# Strategy Research v1 — Frozen-Prediction Structure Selection

run: `frozen_prediction_strategy_v1_20260822_134421`
TASK_STATUS = `COMPLETE`
StrategyStructure_v1 = `S3_OVERLAPPING_TOP5`
promotion_recommendation = Do not auto-promote; freeze `S3_OVERLAPPING_TOP5` only after governance review.
FactorLibrary_v2: `Alpha158 + AMIHUD20 + IVOL20`
ModelFamily: `LightGBM Regression`
ModelCapacity: `max_depth=6 / num_leaves=31`
TrainingWindow: `EXPANDING`

## Executive conclusion

A challenger passed all preregistered economic gates and had the strongest net risk-adjusted result among qualifiers.
The formal reference is S0 Weekly Top5. Net Sharpe: S0=0.3826, S1=0.3083, S2=0.3692, S3=0.8494.

## Frozen prediction audit

{
  "source_run": "experiment_store/training_window_concept_drift_v3_20260822_124946",
  "source_file": "experiment_store/training_window_concept_drift_v3_20260822_124946/prediction_artifacts/W0_EXPANDING.csv.gz",
  "source_file_sha256": "f918857c6856dd6d0235c1a78f9a066d04d0eed6c1df3ab1c07890c19b7904f2",
  "prediction_hash": "f7836e43274d7790f477cf39bd55d38802ad22e33e16a1a3c9cfd976c13daa54",
  "row_count": 321904,
  "date_start": "2021-01-04T00:00:00",
  "date_end": "2025-12-31T00:00:00",
  "date_count": 1212,
  "instrument_count": 273,
  "coverage": 1.0,
  "source_seeds": [
    17,
    42,
    2026
  ],
  "aggregation_method": "arithmetic_mean_across_seeds",
  "aggregate_oof_rank_ic": 0.04417810965004695,
  "approved_oof_rank_ic": 0.0438049192079533,
  "rank_ic_difference": 0.0003731904420936488
}
Reproducibility: `PASS`.

## Exact strategy definitions

- S0: Tuesday-anchor weekly Top5, equal weight, hold until next anchor.
- S1: identical to S0 with Top10.
- S2: Top5 entry; retain existing holdings through rank 10; fill vacancies by highest-ranked non-held names.
- S3: two overlapping Top5 cohorts, 50% current and 50% previous after warm-up; duplicate names aggregate weights.

## Main economic comparison

| strategy_id         |   annualized_return_net |   net_sharpe |   maximum_drawdown_net |   calmar_net |   annual_turnover |   cost_drag |   average_holdings |   average_holding_days | decision           |
|:--------------------|------------------------:|-------------:|-----------------------:|-------------:|------------------:|------------:|-------------------:|-----------------------:|:-------------------|
| S0_WEEKLY_TOP5      |                0.161012 |     0.382553 |              -0.555086 |     0.290066 |       3.04207e-05 |    1.01731  |            4.89439 |                5.72035 | REFERENCE          |
| S1_WEEKLY_TOP10     |                0.121121 |     0.30826  |              -0.479858 |     0.25241  |       3.29107e-05 |    0.846913 |            9.85066 |                6.09444 | RESEARCH_CANDIDATE |
| S2_BUFFERED_TOP5    |                0.156365 |     0.369229 |              -0.577129 |     0.270936 |       2.58901e-05 |    0.931655 |            4.89934 |                6.51811 | RESEARCH_CANDIDATE |
| S3_OVERLAPPING_TOP5 |                0.294691 |     0.849368 |              -0.400227 |     0.73631  |       1.46113e-05 |    0.64482  |            9.03135 |               11.3195  | RESEARCH_CANDIDATE |

## Year-level results

