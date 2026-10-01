# Strategy Confirmation v1 — S0 vs S3 Audit

TASK_STATUS = `COMPLETE`
StrategyConfirmation_v1 = `INCONCLUSIVE`
promotion_recommendation = Do not change production aliases; confirmation outcome requires governance review.

## A. Executive conclusion

All HARD gates pass, but bootstrap certainty, single-year concentration, and operational low-frequency fit are materially contradictory.

## B. Previous decision audit

PREVIOUS_DRAWDOWN_GATE_BUG = `FALSE`
PREVIOUS_DECISION_AUDIT = `INCONSISTENT`

The correct drawdown rule uses loss magnitudes.  The recorded prior S3 G3 result was true; the inconsistency was that the prior prose said S3 failed G1-G3 while its own gate record shows S3 passed those gates and failed the concentration gate.

## C. Frozen prediction audit

- Prediction hash: `f7836e43274d7790f477cf39bd55d38802ad22e33e16a1a3c9cfd976c13daa54`
- Source prediction run: `experiment_store/training_window_concept_drift_v3_20260822_124946`
- Rows: `321904`; dates: `2021-01-04 00:00:00` to `2025-12-31 00:00:00`
- OOF RankIC: `0.04417811`; approved `0.04380492`
- Seeds: `[17, 42, 2026]`; aggregation: `arithmetic_mean_across_seeds`
- Model training invoked: `NO`

## D. Reproduction results

Reproduction status: `PASS`.  Both candidates use the same prediction hash, daily dates, daily NAV/returns, trade totals, calendar, tradability, execution and cost configuration.

| strategy_id         |   annualized_return_net |   net_sharpe |   maximum_drawdown_net |   annual_turnover |   cost_drag |   total_estimated_cost |   total_traded_notional |
|:--------------------|------------------------:|-------------:|-----------------------:|------------------:|------------:|-----------------------:|------------------------:|
| S0_WEEKLY_TOP5      |                0.161012 |     0.382553 |              -0.555086 |         82.597533 |    1.017309 |        10173088.534239 |       5651646595.581222 |
| S3_OVERLAPPING_TOP5 |                0.294691 |     0.849368 |              -0.400227 |         45.443965 |    0.644820 |         6448197.213051 |       3583172180.509138 |

## E. Accounting reconciliation

| strategy_id         |   max_abs_nav_reconciliation_error |   mean_abs_nav_reconciliation_error |   max_abs_position_value_error |   max_abs_cash_equity_error |   max_abs_cost_cumulative_error |   max_abs_gross_net_error |   max_abs_return_reconciliation_error | status   |
|:--------------------|-----------------------------------:|------------------------------------:|-------------------------------:|----------------------------:|--------------------------------:|--------------------------:|--------------------------------------:|:---------|
| S0_WEEKLY_TOP5      |                           0.000000 |                            0.000000 |                       0.000000 |                    0.000000 |                        0.000000 |                  0.000000 |                              0.000000 | PASS     |
| S3_OVERLAPPING_TOP5 |                           0.000000 |                            0.000000 |                       0.000000 |                    0.000000 |                        0.000000 |                  0.000000 |                              0.000000 | PASS     |

S0_NAV_RECONCILIATION = `PASS`
S3_NAV_RECONCILIATION = `PASS`

## F. S3 cohort/netting audit

S3_DUPLICATE_WEIGHT_NETTING = `PASS`
S3_COHORT_EXPIRY_NETTING = `PASS`
S3_AVOIDABLE_ROUND_TRIPS = `0`

Twenty deterministic random rebalance dates plus all duplicate-overlap dates are saved in `cohort_reconciliation.csv`.  Cohort expiry audits are saved in `cohort_expiry_audit.csv`.

## G. Main economic comparison

