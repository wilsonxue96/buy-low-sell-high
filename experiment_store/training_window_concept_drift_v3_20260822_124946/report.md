# Model Research v3 — Training Window / Concept Drift

run: `training_window_concept_drift_v3_20260822_124946`
TASK_STATUS = `COMPLETE`
FactorLibrary_v2: `Alpha158 + AMIHUD20 + IVOL20`
ModelFamily: `LightGBM Regression`
ModelCapacity: `max_depth=6 / num_leaves=31`
TrainingWindow_v3 = `EXPANDING`
ConceptDriftEvidence = `NO_CONCEPT_DRIFT_EVIDENCE`
promotion_recommendation = Do not auto-promote; freeze `EXPANDING` only after governance review.

## Expanding reproduction

reproduction_status = `PASS`
{
  "status": "PASS",
  "reference_run": "experiment_store/lgbm_capacity_qualification_v2_20260820_233516",
  "reference_rank_ic": 0.0438049192079533,
  "reproduced_rank_ic": 0.043804919207953354,
  "difference": 5.551115123125783e-17,
  "reference_coverage": 1.0,
  "reproduced_coverage": 1.0,
  "checks": {
    "same_factor_columns_order": true,
    "same_outer_oof_index": true,
    "same_seed_set": true,
    "same_best_iterations": true,
    "prediction_coverage_consistent": true,
    "rankic_numerically_consistent": true,
    "same_window_oof_index": true
  }
}

## Window comparison

| window        | label      |   oof_rank_ic |   oof_pearson_ic |   delta_vs_expanding |   ci_lower |    ci_upper |   positive_years_vs_expanding |   positive_seeds_vs_expanding |   worst_year_rank_ic |   best_year_rank_ic |   year_rank_ic_std |   worst_incremental_year |   best_incremental_year |   rank_ic_ir |    seed_std |   seed_spread |   avg_train_days |   coverage |   mean_prediction_turnover |   mean_top_decile_turnover |   top_bottom10_spread | decision            |
|:--------------|:-----------|--------------:|-----------------:|---------------------:|-----------:|------------:|------------------------------:|------------------------------:|---------------------:|--------------------:|-------------------:|-------------------------:|------------------------:|-------------:|------------:|--------------:|-----------------:|-----------:|---------------------------:|---------------------------:|----------------------:|:--------------------|
| W0_EXPANDING  | EXPANDING  |     0.0438049 |        0.0623541 |            0         |  0         |  0          |                             0 |                             0 |           0.0213333  |           0.0596808 |          0.0193446 |                0         |             0           |     0.297744 | 0.00101095  |   0.00201242  |           1697.8 |          1 |                   0.159154 |                   0.468341 |            0.00994586 | EXPANDING_REFERENCE |
| W1_ROLLING_5Y | ROLLING_5Y |     0.0290595 |        0.0570702 |           -0.0147454 | -0.0218381 | -0.00777735 |                             0 |                             0 |           0.00635971 |           0.059309  |          0.0230296 |               -0.0348444 |            -0.000371836 |     0.195335 | 0.000224398 |   0.000390449 |           1214.4 |          1 |                   0.157247 |                   0.462616 |            0.00956165 | RESEARCH_ARCHIVE    |
| W2_ROLLING_3Y | ROLLING_3Y |     0.0235417 |        0.049486  |           -0.0202632 | -0.0284776 | -0.0116487  |                             0 |                             0 |           0.0106972  |           0.0443767 |          0.0158051 |               -0.0444503 |            -0.00978759  |     0.158246 | 0.00126054  |   0.00247727  |            729.4 |          1 |                   0.136348 |                   0.427839 |            0.00763835 | RESEARCH_ARCHIVE    |

## Year-level RankIC

| window        |      2021 |      2022 |      2023 |      2024 |       2025 |
|:--------------|----------:|----------:|----------:|----------:|-----------:|
| W0_EXPANDING  | 0.0596808 | 0.0578795 | 0.0213333 | 0.0561031 | 0.0240439  |
| W1_ROLLING_5Y | 0.059309  | 0.0469213 | 0.0114174 | 0.0212587 | 0.00635971 |
| W2_ROLLING_3Y | 0.0443767 | 0.0366778 | 0.0106972 | 0.0116528 | 0.0142563  |

