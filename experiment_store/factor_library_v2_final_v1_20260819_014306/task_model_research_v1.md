# Luna Task — Model Research v1: Small-Data Model Family Selection

## 0. Mission

Project: `buy-low-sell-high`

This task starts the model-layer research phase after factor discovery has been frozen.

Frozen factor library:

```text
FactorLibrary_v2 =
Alpha158
+ AMIHUD20
+ IVOL20
```

Do not change the factor library in this task.

Central question:

> Given a limited effective sample size, how much model complexity is actually justified by the data?

Formal model families:

```text
M0 = LightGBM Regression
M1 = Ridge Regression
M2 = GAM / Additive Nonlinear Model
M3 = LightGBM LambdaRank
```

Optional auxiliary model:

```text
M1b = Elastic Net
```

The purpose is not to maximize model count. The purpose is to determine whether the data support:

```text
linear
→ additive nonlinear
→ interaction tree
→ ranking tree
```

complexity.

---

## 1. Small-data principle

Do not treat panel row count as effective sample size.

The stock-date panel contains many rows, but observations are dependent:

- stocks on the same day share market state;
- nearby dates are autocorrelated;
- market regimes are limited;
- factor-return relationships drift over time.

Therefore:

```text
variance control > model capacity
```

Do not introduce high-capacity architectures merely because the raw row count is large.

---

## 2. Fixed experimental inputs

All models must use exactly the same:

```text
DataSnapshot
FactorLibrary_v2
universe
label
label horizon
purge
outer folds
train/validation dates
sample weights
OOF index
evaluation dates
missing-value policy
```

Explicitly forbidden:

```text
adding factors
removing factors
factor selection
factor sign flipping
changing factor windows
changing label
changing horizon
changing strategy
changing portfolio rules
changing execution/cost assumptions
```

Model-specific scaling is allowed only when mathematically required and must be fit on training data only.

---

## 3. Repository audit

Before editing:

1. run `git status`
2. record branch and commit
3. preserve unrelated user changes
4. inspect:
   - current LightGBM regression implementation
   - model training abstraction
   - prediction artifact contract
   - walk-forward implementation
   - inner validation logic
   - factor matrix builder
   - RankIC evaluator
   - bootstrap utilities
   - ranking model code if present
   - linear/GAM dependencies
5. confirm latest FactorLibrary v2 artifacts can be reproduced

Do not create duplicate pipelines if existing abstractions can be extended safely.

---

## 4. Reproduce current champion first

Before comparing new models, reproduce:

```text
M0 = LightGBM Regression
FactorLibrary_v2 = Alpha158 + AMIHUD20 + IVOL20
```

Reference:

```text
OOF RankIC ≈ 0.0438
```

Require:

```text
same OOF index
same factor columns/order
same folds
same seeds
same prediction coverage
numerically consistent RankIC
```

If materially inconsistent:

```text
REPRODUCIBILITY_FAILURE
```

Stop model interpretation and diagnose drift.

---

## 5. Outer validation

Keep the existing formal:

```text
purged expanding walk-forward
```

Expected validation years:

```text
2021
2022
2023
2024
2025
```

Use repository canonical dates.

Requirements:

```text
purge >= label horizon
```

No silent fold skipping.

Outer validation years must never be used for model-family hyperparameter selection.

---

## 6. Inner validation

Any hyperparameter selection must use only:

```text
training-period data
+
time-ordered inner validation
```

No random K-fold CV over stock-date rows.

Never use outer validation years to choose:

- Ridge alpha
- Elastic Net alpha/l1_ratio
- GAM complexity
- LambdaRank iteration count
- relevance-bin definition
- tree capacity

---

## 7. Formal model matrix

Main models:

```text
M0 = LightGBM Regression
M1 = Ridge Regression
M2 = GAM / Additive Nonlinear Model
M3 = LightGBM LambdaRank
```

Optional:

```text
M1b = Elastic Net
```

Do not add:

```text
XGBoost
CatBoost
Random Forest
ExtraTrees
MLP
LSTM
Transformer
FT-Transformer
TabNet
NODE
AutoML
stacking
blending
ensemble averaging
```

