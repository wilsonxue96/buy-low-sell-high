# Low-Frequency Deployment Qualification v2

TASK_STATUS = `COMPLETE`
DeploymentStructure_v2 = `NO_QUALIFIED_LOW_FREQUENCY_STRUCTURE`
LOW_FREQUENCY_TARGET_INCOMPATIBLE_WITH_CURRENT_SIGNAL_HORIZON = `TRUE`
promotion_recommendation = `Do not change production aliases; no cadence is promoted automatically.`

## A. Executive conclusion

No deployment-friendly cadence preserved the required economic retention.

## B. Frozen prediction audit

Prediction hash: `f7836e43274d7790f477cf39bd55d38802ad22e33e16a1a3c9cfd976c13daa54`; source: `experiment_store/training_window_concept_drift_v3_20260822_124946`; rows: `321904`; dates: `2021-01-04 00:00:00` to `2025-12-31 00:00:00`; RankIC: `0.04417811`; model training: `NO`.

## C. Exact strategy definitions

- R0: Weekly Tuesday S3, two 50% overlapping Top5 cohorts.
- R1: Every second Tuesday anchor, non-overlapping Top5.
- R2: Every fourth Tuesday anchor, non-overlapping Top5.
- R3: Every second Tuesday anchor, two 50% Top5 cohorts, each held four weeks.

## D. Main deployment comparison

| strategy_id                  |   average_orders_per_month |   median_orders_per_month |   months_le_4_orders |   average_unique_names_per_month |   average_notional_turnover_per_month |
|:-----------------------------|---------------------------:|--------------------------:|---------------------:|---------------------------------:|--------------------------------------:|
| R0_WEEKLY_S3                 |                  52.483333 |                 53.000000 |                    0 |                        23.616667 |                       59719536.341819 |
| R1_BIWEEKLY_TOP5             |                  19.366667 |                 18.500000 |                    0 |                        13.550000 |                       51520007.982522 |
| R2_FOUR_WEEK_TOP5            |                   9.800000 |                  9.000000 |                    1 |                         9.316667 |                       20377260.703235 |
| R3_BIWEEKLY_OVERLAPPING_TOP5 |                  27.650000 |                 26.500000 |                    0 |                        17.350000 |                       44126159.930984 |

## E. Main economic comparison

| strategy_id                  |   annualized_return_net |   annualized_return_gross |   net_sharpe |   gross_sharpe |   maximum_drawdown_net |   calmar_net |   annual_turnover |   cost_drag | deployment_fit   |
|:-----------------------------|------------------------:|--------------------------:|-------------:|---------------:|-----------------------:|-------------:|------------------:|------------:|:-----------------|
| R0_WEEKLY_S3                 |                0.294691 |                  0.341651 |     0.849368 |       1.155996 |              -0.400227 |     0.736310 |         45.443965 |    0.644820 | FAIL             |
| R1_BIWEEKLY_TOP5             |                0.313563 |                  0.352392 |     0.838825 |       1.112210 |              -0.527498 |     0.594434 |         43.467314 |    0.556196 | FAIL             |
| R2_FOUR_WEEK_TOP5            |                0.170167 |                  0.194393 |     0.420868 |       0.542539 |              -0.541469 |     0.314269 |         22.078494 |    0.219891 | FAIL             |
| R3_BIWEEKLY_OVERLAPPING_TOP5 |                0.421041 |                  0.446259 |     1.287772 |       1.484031 |              -0.414883 |     1.014841 |         23.842184 |    0.476311 | FAIL             |

## F. Economic-retention analysis

| strategy_id                  |   return_retention |   sharpe_retention |   drawdown_ratio |   turnover_ratio |   order_ratio | min_alpha_retention_gate   |
|:-----------------------------|-------------------:|-------------------:|-----------------:|-----------------:|--------------:|:---------------------------|
| R0_WEEKLY_S3                 |           1.000000 |           1.000000 |         1.000000 |         1.000000 |      1.000000 | True                       |
| R1_BIWEEKLY_TOP5             |           1.064038 |           0.987587 |         1.317996 |         0.956504 |      0.369006 | False                      |
| R2_FOUR_WEEK_TOP5            |           0.577440 |           0.495507 |         1.352904 |         0.485840 |      0.186726 | False                      |
| R3_BIWEEKLY_OVERLAPPING_TOP5 |           1.428753 |           1.516152 |         1.036620 |         0.524650 |      0.526834 | True                       |

