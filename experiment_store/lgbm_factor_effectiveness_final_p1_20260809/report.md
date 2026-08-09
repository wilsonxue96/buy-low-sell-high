# LGBM Factor Effectiveness Report

Generated: 2026-08-09T11:12:26
Label: `close[t+5] / close[t] - 1`

## Factor-set comparison

| factor_set            |   n_features |   n_oof_days |   rank_ic_mean |   rank_ic_ir |   delta_rank_ic |   delta_ci_low |   delta_ci_high |   positive_folds |   n_folds |    seed_std |   worst_year_delta | decision       |
|:----------------------|-------------:|-------------:|---------------:|-------------:|----------------:|---------------:|----------------:|-----------------:|----------:|------------:|-------------------:|:---------------|
| alpha158              |          157 |         1207 |      0.0333359 |     0.21447  |     0           |    0           |      0          |                0 |         5 | 0           |        0           | baseline       |
| pulse                 |          100 |         1207 |      0.0330621 |     0.220604 |    -0.000273711 |   -0.0091621   |      0.00927836 |                2 |         5 | 0.000612963 |       -0.0052958   | preliminary_p1 |
| quant_edge            |           30 |         1207 |      0.0261068 |     0.201348 |    -0.00722901  |   -0.0222259   |      0.00760673 |                1 |         5 | 0.000363003 |       -0.0304368   | preliminary_p1 |
| all_custom            |          130 |         1207 |      0.0367309 |     0.251907 |     0.00339508  |   -0.00960473  |      0.0162692  |                2 |         5 | 0.00121533  |       -0.0151839   | preliminary_p1 |
| alpha158_pulse        |          257 |         1207 |      0.0400182 |     0.262708 |     0.00668232  |   -0.000289253 |      0.0138986  |                4 |         5 | 0.00081518  |       -0.00126403  | preliminary_p1 |
| alpha158_quant_edge   |          187 |         1207 |      0.0413596 |     0.281809 |     0.00802372  |   -0.00142906  |      0.0185659  |                3 |         5 | 0.00140721  |       -0.000925859 | preliminary_p1 |
| alpha158_all_custom   |          287 |         1207 |      0.0427816 |     0.285366 |     0.00944577  |   -0.000634772 |      0.0201306  |                4 |         5 | 0.000958122 |       -0.00603413  | preliminary_p1 |
| n1_shuffled_custom    |          287 |         1207 |      0.0328434 |     0.212643 |    -0.000492488 |   -0.00402301  |      0.0030459  |                2 |         5 | 0.00111032  |       -0.00637534  | preliminary_p1 |
| n2_duplicate_alpha158 |          314 |         1207 |      0.0337507 |     0.217937 |     0.000414865 |   -0.000328279 |      0.00116087 |                4 |         5 | 0.000631982 |       -0.000861308 | preliminary_p1 |

Delta is paired daily OOF RankIC relative to Alpha158. The 95% CI uses a 20-trading-day block bootstrap (2,000 resamples) after averaging repeated seeds within each date.
The universe is a static local panel unless point-in-time membership is supplied separately; this is not a historical CSI300 claim.

## P2 family decisions

P2 was not run for this artifact; no family is promoted.

## P3 robustness

P3 was not run for this artifact.
Trading strategy, portfolio, cost, and signal metrics are intentionally not included.
