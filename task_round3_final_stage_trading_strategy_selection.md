# Luna Task — Round 3/3 FINAL: Stage Trading Strategy Selection & Program Closure

## 0. Mission

Project: `buy-low-sell-high`

This is the final permitted research/deployment-decision round.

```text
ROUND = 3 / 3
ROUND3_IS_FINAL = TRUE
NO_ROUND4_ALLOWED = TRUE
```

The objective is no longer to discover alpha.

The objective is:

> Select exactly one already-tested strategy architecture to use for this stage of trading, or formally conclude that no existing architecture is safe enough to trade.

No new model training.
No new factor research.
No new label horizon.
No new strategy structure.
No threshold search.
No execution-rule search.
No fourth round.

At the end of this task the program must emit exactly one:

```text
STRATEGY_PROGRAM_STATUS = FROZEN_FOR_DEPLOYMENT
```

or:

```text
STRATEGY_PROGRAM_STATUS = RESEARCH_CLOSED_NO_DEPLOYABLE_STRATEGY
```

If frozen for deployment, also emit exactly one:

```text
StageTradingStrategy_v1 = ...
```

from the candidate set below.

---

## 1. Research program state entering Round 3

Frozen factor library:

```text
FactorLibrary_v2 = Alpha158 + AMIHUD20 + IVOL20
```

Frozen short-horizon model stack:

```text
LightGBM Regression
max_depth = 6
num_leaves = 31
TrainingWindow = EXPANDING
seeds = [17, 42, 2026]
```

Frozen short-horizon OOF prediction artifact:

```text
prediction_hash =
f7836e43274d7790f477cf39bd55d38802ad22e33e16a1a3c9cfd976c13daa54
```

Frozen source run:

```text
training_window_concept_drift_v3_20260822_124946
```

Known short-horizon label:

```text
close(t+5) / close(t) - 1
```

Known execution mismatch:

```text
model label begins at close(t)
real execution begins at next open
```

This remains a documented limitation.

Do not fix it in Round 3.

---

## 2. Slower-horizon branch closure

The execution-aligned L20 branch is formally not promoted.

Confirmed:

```text
L20 RankIC ≈ 0.028621735
positive years = 5/5
positive seeds = 3/3
top-minus-bottom spread ≈ 0.023014949
bootstrap fraction(mean > 0) = 0.971
95% CI lower ≈ -0.000817379 < 0
```

Therefore:

```text
L20Inference_v1 = NOT_QUALIFIED
LabelHorizon_v1 = NO_QUALIFIED_SLOWER_HORIZON
```

Round 2 did not create FactorLibrary_v3 because all three preregistered slow-factor candidates were unavailable under the exact-provenance requirement.

Therefore Round 3 must not use L20 predictions for live strategy selection.

The final selection is among already fully tested short-horizon architectures only.

---

## 3. Formal candidate set

Evaluate exactly four previously tested strategy/execution architectures:

```text
T0 = R3_BIWEEKLY_OVERLAPPING_TOP5
T1 = N2_REPLACEMENT_BUDGET_TARGET_WEIGHT
T2 = E1_REPLACEMENT_ONLY
T3 = C1_BREACH_ONLY_CONCENTRATION_GUARD
```

No fifth candidate.

Do not modify any candidate.

---

## 4. Exact candidate definitions

### T0 — R3 biweekly overlapping Top5

```text
biweekly Tuesday refresh
two active four-week Top5 cohorts
50% per cohort
equal weight inside cohort
duplicate names aggregate
next-open execution
```

Approximate prior results:

```text
ann. net return ≈ 0.4210
Net Sharpe ≈ 1.2878
MaxDD ≈ -0.4149
actual orders/month ≈ 27.65
```

### T1 — N2 replacement budget with target-weight execution

```text
same R3 logical cohort system
MAX_DISCRETIONARY_REPLACEMENTS_PER_CALENDAR_MONTH = 2
target-weight maintenance remains active
```

Approximate prior results:

```text
ann. net return ≈ 0.4572
Net Sharpe ≈ 1.4833
MaxDD ≈ -0.2921
annual turnover ≈ 6.46
actual orders/month ≈ 20.52
discretionary replacements/month ≈ 1.97
```

### T2 — E1 replacement-only

```text
same N2 replacement decisions
max 2 discretionary replacements/month
no routine target-weight rebalance
no sleeve rebalance
no cash normalization
weights drift naturally
```

Approximate prior results:

```text
steady-state actual orders/month = 4.00
median actual orders/month = 4.00
months <=4 = 100%

ann. net return ≈ 0.5916
Net Sharpe ≈ 1.6916
MaxDD ≈ -0.2816
```