| strategy_id         |   annualized_return_net |   annualized_return_gross |   annualized_volatility_net |   annualized_volatility_gross |   net_sharpe |   gross_sharpe |   maximum_drawdown_net |   maximum_drawdown_gross |   calmar_net |   total_return_net |   total_return_gross |   annual_turnover |   average_one_way_turnover_per_rebalance |   total_estimated_cost |   total_traded_notional |   average_traded_notional_per_rebalance |   cost_drag |   average_holdings |   maximum_holdings |   average_invested_ratio |   minimum_invested_ratio |   average_cash_ratio |   buy_order_count |   sell_order_count |
|:--------------------|------------------------:|--------------------------:|----------------------------:|------------------------------:|-------------:|---------------:|-----------------------:|-------------------------:|-------------:|-------------------:|---------------------:|------------------:|-----------------------------------------:|-----------------------:|------------------------:|----------------------------------------:|------------:|-------------------:|-------------------:|-------------------------:|-------------------------:|---------------------:|------------------:|-------------------:|
| S0_WEEKLY_TOP5      |                0.161012 |                  0.262739 |                    0.342467 |                      0.263102 |     0.382553 |       0.884597 |              -0.555086 |                -0.326876 |     0.290066 |           1.047947 |             2.065256 |         82.597533 |                                 1.613233 |        10173088.534239 |       5651646595.581222 |                         22076744.513989 |    1.017309 |           4.894389 |                  6 |                 0.972369 |                 0.000000 |             0.027631 |              1183 |               1076 |
| S3_OVERLAPPING_TOP5 |                0.294691 |                  0.341651 |                    0.311633 |                      0.269595 |     0.849368 |       1.155996 |              -0.400227 |                -0.357180 |     0.736310 |           2.456017 |             3.100837 |         45.443965 |                                 0.887577 |         6448197.213051 |       3583172180.509138 |                         13996766.330114 |    0.644820 |           9.031353 |                 11 |                 0.982226 |                 0.000000 |             0.017774 |              1626 |               1523 |

## H. Explicit promotion gate matrix

| gate_id   | type     | rule                                                        | observed                                                              | result   | notes                                                                     |
|:----------|:---------|:------------------------------------------------------------|:----------------------------------------------------------------------|:---------|:--------------------------------------------------------------------------|
| G1        | HARD     | C1 Net Sharpe > C0 Net Sharpe                               | 0.849368 > 0.382553                                                   | True     | delta=0.466816; relative=122.03%                                          |
| G2        | HARD     | C1 >= C0 in at least 3/5 years                              | 4/5 years; min delta=-0.239566; max delta=0.436746                    | True     | mean=0.119255; median=0.065463                                            |
| G3        | HARD     | abs(C1 max DD) <= abs(C0 max DD) + 0.02                     | 0.400227 <= 0.575086                                                  | True     | magnitude improvement=0.154859                                            |
| G4        | ADVISORY | turnover_ratio C1/C0 < 0.80                                 | 0.550185                                                              | True     | C0=82.5975; C1=45.4440                                                    |
| G5        | ADVISORY | cost_drag_ratio C1/C0 < 1.0                                 | 0.633849                                                              | True     | C0=1.017309; C1=0.644820                                                  |
| G6        | ADVISORY | max positive-year contribution <= 50%                       | 52.252235%; dominant_year=2025                                        | False    | <=50 PASS; 50-70 CAUTION; >70 FAIL/HIGH_CONCENTRATION                     |
| G7        | HARD     | reproduction and NAV/accounting reconciliation pass         | reproduction=PASS; accounting=PASS,PASS; expiry=PASS; duplicate=True  | True     | trade, holdings, daily returns, NAV and duplicate weights are reconciled  |
| G8        | ADVISORY | bootstrap CI lower > 0                                      | CI=[-0.00016675, 0.00089706], P(mean>0)=0.9225                        | False    | paired 20-day block bootstrap; not converted to HARD                      |
| G9        | ADVISORY | actual trading activity fits approximately 2-4 trades/month | orders/month C0=37.65; C1=52.48                                       | False    | rebalance events are not counted as trades                                |
| H1        | HARD     | same frozen prediction artifact                             | same_hash=True                                                        | True     | same prediction hash for C0 and C1                                        |
| H2        | HARD     | exact S3 definition reproduced                              | two cohorts; 50% current + 50% previous; duplicate weights aggregated | True     | no cohort-count or weighting search                                       |
| H3        | HARD     | accounting reconciliation passes                            | PASS,PASS                                                             | True     | max NAV reconciliation error is reported in accounting_reconciliation.csv |
| H4        | HARD     | duplicate/expiry netting passes                             | duplicate=True; expiry=PASS; avoidable_round_trips=0                  | True     | no artificial expiry round trips                                          |
| H5        | HARD     | no execution/tradability inconsistency                      | PASS,PASS                                                             | True     | constraints are separately reported; executed trades have EXECUTED status |
| H6        | HARD     | Net Sharpe > S0                                             | 0.849368 > 0.382553                                                   | True     | duplicate explicit HARD-gate statement                                    |
| H7        | HARD     | at least 3/5 annual net returns >= S0                       | 4/5                                                                   | True     | duplicate explicit HARD-gate statement                                    |
| H8        | HARD     | drawdown magnitude gate passes                              | 0.400227 <= 0.575086                                                  | True     | signed drawdown values compared by absolute magnitude                     |

