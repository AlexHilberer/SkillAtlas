# Analysis

What the app answers, how each figure is calculated, what the data shows, and where it should not be trusted.

## Questions

| Question | Where | Method |
|---|---|---|
| Where are the jobs? | Overview map | Kernel density of job locations, drawn as contour lines |
| What gets juniors in, what moves seniors up? | Skills | Difference of two shares with a significance test |
| Which skills belong together? | Skills | Lower confidence bound of the conditional share minus the general share |
| Which jobs fit me, and what should I learn? | My fit | Weighted skill coverage, hard conditions, counterfactual per skill |
| Which tools does a type of job need? | Market | Share per category, filtered by job type |
| Which languages and conditions are expected? | Conditions | Exact combinations, not single values |
| What is changing? | History | Last 4 weeks against the 8 weeks before, with the same test |

## What the data shows

777 jobs of 351 companies, posted between 17 September and 16 December 2026, collected with one 90-day load. Shares refer to all jobs unless a group is named.

### The border is a language border

![Required languages, level and experience](screenshots/conditions.png)

| Required | Luxembourg (450 jobs) | Saarland, Trier, West Palatinate (327 jobs) |
|---|---|---|
| English | **93 %** | 72 % |
| French | **36 %** | 1 % |
| German | 4 % | **86 %** |

Only 4 % of the jobs in Luxembourg ask for German, so a German-speaking applicant needs English there, and French for every third job. The platforms differ too: SAP appears in 22 % of the jobs on the German side and in 8 % of those in Luxembourg.

### Data engineering is a Python and SQL job with a platform on top

![Market tab with data engineering selected](screenshots/selection.png)

Of the 45 data engineering jobs, 67 % name Python, 64 % SQL and 58 % ETL. Then come data quality (49 %), data warehousing (44 %), AWS (40 %), Spark and data modeling (38 % each), Azure (36 %) and Databricks (31 %). 80 % of these jobs are in Luxembourg.

### Juniors are hired for tools, seniors for systems

![Junior against senior](screenshots/skills.png)

| Skill | Junior and intern (106 jobs) | Senior and lead (242 jobs) |
|---|---|---|
| Python | **37 %** | 20 % |
| Large language models | **19 %** | 7 % |
| Git | **13 %** | 3 % |
| CI/CD | 14 % | **25 %** |
| DevOps | 4 % | **11 %** |
| Data modeling | 2 % | **10 %** |
| Data governance | 2 % | **9 %** |

Among jobs that state a level, there are more than twice as many for seniors and leads as for juniors and interns. The median of the stated minimum experience is 5 years. Both describe only ads that state a value: 49 % name a level and 34 % a number of years. Since then a job without a level in its title gets one from its minimum years, its wording or the LLM (see [the pipeline](data-pipeline.md)), so the share with a level is higher than these figures of 16 Dec.

The skill network shows the most asked skills of the filtered jobs. When skills are selected, it lays out only them and the skills named most often with them, in the same force layout.

## Methods

### Chance or difference

With small groups, differences appear by chance. Two shares count as different only if a two-sided z-test for proportions with pooled variance rejects equality at 5 %:

```
|a/n - b/m| > 1.96 * sqrt(p * (1 - p) * (1/n + 1/m))     with p = (a + b) / (n + m)
```

Everything else is shown in pale colours with the note "may be chance" instead of being hidden. The function is `differs` in [`api/common.py`](../backend/app/api/common.py) and serves the level comparison and the trends.

### Skills that belong together

A plain co-occurrence ranking only repeats the most common skills, and a ratio such as lift favours rare ones. SkillAtlas ranks pairs by

```
Wilson lower bound of P(B | A)  -  P(B)
```

The Wilson bound is the share that a small sample safely reaches. "5 of 5 jobs" therefore does not beat "45 of 50". Pairs where one name contains the other are dropped, and a skill appears in at most two pairs.

### Profile match

```
score = 100 * (0.7 * skill coverage + 0.3 * similarity)
```

- **Skill coverage** is the weighted share of the named skills that are in the profile. Required skills count 3, unspecified 2, preferred 1. A focus skill, starred in the profile, counts three times that.
- **Similarity** is the cosine between the embeddings of job and profile, scaled from 0.2 to 0.7 onto 0 to 1.
- **Level.** The years in the profile are compared with the job. An ad that states years is taken at its word; otherwise the level stands for a typical minimum: mid-level 2, senior 5, lead 8 years. More than one year short counts as an experience gap. An internship for someone with a year of experience, or a job whose stated maximum lies more than two years below the profile, is overqualified. Both multiply the score by 0.6, and so does a language the job requires at a higher level than the profile. If the profile ticks the levels it looks for, those decide instead of the years: a job at another level is under- or overqualified, a job without a level fits.
- **Top 5.** The highest scores among qualified and stretch jobs; not yet is left out.

The score sorts. Whether someone is qualified is decided by rules that can be read and checked:

| Result | Rule |
|---|---|
| Qualified | at least 60 % of the required skills, and languages, experience and degree fit |
| Stretch | at least 40 % of the required skills and at most one gap. With a missing language, more than 90 % of the required skills: qualified needs the level the ad asks for |
| Not yet | everything else, also a job that names no technical skill |

**What to learn next** is a counterfactual: for every missing skill it counts the jobs that would become "qualified" with exactly this one skill more. That differs from the most demanded missing skill.

![My fit with a demo profile](screenshots/my-fit.png)

### Charts that filter each other

A click in a chart narrows all others, but never the chart itself, otherwise it would shrink to the clicked bar. Every value is delivered twice: `base` for the filter alone and `jobs` for the filter plus selection. The base stays visible as an outline, so the comparison with the whole is never lost.

### Employers

The Employers page ranks the employers of the filtered jobs, within one country (Luxembourg by default, Germany or both; the city's country decides, and a job placed in both counts in both), optionally within one field (data and AI, cloud and platform, software) and without consultancies, staffing agencies and research. For these jobs it shows how many ads require French, German or English, which cloud and data platforms the ads name, which skills, tools and methods they name most and which certifications they mention. A language counts when the ad requires it, a language named as an alternative does not. Each employer lists the same figures for its own jobs; a click opens its jobs, the best fit first, and the main skills, tools and methods it names. It uses the shared filter, so the place, the period and the industry narrow it like every other page.

## Limits

- **Only surviving ads.** The boards show what is still online. The rising curve in the history is mostly this effect, because older ads have already closed.

  ![History](screenshots/history.png)

  The app states this in the chart and warns that comparisons over time are unreliable until daily collection covers the whole window of 12 weeks, about 10 March 2027.
- **Many tests at once.** The 5 % level applies to one comparison. With dozens of skills, some marked differences are still chance. There is no correction, so single skills near the threshold deserve caution.
- **The search terms define the market.** Boards answer "Data Analyst" also with risk managers or controllers. These jobs count unless a job type is selected.
- **LinkedIn is incomplete.** It cut off most searches of the first load. The gaps close over the following runs.
- **Extraction follows rules.** Its precision has not been measured on labelled ads yet. Unusual wording is missed, and a missing value is shown as "Not stated", not as "no".
- **One region, one point in time.** The figures above describe this load and are not a forecast.
