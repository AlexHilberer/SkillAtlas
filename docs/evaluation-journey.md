# The evaluation journey

How the classification got better, step by step, 27 and 28 December 2026. Each step is one or more runs in the MLflow experiment `skillatlas-classification` (run id in brackets), measured with the method of [evaluation.md](evaluation.md).

Read the numbers with three limits in mind:

- **The labels are made by a language model**, not by people: fresh model instances label blind from the whole ad with a written guide. They are reproducible (see "How reliable are the labels") but share a model family and a guide with the system, so a shared blind spot would stay invisible.
- **Dev and test are small** (185 to 261 jobs per task, 49 and 71 for skills): a 95 % interval is about plus or minus 0.06. The run-to-run spread is therefore taken as **5 percentage points**: a difference of up to 0.05 is called neither better nor worse, and only a larger one counts. Every step below is judged that way.
- **Dev and test were used for about a dozen accept or reject decisions**, so they are no longer untouched. The last section reports a sealed holdout that was drawn afterwards and scored once.

## Overview

Accuracy dev / test, except skills (F1 of the required skills). Labelset 3 is the current reference; the first two columns changed meaning when labels were corrected, see steps 5 and 9.

| Task | First baseline | Now | Change on test | Verdict (band 0.05) |
|---|---|---|---|---|
| IT relevance | 0.85 / 0.85 | 0.95 / 0.94 | +0.09 | better |
| Job type | 0.54 / 0.58 | 0.87 / 0.82 | +0.24 | better |
| Level | 0.70 / 0.69 (old labels) | 0.75 / 0.78 (corrected labels) | see step 9 | no difference (the labels changed, not the system) |
| Company industry | 0.71 / 0.71 | 0.76 / 0.75 | +0.04 | no difference |
| Skills, required F1 (reference v2) | 0.47 / 0.52 | 0.63 / 0.70 | +0.18 | better |
| Skill agent, answers it applied | 0.78 (all terms) | 0.81 (27 % wait in Review) | not comparable | no difference in accuracy, a different coverage |

With the band of 0.05, four of the five tasks changed in a way that counts only in IT relevance, job type and skills; industry and level did not move beyond the spread. The largest wins came from one idea: let the model look at every case, and give it more of the ad, instead of trusting rules first.

## Steps

### 1. First baseline (`c2a3404b`)
Rules plus a model for the unclear cases. Weak spots: IT relevance 0.85 (many titles never reached the model), job type 0.54, industry 0.71. Skills F1 0.41 / 0.42 on the first, small reference (labelset 1).

### 2. Every job title goes to the model (`407ebc69`)
IT relevance 0.85 to 0.95 dev, 0.85 to 0.94 test: better. Giving hidden jobs the type `other` in the same change lowered job type (0.51 dev) and was reverted.

### 3. The model gives every IT title its job type (`f8dc8253`)
Job type 0.54 to 0.64 dev, 0.58 to 0.67 test: better (+0.10 and +0.09).

### 4. Industry by the model, hidden titles typed too (`fef7cfa6`)
Industry 0.71 to 0.76 dev, 0.71 to 0.75 test: no difference (+0.05 and +0.04, inside the band); kept because the model also checks the board label and the cost is small. Job type 0.64 to 0.81 dev, 0.67 to 0.78 test: better (+0.17 and +0.11).

### 5. Level prompt with years and `none` (`f43a7833`, `660611d8`)
No gain: level stayed at 0.69 to 0.70 on old labels. Kept because it matches the label guide.

### 6. A better skills reference, labelset 2 (`8de796d3`)
120 jobs with the whole text instead of 40 with 3000 characters, 159 agent terms with 300 characters of context. Skills F1 moved from 0.41 to 0.47 dev (0.42 to 0.52 test) only because the reference changed. Numbers before and after this point are not comparable.

### 7. New agent prompt, two-run consensus, dictionary clean-up (`90e95aea`, `751a5efc`)
Technical fields and translations count as skills or aliases; a term is applied only when two runs of the agent propose it alike. In a single-run measure the verdict accuracy rose from 0.70 to 0.75 (test 0.66 to 0.71): no difference (+0.05 each). With consensus 0.81 to 0.83 of the applied answers are right, but only about 72 % of the terms are applied, so this is precision at a lower coverage, not a like-for-like gain over the 0.78 of one run over all terms. Merging duplicate soft skills (Autonomy into Independence) and the alias `API` did not move skills F1.

