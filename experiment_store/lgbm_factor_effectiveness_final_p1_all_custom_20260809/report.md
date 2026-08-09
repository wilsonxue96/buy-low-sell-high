# LGBM Factor Effectiveness Report

Generated: 2026-08-09T10:58:25
Label: `close[t+5] / close[t] - 1`

## Factor-set comparison

| factor_set   |   n_features |   n_oof_days |   rank_ic_mean |   rank_ic_ir |   delta_rank_ic |   delta_ci_low |   delta_ci_high |   positive_folds |   n_folds |   seed_std |   worst_year_delta | decision       |
|:-------------|-------------:|-------------:|---------------:|-------------:|----------------:|---------------:|----------------:|-----------------:|----------:|-----------:|-------------------:|:---------------|
| alpha158     |          157 |         1207 |      0.0333359 |     0.21447  |      0          |     0          |       0         |                0 |         5 | 0          |          0         | baseline       |
| all_custom   |          130 |         1207 |      0.0367309 |     0.251907 |      0.00339499 |    -0.00889319 |       0.0159472 |                2 |         5 | 0.00121519 |         -0.0151839 | preliminary_p1 |

Delta is paired daily OOF RankIC relative to Alpha158. The 95% CI uses a 20-trading-day block bootstrap (2,000 resamples) after averaging repeated seeds within each date.
The universe is a static local panel unless point-in-time membership is supplied separately; this is not a historical CSI300 claim.

## P2 family decisions

P2 was not run for this artifact; no family is promoted.

## P3 robustness

P3 was not run for this artifact.
Trading strategy, portfolio, cost, and signal metrics are intentionally not included.
