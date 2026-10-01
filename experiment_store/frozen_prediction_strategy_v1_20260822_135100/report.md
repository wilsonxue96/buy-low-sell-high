# Strategy Research v1 — Frozen-Prediction Structure Selection

run: `frozen_prediction_strategy_v1_20260822_135100`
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
| S0_WEEKLY_TOP5      |                0.161012 |     0.382553 |              -0.555086 |     0.290066 |           412.988 |    1.01731  |            4.89439 |                5.72035 | REFERENCE          |
| S1_WEEKLY_TOP10     |                0.121121 |     0.30826  |              -0.479858 |     0.25241  |           391.803 |    0.846913 |            9.85066 |                6.09444 | RESEARCH_CANDIDATE |
| S2_BUFFERED_TOP5    |                0.156365 |     0.369229 |              -0.577129 |     0.270936 |           364.448 |    0.931655 |            4.89934 |                6.51811 | RESEARCH_CANDIDATE |
| S3_OVERLAPPING_TOP5 |                0.294691 |     0.849368 |              -0.400227 |     0.73631  |           227.22  |    0.64482  |            9.03135 |               11.3195  | RESEARCH_CANDIDATE |

## Year-level results

| strategy_id         | metric           |      2021 |       2022 |       2023 |      2024 |      2025 |
|:--------------------|:-----------------|----------:|-----------:|-----------:|----------:|----------:|
| S0_WEEKLY_TOP5      | cost_drag        |  0.19568  |  0.114991  |  0.12449   |  0.163432 |  0.203752 |
| S0_WEEKLY_TOP5      | maximum_drawdown | -0.230234 | -0.373944  | -0.323755  | -0.24292  | -0.113855 |
| S0_WEEKLY_TOP5      | net_return       |  0.863342 | -0.255888  | -0.178205  |  0.231036 |  0.55981  |
| S0_WEEKLY_TOP5      | sharpe           |  2.4904   | -0.836355  | -0.653739  |  0.569457 |  1.86956  |
| S0_WEEKLY_TOP5      | turnover         | 85.4542   | 81.5258    | 73.9058    | 84.1747   | 87.9271   |
| S1_WEEKLY_TOP10     | cost_drag        |  0.174776 |  0.110283  |  0.124763  |  0.15504  |  0.190855 |
| S1_WEEKLY_TOP10     | maximum_drawdown | -0.248652 | -0.354911  | -0.24623   | -0.226545 | -0.121805 |
| S1_WEEKLY_TOP10     | net_return       |  0.521022 | -0.2738    | -0.0389439 |  0.139312 |  0.528358 |
| S1_WEEKLY_TOP10     | sharpe           |  1.67322  | -1.01526   | -0.269303  |  0.349588 |  2.01922  |
| S1_WEEKLY_TOP10     | turnover         | 83.0444   | 75.6051    | 68.6332    | 81.3978   | 83.1227   |
| S2_BUFFERED_TOP5    | cost_drag        |  0.196086 |  0.101626  |  0.101715  |  0.141477 |  0.180498 |
| S2_BUFFERED_TOP5    | maximum_drawdown | -0.212606 | -0.340285  | -0.287725  | -0.254572 | -0.10895  |
| S2_BUFFERED_TOP5    | net_return       |  1.03834  | -0.300904  | -0.155649  |  0.120446 |  0.570699 |
| S2_BUFFERED_TOP5    | sharpe           |  2.93548  | -0.975801  | -0.579935  |  0.262377 |  1.93939  |
| S2_BUFFERED_TOP5    | turnover         | 80.2034   | 69.9636    | 60.2782    | 77.0826   | 76.9199   |
| S3_OVERLAPPING_TOP5 | cost_drag        |  0.110993 |  0.0600775 |  0.0777082 |  0.097173 |  0.122288 |
| S3_OVERLAPPING_TOP5 | maximum_drawdown | -0.218773 | -0.359898  | -0.247157  | -0.222884 | -0.12415  |
| S3_OVERLAPPING_TOP5 | net_return       |  0.623777 | -0.2381    |  0.13764   |  0.296499 |  0.996556 |
| S3_OVERLAPPING_TOP5 | sharpe           |  1.99365  | -0.835716  |  0.409435  |  0.813759 |  3.61082  |
| S3_OVERLAPPING_TOP5 | turnover         | 47.8156   | 41.3108    | 41.2023    | 48.3562   | 48.5349   |

## Turnover and costs

