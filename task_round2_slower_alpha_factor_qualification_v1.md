# Luna Task — Round 2/3: Slower-Alpha Factor Qualification v1

## 0. Mission

Project: `buy-low-sell-high`

This is:

```text
ROUND = 2 / 3
RESEARCH_ROUNDS_REMAINING_AFTER_THIS = 1
```

Round 1 closed the execution-aligned horizon search:

```text
L20Inference_v1 = NOT_QUALIFIED
LabelHorizon_v1 = NO_QUALIFIED_SLOWER_HORIZON
```

The exact L20 inference confirmation established:

```text
L20 RankIC ≈ 0.028621735
positive years = 5/5
positive seeds = 3/3
top-minus-bottom spread ≈ 0.023014949
bootstrap fraction(mean > 0) = 0.971
95% block-bootstrap CI ≈ [-0.000817379, +0.057643881]
```

The probability field bug was confirmed, but the CI reproduced exactly. Therefore the original strict H3 gate still failed.

The L10/L20/intermediate-horizon search axis is closed.

This Round 2 opens exactly one final research axis:

```text
SLOWER-ALPHA FACTOR INCREMENT
```

Question:

> Can exactly one previously defined, slower-moving factor increment make the frozen execution-aligned L20 model pass the original date-level qualification standard without reopening factor discovery?

No new factor formula may be invented. No parameter/window search is allowed. At most one factor may be added.

---

## 1. Hard three-round closure governance

This task consumes research Round 2.

After this task:

```text
RESEARCH_ROUNDS_USED = 2
RESEARCH_ROUNDS_REMAINING = 1
```

Round 3 is mandatory and final. No Round 4.

If Round 2 succeeds:

```text
ROUND3_ROUTE = FINAL_INTEGRATED_L20_STRATEGY_QUALIFICATION
```

If Round 2 fails:

```text
ROUND3_ROUTE = FINAL_PROGRAM_CLOSURE_QUALIFICATION
```

Round 3 may not open new factors, horizons, models, execution rules, or concentration thresholds.

At the end of Round 3 emit exactly one:

```text
STRATEGY_PROGRAM_STATUS = FROZEN_FOR_DEPLOYMENT
```

or:

```text
STRATEGY_PROGRAM_STATUS = RESEARCH_CLOSED_NO_DEPLOYABLE_STRATEGY
```

---

## 2. Frozen research state

Freeze:

```text
BASE_FACTOR_LIBRARY = Alpha158 + AMIHUD20 + IVOL20
LABEL = close(t+20) / open(t+1) - 1
MODEL = LightGBM Regression
TRAINING_WINDOW = EXPANDING
```

Freeze LightGBM parameters:

```text
objective = regression
learning_rate = 0.03
num_leaves = 31
max_depth = 6
min_child_samples = 100
colsample_bytree = 0.8
subsample = 0.8
subsample_freq = 1
reg_alpha = 0.1
reg_lambda = 1
max_estimators = 800
seeds = [17, 42, 2026]
```

Freeze preprocessing, folds, factor order rules, and data snapshot.

No model-family, capacity, training-window, label-horizon, strategy, or execution search.

---

## 3. Formal candidate set

Use exactly three previously defined factor candidates:

```text
F1 = MOM40_SKIP5
F2 = ER40
F3 = HIGH120
```

They represent three distinct slower-moving mechanisms:

```text
MOM40_SKIP5 = medium-horizon directional persistence with recent-period skip
ER40        = medium-horizon trend/path efficiency
HIGH120     = slower position/proximity-to-long-high structure
```

Do not create formulas from these descriptions. Use only exact existing implementations from the repository/prior experiment artifacts.

---

## 4. Candidate implementation provenance

For each candidate record:

```text
factor_name
source_file
source_symbol/function
source code hash
prior experiment/run reference if available
lookback
input fields
sign convention if explicitly defined
```

If the exact implementation cannot be uniquely resolved:

```text
FACTOR_STATUS = UNAVAILABLE
```

Do not reconstruct it from memory. Do not substitute another candidate.

---

## 5. No factor variants

Forbidden:

```text
MOM20_SKIP5
MOM60_SKIP5
MOM40_SKIP3
ER20
ER60
HIGH60
HIGH250
different skips/lookbacks
factor transforms
factor interactions
```

