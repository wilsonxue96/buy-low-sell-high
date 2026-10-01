# No-Trade Zone / Replacement Budget Qualification v3

TASK_STATUS = `COMPLETE`
NoTradeStructure_v3 = `NO_QUALIFIED_NO_TRADE_STRUCTURE`
promotion_recommendation = `Close the strategy-level trade-suppression search; run a separately preregistered slower-horizon alpha/label study.`

## A. Executive conclusion

No fixed rank-gap/budget structure achieved deployment fit with the preregistered economic gates.

## B. Frozen prediction audit

Hash: `f7836e43274d7790f477cf39bd55d38802ad22e33e16a1a3c9cfd976c13daa54`; source: `experiment_store/training_window_concept_drift_v3_20260822_124946`; rows: `321904`; dates: `2021-01-04 00:00:00` to `2025-12-31 00:00:00`; seeds: `[17, 42, 2026]`; aggregation: `arithmetic_mean_across_seeds`; OOF RankIC: `0.04417811`. No retraining was performed.

## C. N0 reproduction

Status: `PASS`. Daily NAV/returns, metrics, and trade totals were checked against the approved low-frequency R3 artifact.

## D. Exact strategy definitions

- N0: exact R3, biweekly Tuesday refresh, two active four-week Top5 cohorts, 50% per cohort, duplicate target weights aggregated.
- N1: N0 cohort refresh with `MIN_RANK_IMPROVEMENT = 10`.
- N2: N0 cohort refresh with `MAX_DISCRETIONARY_REPLACEMENTS_PER_CALENDAR_MONTH = 2`.
- N3: both fixed rules. No fifth candidate or parameter search was run.

## E. Main deployment comparison

| strategy_id             |   average_actual_orders_per_month |   median_actual_orders_per_month |   pct_months_le_4_actual_orders |   average_discretionary_replacements_per_month |   average_unique_names_per_month | deployment_fit   |
|:------------------------|----------------------------------:|---------------------------------:|--------------------------------:|-----------------------------------------------:|---------------------------------:|:-----------------|
| N0_R3_REFERENCE         |                         27.650000 |                        26.500000 |                        0.000000 |                                       9.500000 |                        17.350000 | FAIL             |
| N1_RANK_GAP             |                         26.283333 |                        26.000000 |                        0.000000 |                                       8.416667 |                        16.466667 | FAIL             |
| N2_REPLACEMENT_BUDGET   |                         20.516667 |                        20.000000 |                        0.000000 |                                       1.966667 |                        11.483333 | FAIL             |
| N3_RANK_GAP_PLUS_BUDGET |                         20.516667 |                        20.000000 |                        0.000000 |                                       1.966667 |                        11.483333 | FAIL             |

Monthly activity distributions (60 calendar months):

| strategy_id             |   months_orders_0_2 |   months_orders_3_4 |   months_orders_5_8 |   months_orders_9_12 |   months_orders_gt12 |   months_replacements_0 |   months_replacements_1 |   months_replacements_2 |   months_replacements_gt2 |
|:------------------------|--------------------:|--------------------:|--------------------:|---------------------:|---------------------:|------------------------:|------------------------:|------------------------:|--------------------------:|
| N0_R3_REFERENCE         |                   0 |                   0 |                   0 |                    0 |                   60 |                       1 |                       0 |                       0 |                        59 |
| N1_RANK_GAP             |                   0 |                   0 |                   0 |                    0 |                   60 |                       1 |                       0 |                       0 |                        59 |
| N2_REPLACEMENT_BUDGET   |                   0 |                   0 |                   0 |                    1 |                   59 |                       1 |                       0 |                      59 |                         0 |
| N3_RANK_GAP_PLUS_BUDGET |                   0 |                   0 |                   0 |                    1 |                   59 |                       1 |                       0 |                      59 |                         0 |

## F. Economic-retention comparison

| strategy_id             |   annualized_return_net |   net_sharpe |   maximum_drawdown_net |   return_retention |   sharpe_retention |   annual_turnover |   cost_drag | hard_economic_retention_gate   | deployment_fit   |
|:------------------------|------------------------:|-------------:|-----------------------:|-------------------:|-------------------:|------------------:|------------:|:-------------------------------|:-----------------|
| N0_R3_REFERENCE         |                0.421041 |     1.287772 |              -0.414883 |           1.000000 |           1.000000 |         23.842184 |    0.476311 | True                           | FAIL             |
| N1_RANK_GAP             |                0.406912 |     1.241237 |              -0.385603 |           0.966442 |           0.963864 |         21.416806 |    0.415380 | True                           | FAIL             |
| N2_REPLACEMENT_BUDGET   |                0.457213 |     1.483251 |              -0.292076 |           1.085912 |           1.151796 |          6.459026 |    0.178961 | True                           | FAIL             |
| N3_RANK_GAP_PLUS_BUDGET |                0.457213 |     1.483251 |              -0.292076 |           1.085912 |           1.151796 |          6.459026 |    0.178961 | True                           | FAIL             |

