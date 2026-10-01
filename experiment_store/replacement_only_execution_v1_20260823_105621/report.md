# Replacement-Only / Weight-Drift Qualification v1

TASK_STATUS = `COMPLETE`
ExecutionStructure_v1 = `NO_QUALIFIED_EXECUTION_STRUCTURE`
EXCESS_ORDER_HYPOTHESIS = `CONFIRMED`
ORDER_ATTRIBUTION_STATUS = `PASS`
promotion_recommendation = `Close the replacement-only execution route; separately preregister slower-horizon alpha/label research.`

## A. Executive conclusion

E1 uses the identical N2 replacement decisions and suppresses routine target-weight maintenance. See the tables and gate matrix below for the final qualification.

## B. Frozen prediction / selection audit

Prediction hash: `f7836e43274d7790f477cf39bd55d38802ad22e33e16a1a3c9cfd976c13daa54`; source: `experiment_store/training_window_concept_drift_v3_20260822_124946`; OOF RankIC: `0.04417811`; no model, factor, label, horizon, or selection change.

## C. E0 reproduction

Status: `PASS`; daily NAV/returns and trade totals were compared with the approved N2 artifact.

## D. E0 order-source decomposition

The E0 excess-order source is shown in `order_reason_summary.csv`. E0 has only approximately two discretionary replacements per month, while target-weight execution also trades unchanged holdings to restore per-name/sleeve target weights.

| Reason                         |   E0 Orders |     E0 % |      E0 Notional |   E1 Orders |     E1 % |      E1 Notional |
|:-------------------------------|------------:|---------:|-----------------:|------------:|---------:|-----------------:|
| INITIALIZATION_BUY             |          10 | 0.008123 |  15083490.769958 |          10 | 0.040650 |   9916637.875366 |
| DISCRETIONARY_REPLACEMENT_SELL |         118 | 0.095857 | 385114762.784886 |         118 | 0.479675 | 579186022.122216 |
| DISCRETIONARY_REPLACEMENT_BUY  |         111 | 0.090171 | 353489861.265564 |         118 | 0.479675 | 577169518.937063 |
| WEIGHT_REBALANCE_SELL          |         429 | 0.348497 | 108995242.229843 |           0 | 0.000000 |         0.000000 |
| WEIGHT_REBALANCE_BUY           |         563 | 0.457352 | 133746749.246025 |           0 | 0.000000 |         0.000000 |
| SLEEVE_REBALANCE_SELL          |           0 | 0.000000 |         0.000000 |           0 | 0.000000 |         0.000000 |
| SLEEVE_REBALANCE_BUY           |           0 | 0.000000 |         0.000000 |           0 | 0.000000 |         0.000000 |
| CASH_NORMALIZATION_SELL        |           0 | 0.000000 |         0.000000 |           0 | 0.000000 |         0.000000 |
| CASH_NORMALIZATION_BUY         |           0 | 0.000000 |         0.000000 |           0 | 0.000000 |         0.000000 |
| FORCED_EXIT                    |           0 | 0.000000 |         0.000000 |           0 | 0.000000 |         0.000000 |
| FORCED_REFILL                  |           0 | 0.000000 |         0.000000 |           0 | 0.000000 |         0.000000 |
| OTHER                          |           0 | 0.000000 |         0.000000 |           0 | 0.000000 |         0.000000 |

## E. Exact E1 execution definition

E1 keeps the same two active logical cohorts and five slots per cohort. It transfers retained logical slots without orders, sells only the outgoing slot quantity for an executed replacement, and buys the incoming slot using released proceeds. No periodic weight, sleeve, or cash normalization is performed.

## F. Replacement-decision identity audit

Decision hashes are saved in `replacement_decision_hashes.json`; E0 and E1 must be identical.

## G. Main deployment results