## G. Year-level robustness

| strategy_id                  |   year |   net_return |    sharpe |   maximum_drawdown |   turnover |   orders_per_month |   unique_names_per_month |   annual_net_return_delta_vs_r0 |   annual_sharpe_delta_vs_r0 |
|:-----------------------------|-------:|-------------:|----------:|-------------------:|-----------:|-------------------:|-------------------------:|--------------------------------:|----------------------------:|
| R0_WEEKLY_S3                 |   2021 |     0.623777 |  1.993650 |          -0.218773 |  47.815584 |          54.166667 |                24.583333 |                        0.000000 |                    0.000000 |
| R0_WEEKLY_S3                 |   2022 |    -0.238100 | -0.835716 |          -0.359898 |  41.310836 |          50.250000 |                22.916667 |                        0.000000 |                    0.000000 |
| R0_WEEKLY_S3                 |   2023 |     0.137640 |  0.409435 |          -0.247157 |  41.202277 |          47.500000 |                20.083333 |                        0.000000 |                    0.000000 |
| R0_WEEKLY_S3                 |   2024 |     0.296499 |  0.813759 |          -0.222884 |  48.356182 |          54.250000 |                25.500000 |                        0.000000 |                    0.000000 |
| R0_WEEKLY_S3                 |   2025 |     0.996556 |  3.610820 |          -0.124150 |  48.534945 |          56.250000 |                25.000000 |                        0.000000 |                    0.000000 |
| R1_BIWEEKLY_TOP5             |   2021 |     0.583667 |  1.733158 |          -0.189015 |  44.143032 |          19.416667 |                13.500000 |                       -0.040110 |                   -0.260492 |
| R1_BIWEEKLY_TOP5             |   2022 |    -0.316468 | -0.994450 |          -0.426030 |  40.751828 |          18.750000 |                13.416667 |                       -0.078368 |                   -0.158733 |
| R1_BIWEEKLY_TOP5             |   2023 |     0.030126 |  0.004346 |          -0.212952 |  40.024356 |          18.333333 |                12.583333 |                       -0.107514 |                   -0.405089 |
| R1_BIWEEKLY_TOP5             |   2024 |     0.266157 |  0.727959 |          -0.208891 |  46.272043 |          20.333333 |                14.250000 |                       -0.030342 |                   -0.085799 |
| R1_BIWEEKLY_TOP5             |   2025 |     1.704984 |  5.449431 |          -0.081804 |  46.145311 |          20.000000 |                14.000000 |                        0.708428 |                    1.838611 |
| R2_FOUR_WEEK_TOP5            |   2021 |     0.429785 |  1.399030 |          -0.144976 |  22.645325 |           9.833333 |                 9.333333 |                       -0.193992 |                   -0.594620 |
| R2_FOUR_WEEK_TOP5            |   2022 |    -0.332494 | -1.018815 |          -0.423326 |  23.575642 |          10.333333 |                 9.833333 |                       -0.094394 |                   -0.183098 |
| R2_FOUR_WEEK_TOP5            |   2023 |     0.057561 |  0.097738 |          -0.241627 |  20.173586 |           9.166667 |                 9.166667 |                       -0.080079 |                   -0.311697 |
| R2_FOUR_WEEK_TOP5            |   2024 |    -0.030038 | -0.180881 |          -0.302000 |  23.847131 |          10.333333 |                 9.416667 |                       -0.326536 |                   -0.994639 |
| R2_FOUR_WEEK_TOP5            |   2025 |     1.317874 |  3.967731 |          -0.144771 |  20.150786 |           9.333333 |                 8.833333 |                        0.321318 |                    0.356912 |
| R3_BIWEEKLY_OVERLAPPING_TOP5 |   2021 |     1.116866 |  4.189915 |          -0.121240 |  25.114347 |          27.666667 |                17.750000 |                        0.493090 |                    2.196265 |
| R3_BIWEEKLY_OVERLAPPING_TOP5 |   2022 |    -0.148834 | -0.553487 |          -0.358913 |  23.308733 |          26.916667 |                16.666667 |                        0.089266 |                    0.282229 |
| R3_BIWEEKLY_OVERLAPPING_TOP5 |   2023 |     0.179055 |  0.554883 |          -0.254014 |  22.405743 |          25.166667 |                16.000000 |                        0.041415 |                    0.145448 |
| R3_BIWEEKLY_OVERLAPPING_TOP5 |   2024 |     0.287736 |  0.862369 |          -0.200743 |  25.411725 |          29.916667 |                18.500000 |                       -0.008763 |                    0.048611 |
| R3_BIWEEKLY_OVERLAPPING_TOP5 |   2025 |     1.074683 |  3.610821 |          -0.150515 |  22.970372 |          28.583333 |                17.833333 |                        0.078127 |                    0.000001 |