## G. Replacement suppression / budget utilization

| strategy_id             |   baseline_opportunities |   executed_discretionary_replacements |   rank_gap_skipped |   budget_skipped |   both_skipped |   forced_exits |   forced_refills |   execution_rate |   average_executed_rank_improvement |   median_executed_rank_improvement |   average_skipped_rank_improvement |   median_skipped_rank_improvement |   mean_label_advantage_executed |   mean_label_advantage_rank_gap_skipped |   mean_label_advantage_budget_skipped |
|:------------------------|-------------------------:|--------------------------------------:|-------------------:|-----------------:|---------------:|---------------:|-----------------:|-----------------:|------------------------------------:|-----------------------------------:|-----------------------------------:|----------------------------------:|--------------------------------:|----------------------------------------:|--------------------------------------:|
| N0_R3_REFERENCE         |                      570 |                                   570 |                  0 |                0 |              0 |              0 |                0 |         1.000000 |                           99.880702 |                          73.000000 |                         nan        |                        nan        |                        0.006579 |                              nan        |                            nan        |
| N1_RANK_GAP             |                      571 |                                   505 |                 66 |                0 |              0 |              0 |                0 |         0.884413 |                          113.750495 |                          97.000000 |                           4.348485 |                          4.000000 |                        0.006848 |                                0.016422 |                            nan        |
| N2_REPLACEMENT_BUDGET   |                      577 |                                   118 |                  0 |              459 |              0 |              0 |                0 |         0.204506 |                          150.610169 |                         145.500000 |                          83.965142 |                         54.000000 |                        0.021700 |                              nan        |                             -0.002284 |
| N3_RANK_GAP_PLUS_BUDGET |                      577 |                                   118 |                  0 |              394 |             65 |              0 |                0 |         0.204506 |                          150.610169 |                         145.500000 |                          83.965142 |                         54.000000 |                        0.021700 |                              nan        |                             -0.003197 |

