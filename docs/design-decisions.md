# Design decisions

The decisions that shape SkillAtlas, each with the reason and the price.

### Views instead of gold tables

| | |
|---|---|
| Decision | The star schema consists of views over silver. |
| Why | No refresh job, no stale data, and a correction in the app is visible at once. Less than 0.2 seconds for the largest request at the current size. |
| Price | Every request calculates again. With far more jobs, `fact_fit` would be the first candidate for a materialised view. |

### Rules extract, the model only extends the dictionary

| | |
|---|---|
| Decision | Skills and conditions are read with a dictionary and regular expressions. The LLM judges only what rules leave open (unknown terms, unsure titles and levels, industries), one task per small call, each item once. |
| Why | Reproducible, testable offline and cheap: a few thousand LLM tokens per run, no matter how many ads it processes. A better dictionary improves old ads as well. |
| Price | Rules for three languages need care, and unusual phrasing is missed. |

### Similar meaning is not enough to merge

| | |
|---|---|
| Decision | Two jobs merge by embedding only if the title matches too. Unclear pairs go to a person. |
| Why | Different jobs of one company reach a cosine of 0.98, because most of the text is the same company presentation. |
| Price | Some duplicates stay until someone decides. A missed merge is visible and reversible, a wrong one hides a job. |

### The text signature outlives the text

| | |
|---|---|
| Decision | A MinHash signature is stored with every job. |
| Why | Descriptions can be deleted after a retention period, and later reposts are still recognised. |
| Price | 128 numbers per job, and a change of the method would need the texts again. |

### State in the database, not in the scheduler

| | |
|---|---|
| Decision | Every search stores its own result, and the next time window follows from it. |
| Why | Any scheduler works, a missed day is made up for, and a blocked board repeats only what is missing. The window is capped at 48 hours, so a long outage needs a `backfill`. |
| Price | More bookkeeping than a fixed "last 24 hours". |

### Three containers, split by dependency and secret

| | |
|---|---|
| Decision | `frontend`, `backend` and a `jobs` container that runs once and exits. |
| Why | Scraping libraries and pandas stay out of the API image (232 MB instead of 398 MB). The API holds the model key only to regrade a single job on request; every scheduled model call runs in `jobs`. Between runs the job needs no memory. |
| Price | Two images from one Dockerfile, and the API must not import scraping code. |

### One schema with prefixes

| | |
|---|---|
| Decision | `bronze_`, `silver_`, `dim_`, `fact_` and `bridge_` in one schema. |
| Why | The shared PostgreSQL gives each project a role that owns one schema and nothing else. Development and tests use the same restricted role, so missing rights show up early. |
| Price | The layers are a convention, not a permission boundary. |

### Two kinds of filter

| | |
|---|---|
| Decision | Filters live in the address and are remembered. A selection in the charts lives in memory and ends with the page. |
| Why | Filters describe what someone is interested in, clicks explore. Mixed together, a click would silently change every later visit. |
| Price | Two concepts to explain. "Keep as filter" connects them. |

### Login fails closed

| | |
|---|---|
| Decision | OpenID Connect is optional, but a half-configured login stops the start. An allow-list and a confirmed email are mandatory. |
| Why | A typo in a setting must not open the app to everyone. |
| Price | A stricter setup, described under [operations](operations.md#login). |
