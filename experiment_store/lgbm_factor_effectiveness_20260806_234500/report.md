# LGBM Factor Effectiveness Report

Generated: 2026-08-07T00:04:50
Label: `close[t+5] / close[t] - 1`

## Factor-set comparison

| factor_set            |   n_features |   n_oof_days |   rank_ic_mean |   rank_ic_ir |   delta_rank_ic |   delta_ci_low |   delta_ci_high |   positive_folds |   n_folds |    seed_std |   worst_year_delta | decision       |
|:----------------------|-------------:|-------------:|---------------:|-------------:|----------------:|---------------:|----------------:|-----------------:|----------:|------------:|-------------------:|:---------------|
| alpha158              |          157 |         1207 |      0.0333359 |     0.21447  |     0           |    0           |      0          |                0 |         5 | 0           |        0           | baseline       |
| pulse                 |          100 |         1207 |      0.0330621 |     0.220604 |    -0.000273719 |   -0.00916213  |      0.0092783  |                2 |         5 | 0.000612973 |       -0.0052958   | preliminary_p1 |
| quant_edge            |           30 |         1207 |      0.0261068 |     0.201348 |    -0.00722902  |   -0.0222259   |      0.00760681 |                1 |         5 | 0.000363006 |       -0.0304369   | preliminary_p1 |
| alpha158_pulse        |          257 |         1207 |      0.0400182 |     0.262708 |     0.00668232  |   -9.06243e-05 |      0.0136791  |                4 |         5 | 0.000815179 |       -0.00126399  | preliminary_p1 |
| alpha158_quant_edge   |          187 |         1207 |      0.0413596 |     0.281809 |     0.00802371  |   -0.00156743  |      0.0185523  |                3 |         5 | 0.00140721  |       -0.000925859 | preliminary_p1 |
| alpha158_all_custom   |          287 |         1207 |      0.0427816 |     0.285366 |     0.00944576  |   -0.000855262 |      0.0204777  |                4 |         5 | 0.000958125 |       -0.00603413  | preliminary_p1 |
| n1_shuffled_custom    |          287 |         1207 |      0.0328743 |     0.212783 |    -0.000461515 |   -0.00390174  |      0.00318734 |                2 |         5 | 0.00115299  |       -0.00622139  | preliminary_p1 |
| n2_duplicate_alpha158 |          314 |         1207 |      0.0337507 |     0.217937 |     0.000414874 |   -0.000358652 |      0.00116189 |                4 |         5 | 0.000631954 |       -0.000861209 | preliminary_p1 |

Delta is paired daily OOF RankIC relative to Alpha158. The 95% CI uses a 20-trading-day block bootstrap (2,000 resamples) after averaging repeated seeds within each date.
The universe is a static local panel unless point-in-time membership is supplied separately; this is not a historical CSI300 claim.
No factor family is promoted by this P1 report. Family add-one/LOFO/permutation analysis is a separate P2 stage.
Trading strategy, portfolio, cost, and signal metrics are intentionally not included.