| strategy_id             | month   |   budget |   budget_used |   unused_budget |   replacement_opportunities |   eligible_opportunities |   deferred_skipped_opportunities | budget_fully_used   | budget_partly_used   | budget_unused   |   carryover |
|:------------------------|:--------|---------:|--------------:|----------------:|----------------------------:|-------------------------:|---------------------------------:|:--------------------|:---------------------|:----------------|------------:|
| N2_REPLACEMENT_BUDGET   | 2021-01 |        2 |             0 |               2 |                           0 |                        0 |                                0 | False               | False                | True            |           0 |
| N2_REPLACEMENT_BUDGET   | 2021-02 |        2 |             2 |               0 |                          10 |                        9 |                                8 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2021-03 |        2 |             2 |               0 |                          14 |                       13 |                               12 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2021-04 |        2 |             2 |               0 |                          10 |                       10 |                                8 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2021-05 |        2 |             2 |               0 |                          10 |                        9 |                                8 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2021-06 |        2 |             2 |               0 |                           9 |                        8 |                                7 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2021-07 |        2 |             2 |               0 |                           8 |                        7 |                                6 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2021-08 |        2 |             2 |               0 |                          12 |                        9 |                               10 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2021-09 |        2 |             2 |               0 |                          10 |                        9 |                                8 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2021-10 |        2 |             2 |               0 |                          10 |                        9 |                                8 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2021-11 |        2 |             2 |               0 |                          10 |                       10 |                                8 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2021-12 |        2 |             2 |               0 |                          10 |                        9 |                                8 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2022-01 |        2 |             2 |               0 |                          10 |                        9 |                                8 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2022-02 |        2 |             2 |               0 |                           9 |                        8 |                                7 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2022-03 |        2 |             2 |               0 |                           8 |                        8 |                                6 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2022-04 |        2 |             2 |               0 |                          10 |                       10 |                                8 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2022-05 |        2 |             2 |               0 |                          15 |                       11 |                               13 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2022-06 |        2 |             2 |               0 |                          10 |                       10 |                                8 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2022-07 |        2 |             2 |               0 |                          10 |                        9 |                                8 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2022-08 |        2 |             2 |               0 |                          10 |                        9 |                                8 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2022-09 |        2 |             2 |               0 |                           9 |                        8 |                                7 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2022-10 |        2 |             2 |               0 |                           9 |                        8 |                                7 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2022-11 |        2 |             2 |               0 |                           7 |                        7 |                                5 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2022-12 |        2 |             2 |               0 |                          10 |                       10 |                                8 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2023-01 |        2 |             2 |               0 |                          10 |                        7 |                                8 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2023-02 |        2 |             2 |               0 |                           9 |                        8 |                                7 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2023-03 |        2 |             2 |               0 |                          10 |                        7 |                                8 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2023-04 |        2 |             2 |               0 |                           9 |                        8 |                                7 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2023-05 |        2 |             2 |               0 |                          11 |                       10 |                                9 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2023-06 |        2 |             2 |               0 |                           8 |                        7 |                                6 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2023-07 |        2 |             2 |               0 |                          10 |                        7 |                                8 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2023-08 |        2 |             2 |               0 |                           9 |                        9 |                                7 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2023-09 |        2 |             2 |               0 |                           9 |                        9 |                                7 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2023-10 |        2 |             2 |               0 |                           8 |                        7 |                                6 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2023-11 |        2 |             2 |               0 |                          10 |                        8 |                                8 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2023-12 |        2 |             2 |               0 |                           9 |                        9 |                                7 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2024-01 |        2 |             2 |               0 |                          13 |                       13 |                               11 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2024-02 |        2 |             2 |               0 |                           5 |                        3 |                                3 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2024-03 |        2 |             2 |               0 |                          10 |                        9 |                                8 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2024-04 |        2 |             2 |               0 |                          13 |                       12 |                               11 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2024-05 |        2 |             2 |               0 |                           9 |                        9 |                                7 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2024-06 |        2 |             2 |               0 |                           8 |                        6 |                                6 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2024-07 |        2 |             2 |               0 |                          10 |                        9 |                                8 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2024-08 |        2 |             2 |               0 |                          10 |                        7 |                                8 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2024-09 |        2 |             2 |               0 |                          14 |                       13 |                               12 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2024-10 |        2 |             2 |               0 |                           9 |                        9 |                                7 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2024-11 |        2 |             2 |               0 |                           8 |                        7 |                                6 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2024-12 |        2 |             2 |               0 |                           8 |                        8 |                                6 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2025-01 |        2 |             2 |               0 |                           9 |                        9 |                                7 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2025-02 |        2 |             2 |               0 |                           8 |                        7 |                                6 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2025-03 |        2 |             2 |               0 |                           8 |                        6 |                                6 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2025-04 |        2 |             2 |               0 |                          14 |                       12 |                               12 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2025-05 |        2 |             2 |               0 |                          10 |                        9 |                                8 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2025-06 |        2 |             2 |               0 |                           9 |                        8 |                                7 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2025-07 |        2 |             2 |               0 |                           8 |                        8 |                                6 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2025-08 |        2 |             2 |               0 |                           8 |                        6 |                                6 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2025-09 |        2 |             2 |               0 |                          14 |                       12 |                               12 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2025-10 |        2 |             2 |               0 |                          10 |                        9 |                                8 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2025-11 |        2 |             2 |               0 |                          10 |                        7 |                                8 | True                | False                | False           |           0 |
| N2_REPLACEMENT_BUDGET   | 2025-12 |        2 |             2 |               0 |                          10 |                        9 |                                8 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2021-01 |        2 |             0 |               2 |                           0 |                        0 |                                0 | False               | False                | True            |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2021-02 |        2 |             2 |               0 |                          10 |                        9 |                                8 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2021-03 |        2 |             2 |               0 |                          14 |                       13 |                               12 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2021-04 |        2 |             2 |               0 |                          10 |                       10 |                                8 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2021-05 |        2 |             2 |               0 |                          10 |                        9 |                                8 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2021-06 |        2 |             2 |               0 |                           9 |                        8 |                                7 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2021-07 |        2 |             2 |               0 |                           8 |                        7 |                                6 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2021-08 |        2 |             2 |               0 |                          12 |                        9 |                               10 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2021-09 |        2 |             2 |               0 |                          10 |                        9 |                                8 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2021-10 |        2 |             2 |               0 |                          10 |                        9 |                                8 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2021-11 |        2 |             2 |               0 |                          10 |                       10 |                                8 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2021-12 |        2 |             2 |               0 |                          10 |                        9 |                                8 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2022-01 |        2 |             2 |               0 |                          10 |                        9 |                                8 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2022-02 |        2 |             2 |               0 |                           9 |                        8 |                                7 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2022-03 |        2 |             2 |               0 |                           8 |                        8 |                                6 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2022-04 |        2 |             2 |               0 |                          10 |                       10 |                                8 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2022-05 |        2 |             2 |               0 |                          15 |                       11 |                               13 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2022-06 |        2 |             2 |               0 |                          10 |                       10 |                                8 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2022-07 |        2 |             2 |               0 |                          10 |                        9 |                                8 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2022-08 |        2 |             2 |               0 |                          10 |                        9 |                                8 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2022-09 |        2 |             2 |               0 |                           9 |                        8 |                                7 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2022-10 |        2 |             2 |               0 |                           9 |                        8 |                                7 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2022-11 |        2 |             2 |               0 |                           7 |                        7 |                                5 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2022-12 |        2 |             2 |               0 |                          10 |                       10 |                                8 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2023-01 |        2 |             2 |               0 |                          10 |                        7 |                                8 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2023-02 |        2 |             2 |               0 |                           9 |                        8 |                                7 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2023-03 |        2 |             2 |               0 |                          10 |                        7 |                                8 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2023-04 |        2 |             2 |               0 |                           9 |                        8 |                                7 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2023-05 |        2 |             2 |               0 |                          11 |                       10 |                                9 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2023-06 |        2 |             2 |               0 |                           8 |                        7 |                                6 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2023-07 |        2 |             2 |               0 |                          10 |                        7 |                                8 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2023-08 |        2 |             2 |               0 |                           9 |                        9 |                                7 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2023-09 |        2 |             2 |               0 |                           9 |                        9 |                                7 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2023-10 |        2 |             2 |               0 |                           8 |                        7 |                                6 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2023-11 |        2 |             2 |               0 |                          10 |                        8 |                                8 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2023-12 |        2 |             2 |               0 |                           9 |                        9 |                                7 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2024-01 |        2 |             2 |               0 |                          13 |                       13 |                               11 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2024-02 |        2 |             2 |               0 |                           5 |                        3 |                                3 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2024-03 |        2 |             2 |               0 |                          10 |                        9 |                                8 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2024-04 |        2 |             2 |               0 |                          13 |                       12 |                               11 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2024-05 |        2 |             2 |               0 |                           9 |                        9 |                                7 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2024-06 |        2 |             2 |               0 |                           8 |                        6 |                                6 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2024-07 |        2 |             2 |               0 |                          10 |                        9 |                                8 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2024-08 |        2 |             2 |               0 |                          10 |                        7 |                                8 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2024-09 |        2 |             2 |               0 |                          14 |                       13 |                               12 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2024-10 |        2 |             2 |               0 |                           9 |                        9 |                                7 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2024-11 |        2 |             2 |               0 |                           8 |                        7 |                                6 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2024-12 |        2 |             2 |               0 |                           8 |                        8 |                                6 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2025-01 |        2 |             2 |               0 |                           9 |                        9 |                                7 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2025-02 |        2 |             2 |               0 |                           8 |                        7 |                                6 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2025-03 |        2 |             2 |               0 |                           8 |                        6 |                                6 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2025-04 |        2 |             2 |               0 |                          14 |                       12 |                               12 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2025-05 |        2 |             2 |               0 |                          10 |                        9 |                                8 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2025-06 |        2 |             2 |               0 |                           9 |                        8 |                                7 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2025-07 |        2 |             2 |               0 |                           8 |                        8 |                                6 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2025-08 |        2 |             2 |               0 |                           8 |                        6 |                                6 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2025-09 |        2 |             2 |               0 |                          14 |                       12 |                               12 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2025-10 |        2 |             2 |               0 |                          10 |                        9 |                                8 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2025-11 |        2 |             2 |               0 |                          10 |                        7 |                                8 | True                | False                | False           |           0 |
| N3_RANK_GAP_PLUS_BUDGET | 2025-12 |        2 |             2 |               0 |                          10 |                        9 |                                8 | True                | False                | False           |           0 |

