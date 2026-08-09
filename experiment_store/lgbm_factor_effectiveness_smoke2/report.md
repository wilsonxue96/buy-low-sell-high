# LGBM Factor Effectiveness Report

Generated: 2026-08-08T21:22:50
Label: `close[t+5] / close[t] - 1`

## Factor-set comparison

| factor_set   |   n_features |   n_oof_days |   rank_ic_mean |   rank_ic_ir |   delta_rank_ic |   delta_ci_low |   delta_ci_high |   positive_folds |   n_folds |   seed_std |   worst_year_delta | decision       |
|:-------------|-------------:|-------------:|---------------:|-------------:|----------------:|---------------:|----------------:|-----------------:|----------:|-----------:|-------------------:|:---------------|
| alpha158     |          157 |         1207 |      0.0120068 |    0.0708834 |       0         |     0          |       0         |                0 |         5 |        nan |         0          | baseline       |
| all_custom   |          130 |         1207 |      0.0261517 |    0.18063   |       0.0141449 |     0.00197051 |       0.0260695 |                4 |         5 |        nan |        -0.00317101 | preliminary_p1 |

Delta is paired daily OOF RankIC relative to Alpha158. The 95% CI uses a 20-trading-day block bootstrap (2,000 resamples) after averaging repeated seeds within each date.
The universe is a static local panel unless point-in-time membership is supplied separately; this is not a historical CSI300 claim.

## P2 family decisions

| family                   |   standalone_rank_ic |   add_to_158_delta_rank_ic |   add_ci_low |   add_ci_high |   positive_folds |   lofo_delta |   permutation_delta |   coverage | decision   |
|:-------------------------|---------------------:|---------------------------:|-------------:|--------------:|-----------------:|-------------:|--------------------:|-----------:|:-----------|
| custom_unclassified      |                  nan |                0.00262027  |  5.21363e-05 |   0.00523265  |                4 |  0.00284917  |         2.40064e-05 |   0.995596 | keep       |
| pulse_high_low           |                  nan |               -0.00148103  | -0.0055134   |   0.00232312  |                2 |  0.00242075  |        -0.00249447  |   0.987307 | research   |
| pulse_ma_position        |                  nan |                0.000315782 | -0.00322365  |   0.00364688  |                2 |  0.00146177  |        -0.00426554  |   0.990857 | research   |
| pulse_momentum           |                  nan |                0.00128031  | -0.000901804 |   0.00342099  |                3 |  0.00152476  |        -8.46516e-05 |   0.994599 | research   |
| pulse_overnight_intraday |                  nan |               -0.00279986  | -0.00590888  |   0.000175986 |                2 |  0.00188845  |        -4.26449e-05 |   0.994387 | research   |
| pulse_volatility         |                  nan |                0.00218973  | -0.00111155  |   0.00547526  |                3 |  0.00101545  |        -0.00153728  |   0.994486 | research   |
| pulse_volume_price       |                  nan |               -0.000314851 | -0.00299292  |   0.00239406  |                3 |  0.00228834  |        -4.56754e-05 |   0.995739 | research   |
| qe_behavioral            |                  nan |                0.00110298  | -0.00185339  |   0.00400979  |                2 | -0.000967377 |        -0.000138435 |   0.97876  | research   |
| qe_idiosyncratic_risk    |                  nan |                0.00241985  | -0.000446434 |   0.0051647   |                4 |  0.00125296  |        -0.000512788 |   0.990562 | research   |
| qe_liquidity             |                  nan |                0.0109711   |  0.00278857  |   0.0194507   |                5 |  0.0138787   |        -0.0152294   |   0.99297  | keep       |

## P3 robustness

P3 was not run for this artifact.
Trading strategy, portfolio, cost, and signal metrics are intentionally not included.
