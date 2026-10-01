# Replacement-Only / Weight-Drift Qualification v1

TASK_STATUS = `COMPLETE`
ExecutionStructure_v1 = `NO_QUALIFIED_EXECUTION_STRUCTURE`
EXCESS_ORDER_HYPOTHESIS = `CONFIRMED`
promotion_recommendation = `Close the replacement-only execution route; separately preregister slower-horizon alpha/label research.`

## A. Executive conclusion

E1 uses the identical N2 replacement decisions and suppresses routine target-weight maintenance. See the tables and gate matrix below for the final qualification.

## B. Frozen prediction / selection audit

Prediction hash: `f7836e43274d7790f477cf39bd55d38802ad22e33e16a1a3c9cfd976c13daa54`; source: `experiment_store/training_window_concept_drift_v3_20260822_124946`; OOF RankIC: `0.04417811`; no model, factor, label, horizon, or selection change.

## C. E0 reproduction

Status: `PASS`; daily NAV/returns and trade totals were compared with the approved N2 artifact.

## D. E0 order-source decomposition

The E0 excess-order source is shown in `order_reason_summary.csv`. E0 has only approximately two discretionary replacements per month, while target-weight execution also trades unchanged holdings to restore per-name/sleeve target weights.

| strategy_id                | primary_reason                 |   order_count |         notional |           cost |   order_pct |
|:---------------------------|:-------------------------------|--------------:|-----------------:|---------------:|------------:|
| E0_TARGET_WEIGHT_REFERENCE | DISCRETIONARY_REPLACEMENT_BUY  |           111 | 353489861.265564 |  459536.819645 |    0.090171 |
| E0_TARGET_WEIGHT_REFERENCE | DISCRETIONARY_REPLACEMENT_SELL |           118 | 385114762.784886 |  885763.954405 |    0.095857 |
| E0_TARGET_WEIGHT_REFERENCE | INITIALIZATION_BUY             |            10 |  15083490.769958 |   19608.538001 |    0.008123 |
| E0_TARGET_WEIGHT_REFERENCE | WEIGHT_REBALANCE_BUY           |           563 | 133746749.246025 |  173977.496120 |    0.457352 |
| E0_TARGET_WEIGHT_REFERENCE | WEIGHT_REBALANCE_SELL          |           429 | 108995242.229843 |  250724.745428 |    0.348497 |
| E1_REPLACEMENT_ONLY        | DISCRETIONARY_REPLACEMENT_BUY  |           116 | 574872118.877745 |  747333.754541 |    0.479339 |
| E1_REPLACEMENT_ONLY        | DISCRETIONARY_REPLACEMENT_SELL |           116 | 576881842.190576 | 1326828.237038 |    0.479339 |
| E1_REPLACEMENT_ONLY        | INITIALIZATION_BUY             |            10 |   9916637.875366 |   12891.629238 |    0.041322 |

## E. Exact E1 execution definition

E1 keeps the same two active logical cohorts and five slots per cohort. It transfers retained logical slots without orders, sells only the outgoing slot quantity for an executed replacement, and buys the incoming slot using released proceeds. No periodic weight, sleeve, or cash normalization is performed.

## F. Replacement-decision identity audit

Decision hashes are saved in `replacement_decision_hashes.json`; E0 and E1 must be identical.

## G. Main deployment results

| strategy_id                |   steady_average_orders_per_month |   steady_median_orders_per_month |   steady_pct_months_le_4 |   steady_average_replacements_per_month |   steady_average_unique_names_per_month | deployment_fit   |
|:---------------------------|----------------------------------:|---------------------------------:|-------------------------:|----------------------------------------:|----------------------------------------:|:-----------------|
| E0_TARGET_WEIGHT_REFERENCE |                         20.610169 |                        20.000000 |                 0.000000 |                                2.000000 |                               11.508475 | FAIL             |
| E1_REPLACEMENT_ONLY        |                          3.932203 |                         4.000000 |                 1.000000 |                                1.966102 |                                3.932203 | PASS             |

Full-sample activity is saved in `monthly_order_reason_summary.csv`; formal fit uses steady state and excludes the first calendar month.

## H. Economic retention

| strategy_id                |   annualized_return_net |   net_sharpe |   maximum_drawdown_net |   annual_turnover |   cost_drag |   return_retention |   sharpe_retention | deployment_fit   |
|:---------------------------|------------------------:|-------------:|-----------------------:|------------------:|------------:|-------------------:|-------------------:|:-----------------|
| E0_TARGET_WEIGHT_REFERENCE |                0.457213 |     1.483251 |              -0.292076 |          6.459026 |    0.178961 |           1.000000 |           1.000000 | FAIL             |
| E1_REPLACEMENT_ONLY        |                0.591961 |     1.692495 |              -0.281634 |          4.966478 |    0.208705 |           1.294715 |           1.141072 | PASS             |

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
| E1_REPLACEMENT_ONLY        |       8.532577 |     8.323872 |       1161670598.943686 |     2087053.620817 |    0.208705 |               3.226106 |                                   3.255851 |                                 -0.029744 |                 0.000000 |