## H. Year-level robustness

| strategy_id             |   year |   net_return |   net_sharpe |   maximum_drawdown |   actual_orders_per_month |   discretionary_replacements_per_month |   unique_names_per_month |   annual_turnover |   cost_drag |   annual_net_return_delta_vs_n0 |   annual_sharpe_delta_vs_n0 |
|:------------------------|-------:|-------------:|-------------:|-------------------:|--------------------------:|---------------------------------------:|-------------------------:|------------------:|------------:|--------------------------------:|----------------------------:|
| N0_R3_REFERENCE         |   2021 |     1.116866 |     4.189915 |          -0.121240 |                 27.666667 |                               9.333333 |                17.750000 |         25.114347 |    0.071825 |                        0.000000 |                    0.000000 |
| N0_R3_REFERENCE         |   2022 |    -0.148834 |    -0.553487 |          -0.358913 |                 26.916667 |                               9.500000 |                16.666667 |         23.308733 |    0.036636 |                        0.000000 |                    0.000000 |
| N0_R3_REFERENCE         |   2023 |     0.179055 |     0.554883 |          -0.254014 |                 25.166667 |                               9.000000 |                16.000000 |         22.405743 |    0.043596 |                        0.000000 |                    0.000000 |
| N0_R3_REFERENCE         |   2024 |     0.287736 |     0.862369 |          -0.200743 |                 29.916667 |                              10.333333 |                18.500000 |         25.411725 |    0.049643 |                        0.000000 |                    0.000000 |
| N0_R3_REFERENCE         |   2025 |     1.074683 |     3.610821 |          -0.150515 |                 28.583333 |                               9.333333 |                17.833333 |         22.970372 |    0.057252 |                        0.000000 |                    0.000000 |
| N1_RANK_GAP             |   2021 |     0.980092 |     3.734545 |          -0.125263 |                 27.000000 |                               8.416667 |                17.250000 |         23.212460 |    0.064605 |                       -0.136775 |                   -0.455370 |
| N1_RANK_GAP             |   2022 |    -0.103413 |    -0.410867 |          -0.312869 |                 24.916667 |                               7.916667 |                15.416667 |         19.853005 |    0.032844 |                        0.045421 |                    0.142620 |
| N1_RANK_GAP             |   2023 |     0.174280 |     0.535675 |          -0.278190 |                 22.833333 |                               7.250000 |                14.500000 |         18.245187 |    0.035492 |                       -0.004775 |                   -0.019208 |
| N1_RANK_GAP             |   2024 |     0.285277 |     0.848535 |          -0.211471 |                 28.666667 |                               9.583333 |                17.750000 |         23.710226 |    0.046214 |                       -0.002458 |                   -0.013834 |
| N1_RANK_GAP             |   2025 |     1.054832 |     3.522345 |          -0.152002 |                 28.000000 |                               8.916667 |                17.416667 |         22.063152 |    0.053955 |                       -0.019851 |                   -0.088475 |
| N2_REPLACEMENT_BUDGET   |   2021 |     1.363337 |     4.790003 |          -0.194046 |                 20.666667 |                               1.833333 |                11.583333 |          8.109236 |    0.022257 |                        0.246470 |                    0.600088 |
| N2_REPLACEMENT_BUDGET   |   2022 |     0.190287 |     0.567899 |          -0.256598 |                 20.916667 |                               2.000000 |                11.583333 |          6.178719 |    0.011824 |                        0.339121 |                    1.121386 |
| N2_REPLACEMENT_BUDGET   |   2023 |     0.260597 |     0.994429 |          -0.199810 |                 20.250000 |                               2.000000 |                11.666667 |          6.120588 |    0.013077 |                        0.081542 |                    0.439546 |
| N2_REPLACEMENT_BUDGET   |   2024 |     0.252907 |     0.741520 |          -0.199089 |                 21.000000 |                               2.000000 |                11.583333 |          5.898001 |    0.011268 |                       -0.034829 |                   -0.120850 |
| N2_REPLACEMENT_BUDGET   |   2025 |     0.458257 |     1.609763 |          -0.165337 |                 19.750000 |                               2.000000 |                11.000000 |          5.988584 |    0.012952 |                       -0.616426 |                   -2.001058 |
| N3_RANK_GAP_PLUS_BUDGET |   2021 |     1.363337 |     4.790003 |          -0.194046 |                 20.666667 |                               1.833333 |                11.583333 |          8.109236 |    0.022257 |                        0.246470 |                    0.600088 |
| N3_RANK_GAP_PLUS_BUDGET |   2022 |     0.190287 |     0.567899 |          -0.256598 |                 20.916667 |                               2.000000 |                11.583333 |          6.178719 |    0.011824 |                        0.339121 |                    1.121386 |
| N3_RANK_GAP_PLUS_BUDGET |   2023 |     0.260597 |     0.994429 |          -0.199810 |                 20.250000 |                               2.000000 |                11.666667 |          6.120588 |    0.013077 |                        0.081542 |                    0.439546 |
| N3_RANK_GAP_PLUS_BUDGET |   2024 |     0.252907 |     0.741520 |          -0.199089 |                 21.000000 |                               2.000000 |                11.583333 |          5.898001 |    0.011268 |                       -0.034829 |                   -0.120850 |
| N3_RANK_GAP_PLUS_BUDGET |   2025 |     0.458257 |     1.609763 |          -0.165337 |                 19.750000 |                               2.000000 |                11.000000 |          5.988584 |    0.012952 |                       -0.616426 |                   -2.001058 |