| strategy_id         | metric           |      2021 |       2022 |       2023 |       2024 |       2025 |
|:--------------------|:-----------------|----------:|-----------:|-----------:|-----------:|-----------:|
| S0_WEEKLY_TOP5      | cost_drag        |  0.19568  |  0.128894  |  0.13671   |  0.0282621 | -0.0765568 |
| S0_WEEKLY_TOP5      | maximum_drawdown | -0.230234 | -0.373944  | -0.323755  | -0.24292   | -0.113855  |
| S0_WEEKLY_TOP5      | net_return       |  0.863342 | -0.255888  | -0.178205  |  0.231036  |  0.55981   |
| S0_WEEKLY_TOP5      | sharpe           |  2.4904   | -0.836355  | -0.653739  |  0.569457  |  1.86956   |
| S0_WEEKLY_TOP5      | turnover         | 85.4542   | 81.5258    | 73.9058    | 84.1747    | 87.9271    |
| S1_WEEKLY_TOP10     | cost_drag        |  0.174776 |  0.127654  |  0.104405  |  0.0620845 | -0.068787  |
| S1_WEEKLY_TOP10     | maximum_drawdown | -0.248652 | -0.354911  | -0.24623   | -0.226545  | -0.121805  |
| S1_WEEKLY_TOP10     | net_return       |  0.521022 | -0.2738    | -0.0389439 |  0.139312  |  0.528358  |
| S1_WEEKLY_TOP10     | sharpe           |  1.67322  | -1.01526   | -0.269303  |  0.349588  |  2.01922   |
| S1_WEEKLY_TOP10     | turnover         | 83.0444   | 75.6051    | 68.6332    | 81.3978    | 83.1227    |
| S2_BUFFERED_TOP5    | cost_drag        |  0.196086 |  0.119789  |  0.113577  |  0.0583919 | -0.087526  |
| S2_BUFFERED_TOP5    | maximum_drawdown | -0.212606 | -0.340285  | -0.287725  | -0.254572  | -0.10895   |
| S2_BUFFERED_TOP5    | net_return       |  1.03834  | -0.300904  | -0.155649  |  0.120446  |  0.570699  |
| S2_BUFFERED_TOP5    | sharpe           |  2.93548  | -0.975801  | -0.579935  |  0.262377  |  1.93939   |
| S2_BUFFERED_TOP5    | turnover         | 80.2034   | 69.9636    | 60.2782    | 77.0826    | 76.9199    |
| S3_OVERLAPPING_TOP5 | cost_drag        |  0.110993 |  0.0718431 |  0.046778  |  0.026267  | -0.103345  |
| S3_OVERLAPPING_TOP5 | maximum_drawdown | -0.218773 | -0.359898  | -0.247157  | -0.222884  | -0.12415   |
| S3_OVERLAPPING_TOP5 | net_return       |  0.623777 | -0.2381    |  0.13764   |  0.296499  |  0.996556  |
| S3_OVERLAPPING_TOP5 | sharpe           |  1.99365  | -0.835716  |  0.409435  |  0.813759  |  3.61082   |
| S3_OVERLAPPING_TOP5 | turnover         | 47.8156   | 41.3108    | 41.2023    | 48.3562    | 48.5349    |

## Turnover and costs

| strategy_id         |   average_one_way_turnover_per_rebalance |   annual_turnover |   rebalance_event_count |   portfolio_change_event_count |   buy_order_count |   sell_order_count |   average_names_changed_per_rebalance |   median_names_changed_per_rebalance |   total_estimated_cost |   cost_drag_total_return |
|:--------------------|-----------------------------------------:|------------------:|------------------------:|-------------------------------:|------------------:|-------------------:|--------------------------------------:|-------------------------------------:|-----------------------:|-------------------------:|
| S0_WEEKLY_TOP5      |                              1.22715e-07 |       3.04207e-05 |                     256 |                            256 |              1183 |               1076 |                               8.23438 |                                    8 |            1.01731e+07 |                 1.01731  |
| S1_WEEKLY_TOP10     |                              1.30809e-07 |       3.29107e-05 |                     256 |                            256 |              2332 |               2067 |                              15.4766  |                                   16 |            8.46913e+06 |                 0.846913 |
| S2_BUFFERED_TOP5    |                              1.04656e-07 |       2.58901e-05 |                     256 |                            256 |              1139 |                977 |                               7.24219 |                                    8 |            9.31655e+06 |                 0.931655 |
| S3_OVERLAPPING_TOP5 |                              6.13736e-08 |       1.46113e-05 |                     256 |                            256 |              1626 |               1523 |                               7.68359 |                                    8 |            6.4482e+06  |                 0.64482  |

Gross-to-net efficiency: S0 cost drag=101.7309%; S1=84.6913%; S2=93.1655%; S3=64.4820%. The selected structure is evaluated on net risk-adjusted return, not gross return alone.

## Holding duration and monthly activity