## Year-level Δ vs Expanding

| window        |         2021 |       2022 |        2023 |       2024 |        2025 |
|:--------------|-------------:|-----------:|------------:|-----------:|------------:|
| W0_EXPANDING  |  0           |  0         |  0          |  0         |  0          |
| W1_ROLLING_5Y | -0.000371836 | -0.0109582 | -0.00991592 | -0.0348444 | -0.0176842  |
| W2_ROLLING_3Y | -0.0153041   | -0.0212017 | -0.0106361  | -0.0444503 | -0.00978759 |

## Seed stability

| window        |   seed |   rank_ic |   expanding_rank_ic |   delta_vs_expanding |
|:--------------|-------:|----------:|--------------------:|---------------------:|
| W0_EXPANDING  |     17 | 0.0439178 |           0.0439178 |            0         |
| W0_EXPANDING  |     42 | 0.0447547 |           0.0447547 |            0         |
| W0_EXPANDING  |   2026 | 0.0427423 |           0.0427423 |            0         |
| W1_ROLLING_5Y |     17 | 0.0289281 |           0.0439178 |           -0.0149896 |
| W1_ROLLING_5Y |     42 | 0.0289317 |           0.0447547 |           -0.015823  |
| W1_ROLLING_5Y |   2026 | 0.0293186 |           0.0427423 |           -0.0134237 |
| W2_ROLLING_3Y |     17 | 0.0249154 |           0.0439178 |           -0.0190023 |
| W2_ROLLING_3Y |     42 | 0.0224382 |           0.0447547 |           -0.0223165 |
| W2_ROLLING_3Y |   2026 | 0.0232715 |           0.0427423 |           -0.0194708 |

## Paired bootstrap

| window        | baseline     |   block_size |   n_bootstraps |     seed |   mean_delta_rank_ic |   ci_lower |    ci_upper |   n_days |
|:--------------|:-------------|-------------:|---------------:|---------:|---------------------:|-----------:|------------:|---------:|
| W1_ROLLING_5Y | W0_EXPANDING |           20 |           2000 | 20260815 |           -0.0147454 | -0.0218381 | -0.00777735 |     1212 |
| W2_ROLLING_3Y | W0_EXPANDING |           20 |           2000 | 20260815 |           -0.0202632 | -0.0284776 | -0.0116487  |     1212 |

## Training sample diagnostics