## H. Trading-activity analysis

Orders, unique instruments, rebalance cadence and notional turnover are separated.  Rebalance events are not counted as trades.

## I. Holding duration

See `holding_duration.csv`; R3 cohort duration is in `cohort_expiry_audit.csv`.

Concentration diagnostics:

| strategy_id                  |   average_holdings |   maximum_holdings |   effective_number_of_holdings |   average_max_single_name_weight |   average_top3_weight |   average_invested_ratio |   average_cash_ratio |
|:-----------------------------|-------------------:|-------------------:|-------------------------------:|---------------------------------:|----------------------:|-------------------------:|---------------------:|
| R0_WEEKLY_S3                 |           9.031353 |                 11 |                       8.889914 |                         0.163798 |              0.395775 |                 0.982226 |             0.017774 |
| R1_BIWEEKLY_TOP5             |           4.892739 |                  6 |                       5.203298 |                         0.213933 |              0.616954 |                 0.970077 |             0.029923 |
| R2_FOUR_WEEK_TOP5            |           4.900165 |                  5 |                       5.143382 |                         0.219989 |              0.623984 |                 0.975498 |             0.024502 |
| R3_BIWEEKLY_OVERLAPPING_TOP5 |           9.257426 |                 10 |                       9.215836 |                         0.152288 |              0.376793 |                 0.983310 |             0.016690 |

## J. Signal staleness / alpha retention

| strategy_id                  | age_bucket   |   mean_current_rank |   median_current_rank |   mean_score_percentile |   fraction_current_top5 |   fraction_current_top10 |   fraction_current_top20 |   fraction_below_top50 |   sample_count |
|:-----------------------------|:-------------|--------------------:|----------------------:|------------------------:|------------------------:|-------------------------:|-------------------------:|-----------------------:|---------------:|
| R0_WEEKLY_S3                 | 0-1_week     |           77.875506 |             48.000000 |                0.293333 |                0.117409 |                 0.205466 |                 0.330972 |               0.485830 |            988 |
| R0_WEEKLY_S3                 | 1-2_weeks    |           84.751096 |             51.000000 |                0.318979 |                0.107456 |                 0.180921 |                 0.292763 |               0.504386 |            912 |
| R0_WEEKLY_S3                 | 2-4_weeks    |           61.894198 |             30.000000 |                0.233662 |                0.197952 |                 0.300341 |                 0.423208 |               0.375427 |            293 |
| R0_WEEKLY_S3                 | >4_weeks     |           48.009259 |             19.000000 |                0.179894 |                0.305556 |                 0.407407 |                 0.509259 |               0.287037 |            108 |
| R1_BIWEEKLY_TOP5             | 0-1_week     |           76.415330 |             45.000000 |                0.288002 |                0.146168 |                 0.222816 |                 0.349376 |               0.468806 |            561 |
| R1_BIWEEKLY_TOP5             | 1-2_weeks    |           81.704331 |             50.000000 |                0.307125 |                0.109228 |                 0.190207 |                 0.303202 |               0.495292 |            531 |
| R1_BIWEEKLY_TOP5             | 2-4_weeks    |           56.155738 |             24.000000 |                0.211591 |                0.229508 |                 0.344262 |                 0.459016 |               0.327869 |            122 |
| R1_BIWEEKLY_TOP5             | >4_weeks     |           27.533333 |              6.000000 |                0.103239 |                0.500000 |                 0.566667 |                 0.733333 |               0.166667 |             30 |
| R2_FOUR_WEEK_TOP5            | 0-1_week     |           73.281588 |             36.000000 |                0.276108 |                0.184116 |                 0.270758 |                 0.393502 |               0.429603 |            277 |
| R2_FOUR_WEEK_TOP5            | 1-2_weeks    |           85.000000 |             54.000000 |                0.320135 |                0.101351 |                 0.192568 |                 0.283784 |               0.530405 |            296 |
| R2_FOUR_WEEK_TOP5            | 2-4_weeks    |           93.553471 |             68.000000 |                0.351738 |                0.099437 |                 0.151970 |                 0.232645 |               0.575985 |            533 |
| R2_FOUR_WEEK_TOP5            | >4_weeks     |           61.720280 |             21.000000 |                0.230295 |                0.244755 |                 0.342657 |                 0.496503 |               0.328671 |            143 |
| R3_BIWEEKLY_OVERLAPPING_TOP5 | 0-1_week     |           78.577068 |             49.000000 |                0.296295 |                0.133459 |                 0.208647 |                 0.332707 |               0.484962 |            532 |
| R3_BIWEEKLY_OVERLAPPING_TOP5 | 1-2_weeks    |           85.698682 |             54.000000 |                0.322439 |                0.096045 |                 0.173258 |                 0.278719 |               0.523540 |            531 |
| R3_BIWEEKLY_OVERLAPPING_TOP5 | 2-4_weeks    |           94.714876 |             66.000000 |                0.356472 |                0.088843 |                 0.145661 |                 0.239669 |               0.561983 |            968 |
| R3_BIWEEKLY_OVERLAPPING_TOP5 | >4_weeks     |           69.597561 |             31.000000 |                0.261593 |                0.182927 |                 0.277439 |                 0.405488 |               0.411585 |            328 |