## I. Signal staleness / alpha retention

| strategy_id             | age_bucket   |   mean_current_rank |   median_current_rank |   mean_score_percentile |   fraction_current_top5 |   fraction_current_top10 |   fraction_current_top20 |   fraction_below_top50 |   fraction_below_top100 |   sample_count |
|:------------------------|:-------------|--------------------:|----------------------:|------------------------:|------------------------:|-------------------------:|-------------------------:|-----------------------:|------------------------:|---------------:|
| N0_R3_REFERENCE         | 0-2_weeks    |           83.218750 |             53.000000 |                0.313019 |                0.099609 |                 0.177734 |                 0.283203 |               0.511719 |                0.328125 |            512 |
| N0_R3_REFERENCE         | 2-4_weeks    |           95.793522 |             67.000000 |                0.360673 |                0.080972 |                 0.137652 |                 0.224696 |               0.564777 |                0.394737 |            494 |
| N0_R3_REFERENCE         | 4-8_weeks    |           80.261538 |             34.500000 |                0.300565 |                0.176923 |                 0.292308 |                 0.400000 |               0.446154 |                0.338462 |            130 |
| N0_R3_REFERENCE         | >8_weeks     |           59.763158 |             30.000000 |                0.225087 |                0.157895 |                 0.236842 |                 0.368421 |               0.342105 |                0.236842 |             38 |
| N1_RANK_GAP             | 0-2_weeks    |           83.757174 |             52.000000 |                0.315019 |                0.099338 |                 0.181015 |                 0.286976 |               0.507726 |                0.337748 |            453 |
| N1_RANK_GAP             | 2-4_weeks    |           98.563927 |             71.500000 |                0.371000 |                0.082192 |                 0.134703 |                 0.214612 |               0.577626 |                0.415525 |            438 |
| N1_RANK_GAP             | 4-8_weeks    |           84.800000 |             42.000000 |                0.318020 |                0.125714 |                 0.262857 |                 0.365714 |               0.445714 |                0.354286 |            175 |
| N1_RANK_GAP             | >8_weeks     |           68.302083 |             32.000000 |                0.257563 |                0.166667 |                 0.270833 |                 0.364583 |               0.406250 |                0.291667 |             96 |
| N2_REPLACEMENT_BUDGET   | 0-2_weeks    |           85.016807 |             57.000000 |                0.321221 |                0.117647 |                 0.168067 |                 0.268908 |               0.521008 |                0.378151 |            119 |
| N2_REPLACEMENT_BUDGET   | 2-4_weeks    |           98.578947 |             67.000000 |                0.372684 |                0.087719 |                 0.157895 |                 0.263158 |               0.578947 |                0.403509 |            114 |
| N2_REPLACEMENT_BUDGET   | 4-8_weeks    |           84.500000 |             55.000000 |                0.319561 |                0.118750 |                 0.212500 |                 0.287500 |               0.537500 |                0.350000 |            160 |
| N2_REPLACEMENT_BUDGET   | >8_weeks     |           91.274486 |             64.000000 |                0.342814 |                0.077388 |                 0.130593 |                 0.233374 |               0.570738 |                0.384522 |            827 |
| N3_RANK_GAP_PLUS_BUDGET | 0-2_weeks    |           85.016807 |             57.000000 |                0.321221 |                0.117647 |                 0.168067 |                 0.268908 |               0.521008 |                0.378151 |            119 |
| N3_RANK_GAP_PLUS_BUDGET | 2-4_weeks    |           98.578947 |             67.000000 |                0.372684 |                0.087719 |                 0.157895 |                 0.263158 |               0.578947 |                0.403509 |            114 |
| N3_RANK_GAP_PLUS_BUDGET | 4-8_weeks    |           84.500000 |             55.000000 |                0.319561 |                0.118750 |                 0.212500 |                 0.287500 |               0.537500 |                0.350000 |            160 |
| N3_RANK_GAP_PLUS_BUDGET | >8_weeks     |           91.274486 |             64.000000 |                0.342814 |                0.077388 |                 0.130593 |                 0.233374 |               0.570738 |                0.384522 |            827 |