Those require a separate task.

---

## 8. M0 — LightGBM Regression

Use the current formal configuration unchanged:

```text
objective          = regression
learning_rate      = 0.03
num_leaves         = 31
max_depth          = 6
min_child_samples  = 100
colsample_bytree   = 0.8
subsample          = 0.8
subsample_freq     = 1
reg_alpha          = 0.1
reg_lambda         = 1.0
max_estimators     = 800
seeds              = [17, 42, 2026]
```

Do not tune M0.

M0 is the paired baseline.

---

## 9. M1 — Ridge Regression

Purpose:

```text
low-variance linear baseline
```

Research question:

> How much of FactorLibrary v2's signal can be extracted by a stable linear model?

Use Ridge:

```text
min ||y - Xβ||² + alpha * ||β||²
```

### 9.1 Preprocessing

Ridge is scale-sensitive.

Requirements:

1. preserve frozen factor preprocessing;
2. any additional imputer/scaler must be fit on training data only;
3. no validation/test statistics in scaler;
4. store transformation parameters per fold.

Preferred if needed:

```text
train-only imputation
train-only StandardScaler
```

Do not apply a different cross-sectional factor normalization merely to help Ridge.

### 9.2 Hyperparameter grid

Use exactly:

```text
alpha = [0.1, 1, 10, 100, 1000]
```

Select using inner validation only.

Do not expand this grid after seeing results.

### 9.3 Outputs

Per outer fold record:

```text
selected_alpha
coefficient vector
coefficient norm
train metric
inner validation metric
outer metric
```

Also report coefficient:

```text
sign stability
rank stability
magnitude dispersion
```

Diagnostic only.

---

## 10. M1b — Elastic Net

Optional, lower priority than Ridge.

Only run after Ridge is complete.

Purpose:

> Check whether modest sparse regularization improves the linear baseline.

Use a small fixed grid:

```text
l1_ratio = [0.05, 0.20, 0.50]
alpha = [0.001, 0.01, 0.1, 1]
```

No grid expansion.

If Elastic Net does not materially outperform Ridge:

```text
RESEARCH_ARCHIVE
```

Do not continue into Lasso search.

---

## 11. M2 — GAM / Additive Nonlinear Model

Purpose:

> Test whether per-factor nonlinearity is useful without large interaction capacity.

Target form:

```text
y_hat = b0 + Σ f_j(x_j)
```

Constraint:

```text
univariate nonlinear effects allowed
large interaction search forbidden
```

Use a mature regularized implementation already available if possible.

Conceptually acceptable:

```text
GAM
regularized spline additive model
Explainable Boosting Machine with interactions disabled
```

Do not introduce a large dependency stack unless necessary.

If no stable implementation exists:

```text
M2_STATUS = BLOCKED
```

Do not silently substitute another model.

### 11.1 Complexity control

Use at most 2–3 pre-registered levels:

```text
LOW
MEDIUM
HIGH
```

Control only a small number of quantities such as:

```text
bins/knots
smoothing/regularization
max rounds
```

Forbidden:

```text
pairwise interaction search
automatic high-order interaction discovery
large parameter sweeps
```

---

## 12. M3 — LightGBM LambdaRank

Purpose:

> Test whether ranking-objective alignment adds value beyond the current regression tree model.

### 12.1 Query definition

Each trading date is one ranking query:

```text
query = date
```

All stocks from the same date belong to the same group.

Forbidden:

```text
full dataset as one query
instrument as query
random date mixing
```

### 12.2 Relevance labels

Use exactly one pre-registered construction.

Within each date, rank future-return labels cross-sectionally:

```text
bottom 20% -> 0
20%-40%    -> 1
40%-60%    -> 2
60%-80%    -> 3
top 20%    -> 4
```

Thus:

```text
n_relevance_bins = 5
```

Do not test 3/10/20 bins.

### 12.3 Capacity

Keep capacity as close as possible to M0:

