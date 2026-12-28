# The evaluation journey

How the classification got better, step by step, 27 and 28 December 2026. Every row is one MLflow run in the experiment `skillatlas-classification` (run id in brackets), measured against the hand-made labels described in [evaluation.md](evaluation.md). Numbers are accuracy on dev / test unless noted. Dev was used for tuning, test only to accept or reject a change.

## Overview

| Task | Start | Now | Gain (test) |
|---|---|---|---|
| IT relevance | 0.85 / 0.85 | 0.95 / 0.94 | +0.09 |
| Job type | 0.54 / 0.58 | 0.81 / 0.78 | +0.20 |
| Level | 0.70 / 0.69 | 0.72 / 0.73 | +0.04 |
| Company industry | 0.71 / 0.71 | 0.76 / 0.75 | +0.04 |
| Skills, required F1 (reference v2) | 0.47 / 0.52 | 0.47 / 0.51 | 0 |
| Skill agent, share right of applied answers | 0.78 | 0.83 | +0.05 |

The biggest wins came from one idea: let the model look at every case instead of trusting the rules first.

## Steps

### 0. First baseline (`c2a3404b`)
Rules plus a model for the unclear cases. Weak spots: IT relevance 0.85 (many titles never reached the model), job type 0.54, industry 0.71. Skills F1 0.41 / 0.42 on the first, small reference (labelset 1).

### 1. Ask the model about every job title (`407ebc69`, commit "Ask the model about every job title…")
IT relevance 0.85 to 0.95 dev and 0.85 to 0.94 test, the largest single step for that task. In the same run, giving hidden jobs the type `other` cost job type accuracy (0.51 dev), so that part was reverted ("no gain" commit).

### 2. The model gives every IT title its job type (`f8dc8253`)
Job type 0.54 to 0.64 dev, 0.58 to 0.67 test.

### 3. Industry by the model and typing of hidden titles (`fef7cfa6`)
Industry 0.71 to 0.76 dev, 0.71 to 0.75 test. Job type 0.64 to 0.81 dev, 0.67 to 0.78 test, because hidden titles now get a real type instead of `other`.

### 4. Level prompt with years per level and `none` (`f43a7833`, `660611d8`)
No gain: level stayed at 0.70 / 0.69 (dev / test 0.69 after the `none` answer). Kept for consistency with the label guide, thresholds tightened to the measured level. The skill agent measure changed here because labelled terms were hidden from it (fairer, lower numbers).

### 5. New skills reference, labelset 2 (`8de796d3`)
120 jobs with the whole ad text instead of 40 with 3000 characters, 159 terms with 300 characters of context. Skills F1 rose from 0.41 to 0.47 dev (0.42 to 0.52 test) only because the reference is better, not because the pipeline changed. Numbers before and after this point are not comparable.

### 6. New agent prompt (`90e95aea`)
Technical fields and translations count as skills or aliases. Fair single-run measure: verdict 0.696 to 0.746 (dev 0.725 to 0.777, test 0.657 to 0.706). The baseline run shows verdict 0.78, alias target 0.48, kind 0.52.

### 7. Dictionary cleaning, `API` alias, Autonomy merged into Independence (`04c9be10`)
Skills F1 stayed at 0.47 / 0.51. Kept because the entries are plainly duplicates, not because of a gain.

### 8. A sure model verdict wins for the level (`c878e566`)
Level 0.69 to 0.71 dev, 0.69 to 0.71 test. The model alone was better than the title (0.74) and the wording (0.70) in the pipeline, so its verdict now comes first, then title, years, wording.

### 9. The model asks about hidden jobs too, plus two-run consensus for the agent (`751a5efc`, current baseline)
Level 0.72 dev, 0.73 test. The skill agent now asks every chunk twice and applies only what both runs propose alike. Of the applied answers 0.83 are right (0.78 with one run). 28 % of the terms wait in Review, so the overall verdict number looks lower (0.60) because Review cases count as not decided.

## Tried and rejected
- Hidden jobs get `other` as job type: no gain, reverted.
- A model step that decides required, preferred or none per skill and ad: skills F1 0.474 to 0.518 dev and 0.515 to 0.534 test, but about 3 million tokens for the backlog. Not built.
- Judging old noise terms again: 100 most frequent terms gave 4 applied and 7 waiting changes, several dubious. A full run would cost about 2.7 million tokens, so only the command `rejudge-noise` stays.
- Tuning on test errors: never done.

## How reliable are the labels
A second labeller (fresh model instances, same guide, no sight of the first labels) re-labelled 100 jobs. Agreement with the first round: IT relevance 0.98 (kappa 0.96), job type 0.92 (0.91), level 0.90 (0.87). The remaining gaps to the system are larger than this noise. Both rounds come from a model with the same guide, so this measures how reproducible the labels are, not whether the guide is right. A spot check of 30 disagreeing labels by a human is still open.

## Open
- Level: rules for title and years still turn silence into a level (for example `mid`) where the ad names none.
- Job type at 0.78 test against 0.92 label agreement is the largest remaining gap.
- Skills F1 0.47 / 0.51 is limited by the rule-based importance and by dictionary gaps.