| strategy_id         |   average_holding_days |   median_holding_days |   holding_days_p25 |   holding_days_p75 |   episode_count |
|:--------------------|-----------------------:|----------------------:|-------------------:|-------------------:|----------------:|
| S0_WEEKLY_TOP5      |                5.72035 |                     5 |                  5 |                  5 |            1037 |
| S1_WEEKLY_TOP10     |                6.09444 |                     5 |                  5 |                  5 |            1959 |
| S2_BUFFERED_TOP5    |                6.51811 |                     5 |                  5 |                  5 |             911 |
| S3_OVERLAPPING_TOP5 |               11.3195  |                    10 |                 10 |                 10 |             967 |

| strategy_id         |   average_change_events_per_month |   median_change_events_per_month |   months_with_0_changes |   months_with_1_2_changes |   months_with_3_4_changes |   months_with_gt4_changes |
|:--------------------|----------------------------------:|---------------------------------:|------------------------:|--------------------------:|--------------------------:|--------------------------:|
| S0_WEEKLY_TOP5      |                           4.26667 |                                4 |                       0 |                         0 |                        41 |                        19 |
| S1_WEEKLY_TOP10     |                           4.26667 |                                4 |                       0 |                         0 |                        41 |                        19 |
| S2_BUFFERED_TOP5    |                           4.26667 |                                4 |                       0 |                         0 |                        41 |                        19 |
| S3_OVERLAPPING_TOP5 |                           4.26667 |                                4 |                       0 |                         0 |                        41 |                        19 |

## Concentration

| strategy_id         |   average_holdings |   maximum_holdings |   effective_number_of_holdings |   average_max_single_name_weight |   average_top3_portfolio_weight |   average_invested_ratio |   minimum_invested_ratio |
|:--------------------|-------------------:|-------------------:|-------------------------------:|---------------------------------:|--------------------------------:|-------------------------:|-------------------------:|
| S0_WEEKLY_TOP5      |            4.89439 |                  6 |                        5.18621 |                         0.2105   |                        0.612667 |                 0.972369 |                        0 |
| S1_WEEKLY_TOP10     |            9.85066 |                 11 |                       10.2141  |                         0.107335 |                        0.313436 |                 0.980513 |                        0 |
| S2_BUFFERED_TOP5    |            4.89934 |                  6 |                        5.18486 |                         0.210398 |                        0.612371 |                 0.972989 |                        0 |
| S3_OVERLAPPING_TOP5 |            9.03135 |                 11 |                        8.88991 |                         0.163798 |                        0.395775 |                 0.982226 |                        0 |

## Drawdowns