```text
learning_rate      = 0.03
num_leaves         = 31
max_depth          = 6
min_child_samples  = 100
colsample_bytree   = 0.8
subsample          = 0.8
subsample_freq     = 1
reg_alpha          = 0.1
reg_lambda         = 1.0
max_estimators     = 800
```

Primary intentional change:

```text
objective: regression -> lambdarank
```

Do not simultaneously tune tree capacity.

### 12.4 Training iteration

Select LambdaRank iteration count using the same inner time-series validation framework.

Do not use outer validation year for early stopping.

Record:

```text
selected_iteration
inner ranking metric
inner RankIC
```

### 12.5 External evaluation

Do not declare LambdaRank winner because training NDCG is higher.

Primary external metric remains:

```text
daily OOF RankIC
```

---

## 13. No model-capacity search in v1

This is model-family selection.

Do not run:

```text
num_leaves grid
max_depth grid
learning_rate grid
min_child grid
LightGBM regularization grid
```

Allowed narrow searches:

```text
Ridge alpha
Elastic Net alpha/l1_ratio
GAM LOW/MEDIUM/HIGH
training iteration through inner validation
```

Capacity tuning belongs to Model Research v2 after a family is selected.

---

## 14. Primary evaluation metric

For each model/date:

```text
IC_t = Spearman(model_score, future_return)
```

Primary metric:

```text
pooled OOF RankIC
```

Also report:

```text
RankIC IR
Pearson IC
```

---

## 15. Mandatory yearly metrics

For every model:

```text
2021 RankIC
2022 RankIC
2023 RankIC
2024 RankIC
2025 RankIC
```

Also:

```text
worst-year RankIC
best-year RankIC
year-to-year dispersion
```

---

## 16. Paired comparison vs M0

For every challenger/date:

```text
delta_IC_t =
IC_challenger_t - IC_M0_t
```

Require:

```text
challenger_oof_index == M0_oof_index
```

Report:

```text
mean ΔRankIC
positive comparison years
worst-year ΔRankIC
best-year ΔRankIC
```

No candidate-specific sample dropping.

---

## 17. Bootstrap

Use the same formal factor-research method:

```text
20 trading-day paired block bootstrap
2000 resamples
fixed bootstrap seed
```

For each challenger vs M0 report:

```text
95% CI lower
95% CI upper
```

Same method for every model.

---

## 18. Promotion gates

A challenger may replace M0 only if it passes the major gates.

### G1 — pooled increment

```text
ΔRankIC >= +0.001
```

### G2 — bootstrap

```text
paired 95% CI lower > 0
```

### G3 — cross-year robustness

At least:

```text
4/5
```

years have:

```text
RankIC_challenger > RankIC_M0
```

### G4 — worst-year control

Flag if:

```text
worst-year ΔRankIC < -0.002
```

### G5 — coverage

```text
prediction coverage >= 80%
```

and no score collapse.

### G6 — concentration

No one positive year should contribute more than approximately:

```text
50%
```

of total positive incremental RankIC.

### G7 — reproducibility

No:

```text
leakage
index mismatch
artifact drift
unexplained stochastic instability
```

---

## 19. Seed handling

For stochastic tree models:

```text
M0
M3
```

run:

```text
seeds = [17, 42, 2026]
```

Report:

```text
seed RankIC
seed ΔRankIC
seed std
```

For deterministic Ridge/GAM:

```text
deterministic = true
seed_std = N/A
```

Do not fabricate seed variation.

If the GAM implementation is stochastic, use the same seeds.

---

## 20. Top-tail diagnostics

RankIC remains primary, but the eventual strategy is concentrated.

Therefore report diagnostic top-tail quality:

```text
top 10% future-return mean
bottom 10% future-return mean
top-bottom 10% spread

top 5% future-return mean
top 5% minus universe mean

top 10 names future-return mean
top 5 names future-return mean
```

Use the existing label horizon.

Do not add portfolio trading logic.

Do not optimize Top-K.

---

## 21. Score/rank diagnostics

For each model report:

```text
daily score std
daily unique score count
top-decile score concentration
adjacent-date rank autocorrelation
prediction turnover proxy
```