| strategy_id         |   average_one_way_turnover_per_rebalance |   annual_turnover |   rebalance_event_count |   portfolio_change_event_count |   buy_order_count |   sell_order_count |   average_names_changed_per_rebalance |   median_names_changed_per_rebalance |   total_estimated_cost |   cost_drag_total_return |
|:--------------------|-----------------------------------------:|------------------:|------------------------:|-------------------------------:|------------------:|-------------------:|--------------------------------------:|-------------------------------------:|-----------------------:|-------------------------:|
| S0_WEEKLY_TOP5      |                                 1.61323  |           412.988 |                     256 |                            256 |              1183 |               1076 |                               8.23438 |                                    8 |            1.01731e+07 |                 1.01731  |
| S1_WEEKLY_TOP10     |                                 1.53048  |           391.803 |                     256 |                            256 |              2332 |               2067 |                              15.4766  |                                   16 |            8.46913e+06 |                 0.846913 |
| S2_BUFFERED_TOP5    |                                 1.42362  |           364.448 |                     256 |                            256 |              1139 |                977 |                               7.24219 |                                    8 |            9.31655e+06 |                 0.931655 |
| S3_OVERLAPPING_TOP5 |                                 0.887577 |           227.22  |                     256 |                            256 |              1626 |               1523 |                               7.68359 |                                    8 |            6.4482e+06  |                 0.64482  |

Gross-to-net efficiency: S0 cost drag=101.7309%; S1=84.6913%; S2=93.1655%; S3=64.4820%. The selected structure is evaluated on net risk-adjusted return, not gross return alone.

## Holding duration and monthly activity

| strategy_id         |   average_holding_days |   median_holding_days |   holding_days_p25 |   holding_days_p75 |   episode_count |
|:--------------------|-----------------------:|----------------------:|-------------------:|-------------------:|----------------:|
| S0_WEEKLY_TOP5      |                5.72035 |                     5 |                  5 |                  5 |            1037 |
| S1_WEEKLY_TOP10     |                6.09444 |                     5 |                  5 |                  5 |            1959 |
| S2_BUFFERED_TOP5    |                6.51811 |                     5 |                  5 |                  5 |             911 |
| S3_OVERLAPPING_TOP5 |               11.3195  |                    10 |                 10 |                 10 |             967 |

S3 cohort holding duration:

| strategy_id         | cohort_id     | cohort_start        | cohort_expiry       |   cohort_holding_days |
|:--------------------|:--------------|:--------------------|:--------------------|----------------------:|
| S3_OVERLAPPING_TOP5 | S3_COHORT_001 | 2021-01-05 00:00:00 | 2021-01-19 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_002 | 2021-01-12 00:00:00 | 2021-01-26 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_003 | 2021-01-19 00:00:00 | 2021-02-02 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_004 | 2021-01-26 00:00:00 | 2021-02-09 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_005 | 2021-02-02 00:00:00 | 2021-02-18 00:00:00 |                     8 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_006 | 2021-02-09 00:00:00 | 2021-02-23 00:00:00 |                     6 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_007 | 2021-02-18 00:00:00 | 2021-03-02 00:00:00 |                     9 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_008 | 2021-02-23 00:00:00 | 2021-03-09 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_009 | 2021-03-02 00:00:00 | 2021-03-16 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_010 | 2021-03-09 00:00:00 | 2021-03-23 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_011 | 2021-03-16 00:00:00 | 2021-03-30 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_012 | 2021-03-23 00:00:00 | 2021-04-06 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_013 | 2021-03-30 00:00:00 | 2021-04-13 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_014 | 2021-04-06 00:00:00 | 2021-04-20 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_015 | 2021-04-13 00:00:00 | 2021-04-27 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_016 | 2021-04-20 00:00:00 | 2021-05-06 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_017 | 2021-04-27 00:00:00 | 2021-05-11 00:00:00 |                     8 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_018 | 2021-05-06 00:00:00 | 2021-05-18 00:00:00 |                     9 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_019 | 2021-05-11 00:00:00 | 2021-05-25 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_020 | 2021-05-18 00:00:00 | 2021-06-01 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_021 | 2021-05-25 00:00:00 | 2021-06-08 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_022 | 2021-06-01 00:00:00 | 2021-06-15 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_023 | 2021-06-08 00:00:00 | 2021-06-22 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_024 | 2021-06-15 00:00:00 | 2021-06-29 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_025 | 2021-06-22 00:00:00 | 2021-07-06 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_026 | 2021-06-29 00:00:00 | 2021-07-13 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_027 | 2021-07-06 00:00:00 | 2021-07-20 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_028 | 2021-07-13 00:00:00 | 2021-07-27 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_029 | 2021-07-20 00:00:00 | 2021-08-03 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_030 | 2021-07-27 00:00:00 | 2021-08-10 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_031 | 2021-08-03 00:00:00 | 2021-08-17 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_032 | 2021-08-10 00:00:00 | 2021-08-24 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_033 | 2021-08-17 00:00:00 | 2021-08-31 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_034 | 2021-08-24 00:00:00 | 2021-09-07 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_035 | 2021-08-31 00:00:00 | 2021-09-14 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_036 | 2021-09-07 00:00:00 | 2021-09-22 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_037 | 2021-09-14 00:00:00 | 2021-09-28 00:00:00 |                     9 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_038 | 2021-09-22 00:00:00 | 2021-10-08 00:00:00 |                     8 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_039 | 2021-09-28 00:00:00 | 2021-10-12 00:00:00 |                     6 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_040 | 2021-10-08 00:00:00 | 2021-10-19 00:00:00 |                     8 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_041 | 2021-10-12 00:00:00 | 2021-10-26 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_042 | 2021-10-19 00:00:00 | 2021-11-02 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_043 | 2021-10-26 00:00:00 | 2021-11-09 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_044 | 2021-11-02 00:00:00 | 2021-11-16 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_045 | 2021-11-09 00:00:00 | 2021-11-23 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_046 | 2021-11-16 00:00:00 | 2021-11-30 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_047 | 2021-11-23 00:00:00 | 2021-12-07 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_048 | 2021-11-30 00:00:00 | 2021-12-14 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_049 | 2021-12-07 00:00:00 | 2021-12-21 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_050 | 2021-12-14 00:00:00 | 2021-12-28 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_051 | 2021-12-21 00:00:00 | 2022-01-04 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_052 | 2021-12-28 00:00:00 | 2022-01-11 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_053 | 2022-01-04 00:00:00 | 2022-01-18 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_054 | 2022-01-11 00:00:00 | 2022-01-25 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_055 | 2022-01-18 00:00:00 | 2022-02-08 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_056 | 2022-01-25 00:00:00 | 2022-02-15 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_057 | 2022-02-08 00:00:00 | 2022-02-22 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_058 | 2022-02-15 00:00:00 | 2022-03-01 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_059 | 2022-02-22 00:00:00 | 2022-03-08 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_060 | 2022-03-01 00:00:00 | 2022-03-15 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_061 | 2022-03-08 00:00:00 | 2022-03-22 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_062 | 2022-03-15 00:00:00 | 2022-03-29 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_063 | 2022-03-22 00:00:00 | 2022-04-06 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_064 | 2022-03-29 00:00:00 | 2022-04-12 00:00:00 |                     9 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_065 | 2022-04-06 00:00:00 | 2022-04-19 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_066 | 2022-04-12 00:00:00 | 2022-04-26 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_067 | 2022-04-19 00:00:00 | 2022-05-05 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_068 | 2022-04-26 00:00:00 | 2022-05-10 00:00:00 |                     8 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_069 | 2022-05-05 00:00:00 | 2022-05-17 00:00:00 |                     9 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_070 | 2022-05-10 00:00:00 | 2022-05-24 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_071 | 2022-05-17 00:00:00 | 2022-05-31 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_072 | 2022-05-24 00:00:00 | 2022-06-07 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_073 | 2022-05-31 00:00:00 | 2022-06-14 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_074 | 2022-06-07 00:00:00 | 2022-06-21 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_075 | 2022-06-14 00:00:00 | 2022-06-28 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_076 | 2022-06-21 00:00:00 | 2022-07-05 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_077 | 2022-06-28 00:00:00 | 2022-07-12 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_078 | 2022-07-05 00:00:00 | 2022-07-19 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_079 | 2022-07-12 00:00:00 | 2022-07-26 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_080 | 2022-07-19 00:00:00 | 2022-08-02 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_081 | 2022-07-26 00:00:00 | 2022-08-09 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_082 | 2022-08-02 00:00:00 | 2022-08-16 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_083 | 2022-08-09 00:00:00 | 2022-08-23 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_084 | 2022-08-16 00:00:00 | 2022-08-30 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_085 | 2022-08-23 00:00:00 | 2022-09-06 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_086 | 2022-08-30 00:00:00 | 2022-09-13 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_087 | 2022-09-06 00:00:00 | 2022-09-20 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_088 | 2022-09-13 00:00:00 | 2022-09-27 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_089 | 2022-09-20 00:00:00 | 2022-10-11 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_090 | 2022-09-27 00:00:00 | 2022-10-18 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_091 | 2022-10-11 00:00:00 | 2022-10-25 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_092 | 2022-10-18 00:00:00 | 2022-11-01 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_093 | 2022-10-25 00:00:00 | 2022-11-08 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_094 | 2022-11-01 00:00:00 | 2022-11-15 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_095 | 2022-11-08 00:00:00 | 2022-11-22 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_096 | 2022-11-15 00:00:00 | 2022-11-29 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_097 | 2022-11-22 00:00:00 | 2022-12-06 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_098 | 2022-11-29 00:00:00 | 2022-12-13 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_099 | 2022-12-06 00:00:00 | 2022-12-20 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_100 | 2022-12-13 00:00:00 | 2022-12-27 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_101 | 2022-12-20 00:00:00 | 2023-01-03 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_102 | 2022-12-27 00:00:00 | 2023-01-10 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_103 | 2023-01-03 00:00:00 | 2023-01-17 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_104 | 2023-01-10 00:00:00 | 2023-01-31 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_105 | 2023-01-17 00:00:00 | 2023-02-07 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_106 | 2023-01-31 00:00:00 | 2023-02-14 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_107 | 2023-02-07 00:00:00 | 2023-02-21 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_108 | 2023-02-14 00:00:00 | 2023-02-28 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_109 | 2023-02-21 00:00:00 | 2023-03-07 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_110 | 2023-02-28 00:00:00 | 2023-03-14 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_111 | 2023-03-07 00:00:00 | 2023-03-21 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_112 | 2023-03-14 00:00:00 | 2023-03-28 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_113 | 2023-03-21 00:00:00 | 2023-04-04 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_114 | 2023-03-28 00:00:00 | 2023-04-11 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_115 | 2023-04-04 00:00:00 | 2023-04-18 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_116 | 2023-04-11 00:00:00 | 2023-04-25 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_117 | 2023-04-18 00:00:00 | 2023-05-04 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_118 | 2023-04-25 00:00:00 | 2023-05-09 00:00:00 |                     8 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_119 | 2023-05-04 00:00:00 | 2023-05-16 00:00:00 |                     9 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_120 | 2023-05-09 00:00:00 | 2023-05-23 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_121 | 2023-05-16 00:00:00 | 2023-05-30 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_122 | 2023-05-23 00:00:00 | 2023-06-06 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_123 | 2023-05-30 00:00:00 | 2023-06-13 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_124 | 2023-06-06 00:00:00 | 2023-06-20 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_125 | 2023-06-13 00:00:00 | 2023-06-27 00:00:00 |                     9 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_126 | 2023-06-20 00:00:00 | 2023-07-04 00:00:00 |                     9 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_127 | 2023-06-27 00:00:00 | 2023-07-11 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_128 | 2023-07-04 00:00:00 | 2023-07-18 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_129 | 2023-07-11 00:00:00 | 2023-07-25 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_130 | 2023-07-18 00:00:00 | 2023-08-01 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_131 | 2023-07-25 00:00:00 | 2023-08-08 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_132 | 2023-08-01 00:00:00 | 2023-08-15 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_133 | 2023-08-08 00:00:00 | 2023-08-22 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_134 | 2023-08-15 00:00:00 | 2023-08-29 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_135 | 2023-08-22 00:00:00 | 2023-09-05 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_136 | 2023-08-29 00:00:00 | 2023-09-12 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_137 | 2023-09-05 00:00:00 | 2023-09-19 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_138 | 2023-09-12 00:00:00 | 2023-09-26 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_139 | 2023-09-19 00:00:00 | 2023-10-10 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_140 | 2023-09-26 00:00:00 | 2023-10-17 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_141 | 2023-10-10 00:00:00 | 2023-10-24 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_142 | 2023-10-17 00:00:00 | 2023-10-31 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_143 | 2023-10-24 00:00:00 | 2023-11-07 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_144 | 2023-10-31 00:00:00 | 2023-11-14 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_145 | 2023-11-07 00:00:00 | 2023-11-21 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_146 | 2023-11-14 00:00:00 | 2023-11-28 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_147 | 2023-11-21 00:00:00 | 2023-12-05 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_148 | 2023-11-28 00:00:00 | 2023-12-12 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_149 | 2023-12-05 00:00:00 | 2023-12-19 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_150 | 2023-12-12 00:00:00 | 2023-12-26 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_151 | 2023-12-19 00:00:00 | 2024-01-02 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_152 | 2023-12-26 00:00:00 | 2024-01-09 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_153 | 2024-01-02 00:00:00 | 2024-01-16 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_154 | 2024-01-09 00:00:00 | 2024-01-23 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_155 | 2024-01-16 00:00:00 | 2024-01-30 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_156 | 2024-01-23 00:00:00 | 2024-02-06 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_157 | 2024-01-30 00:00:00 | 2024-02-20 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_158 | 2024-02-06 00:00:00 | 2024-02-27 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_159 | 2024-02-20 00:00:00 | 2024-03-05 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_160 | 2024-02-27 00:00:00 | 2024-03-12 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_161 | 2024-03-05 00:00:00 | 2024-03-19 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_162 | 2024-03-12 00:00:00 | 2024-03-26 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_163 | 2024-03-19 00:00:00 | 2024-04-02 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_164 | 2024-03-26 00:00:00 | 2024-04-09 00:00:00 |                     9 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_165 | 2024-04-02 00:00:00 | 2024-04-16 00:00:00 |                     9 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_166 | 2024-04-09 00:00:00 | 2024-04-23 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_167 | 2024-04-16 00:00:00 | 2024-04-30 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_168 | 2024-04-23 00:00:00 | 2024-05-07 00:00:00 |                     8 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_169 | 2024-04-30 00:00:00 | 2024-05-14 00:00:00 |                     8 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_170 | 2024-05-07 00:00:00 | 2024-05-21 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_171 | 2024-05-14 00:00:00 | 2024-05-28 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_172 | 2024-05-21 00:00:00 | 2024-06-04 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_173 | 2024-05-28 00:00:00 | 2024-06-11 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_174 | 2024-06-04 00:00:00 | 2024-06-18 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_175 | 2024-06-11 00:00:00 | 2024-06-25 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_176 | 2024-06-18 00:00:00 | 2024-07-02 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_177 | 2024-06-25 00:00:00 | 2024-07-09 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_178 | 2024-07-02 00:00:00 | 2024-07-16 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_179 | 2024-07-09 00:00:00 | 2024-07-23 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_180 | 2024-07-16 00:00:00 | 2024-07-30 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_181 | 2024-07-23 00:00:00 | 2024-08-06 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_182 | 2024-07-30 00:00:00 | 2024-08-13 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_183 | 2024-08-06 00:00:00 | 2024-08-20 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_184 | 2024-08-13 00:00:00 | 2024-08-27 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_185 | 2024-08-20 00:00:00 | 2024-09-03 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_186 | 2024-08-27 00:00:00 | 2024-09-10 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_187 | 2024-09-03 00:00:00 | 2024-09-18 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_188 | 2024-09-10 00:00:00 | 2024-09-24 00:00:00 |                     9 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_189 | 2024-09-18 00:00:00 | 2024-09-30 00:00:00 |                     9 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_190 | 2024-09-24 00:00:00 | 2024-10-08 00:00:00 |                     6 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_191 | 2024-09-30 00:00:00 | 2024-10-15 00:00:00 |                     7 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_192 | 2024-10-08 00:00:00 | 2024-10-22 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_193 | 2024-10-15 00:00:00 | 2024-10-29 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_194 | 2024-10-22 00:00:00 | 2024-11-05 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_195 | 2024-10-29 00:00:00 | 2024-11-12 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_196 | 2024-11-05 00:00:00 | 2024-11-19 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_197 | 2024-11-12 00:00:00 | 2024-11-26 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_198 | 2024-11-19 00:00:00 | 2024-12-03 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_199 | 2024-11-26 00:00:00 | 2024-12-10 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_200 | 2024-12-03 00:00:00 | 2024-12-17 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_201 | 2024-12-10 00:00:00 | 2024-12-24 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_202 | 2024-12-17 00:00:00 | 2024-12-31 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_203 | 2024-12-24 00:00:00 | 2025-01-07 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_204 | 2024-12-31 00:00:00 | 2025-01-14 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_205 | 2025-01-07 00:00:00 | 2025-01-21 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_206 | 2025-01-14 00:00:00 | 2025-01-27 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_207 | 2025-01-21 00:00:00 | 2025-02-05 00:00:00 |                     6 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_208 | 2025-01-27 00:00:00 | 2025-02-11 00:00:00 |                     6 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_209 | 2025-02-05 00:00:00 | 2025-02-18 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_210 | 2025-02-11 00:00:00 | 2025-02-25 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_211 | 2025-02-18 00:00:00 | 2025-03-04 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_212 | 2025-02-25 00:00:00 | 2025-03-11 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_213 | 2025-03-04 00:00:00 | 2025-03-18 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_214 | 2025-03-11 00:00:00 | 2025-03-25 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_215 | 2025-03-18 00:00:00 | 2025-04-01 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_216 | 2025-03-25 00:00:00 | 2025-04-08 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_217 | 2025-04-01 00:00:00 | 2025-04-15 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_218 | 2025-04-08 00:00:00 | 2025-04-22 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_219 | 2025-04-15 00:00:00 | 2025-04-29 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_220 | 2025-04-22 00:00:00 | 2025-05-06 00:00:00 |                     8 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_221 | 2025-04-29 00:00:00 | 2025-05-13 00:00:00 |                     8 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_222 | 2025-05-06 00:00:00 | 2025-05-20 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_223 | 2025-05-13 00:00:00 | 2025-05-27 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_224 | 2025-05-20 00:00:00 | 2025-06-03 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_225 | 2025-05-27 00:00:00 | 2025-06-10 00:00:00 |                    10 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_226 | 2025-06-03 00:00:00 | 2025-06-17 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_227 | 2025-06-10 00:00:00 | 2025-06-24 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_228 | 2025-06-17 00:00:00 | 2025-07-01 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_229 | 2025-06-24 00:00:00 | 2025-07-08 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_230 | 2025-07-01 00:00:00 | 2025-07-15 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_231 | 2025-07-08 00:00:00 | 2025-07-22 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_232 | 2025-07-15 00:00:00 | 2025-07-29 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_233 | 2025-07-22 00:00:00 | 2025-08-05 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_234 | 2025-07-29 00:00:00 | 2025-08-12 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_235 | 2025-08-05 00:00:00 | 2025-08-19 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_236 | 2025-08-12 00:00:00 | 2025-08-26 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_237 | 2025-08-19 00:00:00 | 2025-09-02 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_238 | 2025-08-26 00:00:00 | 2025-09-09 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_239 | 2025-09-02 00:00:00 | 2025-09-16 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_240 | 2025-09-09 00:00:00 | 2025-09-23 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_241 | 2025-09-16 00:00:00 | 2025-09-30 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_242 | 2025-09-23 00:00:00 | 2025-10-09 00:00:00 |                     7 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_243 | 2025-09-30 00:00:00 | 2025-10-14 00:00:00 |                     5 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_244 | 2025-10-09 00:00:00 | 2025-10-21 00:00:00 |                     9 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_245 | 2025-10-14 00:00:00 | 2025-10-28 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_246 | 2025-10-21 00:00:00 | 2025-11-04 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_247 | 2025-10-28 00:00:00 | 2025-11-11 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_248 | 2025-11-04 00:00:00 | 2025-11-18 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_249 | 2025-11-11 00:00:00 | 2025-11-25 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_250 | 2025-11-18 00:00:00 | 2025-12-02 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_251 | 2025-11-25 00:00:00 | 2025-12-09 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_252 | 2025-12-02 00:00:00 | 2025-12-16 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_253 | 2025-12-09 00:00:00 | 2025-12-23 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_254 | 2025-12-16 00:00:00 | 2025-12-30 00:00:00 |                    11 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_255 | 2025-12-23 00:00:00 | NaT                 |                     7 |
| S3_OVERLAPPING_TOP5 | S3_COHORT_256 | 2025-12-30 00:00:00 | NaT                 |                     2 |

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
| S2_BUFFERED_TOP5    |             0.019841  |                        0.0124626 |              3.30781 |                    10 |            0.0124706  |            0.00258572 |                      0.244792 |
| S3_OVERLAPPING_TOP5 |             0.0140584 |                        0.14477   |             38.406   |                   272 |            0.0108416  |            0.00258572 |                    nan        |

Top10 dilution: compare mean selected rank and score percentile in `score_exposure_diagnostics.csv`; S1 uses 9.85 actual holdings on average versus S0's 4.89.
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