Known concentration failure:

```text
max single-name weight ≈ 61.58%
average top3 weight ≈ 70.12%
```

### T3 — C1 breach-only concentration guard

```text
T2 replacement-only base
MAX_SINGLE_NAME_WEIGHT = 25%
MAX_TOP3_WEIGHT = 50%
breach-only trims
trim proceeds stay cash
no redistribution
no routine rebalance
```

Approximate prior results:

```text
steady-state avg actual orders/month ≈ 5.356
median actual orders/month = 4
months <=4 ≈ 64.4%
months <=6 ≈ 74.6%
risk trims/month ≈ 1.593

ann. net return ≈ 0.4737
Net Sharpe ≈ 1.7561
MaxDD ≈ -0.2339
annual turnover ≈ 3.95
average cash ratio ≈ 22.87%

max single-name weight ≈ 25.00%
average top3 weight ≈ 45.91%
```

Known diagnostic:

```text
MICRO_TRIM_CHATTER = TRUE
```

Do not add a deadband in Round 3.

---

## 5. Final decision philosophy

The historical research target was:

```text
2–4 actual orders/month
```

That target remains unchanged in the historical record.

Do not rewrite prior FAIL decisions.

However, Round 3 is a stage-trading deployment decision, not a new hypothesis test.

For this final stage, safety takes priority over exact adherence to the 2–4 monthly order target.

A candidate may receive a documented:

```text
STAGE1_RISK_CONTROL_ACTIVITY_EXCEPTION
```

only when all excess activity above the strict target is caused by mandatory concentration-risk trims.

This exception is a governance policy for Stage 1 trading.

It is not a retroactive change to earlier research gates.

---

## 6. Strict target status

For every candidate report:

```text
STRICT_2_4_ORDER_TARGET = PASS / FAIL
```

Definition:

```text
steady-state average actual orders/month <= 4
AND
steady-state median actual orders/month <= 4
```

No reinterpretation.

---

## 7. Stage-1 operational policy

A candidate may be eligible for Stage 1 trading under one of two paths.

### Path A — Strict

```text
average actual orders/month <= 4
median actual orders/month <= 4
```

### Path B — Risk-control exception

Allowed only if all:

```text
median actual orders/month <= 4
average actual orders/month <= 6
discretionary replacements/month <= 2
all orders above the strict baseline are concentration-risk-control orders
no routine weight/sleeve/cash rebalance orders
```

If Path B is used:

```text
STAGE1_RISK_CONTROL_ACTIVITY_EXCEPTION = TRUE
```

The strict historical 2–4 target remains:

```text
STRICT_2_4_ORDER_TARGET = FAIL
```

---

## 8. Final HARD safety gates

A stage-trading candidate must pass all.

### S1 — Accounting
```text
NAV/cash/position/cost reconciliation PASS
```

### S2 — Deterministic reproduction
```text
reproduction PASS
```

### S3 — No avoidable round trips
```text
avoidable_round_trip_count = 0
```

### S4 — Single-name concentration
```text
maximum realized single-name weight <= 25% + documented execution tolerance
```

### S5 — Top-3 concentration
```text
average top3 portfolio weight <= 50%
```

### S6 — Drawdown
```text
MaxDD >= -35%
```

### S7 — Operational path
Require Path A or documented Path B.

### S8 — No blocked implementation defect
No unresolved accounting, selection, order-source, or position-state defect.

All S1–S8 are HARD.

---

## 9. Final economic viability gates

Require:

```text
annualized net return > 0
Net Sharpe >= 1.0
positive net return in at least 4/5 OOF years
```

Retrieve exact yearly records from immutable experiment artifacts.

Do not estimate missing values.

---

## 10. Candidate eligibility expectations

Do not hard-code the winner, but reproduce evidence faithfully.

Expected evidence implies:

```text
T2 likely fails S4/S5 concentration
T0 likely fails operational activity and drawdown
T1 likely fails operational activity
T3 is the only candidate expected to satisfy safety + economics + Stage-1 operational exception
```

This expectation is diagnostic only.

---

## 11. No new backtest structure

Round 3 may rerun an existing candidate only for exact reproduction/audit.

It may not change:

```text
rebalance cadence
replacement budget
cohort lifetime
weighting
risk thresholds
risk-trim timing
cash handling
cost assumptions
slippage
label
model
factors
```

No optimization.

---

## 12. Required source experiments

Locate and record immutable source runs for T0–T3.

For each save:

```text
source_run
source_manifest_hash
prediction_hash
strategy config hash
trade ledger hash
daily NAV hash
```

If missing:

```text
SOURCE_STATUS = MISSING
```

Do not reconstruct a different strategy.

A missing critical source makes that candidate ineligible.

---

## 13. Final candidate reproduction

For every candidate with complete source artifacts, reproduce or independently validate:

```text
daily NAV
daily returns
orders
monthly order counts
annual turnover
transaction cost
annualized return
Net Sharpe
MaxDD
year returns
concentration
cash ratio
```

Use existing saved outputs whenever sufficient.

Do not retrain models.

---

## 14. Order taxonomy audit

For each candidate report monthly and total:

```text
INITIALIZATION
DISCRETIONARY_REPLACEMENT
ROUTINE_WEIGHT_REBALANCE
RISK_TRIM
FORCED
OTHER
```

For the selected candidate require:

```text
OTHER = 0
```

or a fully explained immaterial amount.

If Stage-1 exception is used, verify all orders above the strict 4/month baseline are attributable to:

```text
RISK_TRIM
```

not discretionary alpha turnover.

---

## 15. Concentration audit

For every candidate report:

```text
average max single-name weight
p95 max single-name weight
maximum single-name weight
average top3 weight
p95 top3 weight
maximum top3 weight
```

For the selected candidate explicitly list:

```text
worst concentration date
largest position
weight
top3 weight
cash ratio
```

No threshold changes.

---

## 16. Cash audit

For every candidate report:

```text
average cash ratio
median cash ratio
p90 cash ratio
maximum cash ratio
```

For T3 also report:

```text
cash created by risk trims
cash remaining until later replacement activity
```

No cash reinvestment rule may be added.

---

## 17. Economic comparison

Produce:

| Candidate | Ann. Net Return | Net Sharpe | Max DD | Positive Years | Annual Turnover | Cost Drag |
|---|---:|---:|---:|---:|---:|---:|

Use exact 2021–2025 OOF period.

---

## 18. Operational comparison

Produce:

| Candidate | Avg Orders/Mo | Median | Discretionary Replacements/Mo | Risk Trims/Mo | Unique Names/Mo | Strict 2–4 |
|---|---:|---:|---:|---:|---:|---|

---

## 19. Risk comparison

Produce:

| Candidate | Max Single | Avg Top3 | Max Top3 | Avg Cash | MaxDD | Safety Gate |
|---|---:|---:|---:|---:|---:|---|

---

## 20. Final gate matrix

For every candidate include exactly:

```text
S1 accounting
S2 reproduction
S3 avoidable round trips
S4 max single concentration
S5 average top3 concentration
S6 drawdown
S7 operational path
S8 implementation integrity

E1 positive ann. net return
E2 Net Sharpe >= 1.0
E3 positive years >=4/5
```

No hidden gates.

---

## 21. Final selection priority

Among candidates passing all HARD safety + economic gates, select in this order:

1. concentration safety
2. operational simplicity
3. lower actual order activity
4. lower MaxDD magnitude
5. higher Net Sharpe
6. higher annualized net return
7. lower turnover
8. lower average cash ratio

Safety outranks return.

No subjective override.

---

## 22. Required final decision

Choose exactly one:

```text
StageTradingStrategy_v1 = T0_R3_BIWEEKLY_OVERLAPPING_TOP5
```

or:

```text
StageTradingStrategy_v1 = T1_N2_REPLACEMENT_BUDGET_TARGET_WEIGHT
```

or:

```text
StageTradingStrategy_v1 = T2_E1_REPLACEMENT_ONLY
```

or:

```text
StageTradingStrategy_v1 = T3_C1_BREACH_ONLY_CONCENTRATION_GUARD
```

or:

```text
StageTradingStrategy_v1 = NO_DEPLOYABLE_STRATEGY
```

No other outcome.

---

## 23. Stage-1 exception record

If T3 is selected through Path B, emit exactly:

```text
STRICT_2_4_ORDER_TARGET = FAIL
STAGE1_RISK_CONTROL_ACTIVITY_EXCEPTION = TRUE
```

and state:

> The stage strategy exceeds the historical strict average-order target only because of concentration-risk-control trims. The discretionary replacement budget remains capped at two per calendar month. This is a deployment governance exception, not a research reclassification.

If the selected candidate passes Path A:

```text
STAGE1_RISK_CONTROL_ACTIVITY_EXCEPTION = FALSE
```

---

## 24. Nominal-price <100 CNY policy

Historical status remains:

```text
PRICE_LT_100_FILTER_STATUS = BLOCKED
```

Do not rewrite historical backtests using adjusted prices.

For Stage 1 deployment, produce:

```text
LIVE_NOMINAL_PRICE_FILTER_STATUS =
VALIDATED_CURRENT_UNADJUSTED_PRICE
```

or:

```text
LIVE_NOMINAL_PRICE_FILTER_STATUS = BLOCKED
```

Validation may only confirm the current/live field truly represents:

```text
current nominal unadjusted tradable price
```

This is operational data validation, not research.

If validated, Stage 1 orders may enforce:

```text
current nominal price < 100 CNY
```

as a universe filter.

If blocked, do not approximate with adjusted price.

Do not optimize the 100 threshold.

---

## 25. Stage trading policy artifact

If deployable, create:

```text
stage_trading_policy.json
```

containing at least:

```text
strategy_id
source_prediction_hash
factor_library
model_family
model_capacity
training_window
label_definition
rebalance_schedule
replacement_budget
execution_mode
single_name_limit
top3_limit
risk_trim_rule
cash_rule
strict_order_target
stage1_exception_status
live_nominal_price_filter_status
fees
stamp_duty
slippage
tradability_rules
research_period
known_limitations
```

No hidden defaults.

---

## 26. Frozen strategy configuration

Also create:

```text
stage_strategy_config.yaml
```

This is the exact configuration intended for this stage of trading.

No tunable ranges.

Only fixed values.

Do not change production aliases automatically.

---

## 27. Trading runbook

Create:

```text
stage_trading_runbook.md
```

including:

```text
when rankings are evaluated
when replacements are allowed
monthly replacement budget reset
outgoing/incoming priority
when concentration risk is checked
how risk trims execute
what happens to trim proceeds
duplicate cohort handling
what to do if a sell cannot execute
what counts as forced activity
order-reason logging
current nominal <100 filter handling
```

---

## 28. Live-stage monitoring metrics

Track only:

```text
actual orders/month
discretionary replacements/month
risk trims/month
turnover
transaction cost
single-name max weight
top3 weight
cash ratio
realized PnL
drawdown
failed/unfilled orders
tradability blocks
```

No automatic parameter changes.

---

## 29. Stage-1 kill conditions

Operational safety stops:

```text
K1 accounting reconciliation failure
K2 unexplained broker-vs-logical position mismatch
K3 repeated orders not explained by approved reason taxonomy
K4 realized single-name weight materially exceeds 25% because guard failed
K5 risk-trim engine fails to execute when tradable
```

If any occur:

```text
STAGE_TRADING_STATUS = HALT_FOR_OPERATIONAL_REVIEW
```

Do not auto-switch strategy.

---

## 30. No performance-based adaptive kill rule

Do not invent:

```text
Sharpe stop
monthly loss stop
drawdown parameter tuning
alpha decay threshold
dynamic replacement budget
```

Performance is monitored only.

Any future revision belongs to a new program.

---

## 31. Program-level final status

If one candidate passes all required gates:

```text
STRATEGY_PROGRAM_STATUS = FROZEN_FOR_DEPLOYMENT
```

If none pass:

```text
STRATEGY_PROGRAM_STATUS = RESEARCH_CLOSED_NO_DEPLOYABLE_STRATEGY
StageTradingStrategy_v1 = NO_DEPLOYABLE_STRATEGY
```

No ambiguous status.

---

## 32. Program closure record

Always emit:

```text
RESEARCH_ROUNDS_USED = 3
RESEARCH_ROUNDS_REMAINING = 0
ROUND3_IS_FINAL = TRUE
NO_ROUND4_ALLOWED = TRUE
FACTOR_RESEARCH = CLOSED
MODEL_RESEARCH = CLOSED
LABEL_HORIZON_RESEARCH = CLOSED
STRATEGY_RESEARCH = CLOSED
EXECUTION_RESEARCH = CLOSED
```

---

## 33. Required experiment directory

Create immutable:

```text
experiment_store/final_program_closure_v1_<timestamp>/
```

---

## 34. Required artifacts

Save at least:

```text
manifest.json
resolved_config.json
source_experiment_registry.json
source_hashes.json
candidate_reproduction.csv
candidate_economic_comparison.csv
candidate_operational_comparison.csv
candidate_risk_comparison.csv
order_reason_summary.csv
concentration_summary.csv
cash_summary.csv
year_results.csv
final_gate_matrix.csv
final_strategy_selection.json
program_closure_status.json
stage_trading_policy.json
stage_strategy_config.yaml
stage_trading_runbook.md
report.md
```