Purpose:

detect:

```text
score collapse
unstable daily rankings
excessively jumpy top-tail selection
```

Diagnostic only.

---

## 22. Small-data overfit diagnostics

For every model record:

```text
train metric
inner-validation metric
outer OOF metric
```

Complexity proxies:

### LightGBM

```text
tree count
depth
leaves
```

### Ridge

```text
selected alpha
coefficient norm
```

### GAM

```text
effective complexity proxy
```

Flag:

```text
train performance rises
while OOF performance deteriorates
```

---

## 23. Training-window research is deferred

Do not compare:

```text
expanding
rolling 3-year
rolling 5-year
```

All models use the current canonical expanding training framework.

Do not run:

```text
model × window × hyperparameter
```

search.

Training-window design is a separate experiment after model-family selection.

---

## 24. Ensemble research is deferred

Do not build:

```text
Ridge + LightGBM
GAM + LightGBM
LambdaRank + Regression
```

ensembles.

First establish independent OOF value.

---

## 25. Required result table

Produce:

| Model | OOF RankIC | ΔIC vs M0 | 95% CI | Positive Years vs M0 | Worst-Year Δ | RankIC IR | Coverage | Complexity | Decision |
|---|---:|---:|---|---:|---:|---:|---:|---|---|

---

## 26. Mandatory yearly tables

Produce:

| Model | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---:|---:|---:|---:|---:|

and:

| Model | 2021 Δ vs M0 | 2022 Δ | 2023 Δ | 2024 Δ | 2025 Δ |
|---|---:|---:|---:|---:|---:|

---

## 27. Decision logic

At the end select exactly one:

```text
ModelFamily_v1_champion = ...
```

Allowed:

```text
LightGBM Regression
Ridge
GAM/Additive
LightGBM LambdaRank
```

Selection priority:

1. paired OOF RankIC
2. bootstrap significance
3. cross-year robustness
4. worst-year behavior
5. small-data stability
6. lower complexity
7. reproducibility
8. top-tail diagnostics
9. pooled RankIC only after stability considerations

A more complex model must earn its complexity.

If a simpler model is statistically indistinguishable from a more complex model and is more stable:

```text
prefer the simpler model
```

---

## 28. Required interpretation

The report must explicitly answer:

### A. Ridge ≈ LightGBM?

If yes:

```text
Most alpha is approximately linear; large interaction capacity is not strongly justified.
```

### B. GAM > Ridge but ≈ LightGBM?

If yes:

```text
Nonlinearity matters, but large interactions may not.
```

### C. LightGBM Regression > GAM?

If yes:

```text
Factor interactions materially contribute.
```

### D. LambdaRank > LightGBM Regression?

If yes:

```text
Ranking-objective alignment adds value beyond tree capacity.
```

### E. LambdaRank fails to beat Regression?

If yes:

```text
Continuous-return regression remains the preferred training objective.
```

Use OOF evidence, not intuition.

---

## 29. No automatic production promotion

Even if a challenger wins:

do not change production aliases/config.

Only output:

```text
promotion_recommendation
```

Actual promotion is a later governance action.

---

## 30. Required artifacts

Create an immutable run, e.g.:

```text
experiment_store/model_family_selection_v1_<timestamp>/
```

Save at least:

```text
manifest.json
resolved_config.json
model_definitions.json
inner_selection_results.csv
fold_results.csv
year_results.csv
model_results.csv
paired_delta_rankic.csv
bootstrap_results.csv
top_tail_diagnostics.csv
score_diagnostics.csv
complexity_diagnostics.csv
prediction_artifacts/
report.md
```

Also store:

```text
Ridge selected alpha per fold
Elastic Net params if run
GAM resolved complexity per fold
LambdaRank selected iteration per fold
```

---

## 31. Leakage/sample-invariance tests

Must pass:

```text
same factor matrix
same OOF sample index
no validation/test scaler leakage
no random row CV
no future feature use
correct date query grouping
no candidate-specific sample dropping
no inf/-inf predictions
```

Add regression tests where needed.

