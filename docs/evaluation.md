# Evaluation of the classification

SkillAtlas decides several things per job by rules and, where the rules leave a gap, by a language model: whether a job is IT work, its job type, its level, the industry of its company and the skills it asks for. The evaluation measures how often these decisions agree with a reference made by hand. It only runs when someone starts it, never in the daily run, and it never changes the pipeline's data.

The step-by-step history of what each change brought is in [evaluation-journey.md](evaluation-journey.md).

## Using it for changes

Every change to the classification (rules in `signals.py`, prompts in `judge.py` or `skill_agent.py`, the model, splitting or merging a step) is decided by this evaluation, not by feel:

1. Run `evaluate --rerun-llm [--agent]` before the change (the run tagged `baseline` is the reference) and look at the errors of the dev part only.
2. Change one thing, run it again, and compare per task with the baseline: keep the change only if the test part improves or stays equal and nothing falls under `thresholds.yaml`. The run-to-run spread is taken as 5 percentage points: a difference of up to 0.05 is neither better nor worse, only a larger one counts (a change inside the band may still be kept for cost or as a fix, but its quality is called unchanged).
3. Never tune on test errors. When the labels change, raise `labelset_version` and make a new baseline.

## The reference

- **What is labelled:** IT relevance (`yes`/`no`), job type, level (`intern` to `lead`, or `none` when the ad gives no hint), industry of the company, and for a smaller set of jobs the skills the ad asks for (`required`) and names (`preferred`).
- **Sample:** up to 50 jobs per class of IT relevance, job type and level, and up to 50 companies per industry, drawn at random by what the system said (`cli eval-sample`). One job serves all three job tasks, so far fewer than classes times 50 jobs are labelled. The export holds title, company and the start of the text, never a prediction, so the labeller is blind.
- **Skills reference:** `cli eval-sample-skills` exports about 120 IT jobs spread over the job types with the whole text (the first labels saw only 3000 characters) and the skill agent terms with 300 characters of context instead of 45. Labels made from it carry `labelset_version` 2; the other tasks stay at 1.
- **Dev and test:** the key of every item fixes its part (`split_of`: two fifths test). Prompts and rules are tuned on dev only; test is the acceptance check, and its errors are not looked at.
- **Storage:** table `evaluation_label` in the database (ids and answers only; the repository is public and holds no ad text). `cli eval-import` checks every answer against the allowed classes and replaces an older label. A new label set gets a higher `labelset_version`; runs are only comparable within one version.
- **Who labels:** the first set was labelled by Claude (a language model, like the system under test), so shared blind spots stay invisible. Labels the system disagrees with can be checked and corrected by hand (`labelled_by='manual'`), which overrides the first label.

- **Labelset 3 and the sealed holdout:** the level labels of ads longer than 3000 characters were redone with the whole text (labelset 3, `labelled_by` `claude-full`). A uniform random draw of 400 further jobs (`cli eval-sample-random`, one per title, none already labelled) is labelled by two blind labellers and a third for disagreements; its labels stay in a file outside the database and the repo and are scored once, against a snapshot of the stored answers, with `cli eval-holdout LABELS SNAPSHOT [SKILLS_SNAPSHOT]`. Do not look at its errors and do not tune on it.
- **Skills labels count under today's names:** `skills_score` resolves every label through the dictionary at scoring time, so a merge or a new alias does not turn a label into a miss.

## The run

`cli evaluate` reads the stored decisions of every labelled item and reports, per task and part: accuracy with a 95 % interval (Wilson), macro F1, precision, recall and F1 per class, the confusion matrix, Cohen's kappa, accuracy by who decided (rule, model, manual), and how well the model's confidence matches its hit rate (expected calibration error). Skills are scored as sets: precision, recall and F1 of the required skills, and recall of everything the ad names. A skill missing from the dictionary counts as missed.