### 8. A sure model verdict wins for the level (`c878e566`, `751a5efc`)
Level 0.69 to 0.72 dev and 0.69 to 0.73 test on the old labels (+0.03 and +0.04): no difference.

### 9. Level labels corrected against the whole text
The first level labels saw only the first 3000 characters of each ad, the system saw all of it. 327 of the 446 labelled ads are longer; labelling them again with the whole text (two labellers, the old label as tiebreaker) changed 42 labels, 31 of them from `none` to a level because the years requirement sat late in the ad. Against the corrected labels the unchanged pipeline scores 0.75 dev and 0.78 test (`b12565b4`; +0.03 and +0.05 over the old labels, no difference: the labels were corrected, the system did not change). So part of what looked like a system error was a label error. Testing seven orders of title, years, model and wording on the corrected dev labels moved accuracy by at most 0.012 (three jobs, no difference); the remaining errors are mostly neighbouring levels (mid against junior, lead against senior). The order was left as it is.

### 10. The job type per job, from title, company and text (`8e8cc2b7`)
Until now one type was decided per title. Asking per job with the company and the first 1200 characters raised dev accuracy from 0.81 to 0.87 (+0.06, better) and test from 0.78 to 0.82 (+0.04, no difference on its own); kept because the test part did not get worse and the dev part gained. Cost: about 330 tokens per job, 0.8 million tokens for the whole backlog.

### 11. A measurement error in the skills score (`65142b40`)
Labels written before the dictionary changed (`Autonomy`, `APIs`) were counted as misses and the merged skill as a false positive. Labels are now resolved through today's dictionary: F1 0.47 to 0.49 dev, 0.51 to 0.52 test without any change to the pipeline (a correction of the score, no difference in the system).

### 12. The model reads the skills of every ad (`65142b40`, baseline `25bb67f8`)
Decomposing the dev errors showed that most missed skills were soft skills the ad implies and skills the dictionary does not have, which a matcher cannot find. A model reading the first 6000 characters and naming required and preferred skills, resolved through the dictionary, raised required F1 from 0.49 to 0.63 on dev and from 0.52 to 0.70 on test: better (+0.14 and +0.18). A fresh model run on the same ads scores 0.54 dev and 0.63 test, so the gain of that run is +0.05 and +0.11; the first is inside the band, so the honest statement is better by at least +0.05 and probably +0.10. Cost: about 1000 tokens per job, 2.3 million tokens for the backlog. Names the dictionary does not know (11,000 distinct ones, many of them non-IT skills or spoken languages) stay in `skills_model` for later use.

## Tried and rejected
- Hidden jobs get `other` as job type: no gain.
- A model step deciding required, preferred or none per skill on top of the matcher: F1 0.474 to 0.518 dev, 0.515 to 0.534 test (+0.04 and +0.02, no difference) for about 3 million tokens. Replaced by step 12, which gains more for less.
- Judging old noise terms again: the 100 most frequent gave 4 applied and 7 waiting changes, several dubious; a full run would cost about 2.7 million tokens. Only the command `rejudge-noise` stays.
- Other level orders (model first, years first, sure `none` wins, title only for intern and lead): within three jobs of the current one.
- Reading the skills twice and keeping what both runs name (120 labelled jobs, required F1): one run 0.628 dev / 0.686 test, second run 0.626 / 0.698, intersection 0.641 / 0.686, union 0.615 / 0.697, required-in-one-and-preferred-in-the-other 0.637 / 0.701. Precision rises and recall falls by about the same; the test gain is at most +0.015 against a run-to-run spread of 0.01 to 0.08, no difference, and not worth doubling 1000 tokens per job.
- Names the model reads that the dictionary lacks, through the skill agent (1851 names in 3 or more companies; the 300 most frequent, 726k tokens, in a savepoint that was rolled back): 209 became skills or aliases, 63 waited; skills F1 0.630 to 0.641 dev and 0.695 to 0.712 test (+0.011 and +0.017, no difference). The agent filed several names as noise that two labellers called skills (Automation, Business Development, Ownership). Code removed; the 98 names labelled blind (two labellers, a third for 20 disagreements) are kept outside the repository.
- Never done: tuning on test errors.