---

## 32. Execution order

Run exactly:

```text
Stage 1  repository audit
Stage 2  reproduce M0
Stage 3  model-specific unit/leakage tests

Stage 4  M1 Ridge smoke
Stage 5  M1 full OOF

Stage 6  M2 GAM/Additive smoke
Stage 7  M2 full OOF or BLOCKED

Stage 8  M3 LambdaRank smoke
Stage 9  M3 full OOF

Stage 10 optional M1b Elastic Net

Stage 11 paired bootstrap
Stage 12 top-tail diagnostics
Stage 13 complexity/overfit diagnostics
Stage 14 final comparison
Stage 15 report
```

Do not skip the M0 reproduction gate.

---

## 33. Acceptance checklist

Task is complete only if:

```text
[ ] FactorLibrary_v2 frozen
[ ] M0 reproduced
[ ] same OOF index across models
[ ] outer folds unchanged
[ ] inner validation time-ordered
[ ] no outer-year hyperparameter selection

[ ] M1 Ridge completed
[ ] Ridge alpha selected by inner validation only
[ ] Ridge scaling fitted on train only

[ ] M2 completed or explicitly BLOCKED
[ ] M2 complexity limited to pre-registered levels
[ ] no interaction search

[ ] M3 LambdaRank completed
[ ] date-based grouping verified
[ ] relevance bins fixed at 5
[ ] no relevance-bin search
[ ] tree capacity kept aligned with M0

[ ] paired daily ΔRankIC computed
[ ] 20-day block bootstrap completed
[ ] yearly comparison completed
[ ] top-tail diagnostics completed
[ ] complexity diagnostics completed

[ ] exactly one champion selected
[ ] no ensemble created
[ ] no training-window search
[ ] no new model family added
[ ] no factor change
[ ] no strategy change
[ ] no production alias changed
[ ] report.md completed
```

If a critical requirement cannot be completed:

```text
TASK_STATUS = INCOMPLETE
```

with exact blocker.

---

## 34. Final report structure

### A. Executive conclusion

```text
ModelFamily_v1_champion = ...
promotion_recommendation = ...
```

### B. M0 reproduction

Reference vs reproduced metrics.

### C. Main model comparison

Full result table.

### D. Year-level results

2021–2025.

### E. Paired comparisons vs M0

ΔRankIC + bootstrap CI.

### F. Hyperparameter selections

Per fold:

```text
Ridge alpha
Elastic Net params if run
GAM complexity
LambdaRank selected iteration
```

### G. Small-data capacity diagnosis

Explicitly answer:

```text
Does model complexity improve OOF performance?
At what level does overfitting begin?
```

### H. Top-tail diagnostics

Report required metrics only.

No strategy optimization.

### I. Stability

Report:

```text
year stability
seed stability
coverage
score dispersion
ranking turnover proxy
```

### J. Model-family interpretation

Answer:

```text
linear enough?
nonlinearity needed?
interactions needed?
ranking objective needed?
```

### K. Limitations

Include:

- static CSI300 research universe
- unresolved PIT nominal-price issue
- limited independent time regimes
- no training-window optimization yet
- no ensemble yet
- no strategy-level economic validation yet

### L. Next task

Recommend exactly one next experiment.

Preferred logic:

```text
if one model family clearly wins:
    run small-capacity tuning inside that family
else:
    prefer simpler/stabler model and study training-window design next
```

Do not execute it.

---

## 35. Final principle

The objective is not to find the most sophisticated model.

The objective is to identify the **lowest-complexity model that extracts the available signal robustly**.

Given limited effective data, a more complex model must demonstrate:

```text
meaningful paired OOF improvement
+
bootstrap support
+
cross-year robustness
+
acceptable worst-year behavior
```

before it is preferred.

If Ridge is statistically indistinguishable from LightGBM, that is an important result.

If current LightGBM Regression remains the best robust model, that is a successful outcome.

If LambdaRank wins cleanly under the same capacity, ranking-objective alignment is justified.

Proceed with strict control of model-family freedom and no post-hoc expansion.
