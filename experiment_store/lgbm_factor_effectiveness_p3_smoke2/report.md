# LGBM Factor Effectiveness Report

Generated: 2026-08-08T22:30:06
Label: `close[t+5] / close[t] - 1`

## Factor-set comparison

| factor_set   |   n_features |   n_oof_days |   rank_ic_mean |   rank_ic_ir |   delta_rank_ic |   delta_ci_low |   delta_ci_high |   positive_folds |   n_folds |   seed_std |   worst_year_delta | decision       |
|:-------------|-------------:|-------------:|---------------:|-------------:|----------------:|---------------:|----------------:|-----------------:|----------:|-----------:|-------------------:|:---------------|
| alpha158     |          157 |          238 |    -0.00137614 |  -0.00948166 |      0          |      0         |       0         |                0 |         1 |        nan |         0          | baseline       |
| all_custom   |          130 |          238 |    -0.00758178 |  -0.049274   |     -0.00620565 |     -0.0310935 |       0.0202918 |                0 |         1 |        nan |        -0.00620565 | preliminary_p1 |

Delta is paired daily OOF RankIC relative to Alpha158. The 95% CI uses a 20-trading-day block bootstrap (2,000 resamples) after averaging repeated seeds within each date.
The universe is a static local panel unless point-in-time membership is supplied separately; this is not a historical CSI300 claim.

## P2 family decisions

P2 was not run for this artifact; no family is promoted.

## P3 robustness

