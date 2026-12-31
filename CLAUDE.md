# CLAUDE.md

Project context and rules for AI agents. This file is the single source of truth for the current state of the repo. Keep it current and concise.

Priority: explicit user instruction > this file > agent defaults.

---

## Project

- **Name:** SkillAtlas
- **Purpose:** Scrape LinkedIn, Indeed, Glassdoor, StepStone, jobs.lu and Moovijob daily, count each job once, and show what the market asks for and which jobs fit the user.
- **Stack:** Python 3.11, FastAPI, SQLAlchemy 2, Alembic, Postgres + pgvector; React 19, TypeScript, Vite, Tailwind 4, ECharts, d3-geo; Microsoft Foundry for embeddings and a few small single-task LLM calls per run.
- **Entry point(s):** `backend/app/cli.py` (jobs), `backend/app/main.py` (API), `frontend/src/main.tsx`

## Commands

- **Install:** `cd backend && python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt`; `cd frontend && npm ci`
- **Test database:** `docker compose -f docker-compose.dev-db.yml up -d` (port 5442, databases `skillatlas` and `skillatlas_test`)
- **Dev:** `cd backend && .venv/bin/uvicorn app.main:app --port 8021`; `cd frontend && npm run dev`
- **Evaluation (by hand):** `docker compose --profile jobs run --rm jobs python -m app.cli evaluate [--rerun-llm] [--agent] [--runs 3] [--tag-baseline]`; `eval-sample DIR`, `eval-sample-skills DIR` (whole ads for the skills reference), `eval-sample-random DIR [N]` (uniform draw for a sealed holdout whose labels stay outside the database) and `eval-import FILE` prepare the labels. Needs `MLFLOW_TRACKING_URI` in `.env` to log (the homelab address is `http://host.docker.internal:8130`); cronn has the entry "Classification evaluation" for "Run now".
- **Daily run:** `cd backend && .venv/bin/python -m app.cli run` (`process` skips scraping, `backfill 90` reaches back 90 days). Export `.env` first.
- **Test:** `cd backend && .venv/bin/python -m pytest -q -n 0 ../packages/*/tests` (our scraper packages, offline); the backend venv holds installed copies, so after changing a package run `.venv/bin/pip install ../packages/<name>` again; `cd backend && .venv/bin/python -m pytest -q` (needs the test database, about 20 s in 8 processes, each with its own copy `skillatlas_test_gw*`; `-n 0` for a debugger); `cd frontend && CHROME=<chrome> node e2e/smoke.mjs http://localhost:8020`
- **Screenshots:** `cd frontend && CHROME=<chrome> node e2e/screenshots.mjs <url>` writes `docs/screenshots/`. Only against a database copy with a made-up profile, the repo is public.
- **Lint / format:** `cd frontend && npm run lint`
- **Build:** `docker compose --profile jobs build`
- **Schema changes:** edit `models.py`, add a migration, then `alembic check`

---

## Rules

Bias: caution over speed. For trivial tasks, use judgment.

### 1. Think before coding

- State your assumptions. If you are unsure, ask.
- If a request has several interpretations, list them. Don't pick one silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop, name what is confusing, and ask before writing code.

### 2. Simplicity

- Write the minimum code that solves the problem.
- No features, options, or configurability beyond what was asked.
- No abstractions for single-use code.
- No error handling for impossible cases.
- If it could be half the size, rewrite it. Test: would a senior engineer call this overcomplicated?
- Match the existing style, even if you would do it differently.

### 3. Verification

- Turn every task into a check you can run:
  - "Fix the bug" -> write a test that reproduces it, then make it pass.
  - "Add validation" -> write tests for invalid input, then make them pass.
  - "Refactor X" -> tests pass before and after.
- For multi-step tasks, state a short plan first:
  `1. <step> -> verify: <check>`
- Loop until every check passes. Only then commit.

### 4. Comments