Only `MOM40_SKIP5`, `ER40`, and `HIGH120`.

---

## 6. Formal model variants

Run exactly:

```text
B0 = BASE_FACTOR_LIBRARY
B1 = BASE_FACTOR_LIBRARY + MOM40_SKIP5
B2 = BASE_FACTOR_LIBRARY + ER40
B3 = BASE_FACTOR_LIBRARY + HIGH120
```

No combinations and no bundle.

At most one factor may be promoted.

---

## 7. Baseline reproduction

B0 must reproduce:

```text
source run = slower_horizon_label_v1_20260922_234123
inference confirmation = l20_inference_confirmation_v1_20260923_234240
```

Expected on the frozen common-date set:

```text
COMMON_OOF_DATES = 1192
RankIC ≈ 0.028621734914
RankIC IR ≈ 0.187712
positive years = 5/5
positive seeds = 3/3
worst-year RankIC ≈ 0.002524562
top-minus-bottom spread ≈ 0.023014949
coverage = 1.0
adjacent rank autocorrelation ≈ 0.912558
Top5 turnover ≈ 0.328967
95% CI lower ≈ -0.000817379177
```

If B0 materially fails:

```text
BASELINE_REPRODUCTION_FAILURE
TASK_STATUS = INCOMPLETE
```

Stop interpretation.

---

## 8. Preprocessing freeze

All variants use identical:

```text
daily median fill
MAD winsorization
daily z-score
existing neutralization behavior
```

No candidate-specific preprocessing, sign flipping, orthogonalization, or nonlinear transformation.

---

## 9. Primitive validity

For each candidate report:

```text
raw coverage
post-preprocess coverage
daily cross-sectional std
fraction dates with nonzero dispersion
rank autocorrelation
```

HARD primitive gate:

```text
post-preprocess coverage >= 0.95
nonzero-dispersion dates >= 0.99
```

Do not repair a failing candidate differently.

---

## 10. Redundancy diagnostics

For each candidate compute:

```text
maximum absolute daily-average Spearman correlation
with any existing BASE_FACTOR_LIBRARY feature
```

Also report correlation with:

```text
AMIHUD20
IVOL20
```

Redundancy is advisory only. Do not orthogonalize.

---

## 11. L20 purge / OOF protocol

Use the already-audited L20 purge.

Require for every fold:

```text
last_training_label_end_date < first_validation_signal_date
```

Outer years:

```text
2021
2022
2023
2024
2025
```

Training:

```text
EXPANDING
```

Seeds:

```text
17
42
2026
```

No added seeds, rolling windows, decay, or regime weighting.

---

## 12. Common evaluation dates

Use exactly the frozen:

```text
COMMON_OOF_DATES = 1192
```

All B0-B3 formal comparisons use the identical date set.

Candidate missingness may not silently alter formal dates.

---

## 13. Primary metrics

For B0-B3 report:

```text
RankIC
RankIC IR
Pearson IC
daily RankIC std
positive years
worst-year RankIC
best-year RankIC
year std
positive seeds
seed std
prediction coverage
score std
unique score count
adjacent-date rank autocorrelation
5-day lag rank correlation
10-day lag rank correlation
Top5 turnover
Top10 turnover
```

MSE is secondary.

---

## 14. Top-tail diagnostics

For each model overall and by year:

```text
Top5 future-label mean
Top10 future-label mean
Top-decile mean
Bottom-decile mean
Top-minus-bottom decile spread
Top5 minus universe mean
Top10 minus universe mean
```

No strategy backtest in Round 2.

---

## 15. Absolute date-level bootstrap

For B0-B3 use exactly:

```text
daily RankIC series
20-trading-day blocks
2000 resamples
seed = 20260815
same deterministic implementation confirmed in Round 1
```

Save all sample means.

Report:

```text
mean
std
2.5% quantile
97.5% quantile
fraction(mean > 0)
fraction(mean <= 0)
```

Use the corrected direct Boolean fraction calculation.

---

## 16. Paired incremental bootstrap

For each challenger:

```text
delta_rankic = candidate daily RankIC - B0 daily RankIC
```

Bootstrap paired deltas with exactly:

```text
20-day blocks
2000 resamples
seed = 20260815
```