| strategy_id         | record_type   | start               | trough              | recovery            |   duration_days |   drawdown |   rank |
|:--------------------|:--------------|:--------------------|:--------------------|:--------------------|----------------:|-----------:|-------:|
| S0_WEEKLY_TOP5      | drawdown      | 2022-01-04 00:00:00 | 2024-02-05 00:00:00 | 2025-09-12 00:00:00 |            1347 | -0.555086  |      1 |
| S0_WEEKLY_TOP5      | drawdown      | 2021-01-26 00:00:00 | 2021-03-24 00:00:00 | 2021-05-14 00:00:00 |             108 | -0.230234  |      2 |
| S0_WEEKLY_TOP5      | drawdown      | 2021-07-16 00:00:00 | 2021-09-27 00:00:00 | 2021-11-29 00:00:00 |             136 | -0.199044  |      3 |
| S0_WEEKLY_TOP5      | drawdown      | 2025-11-11 00:00:00 | 2025-11-21 00:00:00 | 2025-12-02 00:00:00 |              21 | -0.0997514 |      4 |
| S0_WEEKLY_TOP5      | drawdown      | 2025-09-18 00:00:00 | 2025-10-17 00:00:00 | 2025-10-21 00:00:00 |              33 | -0.0673872 |      5 |
| S1_WEEKLY_TOP10     | drawdown      | 2022-01-04 00:00:00 | 2024-02-05 00:00:00 | 2025-08-26 00:00:00 |            1330 | -0.479858  |      1 |
| S1_WEEKLY_TOP10     | drawdown      | 2021-01-26 00:00:00 | 2021-03-24 00:00:00 | 2021-06-18 00:00:00 |             143 | -0.248652  |      2 |
| S1_WEEKLY_TOP10     | drawdown      | 2021-08-26 00:00:00 | 2021-10-12 00:00:00 | 2021-12-08 00:00:00 |             104 | -0.163436  |      3 |
| S1_WEEKLY_TOP10     | drawdown      | 2021-07-16 00:00:00 | 2021-07-30 00:00:00 | 2021-08-25 00:00:00 |              40 | -0.0958353 |      4 |
| S1_WEEKLY_TOP10     | drawdown      | 2025-11-11 00:00:00 | 2025-11-21 00:00:00 | 2025-12-26 00:00:00 |              45 | -0.0777973 |      5 |
| S2_BUFFERED_TOP5    | drawdown      | 2022-01-04 00:00:00 | 2024-02-05 00:00:00 | 2025-11-06 00:00:00 |            1402 | -0.577129  |      1 |
| S2_BUFFERED_TOP5    | drawdown      | 2021-01-26 00:00:00 | 2021-03-24 00:00:00 | 2021-04-28 00:00:00 |              92 | -0.212606  |      2 |
| S2_BUFFERED_TOP5    | drawdown      | 2021-07-26 00:00:00 | 2021-09-27 00:00:00 | 2021-11-29 00:00:00 |             126 | -0.205435  |      3 |
| S2_BUFFERED_TOP5    | drawdown      | 2025-11-11 00:00:00 | 2025-11-21 00:00:00 | NaT                 |              50 | -0.0997601 |      4 |
| S2_BUFFERED_TOP5    | drawdown      | 2021-05-19 00:00:00 | 2021-06-09 00:00:00 | 2021-06-18 00:00:00 |              30 | -0.0582334 |      5 |
| S3_OVERLAPPING_TOP5 | drawdown      | 2021-12-24 00:00:00 | 2022-04-26 00:00:00 | 2024-09-30 00:00:00 |            1011 | -0.400227  |      1 |
| S3_OVERLAPPING_TOP5 | drawdown      | 2021-01-26 00:00:00 | 2021-03-24 00:00:00 | 2021-05-17 00:00:00 |             111 | -0.218773  |      2 |
| S3_OVERLAPPING_TOP5 | drawdown      | 2024-10-09 00:00:00 | 2025-02-05 00:00:00 | 2025-05-08 00:00:00 |             211 | -0.211419  |      3 |
| S3_OVERLAPPING_TOP5 | drawdown      | 2021-08-26 00:00:00 | 2021-10-11 00:00:00 | 2021-12-13 00:00:00 |             109 | -0.141054  |      4 |
| S3_OVERLAPPING_TOP5 | drawdown      | 2021-07-16 00:00:00 | 2021-07-27 00:00:00 | 2021-08-24 00:00:00 |              39 | -0.117487  |      5 |

## Signal dilution and score exposure

| strategy_id         |   mean_selected_score |   mean_selected_score_percentile |   mean_selected_rank |   worst_selected_rank |   selected_label_mean |   universe_label_mean |   retained_rank_6_10_fraction |
|:--------------------|----------------------:|---------------------------------:|---------------------:|----------------------:|----------------------:|----------------------:|------------------------------:|
| S0_WEEKLY_TOP5      |             0.0199882 |                        0.0113068 |              3       |                     5 |            0.0132306  |            0.00258572 |                    nan        |
| S1_WEEKLY_TOP10     |             0.0166719 |                        0.0207292 |              5.5     |                    10 |            0.00988642 |            0.00258572 |                    nan        |
| S2_BUFFERED_TOP5    |             0.019841  |                        0.0124626 |              3.30781 |                    10 |            0.0124706  |            0.00258572 |                      0.121745 |
| S3_OVERLAPPING_TOP5 |             0.0140584 |                        0.14477   |             38.406   |                   272 |            0.0108416  |            0.00258572 |                    nan        |

Top10 dilution: S1 mean selected rank is 9.85 holdings per rebalance versus S0's Top5; compare score exposure in `score_exposure_diagnostics.csv`.
The Top5/Top10 buffer and two-cohort overlap are evaluated without using future labels; labels in the diagnostic table are not portfolio inputs.

## Benchmark relative

| strategy_id         | benchmark   |   benchmark_annualized_return |   annualized_active_return |   tracking_error |   information_ratio |    beta |   alpha_annualized |
|:--------------------|:------------|------------------------------:|---------------------------:|-----------------:|--------------------:|--------:|-------------------:|
| S0_WEEKLY_TOP5      | CSI300      |                    -0.0264977 |                   0.187509 |         0.270628 |            0.804279 | 1.17442 |           0.219496 |
| S1_WEEKLY_TOP10     | CSI300      |                    -0.0264977 |                   0.147619 |         0.212487 |            0.791217 | 1.1466  |           0.169666 |
| S2_BUFFERED_TOP5    | CSI300      |                    -0.0264977 |                   0.182862 |         0.272954 |            0.782582 | 1.15267 |           0.215215 |
| S3_OVERLAPPING_TOP5 | CSI300      |                    -0.0264977 |                   0.321189 |         0.229303 |            1.3812   | 1.18194 |           0.318629 |