## A stronger model as a ceiling (`a4f45a15`, 30 December 2026)
The strongest model of the gateway (gpt-6.1-terra), used only to see what it would add and never in the pipeline. Every model step was run again alone, three times, on the labelled jobs with `evaluate --rerun-llm --runs 3 --agent`, nothing stored. Reference for the comparison is the Luna baseline run `25bb67f8` (dictionary version 1765 then, 1800 for the Terra run).

| Model alone | Luna, test | Terra, test | Verdict (band 0.05) |
|---|---|---|---|
| IT relevance, accuracy | 0.949 | 0.957 | no difference |
| Job type, accuracy | 0.877 | 0.858 | no difference |
| Level, accuracy | 0.784 | 0.753 | no difference |
| Industry, accuracy | 0.765 | 0.783 | no difference |
| Skills, required F1 | 0.628 | 0.683 | edge of the band (dev 0.544 against 0.646) |
| Skill agent, right verdict on 159 terms | 0.589 | 0.692 | better |
| Skill agent, verdicts that stay the same between runs | 0.447 | 0.811 | better (flip rate 0.55 against 0.19) |

Terra adds nothing on the four job tasks. It reads skills somewhat better and judges new terms much more steadily (and with 30 % fewer tokens, 292k against 414k, and 7 against 18 tool errors), but the pipeline already gets that steadiness from the two-run rule of step 7. Not adopted.

## How reliable are the labels
- IT relevance, job type and level: a second labeller re-labelled 100 jobs, agreement 0.98, 0.92 and 0.90 (kappa 0.96, 0.91, 0.87). On the 400 holdout jobs two labellers agreed on 99.3 %, 95.5 % and 95.0 %; a third decided the 41 disagreements.
- Skills: on 40 jobs two labellers agree with F1 0.88 for required skills, and each agrees with my labels with F1 0.83 to 0.84. That is the ceiling a system can be measured against, compared with 0.63 to 0.70 now.
- All of this is one model family and one guide, so it measures reproducibility, not whether the guide is right. A human spot check of 30 disagreeing labels is still open.

## The sealed holdout
400 jobs drawn uniformly at random (one per title, none whose title was labelled before), labelled by two blind labellers and a third for disagreements, 60 of the IT jobs also for skills. Its labels are kept outside the database, were never looked at for tuning and were scored once, against a snapshot of the stored answers taken before the job type and skills steps (`cli eval-holdout`):

| Task | Before | After | Paired difference | Verdict (band 0.05) |
|---|---|---|---|---|
| IT relevance | 0.965 | 0.965 | 0 | no difference |
| Job type | 0.853 (0.81 to 0.88) | 0.885 (0.85 to 0.91) | +0.033 (-0.007 to +0.070), McNemar p 0.13 | no difference |
| Level | 0.787 (0.74 to 0.82) | 0.787 | 0 | no difference |
| Skills, required F1 (60 jobs) | 0.51 (P 0.68, R 0.40) | 0.65 (P 0.79, R 0.56) | +0.15 | better |

Two honest readings: the job type gain on fresh jobs (+0.03) is smaller than on dev (+0.06) and inside the band, so on fresh jobs job type shows no difference; the skills gain holds up (+0.15, better) and comes from recall. The holdout follows the natural mix of ads (most are easy), so its accuracies are higher than the class-balanced dev and test numbers.

## Open
- Level 0.79: the mistakes are neighbouring levels; the label definitions, not the pipeline, are the limit.
- Job type: the biggest confusions are `other` against `analytics` and `consulting`.
- Skills: the agent's noise verdicts for common soft and business skills are the limit for learning the model's names; the agent prompt would need the same treatment as the job-type prompt before that stream pays off.
- A human check of the labels (30 cases) would turn "reproducible" into "right".
