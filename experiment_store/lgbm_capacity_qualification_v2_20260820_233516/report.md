# Model Research v2 — LightGBM Capacity Qualification

run: `lgbm_capacity_qualification_v2_20260820_233516`
TASK_STATUS = `COMPLETE`
FactorLibrary_v2: `Alpha158 + AMIHUD20 + IVOL20`
LightGBM_capacity_v2 = `CURRENT`
promotion_recommendation = Do not auto-promote; freeze `CURRENT` only after governance review.

## CURRENT reproduction

reproduction_status = `PASS`
{
  "status": "PASS",
  "reference_run": "experiment_store/model_family_selection_v1_20260820_001125",
  "reference_rank_ic": 0.0438049192079533,
  "reproduced_rank_ic": 0.043804919207953354,
  "difference": 5.551115123125783e-17,
  "reference_coverage": 1.0,
  "reproduced_coverage": 1.0,
  "checks": {
    "same_factor_columns_order": true,
    "same_fold_dates_and_oof_index": true,
    "same_seed_set": true,
    "same_best_iterations": true,
    "prediction_coverage_consistent": true,
    "rankic_numerically_consistent": true
  }
}

## Capacity comparison

| capacity   | label   |   depth |   leaves |   oof_rank_ic |   delta_vs_current |     ci_lower |     ci_upper |   positive_years_vs_current |   worst_year_rank_ic |   best_year_rank_ic |   worst_year_delta |    seed_std |   seed_spread |   train_oof_gap |   inner_outer_gap |   coverage |   top_bottom10_spread | decision          |
|:-----------|:--------|--------:|---------:|--------------:|-------------------:|-------------:|-------------:|----------------------------:|---------------------:|--------------------:|-------------------:|------------:|--------------:|----------------:|------------------:|-----------:|----------------------:|:------------------|
| C1_SMALL   | SMALL   |       4 |       15 |     0.0395558 |        -0.00424908 | -0.0075311   | -0.000956761 |                           1 |            0.0179399 |           0.0553255 |       -0.0121187   | 0.000910623 |   0.00181997  |       0.0660977 |       0.0039659   |          1 |            0.00927411 | RESEARCH_ARCHIVE  |
| C0_CURRENT | CURRENT |       6 |       31 |     0.0438049 |         0          |  0           |  0           |                           0 |            0.0213333 |           0.0596808 |        0           | 0.00101095  |   0.00201242  |       0.0772438 |       0.000459912 |          1 |            0.00994586 | CURRENT_REFERENCE |
| C2_LARGE   | LARGE   |       7 |       63 |     0.0454178 |         0.00161286 | -0.000642306 |  0.00377017  |                           4 |            0.0241757 |           0.0599809 |       -0.000347392 | 0.000301763 |   0.000591663 |       0.0951085 |       0.00577006  |          1 |            0.00967846 | RESEARCH_ARCHIVE  |

## Year-level RankIC

| capacity   |      2021 |      2022 |      2023 |      2024 |      2025 |
|:-----------|----------:|----------:|----------:|----------:|----------:|
| C1_SMALL   | 0.0553255 | 0.0518347 | 0.0179399 | 0.0439844 | 0.0286745 |
| C0_CURRENT | 0.0596808 | 0.0578795 | 0.0213333 | 0.0561031 | 0.0240439 |
| C2_LARGE   | 0.0599809 | 0.0586532 | 0.028551  | 0.0557557 | 0.0241757 |

## Year-level Δ vs CURRENT

| capacity   |         2021 |         2022 |        2023 |         2024 |        2025 |
|:-----------|-------------:|-------------:|------------:|-------------:|------------:|
| C1_SMALL   | -0.00435536  | -0.00604479  | -0.00339346 | -0.0121187   | 0.0046306   |
| C0_CURRENT |  0           |  0           |  0          |  0           | 0           |
| C2_LARGE   |  0.000300094 |  0.000773661 |  0.00721767 | -0.000347392 | 0.000131804 |

## Seed stability