## Economic bootstrap

| candidate           | baseline       |   block_size |   n_bootstraps |     seed |   mean_daily_net_return_delta |     ci_lower |    ci_upper |   n_days |
|:--------------------|:---------------|-------------:|---------------:|---------:|------------------------------:|-------------:|------------:|---------:|
| S1_WEEKLY_TOP10     | S0_WEEKLY_TOP5 |           20 |           2000 | 20260815 |                  -0.000196578 | -0.000622239 | 0.000213294 |     1212 |
| S2_BUFFERED_TOP5    | S0_WEEKLY_TOP5 |           20 |           2000 | 20260815 |                  -1.60801e-05 | -0.000300263 | 0.000251863 |     1212 |
| S3_OVERLAPPING_TOP5 | S0_WEEKLY_TOP5 |           20 |           2000 | 20260815 |                   0.000393067 | -0.000166752 | 0.000897063 |     1212 |

## Cost stress

| strategy_id         |   cost_multiplier |   total_return |   annualized_return |     sharpe |   maximum_drawdown |   cost_drag | method                                                |
|:--------------------|------------------:|---------------:|--------------------:|-----------:|-------------------:|------------:|:------------------------------------------------------|
| S0_WEEKLY_TOP5      |               0.5 |      1.5566    |          0.215911   |  0.630787  |          -0.427667 |    0.508654 | same executed quantities; diagnostic cost-only stress |
| S0_WEEKLY_TOP5      |               1   |      1.04795   |          0.161012   |  0.382553  |          -0.555086 |    1.01731  | same executed quantities; diagnostic cost-only stress |
| S0_WEEKLY_TOP5      |               2   |      0.0306381 |          0.00630482 | -0.0385999 |          -0.854779 |    2.03462  | same executed quantities; diagnostic cost-only stress |
| S1_WEEKLY_TOP10     |               0.5 |      1.15491   |          0.173388   |  0.560408  |          -0.357099 |    0.423457 | same executed quantities; diagnostic cost-only stress |
| S1_WEEKLY_TOP10     |               1   |      0.731454  |          0.121121   |  0.30826   |          -0.479858 |    0.846913 | same executed quantities; diagnostic cost-only stress |
| S1_WEEKLY_TOP10     |               2   |     -0.11546   |         -0.0252277  | -0.110594  |          -0.773189 |    1.69383  | same executed quantities; diagnostic cost-only stress |
| S2_BUFFERED_TOP5    |               0.5 |      1.47471   |          0.207695   |  0.59549   |          -0.467049 |    0.465828 | same executed quantities; diagnostic cost-only stress |
| S2_BUFFERED_TOP5    |               1   |      1.00889   |          0.156365   |  0.369229  |          -0.577129 |    0.931655 | same executed quantities; diagnostic cost-only stress |
| S2_BUFFERED_TOP5    |               2   |      0.077231  |          0.0156142  | -0.0252758 |          -0.832438 |    1.86331  | same executed quantities; diagnostic cost-only stress |
| S3_OVERLAPPING_TOP5 |               0.5 |      2.77843   |          0.318965   |  1.00178   |          -0.378034 |    0.32241  | same executed quantities; diagnostic cost-only stress |
| S3_OVERLAPPING_TOP5 |               1   |      2.45602   |          0.294691   |  0.849368  |          -0.400227 |    0.64482  | same executed quantities; diagnostic cost-only stress |
| S3_OVERLAPPING_TOP5 |               2   |      1.8112    |          0.24019    |  0.554434  |          -0.520272 |    1.28964  | same executed quantities; diagnostic cost-only stress |

## Strategy decision

StrategyStructure_v1 = `S3_OVERLAPPING_TOP5`
A challenger passed all preregistered economic gates and had the strongest net risk-adjusted result among qualifiers.
No production/default strategy alias was changed.

## Limitations

Static CSI300 research universe, PIT nominal-price `<100 CNY` filter remains BLOCKED and was not applied, one fixed Tuesday weekly anchor, exactly four preregistered structures, no parameter search, and five-year OOF economic sample remains limited.

## Next task

run one confirmation/reproduction task with selected structure frozen
