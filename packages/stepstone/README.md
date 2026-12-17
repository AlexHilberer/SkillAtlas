# stepstone

Searches [StepStone](https://www.stepstone.de) (Germany) and reads its job pages. Requests use the TLS fingerprint and headers of Chrome (`curl_cffi`) and wait a few seconds between each other.

```python
from stepstone import Client

client = Client(pause=3)
jobs = client.search('data engineer', 'Saarbrücken', radius_km=40, max_age_days=2)
job = client.details(jobs[0].id)  # adds the description as Markdown, contract type and hours
```

`search` reads the results from the JSON StepStone embeds in the page and keeps only the jobs that match within the radius, not the nationwide and related ones StepStone adds below them. `details` reads the schema.org `JobPosting` of the job page. Both raise `stepstone.Blocked` on 403 or 429. StepStone's robots.txt disallows search addresses with filters and its terms of use restrict automated access, so whoever runs this is responsible for it.

Tests: `python -m pytest packages/stepstone/tests` (offline, with made-up pages).