Report:

```text
mean delta RankIC
95% CI
fraction(delta mean > 0)
```

Keep date pairing intact.

---

## 17. Year-level incremental diagnostics

For each challenger report:

```text
candidate year RankIC
B0 year RankIC
delta RankIC by year
positive candidate years
positive delta years
worst candidate year
worst delta year
```

---

## 18. Seed-level incremental diagnostics

For each challenger and seed report:

```text
candidate seed RankIC
B0 seed RankIC
seed delta RankIC
positive candidate seeds
positive delta seeds
delta seed std
```

---

## 19. Formal candidate HARD gates

A candidate qualifies only if every gate passes.

### G1 — Provenance
Exact canonical implementation resolved.

### G2 — Primitive validity

```text
coverage >= 0.95
nonzero-dispersion dates >= 0.99
```

### G3 — Absolute L20 RankIC

```text
candidate RankIC > 0
```

### G4 — Absolute L20 inference

```text
candidate 95% date-level RankIC bootstrap CI lower > 0
```

### G5 — Year robustness

```text
positive candidate RankIC in 5/5 years
```

B0 already has 5/5; the augmentation may not sacrifice this.

### G6 — Seed robustness

```text
positive candidate RankIC in 3/3 seeds
```

### G7 — Top-tail robustness

```text
overall Top-minus-bottom spread > 0
positive spread in 5/5 years
```

### G8 — Prediction validity

```text
coverage >= 0.99
score std > 0
non-degenerate scores
```

### G9 — Positive incremental point estimate

```text
candidate RankIC - B0 RankIC > 0
```

### G10 — Incremental inference

```text
paired 20-day block-bootstrap
95% CI lower for delta RankIC > 0
```

No hidden gates.

---

## 20. Why G10 is required

Round 2 is a factor-addition experiment.

A candidate may not be promoted merely because its full L20 model crosses the absolute H3 boundary while the added factor's incremental contribution remains unconfirmed.

Promotion requires:

```text
absolute L20 qualification
AND
paired incremental qualification vs B0
```

Do not weaken G10.

---

## 21. Candidate states

Each candidate receives exactly one:

```text
QUALIFIED
NOT_QUALIFIED
UNAVAILABLE
```

No "promising" promotion state.

---

## 22. Final slow-factor outcomes

Choose exactly one:

```text
SlowAlphaFactor_v1 = MOM40_SKIP5
```

or:

```text
SlowAlphaFactor_v1 = ER40
```

or:

```text
SlowAlphaFactor_v1 = HIGH120
```

or:

```text
SlowAlphaFactor_v1 = NO_QUALIFIED_SLOW_FACTOR
```

---

## 23. If one candidate qualifies

Freeze:

```text
FactorLibrary_v3 = FactorLibrary_v2 + selected factor
LabelHorizon_v2 = L20_EXECUTION_ALIGNED
```

Save its frozen OOF predictions for Round 3.

---

## 24. If multiple candidates qualify

Do not combine them.

Select one using, in order:

1. larger paired mean ΔRankIC
2. larger paired-bootstrap CI lower
3. larger worst-year RankIC
4. lower Top5 turnover
5. lower seed std
6. if still tied, shorter existing lookback; if still tied, lexical factor name

No subjective override.

---

## 25. If no candidate qualifies

Return:

```text
SlowAlphaFactor_v1 = NO_QUALIFIED_SLOW_FACTOR
FactorLibrary_v3 = NOT_CREATED
LabelHorizon_v2 = NOT_PROMOTED
```

Close permanently:

```text
slow-factor search
L20 augmentation search
all factor/horizon research
```

No rescue candidate and no Round 2.5.

---

## 26. No factor bundle after failure

Forbidden:

```text
combine best two
combine all three
average factors
interaction terms
ensemble candidate predictions
```

---

## 27. Model complexity diagnostics

For B0-B3 report:

```text
selected tree count
actual average leaves
actual max depth
average split depth
train RankIC
inner-validation RankIC
outer OOF RankIC
train-inner gap
inner-outer gap
```

Diagnostic only. No capacity changes.

---

## 28. Candidate feature importance

For each challenger report:

```text
candidate gain share/rank
candidate split share/rank
top-20 frequency
```