## I. Year robustness / contribution concentration

The C1-C0 yearly net-return deltas are `{'2021': -0.23956561091969086, '2022': 0.01778790616496806, '2023': 0.31584524806329883, '2024': 0.06546279933909993, '2025': 0.4367462045781063}`. Positive-year count is `4/5`; maximum positive-year contribution share is `52.252235%` in `2025`.

## J. Ex-2025 / ex-best-year diagnostics

| sample                   | strategy_id         |   annualized_net_return |   sharpe |   maximum_drawdown |   mean_daily_return_delta |   excluded_best_year |
|:-------------------------|:--------------------|------------------------:|---------:|-------------------:|--------------------------:|---------------------:|
| full_2021_2025           | S0_WEEKLY_TOP5      |                0.161012 | 0.382553 |          -0.555086 |                  0.000000 |                 2025 |
| full_2021_2025           | S3_OVERLAPPING_TOP5 |                0.294691 | 0.849368 |          -0.400227 |                  0.000393 |                 2025 |
| excluding_2025           | S0_WEEKLY_TOP5      |                0.080934 | 0.144324 |          -0.555086 |                  0.000000 |                 2025 |
| excluding_2025           | S3_OVERLAPPING_TOP5 |                0.160832 | 0.410896 |          -0.400227 |                  0.000237 |                 2025 |
| excluding_best_year_2025 | S0_WEEKLY_TOP5      |                0.080934 | 0.144324 |          -0.555086 |                  0.000000 |                 2025 |
| excluding_best_year_2025 | S3_OVERLAPPING_TOP5 |                0.160832 | 0.410896 |          -0.400227 |                  0.000237 |                 2025 |

Fixed rolling subperiod results:

| strategy_id         | period    |   annualized_net_return |   net_sharpe |   maximum_drawdown |   turnover |
|:--------------------|:----------|------------------------:|-------------:|-------------------:|-----------:|
| S0_WEEKLY_TOP5      | 2021-2022 |                0.160450 |     0.367008 |          -0.396698 | 166.980057 |
| S0_WEEKLY_TOP5      | 2022-2023 |               -0.216155 |    -0.722862 |          -0.434575 | 155.431644 |
| S0_WEEKLY_TOP5      | 2023-2024 |               -0.005527 |    -0.101314 |          -0.447817 | 158.080534 |
| S0_WEEKLY_TOP5      | 2024-2025 |                0.384433 |     1.054331 |          -0.243440 | 172.101811 |
| S3_OVERLAPPING_TOP5 | 2021-2022 |                0.097397 |     0.207831 |          -0.400227 |  89.126420 |
| S3_OVERLAPPING_TOP5 | 2022-2023 |               -0.060234 |    -0.295306 |          -0.359898 |  82.513113 |
| S3_OVERLAPPING_TOP5 | 2023-2024 |                0.212755 |     0.584438 |          -0.263115 |  89.558459 |
| S3_OVERLAPPING_TOP5 | 2024-2025 |                0.619178 |     1.871549 |          -0.222884 |  96.891127 |

