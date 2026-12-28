# Data pipeline

One job container runs once a day, takes ads from four job boards through bronze, silver and gold, and exits. This page follows an ad on that way. The tables are described in the [data model](data-model.md), the reasons in the [design decisions](design-decisions.md).

```mermaid
flowchart TB
    subgraph Sources
        I[Indeed]
        G[Glassdoor]
        L[LinkedIn]
        SS[StepStone]
        J[jobs.lu]
        M[Moovijob]
    end
    Sources --> S["<b>scrape</b><br/>19 terms x 6 regions,<br/>on the boards both chose"]
    S --> LD["<b>pages</b><br/>LinkedIn, StepStone, jobs.lu, Moovijob:<br/>queue of missing descriptions, one by one"]
    LD --> B[("<b>Bronze</b><br/>ads as delivered, JSONB")]
    B --> CL["<b>clean + deduplicate</b><br/>MinHash, fuzzy title, city"]
    CL --> SI[("<b>Silver</b><br/>one row per real job")]
    SI --> EX["<b>extract</b><br/>skills, level, languages, degree ...<br/>rules and dictionary"]
    EX --> CE["<b>certify</b><br/>named certifications,<br/>rules and learned names"]
    CE --> EM["<b>embed</b><br/>similar meaning, typical tasks"]
    EM --> LE["<b>learn</b><br/>what rules leave open,<br/>small single-task LLM calls"]
    LE -- "dictionary grew:<br/>extract again" --> EX
    LE -- "new certification:<br/>certify again" --> CE
    SI --> GO[("<b>Gold</b><br/>star schema of views")]
    LE --> P["<b>purge</b><br/>raw data after 30 days"]
```

