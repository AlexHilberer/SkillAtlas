# SkillAtlas

Collects data, AI and platform jobs in Saarland, Luxembourg and around Trier and Kaiserslautern from LinkedIn, Indeed and Glassdoor once a day, counts each job once, and compares them with your profile.

- **Overview:** map with job density as contour lines and a timeline to narrow the period, top 5 to apply to, postings per day, main skills and platforms
- **Deep dive:** six tabs. Everything in the charts can be clicked, see below
  - **Skills:** what junior jobs ask for compared with senior jobs, and which skills come together
  - **My fit:** how many jobs fit you, and what to learn next
  - **Market:** platforms per industry, and the tools to know per area and job type
  - **Conditions:** languages, level, experience, work model and degree
  - **History:** postings over up to 10 years, rising and falling skills, job types and companies over time
  - **Jobs:** all jobs as a list
- **Filters:** search term, industry, place, language, source, period, skills, level and work model. They apply to both pages and are remembered in the browser. Without a choice, the last 30 days are shown
- **Settings** (gear icon): profile, companies, search terms (each with the job boards that search it) and places, review of duplicates and new skills, state of the last run

## Selecting in the charts

A click on an element in the deep dive selects it, and all other charts and the job list follow. This selection is separate from the filters at the top.

- Combine as much as you like, on all tabs. Several elements of one chart mean "or", different charts mean "and". Several skills mean jobs that name all of them.
- Outlines and the first number show the value without the selection.
- Click an element again to remove it, click beside the elements to clear that chart, or press `Esc` to clear everything.
- The selection is gone when you leave the deep dive or reload. **Keep as filter** moves it to the filters at the top, where one exists.

## What counts

An ad counts as offline 30 days after it was last seen. You can retire it earlier in the job panel. A repost after that counts as a new job.

The language an ad is written in counts as required at C1. If a job is advertised in several languages, C1 is required in each. The language filter hides jobs that require a language you did not select.

## Data model

```
dim_date ─┐                    ┌─ bridge_posting_skill ── dim_skill
dim_company ── fact_posting ───┼─ bridge_posting_city ─── dim_city
                   │           └─ bridge_posting_search ─ dim_search
               fact_fit (match with the profile)
```

Bronze holds the ads as delivered, silver one row per real job, and gold is this star schema made of views.

## Containers

| Container | Purpose | Runs |
|---|---|---|
| `frontend` | Web app (nginx), forwards `/api` and `/auth` | always |
| `backend` | API, creates and updates the tables at start | always |
| `jobs` | Scrapes, deduplicates, extracts, learns, cleans up | once a day, then exits |

## Start

1. Copy `.env.example` to `.env` and fill in the Foundry settings.
2. Choose the database.

**Test database** (pgvector, port 5442):

```bash
docker compose -f docker-compose.dev-db.yml up -d
export COMPOSE_FILE=docker-compose.yml:docker-compose.with-dev-db.yml
```

**Existing `central_postgres`**: create a project role with its own schema, and make sure the `vector` extension is installed. SkillAtlas creates everything else. Set this in `.env`:

```bash
DATABASE_URL=postgresql+psycopg://<role>:<password>@central-postgres:5432/<database>
```

```bash
export COMPOSE_FILE=docker-compose.yml:docker-compose.external-db.yml
```

3. Build, start the web app, and run the first job:

```bash
docker compose --profile jobs build
docker compose up -d                  # http://localhost:8020
docker compose run --rm jobs
```

4. Add what you know under **Settings > My profile**, or import a Resume_Builder file. Name and contact details are not read.

```bash
docker compose run --rm -v /path/to/resume.en.yaml:/resume.yaml:ro jobs python -m app.cli import-profile /resume.yaml
```

## Daily schedule

Any scheduler works. Example for cron, at 06:15:

```cron
15 6 * * * cd /path/to/SkillAtlas && COMPOSE_FILE=docker-compose.yml:docker-compose.external-db.yml docker compose run --rm jobs >> /var/log/skillatlas.log 2>&1
```

The exit code is 1 if every search failed or a processing step crashed. Blocked searches are shown in **Settings > Searches**, and the next run covers the missed period. Two runs at the same time are not possible.

A run takes a while because LinkedIn is queried slowly on purpose. Every search covers the last 48 hours, since its last success at most. LinkedIn work and the other job boards strictly take turns (LinkedIn, Indeed, LinkedIn, Glassdoor, ...), so LinkedIn rests after every request. First the LinkedIn searches list the postings, and a search that fails or ends partial is tried again after longer and longer waits, starting at the page that failed. Every posting without text goes into a queue (`bronze_detail_queue`). Then its page is read, one by one. After a 429, LinkedIn work waits one minute, then twice as long each time, at most five minutes. A blocked page is tried up to five more times. If it stays blocked, it stays queued for the next run. A posting that waited more than 3 days is processed without its text.

## Storage

| Setting | Effect |
|---|---|
| `TEXT_RETENTION_DAYS=0` | Job descriptions are kept forever. A number deletes them that many days after the ad was last seen |
| `RAW_RETENTION_DAYS=30` | Raw scraper data is deleted. This is always on |

Skills, languages, conditions and statistics are kept. **Settings > Searches** shows the size of the database.

## Resources

Measured with about 100 jobs stored:

| Container | Memory | Image |
|---|---|---|
| `frontend` | 20 MB | 62 MB |
| `backend` | 90 MB | 232 MB |
| `jobs`, only during a run | up to 180 MB | 398 MB |

The test database needs about 40 to 80 MB more.

## Tokens

Skills and conditions are extracted with rules, not with the model. The model is used for embeddings of new jobs and for at most one call per run, which classifies unknown terms and companies without an industry. `LLM_DAILY_TOKEN_CAP` limits that call. Usage is shown in **Settings > Searches**.

## Login

Without `OIDC_ISSUER` there is no login, so keep `WEB_BIND=127.0.0.1`. Any OpenID Connect provider works. With Authentik:

1. Set `SKILLATLAS_URL`, `SKILLATLAS_CLIENT_ID` and `SKILLATLAS_CLIENT_SECRET` for the Authentik worker and mount `deploy/authentik-blueprint.yaml` in `/blueprints`. It also marks emails as confirmed, which SkillAtlas requires and Authentik doesn't do by default. Keep the Authentik setting that stops users from changing their own email. If you create the provider by hand, add the same email mapping.
2. Fill in `.env`:

| Setting | Value |
|---|---|
| `OIDC_ISSUER` | `https://<authentik>/application/o/skillatlas/` |
| `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` | as in step 1 |
| `OIDC_REDIRECT_URI` | `https://<skillatlas>/auth/callback` |
| `OIDC_ALLOWED_EMAILS` | your email in Authentik. Everybody else is rejected |
| `SESSION_SECRET` | at least 32 random characters, for example from `openssl rand -hex 32` |

The backend container must be able to reach Authentik (`docker-compose.yml` maps `auth.hilberer.dev` to the host for the homelab). The reverse proxy must pass on `Host` and `X-Forwarded-Proto`.

## More job boards

JobSpy supports further boards. Add one to `SITES` in `backend/app/pipeline/scrape.py`. It then appears in the source filter and the charts by itself.

## Licences of the data

[NOTICE](NOTICE) lists the sources of map, town coordinates and fonts. If you make the app public, link it there.

## Note

LinkedIn's terms of use do not allow scraping. This tool keeps the volume low, but blocks can still happen.

Development notes are in [CLAUDE.md](CLAUDE.md).