| Execution                  |   Full Avg Orders/Mo |   Full Median |   Full % Months <=4 |   Steady Avg Orders/Mo |   Steady Median |   Steady % Months <=4 |   Steady Avg Replacements/Mo |   Steady Avg Unique Names/Mo | Fit   |
|:---------------------------|---------------------:|--------------:|--------------------:|-----------------------:|----------------:|----------------------:|-----------------------------:|-----------------------------:|:------|
| E0_TARGET_WEIGHT_REFERENCE |            20.516667 |     20.000000 |            0.000000 |              20.610169 |       20.000000 |              0.000000 |                     2.000000 |                    11.508475 | FAIL  |
| E1_REPLACEMENT_ONLY        |             4.100000 |      4.000000 |            0.983333 |               4.000000 |        4.000000 |              1.000000 |                     2.000000 |                     4.000000 | PASS  |

Full-sample activity is saved in `monthly_order_reason_summary.csv`; formal fit uses steady state and excludes the first calendar month.

## H. Economic retention

| Execution                  |   Ann. Net Return |   Net Sharpe |    Max DD |   Annual Turnover |   Cost Drag |   Return Retention |   Sharpe Retention | Decision                         |
|:---------------------------|------------------:|-------------:|----------:|------------------:|------------:|-------------------:|-------------------:|:---------------------------------|
| E0_TARGET_WEIGHT_REFERENCE |          0.457213 |     1.483251 | -0.292076 |          6.459026 |    0.178961 |           1.000000 |           1.000000 | REFERENCE                        |
| E1_REPLACEMENT_ONLY        |          0.591632 |     1.691646 | -0.281634 |          4.990948 |    0.209534 |           1.293996 |           1.140499 | NO_QUALIFIED_EXECUTION_STRUCTURE |

## I. Year-level robustness

See `year_results.csv` for 2021–2025 net return, Sharpe, drawdown, orders, unique names, turnover, and cost drag.

## J. Weight drift / concentration

See `daily_cohort_weights.csv`, `weight_drift_diagnostics.csv`, and `concentration_diagnostics.csv`. No drift threshold was used.

## K. Trade-size diagnostics

See `trade_size_diagnostics.csv`; no minimum-order rule was introduced.

## L. Gross-vs-cost attribution

| strategy_id                |   gross_return |   net_return |   total_traded_notional |   transaction_cost |   cost_drag |   net_difference_vs_e0 |   gross_portfolio_weight_path_effect_vs_e0 |   transaction_cost_reduction_effect_vs_e0 |   decomposition_residual |
|:---------------------------|---------------:|-------------:|------------------------:|-------------------:|------------:|-----------------------:|-------------------------------------------:|------------------------------------------:|-------------------------:|
| E0_TARGET_WEIGHT_REFERENCE |       5.276726 |     5.097765 |        996430106.296277 |     1789611.553600 |    0.178961 |               0.000000 |                                   0.000000 |                                  0.000000 |                 0.000000 |
| E1_REPLACEMENT_ONLY        |       8.524168 |     8.314634 |       1166272178.934646 |     2095339.854737 |    0.209534 |               3.216869 |                                   3.247442 |                                 -0.030573 |                 0.000000 |

## M. Cost stress / bootstrap

| strategy_id                |   cost_multiplier |   annualized_net_return |   net_sharpe |   maximum_drawdown |
|:---------------------------|------------------:|------------------------:|-------------:|-------------------:|
| E0_TARGET_WEIGHT_REFERENCE |          0.500000 |                0.461641 |     1.513292 |          -0.289122 |
| E0_TARGET_WEIGHT_REFERENCE |          1.000000 |                0.457213 |     1.483251 |          -0.292076 |
| E0_TARGET_WEIGHT_REFERENCE |          2.000000 |                0.448201 |     1.423090 |          -0.298064 |
| E1_REPLACEMENT_ONLY        |          0.500000 |                0.595344 |     1.713846 |          -0.279246 |
| E1_REPLACEMENT_ONLY        |          1.000000 |                0.591632 |     1.691646 |          -0.281634 |
| E1_REPLACEMENT_ONLY        |          2.000000 |                0.584108 |     1.647049 |          -0.290400 |

