# moovijob

Searches [Moovijob](https://en.moovijob.com) (Luxembourg) and reads its job pages. Requests use the TLS fingerprint and headers of Chrome (`curl_cffi`) and wait a few seconds between each other.

```python
from moovijob import Client

client = Client(pause=3)
jobs = client.search('data engineer', max_age_days=2)
job = client.details(jobs[0].id)  # adds the description as Markdown and the hours
```

`search` returns the newest jobs first, without description and without the carousel of featured jobs. A job's id is the path of its page, because Moovijob has no address by number. `details` reads the schema.org `JobPosting` of the job page. Both raise `moovijob.Blocked` on 403 or 429. Check Moovijob's terms of use before running it; whoever runs this is responsible for it.

Tests: `python -m pytest packages/moovijob/tests` (offline, with made-up pages).
