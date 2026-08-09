# LGBM Factor Effectiveness Report

Generated: 2026-08-09T11:12:49
Label: `close[t+5] / close[t] - 1`

## Factor-set comparison

| factor_set          |   n_features |   n_oof_days |   rank_ic_mean |   rank_ic_ir |   delta_rank_ic |   delta_ci_low |   delta_ci_high |   positive_folds |   n_folds |   seed_std |   worst_year_delta | decision       |
|:--------------------|-------------:|-------------:|---------------:|-------------:|----------------:|---------------:|----------------:|-----------------:|----------:|-----------:|-------------------:|:---------------|
| alpha158            |          157 |         1207 |      0.0334772 |     0.213771 |      0          |     0          |       0         |                0 |         5 |        nan |         0          | baseline       |
| alpha158_quant_edge |          187 |         1207 |      0.0409074 |     0.279401 |      0.00743016 |    -0.00262763 |       0.0177007 |                4 |         5 |        nan |        -0.00259984 | preliminary_p1 |

Delta is paired daily OOF RankIC relative to Alpha158. The 95% CI uses a 20-trading-day block bootstrap (2,000 resamples) after averaging repeated seeds within each date.
The universe is a static local panel unless point-in-time membership is supplied separately; this is not a historical CSI300 claim.

## P2 family decisions

P2 was not run for this artifact; no family is promoted.

## P3 robustness

P3 was not run for this artifact.
Trading strategy, portfolio, cost, and signal metrics are intentionally not included.