- `--rerun-llm [--runs N]` asks the model about every labelled item again, alone and without storing anything, N times (default 3): accuracy per run, how often an item gets a different answer (flip rate), tokens and time. It shows how good the model is independent of the rules, and makes a changed prompt or model comparable.
- `--agent` also runs the skill agent on hand-labelled terms (earlier verdicts, a third each alias, skill and noise, shown as term and surrounding text) in chunks of 20 like the pipeline does, and applies nothing: share of right verdicts, right target of aliases, right kind of new skills, tool calls, rounds and tool errors per run, and how often a verdict flips between runs.
- Every run is logged to MLflow (experiment `skillatlas-classification`, address in `MLFLOW_TRACKING_URI`) with the dictionary version, a hash of the rules, a hash of the prompts and the model as parameters, so each change shows up as a step in the chart. A run tagged `--tag-baseline` is the reference; later runs log the paired difference to it per task (change in accuracy with a bootstrap interval, McNemar's p value). MLflow holds only ids, labels and numbers.
- `app/evaluation/thresholds.yaml` holds the lowest accepted values on the test part. A run below them prints the reason and exits with 1, so cronn shows it red.
- Start it with `docker compose --profile jobs run --rm jobs python -m app.cli evaluate`, or with "Run now" on the entry "Classification evaluation" in the cronn dashboard.

## Limits

- A second labeller (fresh model instances, same guide, no sight of the first labels or the system) re-labelled 100 jobs: agreement 0.98 for IT relevance (kappa 0.96), 0.92 for job type (0.91), 0.90 for level (0.87). Label noise is therefore small next to the gaps to the system (0.94, 0.78, 0.73 on test); the same guide and the same model family stay shared, so this measures how reproducible the labels are, not whether the guide is right.

- Stratifying by the system's answer measures precision per class well, recall per class only roughly (a job the system put in the wrong class could not be drawn for the right one).
- 50 items per class give wide intervals for single classes; read the interval, not only the point.
- The labels follow the definitions in the rules and prompts (`signals.py`, `judge.py`); an unclear definition shows up as disagreement, not as a wrong label.

## What it decided so far

- Kept: every title to the model (IT relevance 0.85 to 0.94 on test), a model step for the job type (0.58 to 0.78), the model checks board industries (0.71 to 0.75), the level prompt with years and `none`.
- Kept: the skill agent prompt for new terms names technical and professional fields ("GIS", "APIs", "Asset Management") and translations as skills (verdict 0.70 to 0.75, dev and test both up about 0.05; the old prompt called "APIs" generic and gave it no proposal). Measured with 3 runs each on labelset 2, after the suite learned to forget the skills the agent had made from the labelled terms (before, such a term looked like an alias of an existing skill).
- Kept: the skill agent judges every chunk of new terms twice and applies only what both runs propose alike (the runs flip on a third of the terms; of the terms they agree on, 84 % are right against 74 % for a single run, and a quarter wait in Review). The suite does the same and reports `applied_accuracy` and `review_share`.
- Kept: the model's level (sure, 0.7 or more) wins over title, years and wording, only a manual level wins over it. The model alone was 0.82 against 0.74 on jobs whose level came from the title, and 0.90 against 0.70 on wording; the rules kept the lead on the years rule alone (0.76 against 0.70). Simulated on the stored answers before the change: dev 0.69 to 0.73, test 0.69 to 0.77.
- Kept: the new level step lifts the whole pipeline from 0.69 to 0.72 on dev and from 0.69 to 0.73 on test (baseline run of 28 Dec 2026). The skill agent applied 0.83 of its answered cases right (0.78 before the two-run rule), with 28 % of the terms in Review.
- Rejected: parking hidden jobs as `other` (no gain), more text or definitions in the company prompt (within noise), a longer text for the level alone, and a model step that decides required, preferred or none for every skill found in an ad (F1 of required skills 0.52 to 0.53 on test for about 1.3k tokens per ad, so about 3 million tokens for the backlog). Most skills the labels name and the rules miss are verb forms ("communicate", "troubleshoot") or soft skills the labeller inferred, or dictionary gaps for the skill agent.