| capacity   |   seed |   rank_ic |   current_rank_ic |   delta_vs_current |
|:-----------|-------:|----------:|------------------:|-------------------:|
| C1_SMALL   |     17 | 0.0395951 |         0.0439178 |       -0.00432264  |
| C1_SMALL   |     42 | 0.0386262 |         0.0447547 |       -0.0061285   |
| C1_SMALL   |   2026 | 0.0404462 |         0.0427423 |       -0.00229611  |
| C0_CURRENT |     17 | 0.0439178 |         0.0439178 |        0           |
| C0_CURRENT |     42 | 0.0447547 |         0.0447547 |        0           |
| C0_CURRENT |   2026 | 0.0427423 |         0.0427423 |        0           |
| C2_LARGE   |     17 | 0.045349  |         0.0439178 |        0.00143126  |
| C2_LARGE   |     42 | 0.0451563 |         0.0447547 |        0.000401613 |
| C2_LARGE   |   2026 | 0.045748  |         0.0427423 |        0.0030057   |

## Paired bootstrap

| capacity   | baseline   |   block_size |   n_bootstraps |     seed |     ci_lower |     ci_upper |   n_days |   mean_delta_rank_ic |
|:-----------|:-----------|-------------:|---------------:|---------:|-------------:|-------------:|---------:|---------------------:|
| C1_SMALL   | C0_CURRENT |           20 |           2000 | 20260815 | -0.0075311   | -0.000956761 |     1212 |          -0.00424908 |
| C2_LARGE   | C0_CURRENT |           20 |           2000 | 20260815 | -0.000642306 |  0.00377017  |     1212 |           0.00161286 |

## Small-data overfit diagnosis

| capacity   |   mean_train_rank_ic |   mean_inner_rank_ic |   mean_outer_rank_ic |   train_inner_gap |   inner_outer_gap | overfit_signal   |
|:-----------|---------------------:|---------------------:|---------------------:|------------------:|------------------:|:-----------------|
| C0_CURRENT |             0.121049 |            0.044268  |            0.0438081 |         0.0767807 |       0.000459912 | False            |
| C1_SMALL   |             0.105654 |            0.0435177 |            0.0395518 |         0.0621358 |       0.0039659   | False            |
| C2_LARGE   |             0.140526 |            0.0511934 |            0.0454233 |         0.0893329 |       0.00577006  | False            |

Increased capacity is considered an overfit signal only when both train and inner metrics improve while outer OOF performance declines versus CURRENT.
Added capacity improves pooled OOF RankIC numerically for LARGE (+0.001613), but its paired Bootstrap CI includes zero; there is no robust incremental OOF evidence.
CURRENT is not demonstrated to be over-capacity. LARGE raises train and inner fit and widens the inner-to-outer gap, but its outer result is slightly higher, so the formal overfit flag remains false.

## 2025 analysis

| capacity   |   rank_ic_2025 |   delta_vs_current_2025 |   daily_score_std |   adjacent_date_rank_autocorrelation |   prediction_turnover_proxy |   selected_iteration_2025 |   top20_gain_concentration |
|:-----------|---------------:|------------------------:|------------------:|-------------------------------------:|----------------------------:|--------------------------:|---------------------------:|
| C1_SMALL   |      0.0286745 |             0.0046306   |        0.0031728  |                             0.671662 |                    0.165848 |                   214.333 |                   0.724153 |
| C0_CURRENT |      0.0240439 |             0           |        0.00279401 |                             0.692547 |                    0.159366 |                   111     |                   0.698148 |
| C2_LARGE   |      0.0241757 |             0.000131804 |        0.00379173 |                             0.675541 |                    0.164284 |                   180.333 |                   0.663105 |

SMALL improves 2025 RankIC versus CURRENT (+0.004631), but loses materially across 2021–2024 and therefore does not justify a capacity change. LARGE does not materially worsen 2025 (+0.000132), while its score dispersion is higher; this is not sufficient to select LARGE.
The 2025 comparison is diagnostic only; no regime switch or 2025-specific tuning was performed.

