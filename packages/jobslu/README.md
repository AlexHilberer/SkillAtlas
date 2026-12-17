# jobslu

Searches [jobs.lu](https://en.jobs.lu) and reads its job pages. Requests use the TLS fingerprint and headers of Chrome (`curl_cffi`) and wait a few seconds between each other.

```python
from jobslu import Client

client = Client(pause=3)
jobs = client.search('data engineer', region='luxembourg', max_age_days=2)
job = client.details(jobs[0].id)  # adds the description as Markdown, contract type and hours
```

`search` returns the newest jobs first, without description. `details` raises `jobslu.Blocked` on 403 or 429. jobs.lu's terms of use forbid scraping, so whoever runs this is responsible for it.

Tests: `python -m pytest packages/jobslu/tests` (offline, with made-up pages).
