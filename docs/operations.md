# Operations

## Containers

| Container | Purpose | Runs | Memory | Image |
|---|---|---|---|---|
| `frontend` | Web app (nginx), forwards `/api` and `/auth` | always | 20 MB | 62 MB |
| `backend` | API, creates and updates the tables at start | always | 90 MB | 232 MB |
| `jobs` | Scrapes, deduplicates, extracts, learns, cleans up | once a day, then exits | up to 180 MB | 398 MB |

The overlays `docker-compose.with-dev-db.yml` and `docker-compose.external-db.yml` choose the database. `COMPOSE_FILE` can also stand in `.env`, so that every `docker compose` command uses the right files.

## Existing PostgreSQL

SkillAtlas needs a role that owns one schema, and the extension `vector`. It creates everything else itself. An administrator prepares it once:

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE ROLE skillatlas LOGIN PASSWORD '<password>';
CREATE SCHEMA skillatlas AUTHORIZATION skillatlas;
ALTER ROLE skillatlas SET search_path = skillatlas, public;
GRANT USAGE ON SCHEMA public TO skillatlas;
```

The overlay for an external database expects the Docker network `central_postgres` and the host `central-postgres`. With the [central_postgres](https://github.com/AlexHilberer/central_postgres) project, this replaces the SQL above:

```bash
scripts/create-project.sh skillatlas
docker compose run --rm schemas
```

Then in the `.env` of SkillAtlas:

```bash
DATABASE_URL=postgresql+psycopg://skillatlas:<password>@central-postgres:5432/<database>
COMPOSE_FILE=docker-compose.yml:docker-compose.external-db.yml
```

## First load

```bash
docker compose --profile jobs build
docker compose run -d --name skillatlas-import jobs python -m app.cli backfill 90
docker logs -f skillatlas-import
```

The load runs in the background and takes a few hours, because LinkedIn is queried slowly on purpose. The jobs appear in the app at the end.

**Move existing data instead.** Into an empty schema, before the first start of the app:

```bash
pg_dump -U postgres -d <source> -n skillatlas -Fc > skillatlas.dump
pg_restore -U postgres -d <target> --role=skillatlas --no-owner --no-privileges -n skillatlas --exit-on-error skillatlas.dump
```

## Daily run

Any scheduler works, for example cron at 06:15:

```cron
15 6 * * * cd /path/to/SkillAtlas && docker compose run --rm -T jobs >> /var/log/skillatlas.log 2>&1
```

Every log line of a job board's lane starts with what it is doing, also JobSpy's own lines, for example `[linkedin | Data Engineer | Saarland | try 2/5 | from row 20 | 30 h back] response status code 429` or `[jobslu | page jl-289588 | try 3/5]`. A search or page that goes wrong logs a warning with the next wait on every try, the last try logs how the search ended.

| Command | Effect |
|---|---|
| `docker compose run --rm jobs` | the daily run |
| `... jobs python -m app.cli backfill 90` | every search reaches back 90 days |
| `... jobs python -m app.cli backfill 90 indeed,glassdoor` | the same, only on the named job boards (`linkedin`, `indeed`, `glassdoor`, `jobslu`, `stepstone`, `moovijob`) |
| `... jobs python -m app.cli process` | everything except scraping |
| `... jobs python -m app.cli migrate` | create or update the tables |

Every search covers the last 48 hours at most, so after an outage of more than two days run `backfill` with the missed days. The exit code is 1 if every search failed or a step crashed. Blocked searches are shown in **Settings > Searches**. Two runs at the same time are not possible.

## Settings

All settings come from `.env`, see [`.env.example`](../.env.example).

| Variable | Meaning |
|---|---|
| `DATABASE_URL` | PostgreSQL connection |
| `MODEL_ENDPOINT`, `MODEL_API_KEY`, `MODEL_API_PATH` | Microsoft Foundry resource (path `/openai/v1`, the default) or an OpenAI-compatible gateway such as LiteLLM (path `/v1`). Without endpoint and key, embeddings and learning are skipped |
| `MODEL_NAME`, `MODEL_EMBEDDINGS_DEPLOYMENT` | Deployments for the LLM calls and the embeddings |
| `SEARCH_PAUSE_SECONDS`, `LINKEDIN_DETAIL_PAUSE_SECONDS` | Pause between two searches and between two LinkedIn pages |
| `LINKEDIN_BLOCK_WAIT_SECONDS` | Wait after a LinkedIn 429, doubled each time, at most five times as long (60) |
| `PROCESSING_INTERVAL_SECONDS` | The least time between two processing passes while the boards still scrape (60) |
| `RAW_RETENTION_DAYS` | Raw ads are deleted this long after they were last seen (30) |
| `TEXT_RETENTION_DAYS` | The same for cleaned descriptions, `0` keeps them |
| `WEB_BIND`, `WEB_PORT` | Address and port of the web app (`127.0.0.1:8020`) |

Skills, conditions and statistics are never deleted. The database holds 31 MB with 777 jobs.

## Login

Without `OIDC_ISSUER` there is no login, so keep `WEB_BIND=127.0.0.1` or another address that only a trusted proxy reaches. Any OpenID Connect provider works. With Authentik:

1. Set `SKILLATLAS_URL`, `SKILLATLAS_CLIENT_ID` and `SKILLATLAS_CLIENT_SECRET` for the Authentik worker and mount [`deploy/authentik-blueprint.yaml`](../deploy/authentik-blueprint.yaml) in `/blueprints`. It also marks emails as confirmed, which SkillAtlas requires and Authentik does not do by default. Keep the Authentik setting that stops users from changing their own email. If you create the provider by hand, add the same email mapping.
2. Fill in `.env`:

| Setting | Value |
|---|---|
| `OIDC_ISSUER` | `https://<authentik>/application/o/skillatlas/` |
| `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` | as in step 1 |
| `OIDC_REDIRECT_URI` | `https://<skillatlas>/auth/callback` |
| `OIDC_ALLOWED_EMAILS` | your email in Authentik. Everybody else is rejected |
| `SESSION_SECRET` | at least 32 random characters, for example from `openssl rand -hex 32` |

The backend container must be able to reach Authentik (`docker-compose.yml` maps `auth.hilberer.dev` to the host for the homelab). The reverse proxy must pass on `Host` and `X-Forwarded-Proto`.

## Profile

Add skills, languages, experience and degree under **Settings > My profile**, or import a Resume_Builder file. Name and contact details are not read.

```bash
docker compose run --rm -v /path/to/resume.en.yaml:/resume.yaml:ro jobs python -m app.cli import-profile /resume.yaml
```

## More job boards or another region

- **Boards:** JobSpy supports more. Add one to `SITES` in [`scrape.py`](../backend/app/pipeline/scrape.py), and it appears in filters and charts by itself.
- **Search terms and places** are edited in **Settings > Searches**. Each term chooses the job boards that search it.
- **The map** covers this region. [`taxonomy/build_geo.py`](../taxonomy/build_geo.py) builds it from the authorities' open data.
