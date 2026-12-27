# SkillAtlas

What does the data and AI job market in my region really ask for, and which of these jobs fit me? SkillAtlas collects ads from LinkedIn, Indeed, Glassdoor, StepStone, jobs.lu and Moovijob every day, resolves them to real jobs, extracts skills and conditions, and turns them into an interactive market analysis for Saarland, Luxembourg and the Trier region. In German or English.

![Overview with job density map](docs/screenshots/overview.png)

<p align="center">
  <img src="docs/screenshots/phone-overview.png" width="30%" alt="Overview on a phone" />
  <img src="docs/screenshots/phone-market.png" width="30%" alt="Platforms by industry on a phone" />
  <img src="docs/screenshots/phone-conditions.png" width="30%" alt="Required languages on a phone" />
</p>

## In numbers

First 90-day load, 16 December 2026:

| | |
|---|---|
| **1,141 ads → 777 jobs** | Every third ad repeats a job that is already known |
| **7,491 skill mentions** | From a dictionary of 349 skills with 658 spellings in three languages |
| **a few thousand LLM tokens per run** | Rules read the ads, the model only judges what rules leave open, each item once |
| **under 0.2 s** | For the largest analysis request, straight from the star schema |
| **132 backend tests in 20 s** | Plus a browser test of every page on desktop and phone |

## What the data shows

- **The border is a language border.** In Luxembourg 93 % of the jobs require English and 36 % French, but only 4 % German. On the German side, 86 % require German.
- **Data engineering means Python and SQL.** 67 % and 64 % of these jobs name them, followed by ETL (58 %), data quality (49 %) and data warehousing (44 %).
- **Juniors are hired for tools, seniors for systems.** Python, Git and LLMs appear more often in junior jobs. CI/CD, data modeling and governance appear more often in senior ones.

The [analysis](docs/analysis.md) explains the methods, the significance tests and the limits of these figures.

| | |
|---|---|
| ![Junior against senior](docs/screenshots/skills.png) | ![Market filtered by data engineering](docs/screenshots/selection.png) |
| ![Languages, level and experience](docs/screenshots/conditions.png) | ![Fit with a demo profile](docs/screenshots/my-fit.png) |

Screenshots use real job data and a made-up profile.

## Architecture

```mermaid
flowchart LR
    subgraph Boards
        LI[LinkedIn]
        IN[Indeed]
        GD[Glassdoor]
        SS[StepStone]
        JL[jobs.lu]
        MJ[Moovijob]
    end
    subgraph Jobs["jobs container, once a day"]
        P["scrape → deduplicate → extract<br/>→ embed → learn → purge"]
    end
    subgraph DB["PostgreSQL + pgvector"]
        B[("Bronze<br/>ads as delivered")] --> S[("Silver<br/>one row per job")] --> G[("Gold<br/>star schema")]
    end
    F["Microsoft Foundry<br/>embeddings, small LLM"]
    API["backend<br/>FastAPI"]
    UI["frontend<br/>React, nginx"]

    Boards --> P
    P <--> DB
    P <--> F
    G --> API --> UI
```

### Star schema

```mermaid
flowchart LR
    DD[dim_date] --- FP
    DC[dim_company] --- FP
    FP["<b>fact_posting</b><br/>one row per real job"]
    FP --- FF["<b>fact_fit</b><br/>match with the profile"]
    FP --- BS[bridge_posting_skill<br/>+ importance] --- DS[dim_skill]
    FP --- BC[bridge_posting_city] --- CI[dim_city]
    FP --- BQ[bridge_posting_search] --- SE[dim_search]
```

## Engineering highlights

- **Entity resolution.** MinHash text signatures, fuzzy titles and embeddings decide step by step whether two ads are the same job. Each decision is stored with rule and score, and can be undone.
- **Incremental and patient.** Every search remembers its last success and covers only the time since. each board runs at its own pace, blocked searches are retried with growing waits, and missing descriptions wait in a queue in Postgres until LinkedIn answers.
- **Extraction without a model call per ad.** Section detection, a skill dictionary and rules for German, English and French separate "required" from "nice to have".
- **A dictionary that learns.** Statistics find unknown terms, a small LLM call judges them, and all stored ads are read again with the larger vocabulary.
- **Honest statistics.** Differences between groups are tested, small samples are penalised with a Wilson bound, and missing values appear as "Not stated".
- **Linked charts.** A click in any chart filters all the others, while the outline keeps the overall value visible.
- **Privacy and least privilege.** Raw ads are deleted after 30 days, the database role owns a single schema, and the model key reaches the API only for regrading a single job from the app.

## Documentation

| Page | Content |
|---|---|
| [Data pipeline](docs/data-pipeline.md) | The way of an ad from the job board to the chart, duplicates, learning, failures, cost |
| [Data model](docs/data-model.md) | Layers, star schema, lineage, example queries |
| [Analysis](docs/analysis.md) | Questions, findings, statistical methods, limits |
| [Design decisions](docs/design-decisions.md) | What was decided, why, and at what price |
| [Evaluation](docs/evaluation.md) | Hand-made reference labels, the evaluation run, MLflow history; the yardstick for every change to rules and prompts |
| [Operations](docs/operations.md) | Database, first load, schedule, settings, login |