## K. Economic bootstrap

| candidate           | baseline       |   block_size |   n_bootstraps |     seed |   mean_daily_net_return_delta |   ci_lower |   ci_upper |   bootstrap_probability_mean_gt_zero |   n_days |
|:--------------------|:---------------|-------------:|---------------:|---------:|------------------------------:|-----------:|-----------:|-------------------------------------:|---------:|
| S3_OVERLAPPING_TOP5 | S0_WEEKLY_TOP5 |           20 |           2000 | 20260815 |                      0.000393 |  -0.000167 |   0.000897 |                             0.922500 |     1212 |

## L. Turnover / cost attribution

| period   |   net_return_delta_c1_minus_c0 |   gross_return_delta_c1_minus_c0 |   cost_drag_delta_c1_minus_c0 |   gross_portfolio_construction_effect |   transaction_cost_reduction_effect |   net_delta_reconciliation_error |   turnover_delta_c1_minus_c0 |
|:---------|-------------------------------:|---------------------------------:|------------------------------:|--------------------------------------:|------------------------------------:|---------------------------------:|-----------------------------:|
| FULL     |                       1.408071 |                         1.035581 |                     -0.372489 |                              1.035581 |                            0.372489 |                         0.000000 |                   -37.153569 |
| 2021     |                      -0.239566 |                        -0.324253 |                     -0.084687 |                             -0.324253 |                            0.084687 |                        -0.000000 |                   -37.638628 |
| 2022     |                       0.017788 |                        -0.037125 |                     -0.054913 |                             -0.037125 |                            0.054913 |                        -0.000000 |                   -40.215009 |
| 2023     |                       0.315845 |                         0.269063 |                     -0.046782 |                              0.269063 |                            0.046782 |                        -0.000000 |                   -32.703522 |
| 2024     |                       0.065463 |                        -0.000796 |                     -0.066259 |                             -0.000796 |                            0.066259 |                         0.000000 |                   -35.818553 |
| 2025     |                       0.436746 |                         0.355282 |                     -0.081464 |                              0.355282 |                            0.081464 |                         0.000000 |                   -39.392132 |

## M. Real monthly trading activity

Rebalance events are not counted as trades.  Orders, unique traded names, notional and monthly distributions are in `monthly_trading_activity.csv` and `monthly_unique_names_traded.csv`.

| strategy_id         |   average_orders_per_month |   median_orders_per_month |   average_unique_names_traded_per_month |   median_unique_names_traded_per_month |   average_notional_turnover_per_month |   average_portfolio_names_changed_per_month |   average_full_exit_entry_events_per_month |   months_orders_0_2 |   months_orders_3_4 |   months_orders_5_8 |   months_orders_9_12 |   months_orders_gt12 |   months_unique_0_2 |   months_unique_3_4 |   months_unique_5_8 |   months_unique_gt8 |
|:--------------------|---------------------------:|--------------------------:|----------------------------------------:|---------------------------------------:|--------------------------------------:|--------------------------------------------:|-------------------------------------------:|--------------------:|--------------------:|--------------------:|---------------------:|---------------------:|--------------------:|--------------------:|--------------------:|--------------------:|
| S0_WEEKLY_TOP5      |                  37.650000 |                 37.000000 |                               20.166667 |                              20.500000 |                       94194109.926354 |                                   20.166667 |                                   4.250000 |                   0 |                   0 |                   0 |                    0 |                   60 |                   0 |                   0 |                   0 |                  60 |
| S3_OVERLAPPING_TOP5 |                  52.483333 |                 53.000000 |                               23.616667 |                              25.000000 |                       59719536.341819 |                                   23.616667 |                                   4.250000 |                   0 |                   0 |                   0 |                    0 |                   60 |                   0 |                   0 |                   0 |                  60 |