| candidate           | baseline                   |   block_size |   n_bootstraps |     seed |   mean_daily_delta |   ci_lower |   ci_upper |   probability_mean_gt_zero |   n_days |
|:--------------------|:---------------------------|-------------:|---------------:|---------:|-------------------:|-----------:|-----------:|---------------------------:|---------:|
| E1_REPLACEMENT_ONLY | E0_TARGET_WEIGHT_REFERENCE |           20 |           2000 | 20260815 |           0.000404 |  -0.000235 |   0.001054 |                   0.892000 |     1212 |

## N. Accounting / cohort reconciliation

| strategy_id                |   max_abs_reconciliation_error |   mean_abs_reconciliation_error | nav_cash_position_cost_return_status   | logical_broker_position_status   |
|:---------------------------|-------------------------------:|--------------------------------:|:---------------------------------------|:---------------------------------|
| E0_TARGET_WEIGHT_REFERENCE |                       0.000000 |                        0.000000 | PASS                                   | PASS                             |
| E1_REPLACEMENT_ONLY        |                       0.000000 |                        0.000000 | PASS                                   | PASS                             |

Order reconciliation:

| strategy_id                |   actual_order_count |   discretionary_replacement_orders |   forced_orders |   initialization_orders |   documented_unavoidable_execution_repair_orders |   expected_order_count |   difference |
|:---------------------------|---------------------:|-----------------------------------:|----------------:|------------------------:|-------------------------------------------------:|-----------------------:|-------------:|
| E0_TARGET_WEIGHT_REFERENCE |                 1231 |                                229 |               0 |                      10 |                                              992 |                   1231 |            0 |
| E1_REPLACEMENT_ONLY        |                  246 |                                236 |               0 |                      10 |                                                0 |                    246 |            0 |

Reproducibility: `PASS`; cohort integrity: `PASS`.

## O. Gate matrix

| gate   | type   | rule                                        | observed                                                                                                                             | result   |
|:-------|:-------|:--------------------------------------------|:-------------------------------------------------------------------------------------------------------------------------------------|:---------|
| H1     | HARD   | E0 reproduction PASS                        | PASS                                                                                                                                 | True     |
| H2     | HARD   | E0/E1 replacement decision hashes identical | 09e743e5ab91353e58f3581c9ffe8a3f844c4da7b2e166b203b43ad8466c2193 == 09e743e5ab91353e58f3581c9ffe8a3f844c4da7b2e166b203b43ad8466c2193 | True     |
| H3     | HARD   | E1 forbidden rebalance orders = 0           | 0                                                                                                                                    | True     |
| H4     | HARD   | Accounting and cohort reconciliation PASS   | True / PASS                                                                                                                          | True     |
| H5     | HARD   | E1 steady-state deployment fit PASS         | PASS                                                                                                                                 | True     |
| H6     | HARD   | Sharpe retention >= 0.85                    | 1.1404988836885854                                                                                                                   | True     |
| H7     | HARD   | Return retention >= 0.80                    | 1.2939963913588528                                                                                                                   | True     |
| H8     | HARD   | E1 max DD <= E0 max DD + 0.05               | 0.9642488264994757                                                                                                                   | True     |
| H9     | HARD   | max single <= 0.25 and average top3 <= 0.50 | 0.615762 / 0.701157                                                                                                                  | False    |

## P. PIT nominal-price limitation

`PRICE_LT_100_FILTER_STATUS = BLOCKED`; the filter was not applied or approximated.

## Q. Final decision

`ExecutionStructure_v1 = NO_QUALIFIED_EXECUTION_STRUCTURE`
`EXCESS_ORDER_HYPOTHESIS = CONFIRMED`

## R. Limitations

Static CSI300 universe; unresolved PIT nominal-price filter; one replacement-only treatment; no minimum-order rule; no drift-rebalance threshold; no alternative replacement budget; five-year OOF sample.

## S. Next task

Close this execution route and separately preregister slower-horizon alpha/label research. Do not execute the next task here.