| Step | Reads | Writes | Code |
|---|---|---|---|
| scrape | search terms with their boards, and places | `bronze_posting`, `run_search` | [`scrape.py`](../backend/app/pipeline/scrape.py) |
| pages | `bronze_detail_queue` | `bronze_posting`, `bronze_detail_queue` | [`detail_queue.py`](../backend/app/pipeline/detail_queue.py), [`jobs_lu.py`](../backend/app/pipeline/jobs_lu.py) |
| silver | unprocessed bronze ads | `silver_posting`, `silver_posting_source`, `silver_company`, `city` | [`clean.py`](../backend/app/pipeline/clean.py), [`dedup.py`](../backend/app/pipeline/dedup.py) |
| extract | texts that are new or were read with an older dictionary | `posting_skill`, `posting_language`, columns of `silver_posting` | [`skills.py`](../backend/app/pipeline/skills.py), [`signals.py`](../backend/app/pipeline/signals.py) |
| certify | texts checked with older rules (vendors are first tidied to the taxonomy's spelling) | `posting_certification`, `certification` | [`certify.py`](../backend/app/pipeline/certify.py) |
| embed | texts without a vector | `silver_posting.embedding`, `posting_responsibility` | [`embed.py`](../backend/app/pipeline/embed.py) |
| learn | terms the dictionary does not know, requirements of jobs with few skills, certificate sentences once per job | `skill`, `skill_decision`, `silver_company.industry`, `certification` | [`discover.py`](../backend/app/pipeline/discover.py) |
| purge | everything past its retention period | deletes | [`purge.py`](../backend/app/pipeline/purge.py) |

A single job can also be sent through these steps again from the job panel ("Regrade", [`regrade.py`](../backend/app/regrade.py)): it is read with the current rules and, if a model is configured, embedded and judged again. Values set by hand stay.

## Incremental loading

Every search covers the time since it last succeeded completely, plus six hours of overlap, at most 48 hours. Only `backfill` reaches further back. The state lives in `run_search`, one row per term, region and board. Each search term and each place choose their boards; a board searches a term at a place only if both chose it, for example LinkedIn only in Saarland and Luxembourg. jobs.lu filters only by its own regions, so it searches Luxembourg.

- **A blocked search is retried in the same run.** A `partial` or `failed` search is tried at most five times in a row, after waits that double with every bad search in a row on that board. A try that brings new rows, such as another LinkedIn page, starts the count of tries again, the wait does not shrink until a search ends `ok`. A partial LinkedIn search starts again at the page that failed. Only the status `ok` moves the window forward, so the next run covers the period again.
- **An ad is never stored twice.** Bronze is keyed by board and the board's own id. A second sighting updates `last_seen`, which later decides whether a job is still online.
- **Each board runs at its own pace.** LinkedIn waits one minute after a 429, then twice as long each time, at most five minutes; Indeed and Glassdoor run straight through, StepStone, jobs.lu and Moovijob, each with a small library of our own in `packages/`, wait about three seconds between any two requests. StepStone searches the German places by town and radius and keeps only its exact matches, not the nationwide and related jobs it adds below them; jobs.lu and Moovijob search Luxembourg. The processing of stored ads runs next to the boards.
- **Descriptions wait in a queue.** LinkedIn, StepStone, jobs.lu and Moovijob list ads without their text. Each one goes into `bronze_detail_queue`, and its page is read after all searches of its board, in that board's lane. A page that stays blocked after five more tries stays queued for the next run. After three days the ad is processed without its text.
- **Two failures in a row** skip the rest of that board. The other boards are not affected.
- **A gap of more than 48 hours is not caught up** by the daily run. After a longer outage, run `backfill`.

## One row per real job

The same job appears on several boards, under different company names and sometimes as a repost. Counting ads would inflate every statistic, so duplicates are resolved when silver is built.

```mermaid
flowchart TB
    A[New ad] --> C["Normalise company, title and city<br/><i>Amazon EU Sarl, (m/w/d), Luxemburg</i>"]
    C --> O["Open jobs of the same company<br/>without a contradicting level"]
    O --> T{"Text similarity >= 0.8<br/>and title >= 85?"}
    T -- yes --> M[Attach to the job]
    T -- no --> N["New job"]
    N --> Q{"Similar text, title and city,<br/>or the same title and text<br/>at another company?"}
    Q -- no --> D[Done]
    Q -- yes --> V["Candidate pair,<br/>compared by embedding"]
    V --> W{"Same title and<br/>cosine >= 0.95?"}
    W -- yes --> M
    W -- no --> R["Review in the app"]
```

- **Ads located only as "Germany"** are not stored, because they say nothing about where the job is (Luxembourg-wide ads stay).
- **Text similarity** is the share of equal values in two MinHash signatures (128 permutations over three-word shingles). The signature is stored with the job, so the comparison still works after the text is deleted.
- **Title similarity** is a token-sort ratio after removing gender suffixes, city names and punctuation.
- **If a text is missing**, the same title in the same city is required.
- **Same company and same normalised title** is one job (rule `title_company`), also from another board or in another town, as long as the texts are in one language and, for two different known towns, similar. A daily sweep (`merge_same_title`) merges such jobs that were stored apart. Similar but not equal titles (Junior and Senior, Dutch and Danish market) are different jobs and stay apart.
- **The later ad wins.** When an ad of a known job is newer, its title, text and date replace the stored ones and the job is read again, so the job always shows the latest version. Older ads change nothing but the sightings.
- **Translations** of one job have little text in common. Pairs in different languages with a cosine of at least 0.7 become candidates, and merge from 0.85 if the title is the same.
- **Every decision is stored** in `silver_posting_source` with its rule and score. A wrong merge can be split in the app, and the pair is remembered as different.

Result after the first 90-day load:

| | |
|---|---|
| Ads processed | 1,141 |
| Real jobs | **777** |
| Merged by text | 301 |
| Merged by meaning | 62 |
| Jobs found on two or three boards | 297 |

**Known gap:** two jobs of one company stayed separate although their embeddings were practically identical. One board listed them in a neighbouring town with a text less than half as long, so they never became a candidate pair.

## Extraction without a model call per ad

A language model per ad would be slow, costly and hard to reproduce. Rules do the work instead.

1. **Sections.** Headings split an ad into tasks, requirements, nice to have, benefits and company presentation, in German, English and French.
2. **Skills.** A dictionary of 349 skills with 658 spellings is compiled into one regular expression. Benefits and company presentation are ignored, because "we use Kafka" in a company portrait is not a requirement.
3. **Importance.** The sentence or its section decides between `required`, `preferred` and `unspecified`.
3b. **Model reading.** After the rules, the LLM reads the first 6000 characters of every ad once and lists the required and preferred skills in standard names. The names the dictionary knows replace what the matcher found (on the labelled jobs the F1 for required skills rose from 0.49 to 0.63 on dev and from 0.52 to 0.69 on test); an empty answer keeps the matcher's result, and names the dictionary does not know stay in `silver_posting.skills_model`. The job type is decided the same way, per job, from title, company and the first 1200 characters.
4. **Ambiguous names** such as R, Go or Chef are matched with exact case and count only if the same line names another skill.
5. **Further signals:** level, years of experience, lowest accepted degree, languages with CEFR level, employment, work model and job type. The LLM reads title and requirements of every job once and decides the level from defined years per level; a level it is sure of (70 % confidence) wins over everything except a level set by hand (0.69 to 0.73 on the dev labels, 0.69 to 0.77 on the test labels). Where it is unsure or finds no hint, the rules decide: the title or the job board first, then the minimum years (up to 1 junior, up to 4 mid, otherwise senior, never lead), then wording in the requirements ("erste Berufserfahrung" junior, "mehrjährige" mid, "langjährige" senior). A job without a rule level and an answer from 40 % confidence waits in Review as a suggestion. A level set by hand is never overwritten. `seniority_source` keeps where it came from.

How often an ad states a value at all (777 jobs):

| Skills | Degree | Work model | Level | Experience |
|---|---|---|---|---|
| 98 % | 66 % | 50 % | 49 % | 34 % |

Missing values stay `NULL` and appear as "Not stated" in every chart. They are never guessed.

## A dictionary that grows

```mermaid
sequenceDiagram
    autonumber
    participant T as Stored texts
    participant D as Dictionary
    participant L as LLM
    participant U as User

    T->>D: capitalised terms the dictionary does not know
    D->>D: keep terms of 3+ companies, mostly in the job part
    D->>L: up to 40 terms with context, 25 per call, only this task
    L-->>D: strict JSON: skill or noise, name, category, confidence
    alt confidence >= 0.8
        D->>D: add skill, raise the dictionary version
        D->>T: read all stored texts again
    else unsure
        D->>U: decide in the app
    end
    D->>D: remember every verdict, also "noise"
```

Statistics do the preselection, the model only judges. A decided term is never asked again, so the number of open terms falls over time.

Before the terms, separate calls sort out jobs outside the field and missing levels, and after them the industries of new companies, each with its own short prompt (`pipeline/judge.py`). Outside IT: obvious titles such as secretary or accountant are hidden by rule, and every other title goes to the LLM once, whatever job type the rules gave it (asking only for the types `other`, `engineering` and `consulting` let almost every wrong verdict through in the evaluation). A second call gives every title its job type (the rules' type is only the first guess: 0.54 against the hand-made labels, the model on the title 0.81). From 70 % confidence the title's jobs are hidden from every view, from 40 % they wait in Review. A job with at most three required skills is read once more by the skill agent (`pipeline/skill_agent.py`, `requirements_asked`). It first looks into the dictionary (`search_skills`, `get_skill`) and only then proposes an alias, a new skill or another kind. The code checks every proposal: the term must stand in the text, must not be an alias already and must not occur in more than 100 postings. From 80 % confidence a proposal applies, below it waits in Review. `agent_log` keeps what the agent looked at, proposed and applied. The same agent judges the unknown terms of the statistics. `python -m app.cli review-kinds`, `review-platforms` and `review-dictionary` let it check kind, category, duplicates and skills that do not exist in that form (merge, remove). The learned skills that many jobs name are copied by hand into `taxonomy/skills.yaml`. The version number makes the dictionary change retroactive: all stored texts are read again without a new scrape.

## Failure handling

- Each step commits on its own, the scrape even after every search. The next run continues from the stored state.
- The boards scrape in parallel lanes and the processing steps run in passes next to them, so Indeed and Glassdoor ads are already in the database while LinkedIn is still waiting for its next turn. `bronze_posting.processed` is the queue of the processing, `bronze_detail_queue` the queue of the LinkedIn pages.
- A failing step does not stop the later ones, above all not the deletion of raw data.
- The result of a run is `ok`, `partial` or `failed`, with counts, tokens and the error. The exit code tells the scheduler.
- A PostgreSQL advisory lock prevents two runs at the same time. It sits on a connection without a transaction, so a long run blocks no index build or vacuum.
- **A database outage is waited out.** When the connection breaks or the server restarts (crash recovery), the run looks once a minute, up to ten times, whether the database answers again (`db.wait_for_db`). A lane then does its current search or page again, a processing pass or run step starts over, and only after ten minutes without an answer does the step fail. The lock connection dies with the database and the lock with it, so a second run could start meanwhile.
- Writes are idempotent (`ON CONFLICT`), so a repeated run creates no duplicates.

## Cost

| 90-day load with 506 new jobs | |
|---|---|
| Embedding tokens | 355,490 |
| LLM tokens | 3,974 |
| Duration | 2 h 36 min, almost all of it slow, deliberately spaced LinkedIn requests |
| Processing after the last request | about 2 minutes |

LinkedIn blocked 55 of its 76 searches partly or completely in this run. The other boards completed all 152. The run used the scheduler before the queue and the lanes, which were built to bring this share down.