- One short sentence max. No exceptions.
- Only where the code is not self-explanatory. Explain *why*, never *what*.
- No commented-out code, no TODOs, no history notes. Those go in [Pitfalls](#pitfalls) or [Open Tasks](#open-tasks).
- Workarounds are the only place a comment is mandatory (see rule 8).

### 5. File length

- Soft limit: **~600 lines**. Exceeding it means refactor.
- One responsibility per file. Split by responsibility, not by line count.
- A file must be readable top to bottom without jumping around.

### 6. Memory (this file)

- Update this file whenever you change structure, commands, dependencies, or conventions.
- Add anything new you discover about the repo.
- Delete outdated information. This file describes the current state, not history.
- Keep entries short. If a section grows too large, condense it.

### 7. Pitfalls

- Document known issues, failed attempts, and workarounds in [Pitfalls](#pitfalls), not in code.

### 8. Git

**Pushing**
- **Never push.** No `git push` in any form, no exceptions, even if a task seems to require it. Only the user pushes.

**When to commit**
- Commit only if a git repo exists (`git rev-parse --is-inside-work-tree`). Never run `git init`.
- Commit after each completed, working change: one logical change per commit, with tests passing.
- Stage specific files. No `git add -A` or `git add .` without checking `git status` first.
- Never commit secrets or build artifacts.
- Never commit a `.env` file. Variants such as `.env.example` may be committed. Staging `.env` is fine when needed, but unstage it with `git restore --staged <file>` before committing. Make sure `.gitignore` lists `.env`.

**Commit messages**
- One line, imperative mood, max 72 characters. Example: `Split auth service into token and session modules`
- Add a body only if the change can't be understood without one. The body is max 2 short lines.
- Never mention AI, Claude, agents, or any assisting tool. No `Co-Authored-By`, no `Generated with`, no `Claude-Session` trailers, no emoji signatures.

**Fixing mistakes**
- If a commit message mentions an AI tool anyway, undo it immediately:
  `git reset --soft HEAD~1`, then recommit with a clean message.
- Check with `git log -1 --format=%B` after every commit.
- If the `commit-msg` hook rejects a commit, rewrite the message. Never bypass the hook.
- Only rewrite your own unpushed commits. Never force anything, never use `--no-verify`, never rewrite history the user already has.

**Subagents**
- Subagents never commit. The main agent reviews their changes and commits.

---

## Subagents

- `comment-cleaner`: run it on changed files after edits. Its changes go in their own commit. Merge its report into Open Tasks and Pitfalls.
- `file-refactorer`: run it when a file exceeds the line limit. One file per spawn. Merge its report into Architecture and Pitfalls.
- `code-reviewer`: run it on your changes before every commit. Fix its "Must fix" findings first.
- `security-auditor`: run it when a change touches auth, input handling, file paths, subprocesses or network code.
- `debugger`: use it when a failure's cause isn't obvious after one look. Merge its Pitfalls notes.
- `test-writer`: use it when new or changed behavior lacks tests.
- `explorer`: use it for broad searches, so file dumps stay out of your context.
- Subagents never edit this file. You merge their reports.

---

## Architecture

| Path | Purpose |
|------|---------|
| `packages/jobslu/`, `stepstone/`, `moovijob/` | Own small libraries per board: search and job pages, Chrome TLS fingerprint via curl_cffi, a pause between requests. Installed into the jobs image from `requirements-jobs.txt` |
| `backend/app/pipeline/jobs_lu.py`, `stepstone_de.py`, `moovijob_lu.py`, `detail_queue.py` | Those boards in the pipeline (`OWN` in `scrape.py`; place per search, rows like JobSpy's) and the page queue they share with LinkedIn |
| `backend/app/pipeline/` | Daily run: `scrape` lanes with `processing.py` passes (`clean` + `dedup` → `extract` → `certify` → `embed` → `discover`) next to them, then `purge`, driven by `run.py` |
| `backend/app/pipeline/lane_log.py` | Prefixes every log line of a scrape lane, JobSpy's too, with board, search, try and window (`set_lane`, installed by `cli.py`) |
| `backend/app/regrade.py`, `pipeline/vectors.py` | One job through the processing again (job panel); `cosine` lives apart from `dedup` so the API needs no rapidfuzz |
| `backend/app/pipeline/skills.py`, `signals.py` | Rule-based extraction first. Then the model reads every ad once (`judge._judge_skills`, `silver_posting.skills_model`, names kept as it wrote them): the skills it names that the dictionary knows (`skills.model_skills`) replace the matcher's, an empty answer keeps the matcher's, and `extract` applies them again after a dictionary change (dev F1 0.49 to 0.63, test 0.52 to 0.69, about 1000 tokens per job). The matcher's importance comes from the section heading or a cue word in the sentence (`taxonomy/cues.yaml`). The seed holds soft skills and non-IT domain skills (finance, HR, sales) next to the technical ones; generic words are `~` ambiguous. Indented bold lines are joined to their bullet (`clean.join_continuations`), and an ad without a requirements section counts every skill it names as required |
| `backend/app/pipeline/certify.py` | Named certifications: rules from `taxonomy/certifications.yaml` plus learned names in every job, the LLM once per job with a certificate sentence (`certif`/`zertifi`) |
| `backend/app/pipeline/discover.py`, `terms.py` | Finds unknown terms and has the skill agent judge them (chunks of 20, each asked twice: only what both runs propose the same, alias target or kind, is applied from confidence 0.8, a disagreement waits in Review; terms without a proposal are stored as noise). Jobs with at most 3 required skills are read once by the skill agent (`requirements_asked`, `discover_from_sparse_jobs`) |
| `backend/app/pipeline/skill_agent.py`, `api/skill_agent.py` | Skill agent: an LLM with a tool loop (Responses API, at most 8 rounds). Read tools `search_skills`, `get_skill`; write tools `propose_alias`, `propose_skill`, `propose_kind`, `propose_category`, `propose_merge`, `propose_remove` only check (term stands in the posting, not already an alias, not in more than 100 postings, seed kinds stay) and return proposals. A batch run applies them from confidence 0.8 (`settle`), the rest waits in Review; `POST /api/skill-agent` chats and applies nothing, `/apply` confirms. `cli review-kinds`, `review-platforms` and `review-dictionary` (merge, remove, correct) go through learned skills, `cli rejudge-noise [--limit N] [--dry-run]` judges terms once stored as noise again (two runs, current prompt, each term once); relevant learned skills (in 10 or more jobs) are copied by hand into `taxonomy/skills.yaml` and `categories.yaml`, the taxonomy only initialises a database. Seed and manual skills are never merged or removed by the agent. Every conversation is in `agent_log` |
| `backend/app/evaluation/` | Evaluation of the classification against hand-made labels (`evaluation_label`: only ids and answers, never ad text): `sample.py` draws 50 jobs or companies per class and exports them without any prediction, `labels.py` checks and stores labels, `run.py` scores IT relevance, job type, level, industry and skills on a fixed dev and test part, by who decided (rule, model, manual), with calibration and, with `--rerun-llm`, the model alone several times (flip rate, tokens). `tracking.py` logs a run to MLflow (experiment `skillatlas-classification`, paired comparison with the run tagged `baseline`); `thresholds.yaml` holds the lowest accepted values. Only started by hand, see `docs/evaluation.md` |
| `backend/app/pipeline/judge.py` | `ask` (batches of 25, one task per call, limits per run, no token cap) and the LLM tasks outside IT, level and industry. Rules settle obvious cases first |
| `backend/app/postings.py` | Merge and split jobs, merge companies (used by API and pipeline) |
| `backend/app/api/review.py`, `review_hints.py` | Review tab: cases with a recommendation (plain rules, reason code the frontend words), links to the ads, evidence endpoints `/api/decisions/{term}/examples` and `/api/titles/{key}/jobs` |
| `backend/app/api/employers.py`, `frontend/src/pages/Employers.tsx` | Employers page: employers ranked by their jobs in a field (`field`, `in_house` leaves out `SERVICE_INDUSTRIES`), the share of jobs requiring each language, the platforms in `STACKS` and the certifications the jobs name. Uses `JobFilter` |
| `backend/app/api/` | `overview`, `deepdive` (statistics), `history` (postings and trends over time), `status` (last run), `jobs`, and the settings endpoints. Writes need the header `X-Requested-With: SkillAtlas` |
| `backend/app/db.py` | Engine and sessions; `retry_on_outage`, `recover`, `wait_for_db` wait out a database outage (ten checks, a minute apart) in the lanes, the processing passes and the run steps |
| `backend/app/foundry.py` | The only code that calls the model (Foundry or the LiteLLM gateway, `MODEL_API_PATH`) |
| `backend/alembic/` | Migrations. `0003` and `0006` hold the current star schema views, `0022` the search views |
| `taxonomy/` | Seed skills with categories, tasks, industries, cue words, town coordinates. `~` marks an ambiguous alias. `build_geo.py` recreates region map, world map and coordinates from the authorities' data |
| `NOTICE` | Licences of map data, coordinates, fonts and libraries. Every new source or dependency goes here |
| `docs/` | Public documentation: pipeline, data model, analysis, design decisions, operations. Update the page when the behaviour changes. Figures there describe the load of 16 Dec 2026 |
| `frontend/src/` | `pages/` (Overview, `deepdive/` one file per tab), `charts/` one file per chart, `Intro.tsx` zoom from the globe, `useTerrain.ts` map animation, `pages/deepdive/selection.tsx` (what is selected in the charts), `settings/` drawer tabs, `components/`, `navigation.ts` (filters and open panels live in the address, filters also in localStorage, the address wins) |
| `deploy/` | Authentik blueprint for the OIDC login |
| `docker-compose*.yml` | `frontend`, `backend`, `jobs`. Overlays choose the database |

- Layers: `bronze_*`, `silver_*`, and gold as a star schema of views (`fact_posting`, `fact_fit`, `dim_*`, `bridge_*`). Prefixes instead of schemas, because the project role of `central_postgres` owns one schema and cannot create others.
- The backend image has no JobSpy, pandas or rapidfuzz. API modules must not import them.
- The jobs container and the API get the model key; the API only for "Regrade".
- Regrade (`POST /api/jobs/{id}/regrade`, `app/regrade.py`, button in the job panel) reads one job again: extraction, certifications, then with a model embedding, title verdict, level and certification sentences. Manual levels, industries and title decisions stay; without a model the model's results stay too. The title verdict applies to every job with that title. Pipeline steps take an optional `ids` filter for this.
- `company_override` and review decisions always win over scraped or model values.
- `fact_fit` is separate from `fact_posting`, so statistics don't compute fit scores.
- Searches, a term (`search_role`) at a place (`search_location`), find ads and can be filtered by as `place / term` (`bronze_posting_search` records term and place, `dim_search` is every term at every place). They are not job categories.
- The language of an ad is required at B2 (a higher stated level stays), in each language if a job has several ads. `postings.require_ad_languages` enforces it after extraction and merging.
- All endpoints share one filter, `JobFilter` in `api/common.py`. `/api/history` ignores its period. The default period is 30 days, in `PERIOD_DAYS` and in `navigation.ts`.
- The deep dive has two separate layers: filters (address, stored) and the chart selection (memory only, parameters `s_*`, `ChartSelection` in `api/common.py`). A chart ignores its own selection. Skill charts are the exception, except for junior against senior and the pairs. `jobs` follows the selection, `base` never does.
- Job types: the rules (`signals.JOB_TYPES`, first match wins) give every job a first type; the model then gives every job, hidden ones too, its own type from title, company and the first 1200 characters of the text (`judge._judge_job_types`, `job_type_model` and `job_type_asked` on the posting, wins over the rules, `sync_job_types` keeps it; `title_decision.job_type` is only the fallback for older jobs). Measured on the dev labels: rules 0.54, model on the title 0.81, model on title, company and text 0.87. `cli migrate` updates stored jobs, so a rule change needs no scrape. The type can't be corrected by hand.
- `/api/trends` ignores the period and compares the last 4 weeks with the 8 before. `differs` in `api/common.py` decides what counts as chance, also for junior against senior.
- Executive and director count as `lead`.
- Level: the model reads every job once, hidden ones too (`level_asked`) with defined years per level and the answer `none` when the ad gives no hint. A level it is sure of (0.7 or more) is kept in `seniority_model` and wins over the rules, only a manual level wins over it (dev 0.69 to 0.72, test 0.69 to 0.73); the rules, in order, are title or board, minimum years (`signals.sync_levels`, never lead, which also re-applies the model's level last), then wording (`LEVEL_CUES`). A job without a rule level gets the model's unsure answer as `seniority_suggested` (0.4-0.7, Review) or stays without a level; one with a rule level keeps it. `seniority_source` records which; the job panel sets a level (`manual`) and the company's industry (`company_override`) by hand.
- Jobs outside IT are hidden in `fact_posting` by `title_decision` (rule `OFF_TOPIC_TITLES` unless `IT_WORDS`, else one LLM verdict per `title_key` for every job type (the evaluation showed that asking only for `other`, `engineering` and `consulting` let 37 of 38 wrong IT verdicts through); 0.4-0.7 is `status='pending'` in Review). They stay in silver, so dedup still sees them. A rule "5+ skills means IT" was tried and disagreed with the LLM on 23 of 60 titles.
- The Companies tab (`/api/companies/overview`, analysis in `api/company_analysis.py`): fit per company from `fact_fit`, skills an industry names clearly more often than all other jobs (`differs`, ranked by the gap in share, ignores its own industry selection), and each company's most frequent skills next to its rhythm and salaries. Below, the certifications the jobs name (`/api/certifications`, `pages/deepdive/Certifications.tsx`), each opening its jobs; the job panel lists them too.
- Certifications: naming one is enough, they never count as a requirement or change the score. `certifications.yaml` splits entries at ` | ` so that `re:` patterns can hold `|`; a name with a pattern is found only by its patterns (TOGAF only next to "certif", because ads name it as a framework). The names beyond the first batch come from the exam catalogue of CertPrepper (CompTIA, Cisco, Oracle, NVIDIA, Google, Microsoft, Snowflake, Databricks, Scrum, ISTQB, Anthropic, dbt Labs); an entry with `: ` in it needs quotes in the YAML. A name the LLM returns that the rules already know links the known one; a learned name that is also a skill (ITIL, Scrum) links only the jobs the LLM read. A vendor key in the yaml lists its spellings (`PMI | Project Management Institute`); `canonical_vendor` maps the LLM's vendors onto them, else a new vendor is kept. The Companies tab groups by vendor and corrects by hand (vendor, merge into another, "not a certificate"; `vendor_manual`, `merged_into`, `hidden`), which wins over the yaml. `cli export-certifications > taxonomy/certifications_learned.yaml` writes learned and corrected ones back; that file wins over `certifications.yaml`.
- Salaries (EUR per year) are shown only in the Companies tab of the deep dive (`/api/companies/overview`), as the range stated in a company's ads.
- Duplicates: equal `title_key` at one company is one job (`title_company` in `dedup._same_offer`, daily sweep `merge_same_title`); the later ad's text and date win (`postings.adopt_ad`, `merge_postings`). `posting_dismissal` (migration `0028`) marks jobs as not interesting: excluded from `/api/recommendations`, sorted last, kept across merges and reposts (`POST /api/jobs/{id}/dismiss` and `/undismiss`).
- Header: on phones it uses smaller gaps and icon buttons so the log-out button of OIDC mode fits; `e2e/smoke.mjs` checks 320, 360 and 390 px with sign-in switched on.
- Job status: `retired` (set by hand, shown as "inactive"), `offline` (not seen for 30 days, `ONLINE_DAYS` and the view must match), else `open`. Only open jobs take part in the duplicate check, so a repost of a closed job is a new job. The frontend shows only `retired`, because the boards can't tell whether a job is still online. The top 5 (`/api/recommendations`) shows the highest scores among qualified and stretch jobs that are not retired.
- `fact_fit` is written out in full in `0024`. `level_fit`: if the profile ticks `levels`, a job at another level is `under` or `over` (no level fits); otherwise the profile's years decide (`years_min`, else mid 2, senior 5, lead 8; interns are too junior from 1 year). `over` and `under` multiply the score by 0.6 and sort after jobs that fit in the job list (`ORDER['fit']` in `api/jobs.py`). A missing language also multiplies the score by 0.6 (`0025`). A focus skill (`profile_skill.focus`, the star in the profile) weighs three times in the coverage.
- Industry: the company name wins (`taxonomy/industry_names.yaml`, applied in `dedup._company` and by `cli migrate`), then the model, which also checks the job board's label (`industries.yaml`) and replaces it from confidence 0.6 (the label was right in 69 % of the cases, the model in 79 %; a scrape does not reset the model's answer). A manual industry in `company_override` wins over all.
- UI text: English is the key, `t()` in `src/i18n/index.ts` looks up German in `src/i18n/de-*.ts` (one file per folder). German is the default, the switch reloads the page. Wrap every new visible text in `t()` and add the German text. The dev server warns about missing ones, and the German pass of `e2e/smoke.mjs` fails on them. Skill names, titles, companies and towns stay untranslated.
- Login fails closed: `auth.check_settings` stops the start if it is half configured, and the provider must confirm the email (`email_verified`).
- A search term and a place each choose their job boards (`search_role.sites`, `search_location.sites`, edited in Settings; terms default to all six boards, places to LinkedIn, Indeed and Glassdoor; StepStone serves only German places, jobs.lu and Moovijob only Luxembourg, so the seeds and migrations add them there). A board searches a term at a place only if both chose it. A new job board needs an entry in `SITES` in `pipeline/scrape.py`, in `OWN` if it has a library of ours, and in `QUEUED` if its searches return no text, plus the lists in `api/settings.py`, `cli.py`, `Searches.tsx` and `format.ts`. Filters and charts pick it up from the data. Every search covers at most the last 48 hours (`MAX_WINDOW_HOURS`), only `backfill` reaches further. Each board is a lane of its own (one thread, own DB session) at its own pace: LinkedIn fires whenever its timer is up, Indeed and Glassdoor run straight through and only slow down after a failed search. A `Processor` (`pipeline/processing.py`) runs the steps silver, extract, embed and learn in passes next to the lanes (queue: `bronze_posting.processed`, at most every `PROCESSING_INTERVAL_SECONDS`, plus a last pass after the lanes), then `purge` runs. LinkedIn requests go through `ChromeSession` (`pipeline/browser.py`, curl_cffi with Chrome's TLS fingerprint, JobSpy's own session for LinkedIn is plain `requests`). LinkedIn work is first all searches, then the page of every posting in `bronze_detail_queue` (pending, done, gave_up), one by one: a blocked LinkedIn request waits 60 s, then twice as long each time, at most 300 s (a page or search is tried at most five times in a row; a search that got further, meaning new rows, starts counting again) and a page stays queued if it stays blocked. On our own boards a timeout, broken connection or 5xx answer on a page counts as blocked too (`detail_queue.is_transient`), so the lane pauses and tries again; any other error counts as a page without text. `scrape()` in `pipeline/scrape.py` is the scheduler, `pipeline/detail_queue.py` holds the queue.
- Review tab (`frontend/src/settings/review/`): every case is one `ReviewRow` (recommended choice is the filled button, `SourceLinks` to the original ads, lazy details); duplicates open a side-by-side `Compare`. `Drawer wide` widens the drawer for it.
- Colours carry meaning: violet is the market, lime is the user's profile, white is selected. No orange and no blue, also not as a tint in the greys. The values live in `index.css` and `charts/theme.ts` and must match.
- Fit has its own colours: lime qualified, violet stretch, red (`unfit`) not yet. Every job gets a class, however few skills it names (`0012`); a missing language or any other gap rules out qualified, and a missing language allows stretch only above 90 % required coverage (`0018`).
- Map data must allow commercial use without a credit on the map. GISCO and geoBoundaries don't.
- The map highlights Saarland, Luxembourg, Trier and Trier-Saarburg (frame in `charts/projection.ts`). Towns in the Eifel and Hunsrück still show in the background, towns beyond `ON_MAP` in `api/overview.py` count as "without a town on this map".
- Inputs use 16 px text on phones (`.input` in `index.css`); smaller text makes iOS zoom in on focus. `e2e/smoke.mjs` reports any element that sticks out on the right (`sticksOut`).
- The CSP allows no outside resources. Fonts and map are bundled.

## Evaluation first

- Every change to classification (rules in `signals.py`, prompts in `judge.py`/`skill_agent.py`, model, splitting or merging a step) is judged by the evaluation (`docs/evaluation.md`): run `evaluate --rerun-llm [--agent]` before and after, tune only on dev errors, keep the change only if the test part does not get worse against the `baseline` run (the spread is taken as 5 points: up to 0.05 is neither better nor worse), and raise `labelset_version` plus a new baseline when labels change. A change to the pipeline also changes the evaluation where needed (a new or split step gets its own task, prediction source and `--rerun-llm` support, hash and tests); the evaluation must always measure what the pipeline really does.

## Conventions

- **Language specifics:** Follow the path-scoped rules for each language (Python, JS/TS, Bash, Java, C#). Where they are silent, follow the language's standard style guide and the patterns already in the file.
- **Naming:** Use descriptive names over abbreviations, and the casing convention of the language. Booleans read as questions (`is_ready`, `hasAccess`). Functions are verbs, and types are nouns. Match the existing names in the codebase before introducing new patterns.
- **Error handling:** Validate input at system boundaries (CLI args, files, network, external APIs), and trust internal code. Fail fast with specific error types and messages that name the bad value. Keep the cause when wrapping errors. Never swallow errors silently (no empty catch blocks). Catch only what you can handle, and let the rest propagate.
- **Testing:** Use the test framework the project already uses. Every behavior change comes with a test. Tests are fast, deterministic, offline and independent of each other. Test behavior through public interfaces, not implementation details. Mock only at external boundaries (network, time, filesystem, subprocess).
- **Dependencies:** Prefer the standard library, then existing dependencies. Add a new one only if it saves substantial code, is actively maintained, and has a compatible license. Declare it in the project's manifest (`pyproject.toml`, `package.json`, `pom.xml`/`build.gradle`, `.csproj`) with a version constraint, use the lock file of the existing package manager, and keep dev-only tools out of the runtime dependencies. Record every new dependency and why it was added in this file.
  - `python-jobspy` (jobs only): scraping of LinkedIn, Indeed and Glassdoor. `jobslu`, `stepstone`, `moovijob` (jobs only, `packages/`): boards JobSpy doesn't cover; need `curl_cffi`, `beautifulsoup4`, `markdownify`, which JobSpy brings anyway. `rapidfuzz` (jobs only): fuzzy titles. `pgvector`: vector column type.
  - `authlib`, `itsdangerous`: optional OIDC login. `httpx`: HTTP client for Foundry.
  - `@fontsource-variable/geist`, `@fontsource-variable/geist-mono`: bundled fonts.
  - `echarts`: network and line charts. Other charts are HTML or SVG. `d3-geo`, `d3-contour`: map projection and density contours. `d3-force`: fixed layout of the skill network.
  - `mlflow-skinny` (jobs only): client for the evaluation log on the MLflow server of the homelab.
  - `pytest-xdist` (dev): runs the tests in parallel.
  - `playwright-core` (dev): browser smoke test.

---

## Pitfalls

### Known issues

- LinkedIn answers with 429 after a few searches. Impact: those searches are stored as `partial` or `failed`, and the next run covers the same period again. A search that fails or ends partial is tried at most five times in a row (`MAX_TRIES`), after waits that double with every bad search in a row of that site (`MAX_BACKOFF_STEPS`). Only an `ok` search ends that streak, a partial one does not, and the page phase counts its own. A gap of more than 48 hours between two successful searches is not caught up, except with `backfill`. Backoff does not help against an IP block. Location: `pipeline/scrape.py`
- The scrape lanes and the processing passes update the same `bronze_posting` rows. Both take their row locks in id order (`scrape._search` locks the rows it found first, `build_silver` and `_note_languages` order by id and commit every 50 rows). Any new code that updates many bronze rows must do the same, or the run fails with a deadlock (`test_lanes_and_passes_that_touch_the_same_rows_do_not_deadlock`).
- Job boards don't say when a job closes, and a search rarely returns an old ad again. Impact: "offline" usually means 30 days after the ad was found.
- jobs.lu forbids scraping in its terms and sits behind Akamai bot protection; it may start refusing (`jobslu.Blocked`). Its keyword search matches any word, like the other boards. Past the last results page it answers 404.
- StepStone restricts automated access and its robots.txt disallows the filtered search addresses (`?radius=&page=`) we use; it may start refusing (`stepstone.Blocked`, also raised for a page without its embedded results). It answers 403 "Access denied" for a job address without the text part, so `details` puts a placeholder there. stepstone.lu redirects to jobs.lu, StepStone's Luxembourg board, and stepstone.de finds no exact matches in Luxembourg, so StepStone searches only German places. Only the `main` section of its results is kept: 3 to 11 jobs per search, the `semantic` and `regional` ones (40 to 190) are nationwide or loosely related.
- Moovijob job pages have no address by number, so the page path is the job's id. Its search lists a few promoted older jobs first and the result list twice (phone and desktop). Ads located only as "Luxembourg" get no town.
- Glassdoor has no Luxembourg site in JobSpy. Its Luxembourg searches go through glassdoor.de (`GLASSDOOR_COUNTRIES`).
- A job split by hand has no skills until the next run. Until then the job list shows it, but the charts and their counts don't.
- Ads that closed before daily collection started (16 Dec 2026) are missing. Impact: trends are not reliable until about March 2027, and the History tab says so.
- After a dictionary change, skills in older postings appear only after the next run.

### Attempted and rejected

- **Approach:** Merge jobs on embedding similarity alone.
  **Result:** Separate jobs at one company reach 0.98. The title must match too.
- **Approach:** Temporary tables in migrations.
  **Result:** The production role may not create them.
- **Approach:** `pg_advisory_xact_lock` for the daily run.
  **Result:** It keeps a transaction open for hours ("idle in transaction"), which blocks index builds and autovacuum. `run_lock` takes a session-level lock on an AUTOCOMMIT connection and unlocks it explicitly, because the pool would keep it. The scraper commits its read sessions before it waits.

### Workarounds

- **Problem:** JobSpy fetches LinkedIn details without pauses, and about half are blocked.
  **Workaround:** Own slow loop around JobSpy's private detail method, so the version is pinned below 1.6.
  **Location:** `backend/app/pipeline/detail_queue.py`
  **Remove when:** JobSpy can pause between detail requests.

- **Problem:** JobSpy's LinkedIn scraper uses plain `requests` with a fixed Chrome 120 user agent, a script fingerprint, while its Indeed and Glassdoor scrapers impersonate Chrome through curl_cffi.
  **Workaround:** `use_chrome_for_linkedin()` swaps in `ChromeSession` and drops the fixed user agent. The IP stays the main limit, so the effect is small. To undo, remove the call in `scrape.fetch` and `jobspy_fetcher`.
  **Location:** `backend/app/pipeline/browser.py`
  **Remove when:** JobSpy impersonates Chrome for LinkedIn itself.

---

## Open Tasks

- [ ] Recognise a region without a country, such as "Saarland" or "Trier Region" (reason: 19 jobs have it stored as their country)
- [ ] Compare jobs of one company and title across towns (reason: two Hornbach jobs are counted twice)
- [ ] Tune duplicate thresholds on about 100 hand-labelled pairs (reason: current values come from about 100 jobs)
- [ ] Set up the external schedule and the `central_postgres` role (reason: done outside this repo)
