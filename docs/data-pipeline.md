# Data pipeline

One job container runs once a day, takes ads from three job boards through bronze, silver and gold, and exits. This page follows an ad on that way. The tables are described in the [data model](data-model.md), the reasons in the [design decisions](design-decisions.md).

```mermaid
flowchart TB
    subgraph Sources
        I[Indeed]
        G[Glassdoor]
        L[LinkedIn]
    end
    Sources --> S["<b>scrape</b><br/>19 terms x 4 regions x 3 boards"]
    S --> LD["<b>linkedin details</b><br/>missing descriptions, one by one"]
    LD --> B[("<b>Bronze</b><br/>ads as delivered, JSONB")]
    B --> CL["<b>clean + deduplicate</b><br/>MinHash, fuzzy title, city"]
    CL --> SI[("<b>Silver</b><br/>one row per real job")]
    SI --> EX["<b>extract</b><br/>skills, level, languages, degree ...<br/>rules and dictionary"]
    EX --> EM["<b>embed</b><br/>similar meaning, typical tasks"]
    EM --> LE["<b>learn</b><br/>unknown terms, at most one LLM call"]
    LE -- "dictionary grew:<br/>extract again" --> EX
    SI --> GO[("<b>Gold</b><br/>star schema of views")]
    LE --> P["<b>purge</b><br/>raw data after 30 days"]
```

| Step | Reads | Writes | Code |
|---|---|---|---|
| scrape | search terms and places | `bronze_posting`, `run_search` | [`scrape.py`](../backend/app/pipeline/scrape.py) |
| linkedin details | bronze ads without a description | `bronze_posting` | [`linkedin_details.py`](../backend/app/pipeline/linkedin_details.py) |
| silver | unprocessed bronze ads | `silver_posting`, `silver_posting_source`, `silver_company`, `city` | [`clean.py`](../backend/app/pipeline/clean.py), [`dedup.py`](../backend/app/pipeline/dedup.py) |
| extract | texts that are new or were read with an older dictionary | `posting_skill`, `posting_language`, columns of `silver_posting` | [`skills.py`](../backend/app/pipeline/skills.py), [`signals.py`](../backend/app/pipeline/signals.py) |
| embed | texts without a vector | `silver_posting.embedding`, `posting_responsibility` | [`embed.py`](../backend/app/pipeline/embed.py) |
| learn | terms the dictionary does not know | `skill`, `skill_decision`, `silver_company.industry` | [`discover.py`](../backend/app/pipeline/discover.py) |
| purge | everything past its retention period | deletes | [`purge.py`](../backend/app/pipeline/purge.py) |

## Incremental loading

Every search covers the time since it last succeeded completely, plus six hours of overlap, at most 30 days. The state lives in `run_search`, one row per term, region and board.

- **A blocked search heals itself.** Only the status `ok` moves the window forward. A `partial` or `failed` search is repeated over the same period in the next run.
- **An ad is never stored twice.** Bronze is keyed by board and the board's own id. A second sighting updates `last_seen`, which later decides whether a job is still online.
- **LinkedIn takes turns.** It blocks after a few requests, so a run does 14 of its 76 searches, longest waiting first.
- **Two failures in a row** skip the rest of that board. The other boards are not affected.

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

- **Text similarity** is the share of equal values in two MinHash signatures (128 permutations over three-word shingles). The signature is stored with the job, so the comparison still works after the text is deleted.
- **Title similarity** is a token-sort ratio after removing gender suffixes, city names and punctuation.
- **If a text is missing**, the same title in the same city is required.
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
4. **Ambiguous names** such as R, Go or Chef are matched with exact case and count only if the same line names another skill.
5. **Further signals:** level, years of experience, lowest accepted degree, languages with CEFR level, employment, work model and job type.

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
    D->>L: up to 40 terms with context, 20 companies without industry
    L-->>D: strict JSON: skill or noise, name, category, confidence
    alt confidence >= 0.8
        D->>D: add skill, raise the dictionary version
        D->>T: read all stored texts again
    else unsure
        D->>U: decide in the app
    end
    D->>D: remember every verdict, also "noise"
```

Statistics do the preselection, the model only judges. A decided term is never asked again, so the number of open terms falls over time. The version number makes the dictionary change retroactive: all stored texts are read again without a new scrape.

## Failure handling

- Each step commits on its own, the scrape even after every search. The next run continues from the stored state.
- A failing step does not stop the later ones, above all not the deletion of raw data.
- The result of a run is `ok`, `partial` or `failed`, with counts, tokens and the error. The exit code tells the scheduler.
- A PostgreSQL advisory lock prevents two runs at the same time.
- Writes are idempotent (`ON CONFLICT`), so a repeated run creates no duplicates.

## Cost

| 90-day load with 506 new jobs | |
|---|---|
| Embedding tokens | 355,490 |
| LLM tokens | 3,974 |
| Duration | 2 h 36 min, almost all of it slow, deliberately spaced LinkedIn requests |
| Processing after the last request | about 2 minutes |

LinkedIn blocked 55 of its 76 searches partly or completely in this run. The other boards completed all 152.