If no strategy is deployable, still create the final selection/closure/report artifacts and mark live-config artifacts `NOT_CREATED`.

---

## 35. Required report structure

### A. Executive conclusion

```text
STRATEGY_PROGRAM_STATUS = ...
StageTradingStrategy_v1 = ...
```

### B. Final three-round governance status

```text
RESEARCH_ROUNDS_USED = 3
RESEARCH_ROUNDS_REMAINING = 0
NO_ROUND4_ALLOWED = TRUE
```

### C. Frozen upstream stack
### D. Closed L20 / slow-alpha branch
### E. Candidate definitions
### F. Source artifact / hash audit
### G. Economic comparison
### H. Operational comparison
### I. Concentration / cash comparison
### J. Order-source audit
### K. Explicit final gate matrix
### L. Final strategy selection
### M. Strict 2–4 target status
### N. Stage-1 risk-control exception status
### O. `<100 CNY` operational filter status
### P. Frozen stage strategy configuration
### Q. Trading runbook
### R. Known limitations

Include at least:

```text
static CSI300 historical universe
short-horizon label / next-open mismatch
historical PIT nominal-price filter blocked
five-year OOF period
no independent post-2025 OOS validation
risk-control trims may increase monthly order count
```

### S. Final program closure

State explicitly:

```text
No further research round is authorized under this program.
```

---

## 36. Acceptance checklist

```text
[ ] Round 3/3 recorded
[ ] no Round 4 path

[ ] no new factors
[ ] no new labels
[ ] no model retraining
[ ] no new strategy structure
[ ] no new execution threshold

[ ] T0 source audited
[ ] T1 source audited
[ ] T2 source audited
[ ] T3 source audited

[ ] economics compared
[ ] actual orders compared
[ ] replacement counts compared
[ ] risk trims compared
[ ] concentration compared
[ ] cash compared
[ ] year results checked

[ ] S1-S8 evaluated for every candidate
[ ] E1-E3 evaluated for every candidate
[ ] no hidden selection gate

[ ] strict 2–4 target status preserved
[ ] Stage-1 exception explicitly documented if used

[ ] current nominal-price field status reported
[ ] adjusted-price substitution prohibited

[ ] exactly one StageTradingStrategy_v1 outcome
[ ] exactly one STRATEGY_PROGRAM_STATUS outcome

[ ] stage_trading_policy.json created if deployable
[ ] stage_strategy_config.yaml created if deployable
[ ] stage_trading_runbook.md created if deployable

[ ] no production alias auto-change
[ ] program closure record written
[ ] report.md completed
```

If a critical source or accounting artifact is missing:

```text
TASK_STATUS = INCOMPLETE
```

but do not open Round 4.

Resolve only the missing operational/audit artifact under this same final-round specification.

---

## 37. Final Luna response format

Return:

## 1. Files changed
## 2. Three-round closure status
## 3. Frozen upstream stack
## 4. Source artifact audit
## 5. Candidate economic comparison
## 6. Candidate operational comparison
## 7. Candidate risk comparison
## 8. Order-source audit
## 9. Final gate matrix
## 10. Final strategy decision

```text
STRATEGY_PROGRAM_STATUS = ...
StageTradingStrategy_v1 = ...
```

## 11. Strict-order target

```text
STRICT_2_4_ORDER_TARGET = ...
```

## 12. Stage-1 exception

```text
STAGE1_RISK_CONTROL_ACTIVITY_EXCEPTION = ...
```

## 13. `<100 CNY` status

```text
PRICE_LT_100_FILTER_STATUS = BLOCKED
LIVE_NOMINAL_PRICE_FILTER_STATUS = ...
```

## 14. Frozen trading configuration
## 15. Trading runbook
## 16. Known limitations
## 17. Program closure

```text
RESEARCH_ROUNDS_USED = 3
RESEARCH_ROUNDS_REMAINING = 0
NO_ROUND4_ALLOWED = TRUE
```

Do not propose another research task.

---

## 38. Final principle

This round chooses a strategy to trade, not a strategy to continue researching.

Do not maximize historical return.

Do not rescue a candidate with parameter changes.

Choose only among already-tested architectures.

Safety outranks return.

The strict historical 2–4 actual-orders/month target remains part of the record.

If the safest already-tested architecture exceeds that strict average only because of frozen concentration-risk trims, Round 3 may explicitly use the Stage-1 risk-control activity exception.

If no existing candidate is safe, reproducible, economically viable, and operationally acceptable under that policy, close the program without live deployment.

After this decision, the research program is closed.