| factor_set          | capacity   | preprocessing   | objective   |   rank_ic_mean |   n_oof_days |   seed_std |   n_folds |
|:--------------------|:-----------|:----------------|:------------|---------------:|-------------:|-----------:|----------:|
| alpha158            | default    | percentile_rank | lambdarank  |     0.0150311  |          238 |   0.204849 |         1 |
| alpha158            | default    | percentile_rank | rank_xendcg |     0.0205464  |          238 |   0.177745 |         1 |
| alpha158            | default    | percentile_rank | regression  |     0.018291   |          238 |   0.153111 |         1 |
| alpha158            | default    | raw             | lambdarank  |     0.00650001 |          238 |   0.197147 |         1 |
| alpha158            | default    | raw             | rank_xendcg |     0.0328645  |          238 |   0.164282 |         1 |
| alpha158            | default    | raw             | regression  |    -0.00137614 |          238 |   0.145137 |         1 |
| alpha158            | default    | winsorized      | lambdarank  |     0.0024903  |          238 |   0.174015 |         1 |
| alpha158            | default    | winsorized      | rank_xendcg |     0.0321691  |          238 |   0.157684 |         1 |
| alpha158            | default    | winsorized      | regression  |     0.0139319  |          238 |   0.147993 |         1 |
| alpha158            | large      | percentile_rank | lambdarank  |     0.0150513  |          238 |   0.180466 |         1 |
| alpha158            | large      | percentile_rank | rank_xendcg |     0.0236247  |          238 |   0.164656 |         1 |
| alpha158            | large      | percentile_rank | regression  |     0.0221627  |          238 |   0.154225 |         1 |
| alpha158            | large      | raw             | lambdarank  |     0.0102471  |          238 |   0.170227 |         1 |
| alpha158            | large      | raw             | rank_xendcg |     0.0333323  |          238 |   0.159189 |         1 |
| alpha158            | large      | raw             | regression  |     0.0109255  |          238 |   0.129913 |         1 |
| alpha158            | large      | winsorized      | lambdarank  |     0.0128159  |          238 |   0.152399 |         1 |
| alpha158            | large      | winsorized      | rank_xendcg |     0.0277323  |          238 |   0.156322 |         1 |
| alpha158            | large      | winsorized      | regression  |     0.0173151  |          238 |   0.142367 |         1 |
| alpha158            | small      | percentile_rank | lambdarank  |     0.00330023 |          238 |   0.226592 |         1 |
| alpha158            | small      | percentile_rank | rank_xendcg |     0.0185031  |          238 |   0.184367 |         1 |
| alpha158            | small      | percentile_rank | regression  |     0.0225844  |          238 |   0.133466 |         1 |
| alpha158            | small      | raw             | lambdarank  |     0.00567676 |          238 |   0.197456 |         1 |
| alpha158            | small      | raw             | rank_xendcg |     0.0310301  |          238 |   0.176025 |         1 |
| alpha158            | small      | raw             | regression  |     0.00480562 |          238 |   0.152412 |         1 |
| alpha158            | small      | winsorized      | lambdarank  |     0.00918101 |          238 |   0.18904  |         1 |
| alpha158            | small      | winsorized      | rank_xendcg |     0.0337212  |          238 |   0.173928 |         1 |
| alpha158            | small      | winsorized      | regression  |     0.00843897 |          238 |   0.172419 |         1 |
| alpha158_all_custom | default    | percentile_rank | lambdarank  |     0.00941957 |          238 |   0.152922 |         1 |
| alpha158_all_custom | default    | percentile_rank | rank_xendcg |     0.0216598  |          238 |   0.175732 |         1 |
| alpha158_all_custom | default    | percentile_rank | regression  |     0.0127837  |          238 |   0.137635 |         1 |
| alpha158_all_custom | default    | raw             | lambdarank  |     0.0158124  |          238 |   0.196138 |         1 |
| alpha158_all_custom | default    | raw             | rank_xendcg |     0.027089   |          238 |   0.169258 |         1 |
| alpha158_all_custom | default    | raw             | regression  |     0.0038688  |          238 |   0.135515 |         1 |
| alpha158_all_custom | default    | winsorized      | lambdarank  |     0.0104626  |          238 |   0.156742 |         1 |
| alpha158_all_custom | default    | winsorized      | rank_xendcg |     0.0222833  |          238 |   0.160422 |         1 |
| alpha158_all_custom | default    | winsorized      | regression  |     0.0251757  |          238 |   0.146384 |         1 |
| alpha158_all_custom | large      | percentile_rank | lambdarank  |     0.00775163 |          238 |   0.176676 |         1 |
| alpha158_all_custom | large      | percentile_rank | rank_xendcg |     0.0284938  |          238 |   0.161835 |         1 |
| alpha158_all_custom | large      | percentile_rank | regression  |     0.00345408 |          238 |   0.14213  |         1 |
| alpha158_all_custom | large      | raw             | lambdarank  |     0.0162765  |          238 |   0.144103 |         1 |
| alpha158_all_custom | large      | raw             | rank_xendcg |     0.0225909  |          238 |   0.154554 |         1 |
| alpha158_all_custom | large      | raw             | regression  |     0.00561731 |          238 |   0.152576 |         1 |
| alpha158_all_custom | large      | winsorized      | lambdarank  |     0.0213972  |          238 |   0.140724 |         1 |
| alpha158_all_custom | large      | winsorized      | rank_xendcg |     0.0183346  |          238 |   0.154134 |         1 |
| alpha158_all_custom | large      | winsorized      | regression  |     0.0130443  |          238 |   0.12522  |         1 |
| alpha158_all_custom | small      | percentile_rank | lambdarank  |     0.00367197 |          238 |   0.185377 |         1 |
| alpha158_all_custom | small      | percentile_rank | rank_xendcg |     0.0168705  |          238 |   0.205368 |         1 |
| alpha158_all_custom | small      | percentile_rank | regression  |     0.00337008 |          238 |   0.159314 |         1 |
| alpha158_all_custom | small      | raw             | lambdarank  |     0.00618144 |          238 |   0.218361 |         1 |
| alpha158_all_custom | small      | raw             | rank_xendcg |     0.0232801  |          238 |   0.178879 |         1 |
| alpha158_all_custom | small      | raw             | regression  |     0.00396132 |          238 |   0.101324 |         1 |
| alpha158_all_custom | small      | winsorized      | lambdarank  |     0.0199895  |          238 |   0.184892 |         1 |
| alpha158_all_custom | small      | winsorized      | rank_xendcg |     0.0218799  |          238 |   0.18446  |         1 |
| alpha158_all_custom | small      | winsorized      | regression  |     0.0119368  |          238 |   0.106394 |         1 |
Trading strategy, portfolio, cost, and signal metrics are intentionally not included.