| strategy_id             | age_bucket   |   future_label_mean |   universe_label_mean |   excess_label |   entry_excess_label |   alpha_retention | denominator_positive   |
|:------------------------|:-------------|--------------------:|----------------------:|---------------:|---------------------:|------------------:|:-----------------------|
| N0_R3_REFERENCE         | 0-2_weeks    |            0.004180 |              0.000335 |       0.003845 |             0.003845 |          1.000000 | True                   |
| N0_R3_REFERENCE         | 2-4_weeks    |            0.003617 |              0.000974 |       0.002643 |             0.003845 |          0.687363 | True                   |
| N0_R3_REFERENCE         | 4-8_weeks    |            0.008784 |              0.001722 |       0.007062 |             0.003845 |          1.836682 | True                   |
| N0_R3_REFERENCE         | >8_weeks     |           -0.001473 |              0.000682 |      -0.002156 |             0.003845 |         -0.560735 | True                   |
| N1_RANK_GAP             | 0-2_weeks    |            0.006269 |             -0.000079 |       0.006348 |             0.006348 |          1.000000 | True                   |
| N1_RANK_GAP             | 2-4_weeks    |            0.001438 |              0.001675 |      -0.000237 |             0.006348 |         -0.037359 | True                   |
| N1_RANK_GAP             | 4-8_weeks    |            0.003652 |              0.001733 |       0.001919 |             0.006348 |          0.302278 | True                   |
| N1_RANK_GAP             | >8_weeks     |            0.014034 |             -0.000265 |       0.014299 |             0.006348 |          2.252494 | True                   |
| N2_REPLACEMENT_BUDGET   | 0-2_weeks    |            0.012630 |              0.000852 |       0.011778 |             0.011778 |          1.000000 | True                   |
| N2_REPLACEMENT_BUDGET   | 2-4_weeks    |            0.006175 |             -0.000606 |       0.006781 |             0.011778 |          0.575748 | True                   |
| N2_REPLACEMENT_BUDGET   | 4-8_weeks    |           -0.001567 |             -0.002898 |       0.001331 |             0.011778 |          0.113008 | True                   |
| N2_REPLACEMENT_BUDGET   | >8_weeks     |            0.006930 |              0.002121 |       0.004809 |             0.011778 |          0.408274 | True                   |
| N3_RANK_GAP_PLUS_BUDGET | 0-2_weeks    |            0.012630 |              0.000852 |       0.011778 |             0.011778 |          1.000000 | True                   |
| N3_RANK_GAP_PLUS_BUDGET | 2-4_weeks    |            0.006175 |             -0.000606 |       0.006781 |             0.011778 |          0.575748 | True                   |
| N3_RANK_GAP_PLUS_BUDGET | 4-8_weeks    |           -0.001567 |             -0.002898 |       0.001331 |             0.011778 |          0.113008 | True                   |
| N3_RANK_GAP_PLUS_BUDGET | >8_weeks     |            0.006930 |              0.002121 |       0.004809 |             0.011778 |          0.408274 | True                   |