## Feature-use stability

| capacity   | feature   |   mean_importance_share |   mean_rank |   top20_frequency |
|:-----------|:----------|------------------------:|------------:|------------------:|
| C1_SMALL   | AMIHUD20  |               0.121988  |     2.46667 |          1        |
| C1_SMALL   | IVOL20    |               0.0212866 |     7.73333 |          1        |
| C0_CURRENT | AMIHUD20  |               0.113054  |     2.26667 |          1        |
| C0_CURRENT | IVOL20    |               0.0190141 |     9.8     |          0.866667 |
| C2_LARGE   | AMIHUD20  |               0.104592  |     2.4     |          1        |
| C2_LARGE   | IVOL20    |               0.0225973 |     7.13333 |          1        |

`feature_importance_gain.csv` and `feature_importance_split.csv` contain fold/seed-level importance and rank data. The primary capacity decision does not use feature importance.

## Lightweight interaction diagnostics

| capacity   |   actual_tree_count |   avg_leaves_per_tree |   actual_max_depth |   avg_split_depth |   fraction_splits_depth_ge_3 |   fraction_splits_depth_ge_4 |   fraction_splits_depth_ge_5 |
|:-----------|--------------------:|----------------------:|-------------------:|------------------:|-----------------------------:|-----------------------------:|-----------------------------:|
| C0_CURRENT |             223.467 |               25.7326 |                  5 |           3.50394 |                     0.756621 |                     0.580242 |                     0.329711 |
| C1_SMALL   |             270.533 |               12.1929 |                  3 |           2.08367 |                     0.441455 |                     0        |                     0        |
| C2_LARGE   |             235.867 |               37.0801 |                  6 |           4.23757 |                     0.831374 |                     0.705928 |                     0.525125 |

## Top-tail diagnostics

| capacity   |   top10pct_future_return_mean |   bottom10pct_future_return_mean |   top_bottom10pct_spread |   top5pct_future_return_mean |   top5pct_minus_universe_mean |   top10_names_future_return_mean |   top5_names_future_return_mean |
|:-----------|------------------------------:|---------------------------------:|-------------------------:|-----------------------------:|------------------------------:|---------------------------------:|--------------------------------:|
| C0_CURRENT |                    0.00849688 |                      -0.00144898 |               0.00994586 |                    0.0104238 |                    0.00756842 |                        0.011252  |                       0.0133534 |
| C1_SMALL   |                    0.00857281 |                      -0.0007013  |               0.00927411 |                    0.0105422 |                    0.00768682 |                        0.011776  |                       0.0140084 |
| C2_LARGE   |                    0.00838228 |                      -0.00129618 |               0.00967846 |                    0.0101251 |                    0.00726973 |                        0.0112105 |                       0.0134548 |

## Ranking stability

| capacity   |   daily_score_std |   daily_unique_score_count |   top_decile_score_concentration |   adjacent_date_rank_autocorrelation |   prediction_turnover_proxy |   top_decile_membership_turnover |
|:-----------|------------------:|---------------------------:|---------------------------------:|-------------------------------------:|----------------------------:|---------------------------------:|
| C0_CURRENT |        0.00518178 |                    265.568 |                          2.73972 |                             0.703755 |                    0.159154 |                         0.468341 |
| C1_SMALL   |        0.00506713 |                    265.597 |                          2.89608 |                             0.695721 |                    0.16219  |                         0.464192 |
| C2_LARGE   |        0.00573811 |                    265.597 |                          2.77351 |                             0.695115 |                    0.161863 |                         0.48112  |

## Capacity decision

Selected `CURRENT`. SMALL lost meaningful OOF signal or failed equivalence gates, while LARGE did not earn its complexity.

No production alias/config was changed, and no ensemble, training-window search, strategy optimization or new factor was run.

## Limitations

Static CSI300 research universe, unresolved PIT nominal-price constraint, limited independent market regimes, training-window design still frozen, no ensemble, and no strategy-level economic validation.

## Next task

Model Research v3 — Training Window / Concept Drift