| strategy_id                  | age_bucket   |   future_label_mean |   universe_label_mean |   excess_label |   entry_excess_label |   alpha_retention | denominator_positive   |
|:-----------------------------|:-------------|--------------------:|----------------------:|---------------:|---------------------:|------------------:|:-----------------------|
| R0_WEEKLY_S3                 | 0-1_week     |            0.007192 |              0.002611 |       0.004581 |             0.004581 |          1.000000 | True                   |
| R0_WEEKLY_S3                 | 1-2_weeks    |            0.007502 |              0.003046 |       0.004456 |             0.004581 |          0.972763 | True                   |
| R0_WEEKLY_S3                 | 2-4_weeks    |            0.006141 |              0.001290 |       0.004851 |             0.004581 |          1.059015 | True                   |
| R0_WEEKLY_S3                 | >4_weeks     |            0.007792 |              0.003586 |       0.004206 |             0.004581 |          0.918252 | True                   |
| R1_BIWEEKLY_TOP5             | 0-1_week     |            0.012431 |              0.005555 |       0.006876 |             0.006876 |          1.000000 | True                   |
| R1_BIWEEKLY_TOP5             | 1-2_weeks    |            0.004474 |             -0.000070 |       0.004544 |             0.006876 |          0.660843 | True                   |
| R1_BIWEEKLY_TOP5             | 2-4_weeks    |            0.001992 |              0.000452 |       0.001540 |             0.006876 |          0.224024 | True                   |
| R1_BIWEEKLY_TOP5             | >4_weeks     |            0.015246 |              0.003825 |       0.011421 |             0.006876 |          1.660990 | True                   |
| R2_FOUR_WEEK_TOP5            | 0-1_week     |            0.013655 |              0.008958 |       0.004697 |             0.004697 |          1.000000 | True                   |
| R2_FOUR_WEEK_TOP5            | 1-2_weeks    |            0.003516 |             -0.000996 |       0.004512 |             0.004697 |          0.960653 | True                   |
| R2_FOUR_WEEK_TOP5            | 2-4_weeks    |            0.007056 |              0.001373 |       0.005683 |             0.004697 |          1.209904 | True                   |
| R2_FOUR_WEEK_TOP5            | >4_weeks     |           -0.000897 |             -0.000051 |      -0.000846 |             0.004697 |         -0.180031 | True                   |
| R3_BIWEEKLY_OVERLAPPING_TOP5 | 0-1_week     |            0.011660 |              0.005602 |       0.006058 |             0.006058 |          1.000000 | True                   |
| R3_BIWEEKLY_OVERLAPPING_TOP5 | 1-2_weeks    |            0.002363 |             -0.001509 |       0.003871 |             0.006058 |          0.639063 | True                   |
| R3_BIWEEKLY_OVERLAPPING_TOP5 | 2-4_weeks    |            0.006702 |              0.002869 |       0.003833 |             0.006058 |          0.632775 | True                   |
| R3_BIWEEKLY_OVERLAPPING_TOP5 | >4_weeks     |            0.009662 |              0.004003 |       0.005658 |             0.006058 |          0.934026 | True                   |

## K. Turnover / costs

See `turnover_summary.csv`; notional turnover is distinct from order count.