## J. No-trade opportunity cost

Saved in `no_trade_opportunity_cost.csv`; labels are diagnostics only and were not used by the trading rule.

## K. Turnover / cost attribution

| strategy_id             |   gross_return |   net_return |   total_traded_notional |   transaction_cost |   cost_drag |   net_difference_vs_n0 |   gross_portfolio_effect_vs_n0 |   transaction_cost_reduction_effect_vs_n0 |   decomposition_residual |
|:------------------------|---------------:|-------------:|------------------------:|-------------------:|------------:|-----------------------:|-------------------------------:|------------------------------------------:|-------------------------:|
| N0_R3_REFERENCE         |       4.880790 |     4.404479 |       2647569595.859027 |     4763107.915262 |    0.476311 |               0.000000 |                       0.000000 |                                  0.000000 |                 0.000000 |
| N1_RANK_GAP             |       4.566672 |     4.151292 |       2309243317.237735 |     4153804.148384 |    0.415380 |              -0.253188 |                      -0.314118 |                                  0.060930 |                 0.000000 |
| N2_REPLACEMENT_BUDGET   |       5.276726 |     5.097765 |        996430106.296277 |     1789611.553600 |    0.178961 |               0.693286 |                       0.395936 |                                  0.297350 |                 0.000000 |
| N3_RANK_GAP_PLUS_BUDGET |       5.276726 |     5.097765 |        996430106.296277 |     1789611.553600 |    0.178961 |               0.693286 |                       0.395936 |                                  0.297350 |                 0.000000 |