## Tech stack

| Layer | Technology |
|---|---|
| Pipeline | Python 3.11, JobSpy, RapidFuzz, MinHash, SQLAlchemy 2 |
| Database | PostgreSQL 18, pgvector, Alembic |
| AI services | Microsoft Foundry: `text-embedding-3-small`, a small LLM with strict JSON output, one task per call |
| API | FastAPI, OpenID Connect (Authlib) |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, TanStack Query and Router, ECharts, D3 |
| Delivery | Docker Compose, three images, any scheduler |

## Quick start

Requirements: Docker, and a Microsoft Foundry resource for embeddings and learning.

```bash
cp .env.example .env                                        # fill in the Foundry settings
docker compose -f docker-compose.dev-db.yml up -d --wait    # PostgreSQL with pgvector
export COMPOSE_FILE=docker-compose.yml:docker-compose.with-dev-db.yml
docker compose --profile jobs build
docker compose up -d                                        # http://localhost:8020
docker compose run --rm jobs                                # first run, takes a while
```

Then add your skills under **Settings > My profile**. An existing database, the 90-day load and the daily schedule are described under [operations](docs/operations.md).

## Development

```bash
cd backend && python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
cd frontend && npm ci && npm run dev
```

| Task | Command |
|---|---|
| Backend tests | `cd backend && .venv/bin/python -m pytest -q` (needs the test database, scraper and model are faked) |
| Lint and build | `cd frontend && npm run lint && npm run build` |
| Evaluation | `docker compose --profile jobs run --rm jobs python -m app.cli evaluate [--rerun-llm] [--agent]`; run it before and after every change to rules or prompts and keep the change only if it scores better (see [Evaluation](docs/evaluation.md)) |
| Browser test | `cd frontend && node e2e/smoke.mjs http://localhost:8020` |
| Screenshots | `cd frontend && node e2e/screenshots.mjs http://localhost:8020` (use a made-up profile) |

```
backend/app/pipeline/   the daily run, one file per step
backend/app/api/        statistics, jobs and settings
backend/alembic/        tables and views
backend/tests/          pipeline, API, migration and login tests
frontend/src/           pages, one file per chart, map and intro
taxonomy/               seed skills, tasks, industries, town coordinates
docs/                   the pages above
deploy/                 Authentik blueprint for the login
```

## How the LLM is used

The LLM is the second step, never the first. Rules and the dictionary read every ad; the model only sees what they leave open, and every verdict is stored so nothing is asked twice.

| Task | Rules first (free) | Then the LLM | Applied from | Unsure verdicts |
|---|---|---|---|---|
| Outside IT | job type rules place most titles in IT; obvious non-IT titles (secretary, sales, accounting, HR …) are hidden | the remaining titles, at most 150 per run | 0.7: jobs hidden | 0.4–0.7: Review, "Maybe outside IT" |
| Level | title or job board, then minimum years, then wording such as "erste Berufserfahrung" or "mehrjährige" | title and 400 characters of requirements, at most 100 jobs per run | 0.7 | 0.4–0.7: Review, "Level suggestions" |
| New skills | dictionary; statistics keep terms of 3+ companies | the term with its context, at most 40 per run | 0.8: added to the dictionary | Review, "New terms" |
| Industry | company name rules, then the job board's label | name and short text, at most 20 companies per run | 0.6 | stays empty; can be set by hand |

- **One task per call, 25 items per call.** The model is small, so short prompts with one rule set give better answers than one long mixed prompt. Each prompt carries a few examples.
- **Order:** outside IT, level, terms, industries. Jobs hidden in the first step are never sent to the second.
- **Limits per processing pass**, no token cap: at most 150 titles, 100 levels, 40 terms and 20 companies, and nothing decided is asked again. The tokens each run used are stored in `run.llm_tokens`.
- **You decide last.** Manual decisions beat the model and rules, and Settings → Review lists every hidden title and unsure verdict.
- **Not sent to the LLM:** the ad texts as a whole, your profile, and anything about you. Languages, degree, experience, work model and skills in the ads are read by rules only.

## Responsible use

SkillAtlas is a personal project for a single user. The terms of use of LinkedIn and jobs.lu do not allow scraping, StepStone restricts automated access and its robots.txt disallows the filtered search addresses used here. The tool keeps the volume low and waits between requests, but whoever runs it is responsible for respecting the terms of the job boards. Collected ads are not part of this repository.

## License

MIT, see [LICENSE](LICENSE). Map data, coordinates, fonts and libraries keep their own licences, listed in [NOTICE](NOTICE). To cite this project, use [CITATION.cff](CITATION.cff).