| window        | label      |   fold | training_start   | training_end   |   calendar_span_days |   trading_days |   stock_date_rows |   instrument_count |   effective_rows |   rows_vs_expanding |   days_vs_expanding |   purge_days | validation_start   | purge_start   | purge_end   | max_training_date_before_validation   |
|:--------------|:-----------|-------:|:-----------------|:---------------|---------------------:|---------------:|------------------:|-------------------:|-----------------:|--------------------:|--------------------:|-------------:|:-------------------|:--------------|:------------|:--------------------------------------|
| W0_EXPANDING  | EXPANDING  |   2021 | 2016-01-04       | 2020-12-24     |                 1817 |           1213 |            259812 |                249 |           259812 |            1        |            1        |            5 | 2021-01-04         | 2020-12-25    | 2020-12-31  | 2020-12-24                            |
| W0_EXPANDING  | EXPANDING  |   2022 | 2016-01-04       | 2021-12-24     |                 2182 |           1456 |            321140 |                259 |           321140 |            1        |            1        |            5 | 2022-01-04         | 2021-12-27    | 2021-12-31  | 2021-12-24                            |
| W0_EXPANDING  | EXPANDING  |   2023 | 2016-01-04       | 2022-12-23     |                 2546 |           1698 |            384726 |                267 |           384726 |            1        |            1        |            5 | 2023-01-03         | 2022-12-26    | 2022-12-30  | 2022-12-23                            |
| W0_EXPANDING  | EXPANDING  |   2024 | 2016-01-04       | 2023-12-22     |                 2910 |           1940 |            449997 |                271 |           449997 |            1        |            1        |            5 | 2024-01-02         | 2023-12-25    | 2023-12-29  | 2023-12-22                            |
| W0_EXPANDING  | EXPANDING  |   2025 | 2016-01-04       | 2024-12-24     |                 3278 |           2182 |            515512 |                271 |           515512 |            1        |            1        |            5 | 2025-01-02         | 2024-12-25    | 2024-12-31  | 2024-12-24                            |
| W1_ROLLING_5Y | ROLLING_5Y |   2021 | 2016-01-04       | 2020-12-24     |                 1817 |           1213 |            259812 |                249 |           259812 |            1        |            1        |            5 | 2021-01-04         | 2020-12-25    | 2020-12-31  | 2020-12-24                            |
| W1_ROLLING_5Y | ROLLING_5Y |   2022 | 2016-12-26       | 2021-12-24     |                 1825 |           1217 |            275274 |                259 |           275274 |            0.857178 |            0.835852 |            5 | 2022-01-04         | 2021-12-27    | 2021-12-31  | 2021-12-24                            |
| W1_ROLLING_5Y | ROLLING_5Y |   2023 | 2017-12-25       | 2022-12-23     |                 1825 |           1215 |            290230 |                267 |           290230 |            0.754381 |            0.715548 |            5 | 2023-01-03         | 2022-12-26    | 2022-12-30  | 2022-12-23                            |
| W1_ROLLING_5Y | ROLLING_5Y |   2024 | 2018-12-24       | 2023-12-22     |                 1825 |           1214 |            303746 |                271 |           303746 |            0.674996 |            0.625773 |            5 | 2024-01-02         | 2023-12-25    | 2023-12-29  | 2023-12-22                            |
| W1_ROLLING_5Y | ROLLING_5Y |   2025 | 2019-12-24       | 2024-12-24     |                 1828 |           1213 |            314596 |                271 |           314596 |            0.610259 |            0.555912 |            5 | 2025-01-02         | 2024-12-25    | 2024-12-31  | 2024-12-24                            |
| W2_ROLLING_3Y | ROLLING_3Y |   2021 | 2017-12-25       | 2020-12-24     |                 1096 |            730 |            165316 |                249 |           165316 |            0.636291 |            0.601814 |            5 | 2021-01-04         | 2020-12-25    | 2020-12-31  | 2020-12-24                            |
| W2_ROLLING_3Y | ROLLING_3Y |   2022 | 2018-12-24       | 2021-12-24     |                 1097 |            730 |            174889 |                259 |           174889 |            0.544588 |            0.501374 |            5 | 2022-01-04         | 2021-12-27    | 2021-12-31  | 2021-12-24                            |
| W2_ROLLING_3Y | ROLLING_3Y |   2023 | 2019-12-23       | 2022-12-23     |                 1097 |            730 |            184043 |                267 |           184043 |            0.478374 |            0.429918 |            5 | 2023-01-03         | 2022-12-26    | 2022-12-30  | 2022-12-23                            |
| W2_ROLLING_3Y | ROLLING_3Y |   2024 | 2020-12-22       | 2023-12-22     |                 1096 |            730 |            190929 |                271 |           190929 |            0.424289 |            0.376289 |            5 | 2024-01-02         | 2023-12-25    | 2023-12-29  | 2023-12-22                            |
| W2_ROLLING_3Y | ROLLING_3Y |   2025 | 2021-12-24       | 2024-12-24     |                 1097 |            727 |            194631 |                271 |           194631 |            0.377549 |            0.333181 |            5 | 2025-01-02         | 2024-12-25    | 2024-12-31  | 2024-12-24                            |

## Train / inner / outer diagnostics

| window        |   mean_train_rank_ic |   mean_inner_rank_ic |   mean_outer_rank_ic |   train_days |   train_rows |   train_inner_gap |   inner_outer_gap |
|:--------------|---------------------:|---------------------:|---------------------:|-------------:|-------------:|------------------:|------------------:|
| W0_EXPANDING  |             0.121049 |            0.0442682 |            0.0438081 |       1697.8 |       386237 |         0.0767805 |       0.000460087 |
| W1_ROLLING_5Y |             0.108428 |            0.0291598 |            0.0290532 |       1214.4 |       288732 |         0.0792681 |       0.000106527 |
| W2_ROLLING_3Y |             0.109799 |            0.0287782 |            0.0235322 |        729.4 |       181962 |         0.0810205 |       0.00524604  |