## L. Cost stress

| strategy_id             |   cost_multiplier |   annualized_net_return |   net_sharpe |   maximum_drawdown |   total_return |
|:------------------------|------------------:|------------------------:|-------------:|-------------------:|---------------:|
| N0_R3_REFERENCE         |          0.500000 |                0.433861 |     1.385810 |          -0.402651 |       4.642635 |
| N0_R3_REFERENCE         |          1.000000 |                0.421041 |     1.287772 |          -0.414883 |       4.404479 |
| N0_R3_REFERENCE         |          2.000000 |                0.393997 |     1.092903 |          -0.440493 |       3.928169 |
| N1_RANK_GAP             |          0.500000 |                0.418541 |     1.327437 |          -0.375165 |       4.358982 |
| N1_RANK_GAP             |          1.000000 |                0.406912 |     1.241237 |          -0.385603 |       4.151292 |
| N1_RANK_GAP             |          2.000000 |                0.382492 |     1.070044 |          -0.407417 |       3.735911 |
| N2_REPLACEMENT_BUDGET   |          0.500000 |                0.461641 |     1.513292 |          -0.289122 |       5.187246 |
| N2_REPLACEMENT_BUDGET   |          1.000000 |                0.457213 |     1.483251 |          -0.292076 |       5.097765 |
| N2_REPLACEMENT_BUDGET   |          2.000000 |                0.448201 |     1.423090 |          -0.298064 |       4.918804 |
| N3_RANK_GAP_PLUS_BUDGET |          0.500000 |                0.461641 |     1.513292 |          -0.289122 |       5.187246 |
| N3_RANK_GAP_PLUS_BUDGET |          1.000000 |                0.457213 |     1.483251 |          -0.292076 |       5.097765 |
| N3_RANK_GAP_PLUS_BUDGET |          2.000000 |                0.448201 |     1.423090 |          -0.298064 |       4.918804 |

## M. Bootstrap

| candidate               | baseline        |   block_size |   n_bootstraps |     seed |   mean_daily_delta |   ci_lower |   ci_upper |   probability_mean_gt_zero |   n_days |
|:------------------------|:----------------|-------------:|---------------:|---------:|-------------------:|-----------:|-----------:|---------------------------:|---------:|
| N1_RANK_GAP             | N0_R3_REFERENCE |           20 |           2000 | 20260815 |          -0.000039 |  -0.000293 |   0.000224 |                   0.376000 |     1212 |
| N2_REPLACEMENT_BUDGET   | N0_R3_REFERENCE |           20 |           2000 | 20260815 |           0.000082 |  -0.000581 |   0.000753 |                   0.611000 |     1212 |
| N3_RANK_GAP_PLUS_BUDGET | N0_R3_REFERENCE |           20 |           2000 | 20260815 |           0.000082 |  -0.000581 |   0.000753 |                   0.611000 |     1212 |

## N. Accounting / cohort netting / reproducibility

| strategy_id             |   max_abs_reconciliation_error |   mean_abs_reconciliation_error | status   |   avoidable_round_trip_count |   avoidable_round_trip_notional |
|:------------------------|-------------------------------:|--------------------------------:|:---------|-----------------------------:|--------------------------------:|
| N0_R3_REFERENCE         |                       0.000000 |                        0.000000 | PASS     |                            0 |                        0.000000 |
| N1_RANK_GAP             |                       0.000000 |                        0.000000 | PASS     |                            0 |                        0.000000 |
| N2_REPLACEMENT_BUDGET   |                       0.000000 |                        0.000000 | PASS     |                            0 |                        0.000000 |
| N3_RANK_GAP_PLUS_BUDGET |                       0.000000 |                        0.000000 | PASS     |                            0 |                        0.000000 |

Reproducibility status: `PASS`; avoidable round trips are required to be zero for every candidate.

## O. PIT nominal-price limitation

`PRICE_LT_100_FILTER_STATUS = BLOCKED`; it was not applied or approximated.

## P. Final decision

`NoTradeStructure_v3 = NO_QUALIFIED_NO_TRADE_STRUCTURE`

## Q. Limitations

Static CSI300 universe; unresolved PIT nominal-price filter; fixed gap 10 only; fixed budget 2 only; current short-horizon frozen signal; five-year OOF sample; no adaptive, score-threshold, cadence, holding-period, or model changes.

## R. Next task

Close this search and separately preregister a slower-horizon alpha/label research program. Do not execute it here.
