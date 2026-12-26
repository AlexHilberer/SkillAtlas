# Data model

Three layers in one PostgreSQL schema: bronze keeps what the boards delivered, silver holds one row per real job, gold is a star schema for analysis. Prefixes separate the layers, because the project role of the shared database owns exactly one schema.

| Layer | Grain | Form | Lifetime |
|---|---|---|---|
| Bronze | one ad on one board | tables, payload as JSONB | payload is deleted after 30 days |
| Silver | one real job | normalised tables | kept |
| Gold | one real job | views | computed on read |

## Gold: star schema

```mermaid
erDiagram
    dim_date ||--o{ fact_posting : "posted_on"
    dim_company |o--o{ fact_posting : "company_id"
    fact_posting ||--o{ bridge_posting_skill : ""
    dim_skill ||--o{ bridge_posting_skill : ""
    fact_posting ||--o{ bridge_posting_city : ""
    dim_city ||--o{ bridge_posting_city : ""
    fact_posting ||--o{ bridge_posting_search : ""
    dim_search ||--o{ bridge_posting_search : ""
    fact_posting ||--o| fact_fit : "posting_id"

    fact_posting {
        int id PK
        date posted_on
        int company_id FK
        text job_type
        text seniority
        text seniority_source "title, years, text, llm, suggested, manual"
        text seniority_suggested
        int years_min
        text education
        text working_model
        text status "open, offline, retired"
        int ads "ads merged into this job"
    }
    fact_fit {
        int posting_id FK
        float coverage
        float similarity
        text_array missing
        text_array gaps
        int score "0 to 100"
        text qualification
        text level_fit "fits, over, under"
    }
    dim_company {
        int id PK
        text name
        text industry
        text industry_source "source, name, llm, manual"
        text size
    }
    dim_skill {
        int id PK
        text name
        text kind "technical, tool, methodology, soft"
        text category
    }
    dim_city {
        int id PK
        text name
        text country
        float lat
        float lon
    }
    dim_date {
        date date PK
        date week
        date month
        int weekday
    }
    dim_search {
        int role_id PK
        int location_id PK
        text term
        text place
    }
    bridge_posting_skill {
        int posting_id FK
        int skill_id FK
        text importance "required, preferred, unspecified"
    }
```

- **Grain.** `fact_posting` has one row per real job. `ads` tells how many ads were merged into it.
- **Bridges instead of wide rows.** A job has many skills, towns and searches (a search is a term at a place, so the filter groups terms by place). `bridge_posting_skill` also carries the importance, so "required" and "nice to have" are separable in any query.
- **Two facts.** `fact_fit` depends on the user's profile and is expensive, so market statistics do not touch it.
- **Corrections win.** `dim_company` puts manual values (`company_override`) over scraped ones with `COALESCE`. A later scrape cannot undo an edit, and `industry_source` shows where a value came from.
- **Views, not tables.** There is no refresh step and no stale copy. With 777 jobs, the largest request of the app takes less than 0.2 seconds.

### Example queries

Most requested data engineering skills:

```sql
SELECT s.name, count(*) AS jobs
FROM fact_posting p
JOIN bridge_posting_skill b ON b.posting_id = p.id AND b.importance = 'required'
JOIN dim_skill s ON s.id = b.skill_id AND s.category = 'pipeline'
GROUP BY s.name
ORDER BY jobs DESC;
```

Open jobs per week and industry:

```sql
SELECT d.week, coalesce(c.industry, 'not set') AS industry, count(*) AS jobs
FROM fact_posting p
JOIN dim_date d ON d.date = p.posted_on
LEFT JOIN dim_company c ON c.id = p.company_id
WHERE p.status = 'open'
GROUP BY 1, 2
ORDER BY 1, 3 DESC;
```

A job with several skills appears once per skill after a join with the bridge. Use `count(DISTINCT p.id)` for totals across skills.

## Bronze and silver