## M. Cost stress / bootstrap

| strategy_id                |   cost_multiplier |   annualized_net_return |   net_sharpe |   maximum_drawdown |
|:---------------------------|------------------:|------------------------:|-------------:|-------------------:|
| E0_TARGET_WEIGHT_REFERENCE |          0.500000 |                0.461641 |     1.513292 |          -0.289122 |
| E0_TARGET_WEIGHT_REFERENCE |          1.000000 |                0.457213 |     1.483251 |          -0.292076 |
| E0_TARGET_WEIGHT_REFERENCE |          2.000000 |                0.448201 |     1.423090 |          -0.298064 |
| E1_REPLACEMENT_ONLY        |          0.500000 |                0.595655 |     1.714644 |          -0.279246 |
| E1_REPLACEMENT_ONLY        |          1.000000 |                0.591961 |     1.692495 |          -0.281634 |
| E1_REPLACEMENT_ONLY        |          2.000000 |                0.584473 |     1.648001 |          -0.290400 |

| candidate           | baseline                   |   block_size |   n_bootstraps |     seed |   mean_daily_delta |   ci_lower |   ci_upper |   probability_mean_gt_zero |   n_days |
|:--------------------|:---------------------------|-------------:|---------------:|---------:|-------------------:|-----------:|-----------:|---------------------------:|---------:|
| E1_REPLACEMENT_ONLY | E0_TARGET_WEIGHT_REFERENCE |           20 |           2000 | 20260815 |           0.000404 |  -0.000234 |   0.001058 |                   0.893000 |     1212 |

## N. Accounting / cohort reconciliation

| strategy_id                |   max_abs_reconciliation_error |   mean_abs_reconciliation_error | nav_cash_position_cost_return_status   | logical_broker_position_status   |
|:---------------------------|-------------------------------:|--------------------------------:|:---------------------------------------|:---------------------------------|
| E0_TARGET_WEIGHT_REFERENCE |                       0.000000 |                        0.000000 | PASS                                   | PASS                             |
| E1_REPLACEMENT_ONLY        |                       0.000000 |                        0.000000 | PASS                                   | PASS                             |

Reproducibility: `PASS`.

## O. Gate matrix

| gate   | type   | rule                                        | observed                                                                                                                             | result   |
|:-------|:-------|:--------------------------------------------|:-------------------------------------------------------------------------------------------------------------------------------------|:---------|
| H1     | HARD   | E0 reproduction PASS                        | PASS                                                                                                                                 | True     |
| H2     | HARD   | E0/E1 replacement decision hashes identical | 09e743e5ab91353e58f3581c9ffe8a3f844c4da7b2e166b203b43ad8466c2193 == 09e743e5ab91353e58f3581c9ffe8a3f844c4da7b2e166b203b43ad8466c2193 | True     |
| H3     | HARD   | E1 forbidden rebalance orders = 0           | 0                                                                                                                                    | True     |
| H4     | HARD   | Accounting and cohort reconciliation PASS   | True / True                                                                                                                          | True     |
| H5     | HARD   | E1 steady-state deployment fit PASS         | PASS                                                                                                                                 | True     |
| H6     | HARD   | Sharpe retention >= 0.85                    | 1.141071534256277                                                                                                                    | True     |
| H7     | HARD   | Return retention >= 0.80                    | 1.2947151106984933                                                                                                                   | True     |
| H8     | HARD   | E1 max DD <= E0 max DD + 0.05               | 0.9642488264994757                                                                                                                   | True     |
| H9     | HARD   | max single <= 0.25 and average top3 <= 0.50 | 0.615762 / 0.701165                                                                                                                  | False    |

## P. PIT nominal-price limitation

`PRICE_LT_100_FILTER_STATUS = BLOCKED`; the filter was not applied or approximated.

## Q. Final decision

`ExecutionStructure_v1 = NO_QUALIFIED_EXECUTION_STRUCTURE`
`EXCESS_ORDER_HYPOTHESIS = CONFIRMED`

## R. Limitations

Static CSI300 universe; unresolved PIT nominal-price filter; one replacement-only treatment; no minimum-order rule; no drift-rebalance threshold; no alternative replacement budget; five-year OOF sample.

## S. Next task

Close this execution route and separately preregister slower-horizon alpha/label research. Do not execute the next task here.