## L. Cost stress

| strategy_id                  |   cost_multiplier |   annualized_net_return |   sharpe |   maximum_drawdown |   total_return |
|:-----------------------------|------------------:|------------------------:|---------:|-------------------:|---------------:|
| R0_WEEKLY_S3                 |          0.500000 |                0.318965 | 1.001780 |          -0.378034 |       2.778427 |
| R0_WEEKLY_S3                 |          1.000000 |                0.294691 | 0.849368 |          -0.400227 |       2.456017 |
| R0_WEEKLY_S3                 |          2.000000 |                0.240190 | 0.554434 |          -0.520272 |       1.811198 |
| R1_BIWEEKLY_TOP5             |          0.500000 |                0.333514 | 0.975215 |          -0.491268 |       2.982790 |
| R1_BIWEEKLY_TOP5             |          1.000000 |                0.313563 | 0.838825 |          -0.527498 |       2.704692 |
| R1_BIWEEKLY_TOP5             |          2.000000 |                0.269805 | 0.570947 |          -0.668543 |       2.148497 |
| R2_FOUR_WEEK_TOP5            |          0.500000 |                0.182516 | 0.481157 |          -0.499050 |       1.236602 |
| R2_FOUR_WEEK_TOP5            |          1.000000 |                0.170167 | 0.420868 |          -0.541469 |       1.126657 |
| R2_FOUR_WEEK_TOP5            |          2.000000 |                0.143868 | 0.304614 |          -0.630250 |       0.906766 |
| R3_BIWEEKLY_OVERLAPPING_TOP5 |          0.500000 |                0.433861 | 1.385810 |          -0.402651 |       4.642635 |
| R3_BIWEEKLY_OVERLAPPING_TOP5 |          1.000000 |                0.421041 | 1.287772 |          -0.414883 |       4.404479 |
| R3_BIWEEKLY_OVERLAPPING_TOP5 |          2.000000 |                0.393997 | 1.092903 |          -0.440493 |       3.928169 |

## M. Bootstrap

| candidate                    | baseline     |   block_size |   n_bootstraps |     seed |   mean_daily_delta |   ci_lower |   ci_upper |   probability_mean_gt_zero |   n_days |
|:-----------------------------|:-------------|-------------:|---------------:|---------:|-------------------:|-----------:|-----------:|---------------------------:|---------:|
| R1_BIWEEKLY_TOP5             | R0_WEEKLY_S3 |           20 |           2000 | 20260815 |           0.000091 |  -0.000551 |   0.000760 |                   0.593500 |     1212 |
| R2_FOUR_WEEK_TOP5            | R0_WEEKLY_S3 |           20 |           2000 | 20260815 |          -0.000373 |  -0.001144 |   0.000454 |                   0.186500 |     1212 |
| R3_BIWEEKLY_OVERLAPPING_TOP5 | R0_WEEKLY_S3 |           20 |           2000 | 20260815 |           0.000360 |  -0.000229 |   0.000983 |                   0.870500 |     1212 |

## N. Accounting / reproducibility

Reproducibility: `PASS`
R0 source reproduction: `PASS`

| strategy_id                  |   max_abs_nav_reconciliation_error |   mean_abs_nav_reconciliation_error | status   |
|:-----------------------------|-----------------------------------:|------------------------------------:|:---------|
| R0_WEEKLY_S3                 |                           0.000000 |                            0.000000 | PASS     |
| R1_BIWEEKLY_TOP5             |                           0.000000 |                            0.000000 | PASS     |
| R2_FOUR_WEEK_TOP5            |                           0.000000 |                            0.000000 | PASS     |
| R3_BIWEEKLY_OVERLAPPING_TOP5 |                           0.000000 |                            0.000000 | PASS     |

## O. Final deployment decision

DeploymentStructure_v2 = `NO_QUALIFIED_LOW_FREQUENCY_STRUCTURE`
LOW_FREQUENCY_TARGET_INCOMPATIBLE_WITH_CURRENT_SIGNAL_HORIZON = `TRUE`

## P. Limitations

Static CSI300 universe, PIT nominal-price filter remains BLOCKED, fixed Tuesday anchor, exactly four preregistered cadences, short-horizon frozen predictions, five-year OOF sample, and no event-trigger/no-trade-zone logic tested.

## Q. Next task

Recommend one event-trigger / no-trade-zone research task using the frozen economic champion.  Do not execute it in this run.