Removing old data does not reduce structural bias enough to offset estimation variance: W0_EXPANDING train-inner=0.076780, inner-outer=0.000460; W1_ROLLING_5Y train-inner=0.079268, inner-outer=0.000107; W2_ROLLING_3Y train-inner=0.081020, inner-outer=0.005246.

## 2025 diagnosis

| window        |   rank_ic_2025 |   delta_vs_expanding_2025 |   rank_ic_ir_2025 |   daily_score_std |   adjacent_date_rank_autocorrelation |   prediction_turnover_proxy |   top_decile_membership_turnover |   selected_iteration_2025 |   training_rows_2025 |
|:--------------|---------------:|--------------------------:|------------------:|------------------:|-------------------------------------:|----------------------------:|---------------------------------:|--------------------------:|---------------------:|
| W0_EXPANDING  |     0.0240439  |                0          |         0.167718  |        0.00279401 |                             0.692547 |                    0.159366 |                         0.539022 |                       111 |               515512 |
| W1_ROLLING_5Y |     0.00635971 |               -0.0176842  |         0.0465561 |        0.00153875 |                             0.685386 |                    0.159158 |                         0.512636 |                        28 |               314596 |
| W2_ROLLING_3Y |     0.0142563  |               -0.00978759 |         0.123405  |        0.00019922 |                             0.658606 |                    0.134493 |                         0.521692 |                         2 |               194631 |

Explicit answer: recent-only training does not improve 2025. W1 is 0.006360 versus W0 0.024044 (Δ -0.017684); W2 is 0.014256 (Δ -0.009788). The cost is lower 2025 predictive quality and fewer training rows; the mean 2021–2024 deltas are W1 -0.014023 and W2 -0.022898.

## Recency-benefit trend

For W1/W2 respectively, mean Δ vs expanding moved from -0.005665/-0.018253 in 2021–2022 to -0.026264/-0.027119 in 2024–2025; both remain negative, so recency-only training shows no incremental benefit.
See `concept_drift_diagnostics.csv` for W1−W0, W2−W0 and W2−W1 by outer year. No dynamic window rule was created.

## Prediction similarity

| pair                           | period   |   rank_corr |   top_decile_membership_overlap |   n_days |
|:-------------------------------|:---------|------------:|--------------------------------:|---------:|
| W1_ROLLING_5Y_vs_W0_EXPANDING  | OVERALL  |    0.835922 |                        0.719106 |     1212 |
| W1_ROLLING_5Y_vs_W0_EXPANDING  | 2021     |    0.997424 |                        0.964153 |      243 |
| W1_ROLLING_5Y_vs_W0_EXPANDING  | 2022     |    0.90736  |                        0.741996 |      242 |
| W1_ROLLING_5Y_vs_W0_EXPANDING  | 2023     |    0.794472 |                        0.689849 |      242 |
| W1_ROLLING_5Y_vs_W0_EXPANDING  | 2024     |    0.796714 |                        0.623422 |      242 |
| W1_ROLLING_5Y_vs_W0_EXPANDING  | 2025     |    0.683604 |                        0.575691 |      243 |
| W2_ROLLING_3Y_vs_W0_EXPANDING  | OVERALL  |    0.66347  |                        0.530808 |     1212 |
| W2_ROLLING_3Y_vs_W0_EXPANDING  | 2021     |    0.831581 |                        0.64263  |      243 |
| W2_ROLLING_3Y_vs_W0_EXPANDING  | 2022     |    0.768116 |                        0.594517 |      242 |
| W2_ROLLING_3Y_vs_W0_EXPANDING  | 2023     |    0.737192 |                        0.593957 |      242 |
| W2_ROLLING_3Y_vs_W0_EXPANDING  | 2024     |    0.567799 |                        0.49067  |      242 |
| W2_ROLLING_3Y_vs_W0_EXPANDING  | 2025     |    0.413003 |                        0.332624 |      243 |
| W2_ROLLING_3Y_vs_W1_ROLLING_5Y | OVERALL  |    0.751931 |                        0.57601  |     1212 |
| W2_ROLLING_3Y_vs_W1_ROLLING_5Y | 2021     |    0.82951  |                        0.642794 |      243 |
| W2_ROLLING_3Y_vs_W1_ROLLING_5Y | 2022     |    0.801281 |                        0.621346 |      242 |
| W2_ROLLING_3Y_vs_W1_ROLLING_5Y | 2023     |    0.832453 |                        0.659319 |      242 |
| W2_ROLLING_3Y_vs_W1_ROLLING_5Y | 2024     |    0.757184 |                        0.559451 |      242 |
| W2_ROLLING_3Y_vs_W1_ROLLING_5Y | 2025     |    0.539784 |                        0.397602 |      243 |