## N. Signal dilution / cohort-age alpha retention

| strategy_id         |   cohort_age |   mean_current_rank |   median_current_rank |   mean_score_percentile |   fraction_current_top5 |   fraction_current_top10 |   fraction_current_top20 |   fraction_below_top50 |   future_label_mean |   universe_label_mean |
|:--------------------|-------------:|--------------------:|----------------------:|------------------------:|------------------------:|-------------------------:|-------------------------:|-----------------------:|--------------------:|----------------------:|
| S3_OVERLAPPING_TOP5 |            0 |            3.000000 |              3.000000 |                0.011307 |                1.000000 |                 1.000000 |                 1.000000 |               0.000000 |            0.013231 |              0.002586 |
| S3_OVERLAPPING_TOP5 |            1 |           69.773725 |             34.000000 |                0.263072 |                0.169608 |                 0.262941 |                 0.398039 |               0.421373 |            0.008590 |              0.002484 |

| strategy_id         |   cohort_age |   cohort_future_label_mean |   universe_future_label_mean |   new_cohort_future_label_mean |   aged_alpha_retention | denominator_positive   |
|:--------------------|-------------:|---------------------------:|-----------------------------:|-------------------------------:|-----------------------:|:-----------------------|
| S3_OVERLAPPING_TOP5 |            0 |                   0.013231 |                     0.002586 |                       0.013231 |               1.000000 | True                   |
| S3_OVERLAPPING_TOP5 |            1 |                   0.008590 |                     0.002484 |                       0.013231 |               0.568230 | True                   |

## O. Cost stress

| strategy_id         |   cost_multiplier |   total_return |   annualized_return |    sharpe |   maximum_drawdown |   cost_drag |
|:--------------------|------------------:|---------------:|--------------------:|----------:|-------------------:|------------:|
| S0_WEEKLY_TOP5      |          0.500000 |       1.556601 |            0.215911 |  0.630787 |          -0.427667 |    0.508654 |
| S0_WEEKLY_TOP5      |          1.000000 |       1.047947 |            0.161012 |  0.382553 |          -0.555086 |    1.017309 |
| S0_WEEKLY_TOP5      |          2.000000 |       0.030638 |            0.006305 | -0.038600 |          -0.854779 |    2.034618 |
| S3_OVERLAPPING_TOP5 |          0.500000 |       2.778427 |            0.318965 |  1.001780 |          -0.378034 |    0.322410 |
| S3_OVERLAPPING_TOP5 |          1.000000 |       2.456017 |            0.294691 |  0.849368 |          -0.400227 |    0.644820 |
| S3_OVERLAPPING_TOP5 |          2.000000 |       1.811198 |            0.240190 |  0.554434 |          -0.520272 |    1.289639 |

## P. Tradability / PIT-price limitation

| strategy_id         |   unfilled_buy_count |   unfilled_sell_count |   partial_fill_count |   suspension_blocked_orders |   limit_up_blocked_buys |   limit_down_blocked_sells |   other_constraint_count | all_ledger_trades_executed   | status   |
|:--------------------|---------------------:|----------------------:|---------------------:|----------------------------:|------------------------:|---------------------------:|-------------------------:|:-----------------------------|:---------|
| S0_WEEKLY_TOP5      |                    5 |                     3 |                    0 |                           0 |                       0 |                          0 |                        8 | True                         | PASS     |
| S3_OVERLAPPING_TOP5 |                   32 |                     9 |                    0 |                           0 |                       0 |                          0 |                       42 | True                         | PASS     |

PRICE_LT_100_FILTER_STATUS = `BLOCKED`

## Q. Final decision

StrategyConfirmation_v1 = `INCONCLUSIVE`
promotion_recommendation = `Do not promote S3 or change production aliases; resolve the confirmation uncertainty and rerun this exact task.`
No production/default alias was changed.

## R. Next task

`fix the identified gate/operational confirmation uncertainty and rerun this exact confirmation task`; do not execute it in this run.