Also report AMIHUD20 and IVOL20 for context.

Importance does not determine qualification.

---

## 29. Prediction-map change diagnostics

For each challenger vs B0 report daily cross-sectional:

```text
prediction Spearman correlation
Top5 overlap
Top10 overlap
```

and overall means.

No ensemble.

---

## 30. No strategy backtest in Round 2

Do not run:

```text
Top5 strategy
biweekly/monthly strategy
replacement budget
replacement-only execution
concentration guard
portfolio cost stress
```

Round 3 is the only remaining strategy round.

---

## 31. PIT nominal-price status

Report exactly:

```text
PRICE_LT_100_FILTER_STATUS = APPLIED_VALIDATED
```

or:

```text
PRICE_LT_100_FILTER_STATUS = BLOCKED
```

If blocked, do not apply or approximate it.

---

## 32. Formal Round-3 routing

If:

```text
SlowAlphaFactor_v1 != NO_QUALIFIED_SLOW_FACTOR
```

then:

```text
ROUND3_ROUTE = FINAL_INTEGRATED_L20_STRATEGY_QUALIFICATION
```

If:

```text
SlowAlphaFactor_v1 = NO_QUALIFIED_SLOW_FACTOR
```

then:

```text
ROUND3_ROUTE = FINAL_PROGRAM_CLOSURE_QUALIFICATION
```

Do not execute Round 3.

---

## 33. Round-3 finality

Print:

```text
RESEARCH_ROUNDS_USED = 2
RESEARCH_ROUNDS_REMAINING = 1
ROUND3_IS_FINAL = TRUE
NO_ROUND4_ALLOWED = TRUE
```

Round 3 must terminate the program with one of:

```text
FROZEN_FOR_DEPLOYMENT
RESEARCH_CLOSED_NO_DEPLOYABLE_STRATEGY
```

---

## 34. No production auto-promotion

Even if a factor qualifies:

```text
do not change production aliases
do not change production label
do not change production strategy
```

Only save research artifacts and recommendation.

---

## 35. Required experiment directory

Create immutable:

```text
experiment_store/slower_alpha_factor_v1_<timestamp>/
```

---

## 36. Required artifacts

Save at least:

```text
manifest.json
resolved_config.json

baseline_reference.json
factor_candidate_provenance.json
factor_primitive_diagnostics.csv
factor_redundancy.csv

predictions_B0_L20.csv.gz
predictions_B1_MOM40_SKIP5_L20.csv.gz
predictions_B2_ER40_L20.csv.gz
predictions_B3_HIGH120_L20.csv.gz

daily_rankic.csv
metrics_summary.csv
year_metrics.csv
seed_metrics.csv

absolute_bootstrap_sample_means.csv
absolute_bootstrap_summary.csv

paired_delta_rankic.csv
paired_bootstrap_sample_means.csv
paired_bootstrap_summary.csv

top_tail_diagnostics.csv
prediction_persistence.csv
prediction_overlap.csv

feature_importance.csv
model_complexity.csv

qualification_gate_matrix.csv
slow_alpha_selection.json
round3_route.json
three_round_closure_status.json
report.md
```

If a candidate is unavailable, save the explicit provenance/error record instead of fabricating prediction files.

---

## 37. Main comparison table

| Metric | B0 Base | +MOM40_SKIP5 | +ER40 | +HIGH120 |
|---|---:|---:|---:|---:|
| RankIC | | | | |
| RankIC IR | | | | |
| Absolute CI lower | | | | |
| Positive years | | | | |
| Worst-year RankIC | | | | |
| Positive seeds | | | | |
| Top-bottom spread | | | | |
| Adjacent rank autocorr | | | | |
| Top5 turnover | | | | |
| Coverage | | | | |

---

## 38. Incremental comparison table

| Candidate | ΔRankIC | Δ CI Lower | Δ CI Upper | P(Δ>0) | Positive Δ Years | Positive Δ Seeds | Result |
|---|---:|---:|---:|---:|---:|---:|---|

Use corrected direct bootstrap fractions.

---

## 39. Gate matrix

Produce:

```text
MOM40_SKIP5 × G1-G10
ER40 × G1-G10
HIGH120 × G1-G10
```

Schema:

| Candidate | Gate | Type | Rule | Observed | Result |
|---|---|---|---|---|---|

No hidden logic.

---

## 40. Report structure

### A. Executive conclusion

```text
SlowAlphaFactor_v1 = ...
FactorLibrary_v3 = ...
LabelHorizon_v2 = ...
ROUND3_ROUTE = ...
```

### B. Three-round governance status
### C. Frozen research state
### D. B0 L20 reproduction
### E. Candidate provenance
### F. Primitive coverage / redundancy
### G. Common-date model comparison
### H. Year robustness
### I. Seed robustness
### J. Absolute bootstrap
### K. Paired incremental bootstrap
### L. Top-tail diagnostics
### M. Prediction persistence / overlap
### N. Feature importance
### O. Model complexity
### P. Explicit G1-G10 matrix
### Q. Final slow-factor decision
### R. Round-3 route
### S. Limitations

Include:

```text
static CSI300
PIT nominal-price filter blocked if unresolved
only three pre-existing slow candidates
no factor combinations
L20 labels overlap 20 trading days
five OOF years
same LGBM family/capacity/window
```

### T. Next task

Name Round 3 only. Do not execute it.

---

## 41. Acceptance checklist

```text
[ ] Round 2/3 recorded
[ ] no Round 4 path

[ ] FactorLibrary_v2 frozen
[ ] L20 frozen
[ ] LGBM family/capacity frozen
[ ] expanding window frozen

[ ] exactly MOM40_SKIP5 / ER40 / HIGH120
[ ] exact prior implementations only
[ ] no fourth candidate
[ ] no variants
[ ] no bundles

[ ] B0 reproduced
[ ] exact 1192 common dates
[ ] L20 purge unchanged

[ ] primitive coverage reported
[ ] redundancy reported
[ ] year metrics reported
[ ] seed metrics reported
[ ] top-tail metrics reported
[ ] persistence reported

[ ] corrected absolute bootstrap run
[ ] all bootstrap means saved
[ ] paired delta bootstrap run
[ ] all paired means saved

[ ] G1-G10 matrix for all candidates
[ ] at most one factor selected

[ ] no strategy backtest
[ ] no execution research
[ ] no horizon search
[ ] no model search

[ ] ROUND3_ROUTE emitted
[ ] RESEARCH_ROUNDS_REMAINING = 1
[ ] ROUND3_IS_FINAL = TRUE
[ ] no production alias auto-change
[ ] report.md completed
```

If critical infrastructure/audit work is blocked:

```text
TASK_STATUS = INCOMPLETE
```

with exact blocker.

An implementation-fix rerun of this exact task does not create a new research round and may not alter candidates or gates.

---

## 42. Final Luna response format

Return:

## 1. Files changed
## 2. Three-round governance status
## 3. Frozen research state
## 4. B0 L20 reproduction
## 5. Candidate provenance
## 6. Primitive diagnostics
## 7. Main model results
## 8. Year results
## 9. Seed results
## 10. Absolute bootstrap
## 11. Paired incremental bootstrap
## 12. Top-tail / persistence
## 13. Feature importance / complexity
## 14. Gate matrix
## 15. Final decision

```text
SlowAlphaFactor_v1 = ...
FactorLibrary_v3 = ...
LabelHorizon_v2 = ...
```

## 16. Round-3 route

```text
ROUND3_ROUTE = ...
```

## 17. Closure status

```text
RESEARCH_ROUNDS_USED = 2
RESEARCH_ROUNDS_REMAINING = 1
ROUND3_IS_FINAL = TRUE
NO_ROUND4_ALLOWED = TRUE
```

## 18. Promotion recommendation
## 19. Limitations
## 20. Next task

Do not execute Round 3.

---

## 43. Final principle

This is the last alpha-research round.

The goal is not to discover the best possible slow factor.

The goal is to give three already-defined, economically distinct slow candidates exactly one fair incremental test against the frozen L20 baseline.

A candidate must prove both:

```text
absolute L20 viability
AND
independent incremental value vs B0
```

No combinations, no parameter search, no rescue candidate.

If one qualifies, freeze it immediately for the final Round 3 strategy test.

If none qualifies, close factor and horizon research permanently and use Round 3 only to make the final program-level deployment/closure decision.

There is no Round 4.