## Feature stability

| window        | feature   |   mean_importance_share |   mean_rank |   top20_frequency |   mean_top10_importance_share |   mean_top20_importance_share |
|:--------------|:----------|------------------------:|------------:|------------------:|------------------------------:|------------------------------:|
| W0_EXPANDING  | AMIHUD20  |               0.113054  |     2.26667 |          1        |                      0.628851 |                      0.731623 |
| W0_EXPANDING  | IVOL20    |               0.0190141 |     9.8     |          0.866667 |                      0.628851 |                      0.731623 |
| W1_ROLLING_5Y | AMIHUD20  |               0.109419  |     2.6     |          1        |                      0.593925 |                      0.712234 |
| W1_ROLLING_5Y | IVOL20    |               0.0244312 |     7.73333 |          1        |                      0.593925 |                      0.712234 |
| W2_ROLLING_3Y | AMIHUD20  |               0.144561  |     2       |          1        |                      0.572855 |                      0.711313 |
| W2_ROLLING_3Y | IVOL20    |               0.0197011 |    11.8     |          0.866667 |                      0.572855 |                      0.711313 |

## Ranking / top-tail stability

| window        |   daily_score_std |   daily_unique_score_count |   top_decile_score_concentration |   adjacent_date_rank_autocorrelation |   prediction_turnover_proxy |   top_decile_membership_turnover |
|:--------------|------------------:|---------------------------:|---------------------------------:|-------------------------------------:|----------------------------:|---------------------------------:|
| W0_EXPANDING  |        0.00518183 |                    265.568 |                          2.73972 |                             0.703755 |                    0.159154 |                         0.468341 |
| W1_ROLLING_5Y |        0.00491797 |                    259.083 |                          2.76427 |                             0.712584 |                    0.157247 |                         0.462616 |
| W2_ROLLING_3Y |        0.00455297 |                    215.12  |                          2.43326 |                             0.756011 |                    0.136348 |                         0.427839 |

| window        |   top10pct_future_return_mean |   bottom10pct_future_return_mean |   top_bottom10pct_spread |   top5pct_future_return_mean |   top5pct_minus_universe_mean |   top10_names_future_return_mean |   top5_names_future_return_mean |
|:--------------|------------------------------:|---------------------------------:|-------------------------:|-----------------------------:|------------------------------:|---------------------------------:|--------------------------------:|
| W0_EXPANDING  |                    0.00849688 |                     -0.00144898  |               0.00994586 |                   0.0104238  |                    0.00756842 |                       0.011252   |                       0.0133534 |
| W1_ROLLING_5Y |                    0.00846132 |                     -0.00110033  |               0.00956165 |                   0.0101527  |                    0.00729735 |                       0.0112004  |                       0.013819  |
| W2_ROLLING_3Y |                    0.00706413 |                     -0.000574222 |               0.00763835 |                   0.00819494 |                    0.00533959 |                       0.00927761 |                       0.0124148 |

## Concept-drift conclusion

ConceptDriftEvidence = `NO_CONCEPT_DRIFT_EVIDENCE`. Neither rolling window passed the full paired OOF, bootstrap, cross-year and stability gates.

## Final training-window decision

TrainingWindow_v3 = `EXPANDING`. No production alias, strategy, factor, capacity or execution assumption was changed.

## Limitations

Static CSI300 universe, unresolved PIT nominal-price constraint, only three hard windows tested, no adaptive decay, no ensemble, and no strategy-level economic validation.

## Next task

freeze model training configuration and move to frozen-prediction strategy research