```mermaid
erDiagram
    run ||--o{ run_search : "one per term, region, board"
    search_role ||--o{ run_search : ""
    search_location ||--o{ run_search : ""
    bronze_posting ||--o{ bronze_posting_search : "found by"
    bronze_posting ||--o| bronze_detail_queue : "page still to read"
    search_role ||--o{ bronze_posting_search : ""
    search_location ||--o{ bronze_posting_search : ""
    bronze_posting ||--o| silver_posting_source : "merged into"
    silver_posting ||--|{ silver_posting_source : "rule, score"
    silver_company |o--o{ silver_posting : ""
    silver_company ||--o{ company_alias : "other spellings"
    silver_company ||--o| company_override : "manual values"
    silver_posting ||--o{ posting_skill : "importance"
    skill ||--o{ posting_skill : ""
    skill ||--o{ skill_alias : "spellings"
    silver_posting ||--o{ posting_language : "CEFR level"
    silver_posting ||--o{ posting_certification : "rule or llm"
    certification ||--o{ posting_certification : ""
    silver_posting ||--o{ posting_city : ""
    city ||--o{ posting_city : ""
    silver_posting ||--o{ posting_responsibility : "typical tasks"
    responsibility ||--o{ posting_responsibility : ""
    silver_posting ||--o{ duplicate_candidate : "pairs to check"
    title_decision ||--o{ silver_posting : "title_key, outside IT?"
```

- **Lineage.** `silver_posting_source` links every ad to its job with the rule and score of the match. Any number in a chart can be traced back to ads and their original address.
- **Company names** are resolved through `company_alias`. Merging two companies in the app moves the aliases, so future ads land on the right one.
- **Vectors** are stored next to the job (`vector(512)`, pgvector). There is no vector index: exact comparison is fast enough for this size and has no recall loss.
- **The LinkedIn queue** `bronze_detail_queue` holds one row per ad whose page must still be read, with `pending`, `done` or `gave_up` and the number of attempts. It survives a crashed or blocked run.
- **Outside IT.** `title_decision` holds one verdict per normalised title (`on_topic`, `decided_by` rule, llm or manual, `status` applied or pending). `fact_posting` leaves out jobs whose title is decided outside IT; silver keeps them, so dedup still recognises reposts.
- **Certifications.** `certification` holds every named certification with its vendor, from [`certifications.yaml`](../taxonomy/certifications.yaml) (`seed`) or learned by the LLM (`llm`). `posting_certification` links a job to the ones it names; naming is enough, they don't count as requirements and don't change the fit score. `silver_posting.certifications_version` records the rules a job was checked with, `certifications_asked` that the LLM has read its certificate sentences. Corrections made by hand stay: `vendor_manual` keeps a vendor, `merged_into` sends a name's jobs to another certification, `hidden` marks a name that is no certification.
- **Search settings.** `search_role.sites` and `search_location.sites` name the boards for a term and a place.
- **Not interested.** `posting_dismissal` holds the jobs the user marked as not interesting. They stay in lists and statistics, are never in the top 5 and sort last. The mark survives merges and carries over to a repost of the same company and title.
- **Job status** comes from sightings. Job boards do not report when a job closes, so a job is `offline` 30 days after it was last seen, and a repost after that is a new job. The app does not show this guess. It shows only `retired`, which the user sets by hand as "inactive".

## Dictionary

`skill`, `skill_alias` and `skill_decision` hold the vocabulary of the extraction. Product lines of one vendor count as one skill where ads use them interchangeably: SAP HANA, S/4HANA and SAP BTP are spellings of SAP. It starts from the YAML files in [`taxonomy/`](../taxonomy) and grows in the database. `dictionary_state.version` is stored with every read job, which makes it clear which texts must be read again. Skills have a kind: technical skill (a general field or concept), tool (something used to solve problems: language, operating system, product, library), method (practice or discipline, also technical ones) or general skill (personal traits and business knowledge outside IT). `agent_log` is the protocol of the skill agent.

## Migrations

Alembic creates and changes everything, also the views, when the backend or a job starts. The test setup goes down to an empty schema and up again, so every downgrade is exercised too. The test database uses the same restricted role as production: it owns one schema and cannot create extensions or other schemas.
