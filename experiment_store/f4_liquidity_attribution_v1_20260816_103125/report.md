# F4 Liquidity Attribution + AkShare Benchmark Integration

run：`f4_liquidity_attribution_v1_20260816_103125`

## A. Executive summary

- Prior F4 A7 reproduction: **PASS**。
- Preferred subset: **A5_AMIHUD20_TURN_PERSIST20**；status **RESEARCH**。
- Attribution changes only the three pre-registered F4 primitives; model, label, folds, purge, seeds, preprocessing and gates remain frozen.
- 2025 diagnosis is based on actual OOF subset deltas and primitive diagnostics; no regime switch or post-hoc threshold search was used.
- Benchmark: AkShare `stock_zh_index_daily_tx(sh000300)`，coverage 1.000000，hash `ab5c408dd1cb2c821bc3e05c07111c91c7accc908437c135c3fdba1c988ec6dd`。
- Residual-factor engineering smoke: **PASS**；not a formal F1/F3 promotion study.

## B. Reproduction audit

| metric | prior | reproduced | diff |
|---|---:|---:|---:|
| candidate_rank_ic | 0.0422257638970426 | 0.0422189681573072 | -6.795739735401818e-06 |
| delta_rank_ic | 0.00868900819822 | 0.0086821968707381 | -6.811327481899901e-06 |
| ci_lower | 0.0002512550070226 | 0.0004898608156289 | 0.0002386058086063 |
| ci_upper | 0.0167718507230364 | 0.0167935524681555 | 2.1701745119100807e-05 |
| positive_years | 4 | 4 | 0 |
| worst_year_delta | -0.0082040986312557 | -0.0082040986312557 | 0.0 |
| seed_std | 0.0006268918906192 | 0.0005694497587637 | -5.744213185550004e-05 |

Checks: `{"same_oof_index": true, "same_fold_dates": true, "same_best_iterations": true, "same_feature_names_order": true, "same_coverage": true, "same_rankic_metrics": true, "same_year_level_results": true}`

## C. Attribution result table

| candidate                  | features                       |   candidate_rank_ic |   delta_rank_ic |     ci_lower |    ci_upper |   positive_years |   worst_year |   worst_year_delta |    seed_std |   max_fold_positive_contribution | decision   |
|:---------------------------|:-------------------------------|--------------------:|----------------:|-------------:|------------:|-----------------:|-------------:|-------------------:|------------:|---------------------------------:|:-----------|
| A0_Alpha158                | Alpha158-only                  |           0.0335368 |     0           |  0           | 0           |                0 |         2021 |        0           | 0           |                       nan        | BASELINE   |
| A1_AMIHUD20                | AMIHUD20                       |           0.0415733 |     0.00803656  |  0.00202444  | 0.0140668   |                4 |         2025 |       -0.00254697  | 0.000894925 |                         0.52058  | RESEARCH   |
| A2_TURN20                  | TURN20                         |           0.0359183 |     0.00238152  | -0.00151781  | 0.00596464  |                3 |         2025 |       -0.00339068  | 0.0012403   |                         0.466359 | RESEARCH   |
| A3_TURN_PERSIST20          | TURN_PERSIST20                 |           0.0332991 |    -0.000237686 | -0.0011459   | 0.000702483 |                2 |         2021 |       -0.000940673 | 0.0015455   |                         0.826766 | RESEARCH   |
| A4_AMIHUD20_TURN20         | AMIHUD20,TURN20                |           0.0429308 |     0.00939401  |  0.00127079  | 0.0172131   |                4 |         2025 |       -0.00788469  | 0.00111766  |                         0.526327 | RESEARCH   |
| A5_AMIHUD20_TURN_PERSIST20 | AMIHUD20,TURN_PERSIST20        |           0.04185   |     0.00831324  |  0.00206352  | 0.014156    |                4 |         2025 |       -0.00248314  | 0.00108901  |                         0.50295  | RESEARCH   |
| A6_TURN20_TURN_PERSIST20   | TURN20,TURN_PERSIST20          |           0.0357023 |     0.00216552  | -0.00176746  | 0.00615473  |                3 |         2025 |       -0.0025716   | 9.82897e-05 |                         0.509446 | RESEARCH   |
| A7_F4_FULL                 | AMIHUD20,TURN20,TURN_PERSIST20 |           0.042219  |     0.0086822   |  0.000489861 | 0.0167936   |                4 |         2025 |       -0.0082041   | 0.00056945  |                         0.520476 | RESEARCH   |

## D. Year-level attribution

| candidate                  |         2021 |        2022 |         2023 |         2024 |         2025 |       pooled |
|:---------------------------|-------------:|------------:|-------------:|-------------:|-------------:|-------------:|
| A0_Alpha158                |  0           | 0           |  0           |  0           |  0           |  0           |
| A1_AMIHUD20                |  0.0062418   | 0.0103687   |  0.0222709   |  0.0038995   | -0.00254697  |  0.00803656  |
| A2_TURN20                  |  0.00405869  | 0.00516078  |  0.00805706  | -0.00196134  | -0.00339068  |  0.00238152  |
| A3_TURN_PERSIST20          | -0.000940673 | 7.76291e-05 | -2.55213e-05 | -0.000669962 |  0.000370489 | -0.000237686 |
| A4_AMIHUD20_TURN20         |  0.00788261  | 0.014093    |  0.0289124   |  0.00404438  | -0.00788469  |  0.00939401  |
| A5_AMIHUD20_TURN_PERSIST20 |  0.00523298  | 0.0107747   |  0.0221835   |  0.00591554  | -0.00248314  |  0.00831324  |
| A6_TURN20_TURN_PERSIST20   |  0.00246336  | 0.00481791  |  0.00756169  | -0.0014254   | -0.0025716   |  0.00216552  |
| A7_F4_FULL                 |  0.00715596  | 0.0129757   |  0.026904    |  0.00465549  | -0.0082041   |  0.0086822   |

## E. Seed stability

| candidate                  |   seed |   baseline_rank_ic |   candidate_rank_ic |   delta_rank_ic |
|:---------------------------|-------:|-------------------:|--------------------:|----------------:|
| A0_Alpha158                |     17 |          0.0336395 |           0.0336395 |      0          |
| A0_Alpha158                |     42 |          0.0345387 |           0.0345387 |      0          |
| A0_Alpha158                |   2026 |          0.0324321 |           0.0324321 |      0          |
| A1_AMIHUD20                |     17 |          0.0336395 |           0.0424052 |      0.00876564 |
| A1_AMIHUD20                |     42 |          0.0345387 |           0.0415765 |      0.00703781 |
| A1_AMIHUD20                |   2026 |          0.0324321 |           0.0407383 |      0.00830623 |
| A2_TURN20                  |     17 |          0.0336395 |           0.0354817 |      0.00184218 |
| A2_TURN20                  |     42 |          0.0345387 |           0.0360409 |      0.00150219 |
| A2_TURN20                  |   2026 |          0.0324321 |           0.0362322 |      0.00380018 |
| A3_TURN_PERSIST20          |     17 |          0.0336395 |           0.0326271 |     -0.00101245 |
| A3_TURN_PERSIST20          |     42 |          0.0345387 |           0.0332962 |     -0.00124256 |
| A3_TURN_PERSIST20          |   2026 |          0.0324321 |           0.033974  |      0.00154195 |
| A4_AMIHUD20_TURN20         |     17 |          0.0336395 |           0.0438121 |      0.0101726  |
| A4_AMIHUD20_TURN20         |     42 |          0.0345387 |           0.0426521 |      0.00811336 |
| A4_AMIHUD20_TURN20         |   2026 |          0.0324321 |           0.0423281 |      0.00989607 |
| A5_AMIHUD20_TURN_PERSIST20 |     17 |          0.0336395 |           0.0420104 |      0.00837089 |
| A5_AMIHUD20_TURN_PERSIST20 |     42 |          0.0345387 |           0.0417353 |      0.00719655 |
| A5_AMIHUD20_TURN_PERSIST20 |   2026 |          0.0324321 |           0.0418044 |      0.00937229 |
| A6_TURN20_TURN_PERSIST20   |     17 |          0.0336395 |           0.0358712 |      0.00223169 |
| A6_TURN20_TURN_PERSIST20   |     42 |          0.0345387 |           0.0365913 |      0.00205258 |
| A6_TURN20_TURN_PERSIST20   |   2026 |          0.0324321 |           0.0346444 |      0.0022123  |
| A7_F4_FULL                 |     17 |          0.0336395 |           0.0423631 |      0.00872361 |
| A7_F4_FULL                 |     42 |          0.0345387 |           0.0426319 |      0.00809317 |
| A7_F4_FULL                 |   2026 |          0.0324321 |           0.0416619 |      0.00922981 |

## F. Incremental subset comparisons

| left_candidate             | right_candidate            |   delta_rank_ic |     ci_lower |    ci_upper |   positive_years |   worst_year |   worst_year_delta |   best_year |   best_year_delta |   n_days |
|:---------------------------|:---------------------------|----------------:|-------------:|------------:|-----------------:|-------------:|-------------------:|------------:|------------------:|---------:|
| A4_AMIHUD20_TURN20         | A1_AMIHUD20                |     0.00135745  | -0.00190916  | 0.00431658  |                4 |         2025 |        -0.00533772 |        2023 |       0.00664148  |     1212 |
| A4_AMIHUD20_TURN20         | A2_TURN20                  |     0.00701249  |  0.00166465  | 0.0122911   |                4 |         2025 |        -0.00449401 |        2023 |       0.0208553   |     1212 |
| A5_AMIHUD20_TURN_PERSIST20 | A1_AMIHUD20                |     0.000276687 | -0.000688097 | 0.00119228  |                3 |         2021 |        -0.00100882 |        2024 |       0.00201604  |     1212 |
| A5_AMIHUD20_TURN_PERSIST20 | A3_TURN_PERSIST20          |     0.00855093  |  0.00247839  | 0.0147111   |                4 |         2025 |        -0.00285363 |        2023 |       0.022209    |     1212 |
| A6_TURN20_TURN_PERSIST20   | A2_TURN20                  |    -0.000215993 | -0.00128181  | 0.000887269 |                2 |         2021 |        -0.00159533 |        2025 |       0.000819083 |     1212 |
| A6_TURN20_TURN_PERSIST20   | A3_TURN_PERSIST20          |     0.00240321  | -0.00129817  | 0.00622724  |                3 |         2025 |        -0.00294209 |        2023 |       0.00758721  |     1212 |
| A7_F4_FULL                 | A4_AMIHUD20_TURN20         |    -0.000711811 | -0.00174099  | 0.000254568 |                1 |         2023 |        -0.00200837 |        2024 |       0.000611111 |     1212 |
| A7_F4_FULL                 | A5_AMIHUD20_TURN_PERSIST20 |     0.000368953 | -0.00317819  | 0.00391194  |                3 |         2025 |        -0.00572096 |        2023 |       0.00472054  |     1212 |
| A7_F4_FULL                 | A6_TURN20_TURN_PERSIST20   |     0.00651667  |  0.00094834  | 0.0122488   |                4 |         2025 |        -0.0056325  |        2023 |       0.0193423   |     1212 |

## G. Redundancy and dependence

F4 internal daily cross-sectional Spearman / coverage overlap:

| record_type   |   fold |   factor_name |   alpha158_feature |   mean_cross_sectional_spearman |   abs_correlation |   is_max_abs_correlation | exact_duplicate   |   proportional |   proportional_scale |   daily_rank_equivalent |   candidate_unique_values |   candidate_coverage | left_factor   | right_factor   |   mean_daily_cross_sectional_spearman |   mean_overlap |   left_missingness |   right_missingness | rank_equivalent   |   n_days |
|:--------------|-------:|--------------:|-------------------:|--------------------------------:|------------------:|-------------------------:|:------------------|---------------:|---------------------:|------------------------:|--------------------------:|---------------------:|:--------------|:---------------|--------------------------------------:|---------------:|-------------------:|--------------------:|:------------------|---------:|
| f4_internal   |   2021 |           nan |                nan |                             nan |               nan |                      nan | False             |            nan |                  nan |                     nan |                       nan |                  nan | AMIHUD20      | TURN20         |                            0.0171689  |       0.978971 |          0.021029  |          0.0199828  | False             |     1193 |
| f4_internal   |   2021 |           nan |                nan |                             nan |               nan |                      nan | False             |            nan |                  nan |                     nan |                       nan |                  nan | AMIHUD20      | TURN_PERSIST20 |                            0.0883337  |       0.978971 |          0.021029  |          0.00529703 | False             |     1193 |
| f4_internal   |   2021 |           nan |                nan |                             nan |               nan |                      nan | False             |            nan |                  nan |                     nan |                       nan |                  nan | TURN20        | TURN_PERSIST20 |                            0.140842   |       0.980017 |          0.0199828 |          0.00529703 | False             |     1194 |
| f4_internal   |   2022 |           nan |                nan |                             nan |               nan |                      nan | False             |            nan |                  nan |                     nan |                       nan |                  nan | AMIHUD20      | TURN20         |                           -0.00841232 |       0.98194  |          0.0180603 |          0.0171617  | False             |     1436 |
| f4_internal   |   2022 |           nan |                nan |                             nan |               nan |                      nan | False             |            nan |                  nan |                     nan |                       nan |                  nan | AMIHUD20      | TURN_PERSIST20 |                            0.087683   |       0.98194  |          0.0180603 |          0.00454835 | False             |     1436 |
| f4_internal   |   2022 |           nan |                nan |                             nan |               nan |                      nan | False             |            nan |                  nan |                     nan |                       nan |                  nan | TURN20        | TURN_PERSIST20 |                            0.128824   |       0.982838 |          0.0171617 |          0.00454835 | False             |     1437 |
| f4_internal   |   2023 |           nan |                nan |                             nan |               nan |                      nan | False             |            nan |                  nan |                     nan |                       nan |                  nan | AMIHUD20      | TURN20         |                           -0.0245843  |       0.984196 |          0.0158044 |          0.0150182  | False             |     1678 |
| f4_internal   |   2023 |           nan |                nan |                             nan |               nan |                      nan | False             |            nan |                  nan |                     nan |                       nan |                  nan | AMIHUD20      | TURN_PERSIST20 |                            0.0870266  |       0.984196 |          0.0158044 |          0.00398308 | False             |     1678 |
| f4_internal   |   2023 |           nan |                nan |                             nan |               nan |                      nan | False             |            nan |                  nan |                     nan |                       nan |                  nan | TURN20        | TURN_PERSIST20 |                            0.119391   |       0.984982 |          0.0150182 |          0.00398308 | False             |     1679 |
| f4_internal   |   2024 |           nan |                nan |                             nan |               nan |                      nan | False             |            nan |                  nan |                     nan |                       nan |                  nan | AMIHUD20      | TURN20         |                           -0.0423425  |       0.985979 |          0.0140208 |          0.0133231  | False             |     1920 |
| f4_internal   |   2024 |           nan |                nan |                             nan |               nan |                      nan | False             |            nan |                  nan |                     nan |                       nan |                  nan | AMIHUD20      | TURN_PERSIST20 |                            0.0818032  |       0.985979 |          0.0140208 |          0.00353029 | False             |     1920 |
| f4_internal   |   2024 |           nan |                nan |                             nan |               nan |                      nan | False             |            nan |                  nan |                     nan |                       nan |                  nan | TURN20        | TURN_PERSIST20 |                            0.121629   |       0.986677 |          0.0133231 |          0.00353029 | False             |     1921 |
| f4_internal   |   2025 |           nan |                nan |                             nan |               nan |                      nan | False             |            nan |                  nan |                     nan |                       nan |                  nan | AMIHUD20      | TURN20         |                           -0.0543336  |       0.987534 |          0.0124658 |          0.0118455  | False             |     2162 |
| f4_internal   |   2025 |           nan |                nan |                             nan |               nan |                      nan | False             |            nan |                  nan |                     nan |                       nan |                  nan | AMIHUD20      | TURN_PERSIST20 |                            0.0757629  |       0.987534 |          0.0124658 |          0.00313875 | False             |     2162 |
| f4_internal   |   2025 |           nan |                nan |                             nan |               nan |                      nan | False             |            nan |                  nan |                     nan |                       nan |                  nan | TURN20        | TURN_PERSIST20 |                            0.115251   |       0.988155 |          0.0118455 |          0.00313875 | False             |     2163 |

Alpha158 maximum-correlation audit is in `factor_redundancy.csv`; it uses training dates only.

## H. Feature-importance stability (diagnostic only)

| feature_name   |    median |   dispersion |   usage_count |
|:---------------|----------:|-------------:|--------------:|
| AMIHUD20       | 0.522692  |    0.142419  |            60 |
| TURN20         | 0.276396  |    0.0500316 |            60 |
| TURN_PERSIST20 | 0.0372484 |    0.0146594 |            60 |

A7 and every smaller subset were recorded in gain/split CSVs. Importance is not a promotion gate.

## I. 2025 failure analysis

| record_type         | candidate   | factor_name    |   year |      median |   dispersion |   missingness |   daily_rank_ic |   rank_autocorrelation |   max_alpha158_abs_spearman |   n_days |   market_return |   market_realized_vol |   median_amount |   median_turnover |   score_std |   unique_score_count |   top_decile_mean |   bottom_decile_mean |   top_decile_abs_share |   prediction_coverage |
|:--------------------|:------------|:---------------|-------:|------------:|-------------:|--------------:|----------------:|-----------------------:|----------------------------:|---------:|----------------:|----------------------:|----------------:|------------------:|------------:|---------------------:|------------------:|---------------------:|-----------------------:|----------------------:|
| liquidity_primitive |             | AMIHUD20       |   2016 | 5.74797e-11 |  6.29367e-10 |   0.0884045   |      0.0295773  |               0.997135 |                    0.385471 |      224 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | TURN20         |   2016 | 0.00901374  |  0.0225303   |   0.0840123   |     -0.0621664  |               0.998861 |                    0.652093 |      225 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | TURN_PERSIST20 |   2016 | 0.314014    |  0.221336    |   0.02228     |     -0.0245082  |               0.922684 |                    0.469099 |      239 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | AMIHUD20       |   2017 | 4.32266e-11 |  1.11883e-09 |   0.003179    |     -0.00408779 |               0.997625 |                    0.415666 |      244 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | TURN20         |   2017 | 0.00777004  |  0.0220699   |   0.00304745  |     -0.0303346  |               0.998668 |                    0.588083 |      244 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | TURN_PERSIST20 |   2017 | 0.301119    |  0.234763    |   0.000959605 |     -0.0220194  |               0.92343  |                    0.443189 |      244 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | AMIHUD20       |   2018 | 7.13888e-11 |  2.35888e-10 |   0.00364425  |      0.0259785  |               0.997598 |                    0.381111 |      243 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | TURN20         |   2018 | 0.00734756  |  0.0188474   |   0.0034326   |     -0.0659073  |               0.999107 |                    0.596267 |      243 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | TURN_PERSIST20 |   2018 | 0.301474    |  0.228749    |   0.000722739 |     -0.00363418 |               0.924531 |                    0.374458 |      243 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | AMIHUD20       |   2019 | 5.08967e-11 |  1.92028e-10 |   0.00450046  |     -0.00651147 |               0.997963 |                    0.325345 |      244 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | TURN20         |   2019 | 0.00806033  |  0.0202389   |   0.00428866  |      0.0283872  |               0.999097 |                    0.637726 |      244 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | TURN_PERSIST20 |   2019 | 0.355552    |  0.231143    |   0.00114197  |     -0.0321527  |               0.926751 |                    0.432697 |      244 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | AMIHUD20       |   2020 | 3.65486e-11 |  2.18569e-10 |   0.00501489  |     -0.00573263 |               0.997461 |                    0.286465 |      243 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | TURN20         |   2020 | 0.010386    |  0.0245052   |   0.00475199  |      0.007554   |               0.999085 |                    0.656307 |      243 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | TURN_PERSIST20 |   2020 | 0.392315    |  0.236698    |   0.00124045  |     -0.0494121  |               0.927003 |                    0.457545 |      243 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | AMIHUD20       |   2021 | 2.60887e-11 |  6.10562e-11 |   0.00324079  |      0.0471383  |               0.998048 |                    0.275688 |      243 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | TURN20         |   2021 | 0.0104959   |  0.0172327   |   0.00307899  |     -0.0197634  |               0.998981 |                    0.612836 |      243 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | TURN_PERSIST20 |   2021 | 0.352994    |  0.231931    |   0.000810806 |      0.00370109 |               0.924641 |                    0.418563 |      243 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | AMIHUD20       |   2022 | 3.35146e-11 |  7.36824e-11 |   0.00322179  |      0.0386514  |               0.997965 |                    0.274434 |      242 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | TURN20         |   2022 | 0.00827449  |  0.0126902   |   0.00306586  |     -0.0573715  |               0.998884 |                    0.57506  |      242 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | TURN_PERSIST20 |   2022 | 0.342077    |  0.223713    |   0.000851874 |     -0.00765029 |               0.921382 |                    0.36478  |      242 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | AMIHUD20       |   2023 | 2.82551e-11 |  5.18923e-11 |   0.00128535  |      0.0479717  |               0.997473 |                    0.235447 |      242 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | TURN20         |   2023 | 0.00654858  |  0.022041    |   0.00121625  |     -0.0532883  |               0.998883 |                    0.611544 |      242 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | TURN_PERSIST20 |   2023 | 0.312133    |  0.232717    |   0.000276085 |      0.0073631  |               0.921721 |                    0.379837 |      242 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | AMIHUD20       |   2024 | 2.88607e-11 |  3.82609e-11 |   2.73658e-05 |      0.00496111 |               0.997572 |                    0.290951 |      242 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | TURN20         |   2024 | 0.00819743  |  0.0144788   |   2.73658e-05 |     -0.0486129  |               0.999056 |                    0.612241 |      242 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | TURN_PERSIST20 |   2024 | 0.383682    |  0.220798    |   2.73658e-05 |     -0.0386756  |               0.925146 |                    0.402201 |      242 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | AMIHUD20       |   2025 | 1.6511e-11  |  1.62554e-11 |   0.000789579 |     -0.00886336 |               0.997361 |                    0.240491 |      243 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | TURN20         |   2025 | 0.00932931  |  0.0168802   |   0.000748699 |      0.0380781  |               0.99903  |                    0.630152 |      243 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| liquidity_primitive |             | TURN_PERSIST20 |   2025 | 0.344445    |  0.231006    |   0.000176921 |     -0.0145161  |               0.925837 |                    0.418208 |      243 |             nan |                   nan |             nan |               nan |         nan |                  nan |               nan |                  nan |                    nan |                   nan |

| record_type   | candidate   | factor_name      |   year |   median |   dispersion |   missingness |   daily_rank_ic |   rank_autocorrelation |   max_alpha158_abs_spearman |   n_days |   market_return |   market_realized_vol |   median_amount |   median_turnover |   score_std |   unique_score_count |   top_decile_mean |   bottom_decile_mean |   top_decile_abs_share |   prediction_coverage |
|:--------------|:------------|:-----------------|-------:|---------:|-------------:|--------------:|----------------:|-----------------------:|----------------------------:|---------:|----------------:|----------------------:|----------------:|------------------:|------------:|---------------------:|------------------:|---------------------:|-----------------------:|----------------------:|
| market_state  |             | market_benchmark |   2016 |      nan |          nan |           nan |             nan |                    nan |                         nan |      nan |    -0.000104006 |            0.0109318  |     2.47625e+08 |        0.00835447 |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| market_state  |             | market_benchmark |   2017 |      nan |          nan |           nan |             nan |                    nan |                         nan |      nan |     0.00082809  |            0.00607223 |     2.64906e+08 |        0.0071368  |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| market_state  |             | market_benchmark |   2018 |      nan |          nan |           nan |             nan |                    nan |                         nan |      nan |    -0.00110926  |            0.0130793  |     2.39434e+08 |        0.00673834 |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| market_state  |             | market_benchmark |   2019 |      nan |          nan |           nan |             nan |                    nan |                         nan |      nan |     0.00134079  |            0.0117076  |     3.04047e+08 |        0.00761535 |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| market_state  |             | market_benchmark |   2020 |      nan |          nan |           nan |             nan |                    nan |                         nan |      nan |     0.00109417  |            0.0133828  |     5.01302e+08 |        0.00989339 |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| market_state  |             | market_benchmark |   2021 |      nan |          nan |           nan |             nan |                    nan |                         nan |      nan |    -0.000151215 |            0.0113602  |     6.57372e+08 |        0.00987312 |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| market_state  |             | market_benchmark |   2022 |      nan |          nan |           nan |             nan |                    nan |                         nan |      nan |    -0.000924379 |            0.0124016  |     4.68164e+08 |        0.00760623 |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| market_state  |             | market_benchmark |   2023 |      nan |          nan |           nan |             nan |                    nan |                         nan |      nan |    -0.000463053 |            0.00832979 |     4.35803e+08 |        0.00609247 |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| market_state  |             | market_benchmark |   2024 |      nan |          nan |           nan |             nan |                    nan |                         nan |      nan |     0.000655759 |            0.0112818  |     5.70022e+08 |        0.00786593 |         nan |                  nan |               nan |                  nan |                    nan |                   nan |
| market_state  |             | market_benchmark |   2025 |      nan |          nan |           nan |             nan |                    nan |                         nan |      nan |     0.000716127 |            0.00912203 |     7.62537e+08 |        0.00868948 |         nan |                  nan |               nan |                  nan |                    nan |                   nan |

The answer must be taken from the A1–A7 OOF year table above: the primitive/subset with the largest negative 2025 delta is the direct attribution candidate. Distribution, missingness, IC, rank autocorrelation and Alpha158 dependence are diagnostics only; they do not establish a causal regime explanation.

## J. Preferred F4 subset

preferred_F4_subset = `A5_AMIHUD20_TURN_PERSIST20`
status = `RESEARCH`

Selection prioritizes promotion gates, then cross-year robustness (positive years, worst-year delta, concentration, seed stability), rather than pooled RankIC alone.

## K. Market benchmark integration

- benchmark_id: `CSI300`; source: `akshare.stock_zh_index_daily_tx`; symbol: `sh000300`
- price field: `close`; adjustment: `as_supplied_qfq`; calendar: `cn_stock`
- date coverage: `2016-01-04` to `2025-12-31`, rows `2430`, missing dates `0`, duplicates `0`
- return formula: `close[t] / close[t-1] - 1`; hash: `ab5c408dd1cb2c821bc3e05c07111c91c7accc908437c135c3fdba1c988ec6dd`
- The benchmark is passed explicitly into the factor generator; no cross-sectional fallback or future fill exists.

## L. Residual-factor engineering smoke

`ENGINEERING_SMOKE_ONLY`

| factor_name   |   valid_rows |   coverage | finite   | example_date   | example_symbol   |   example_value |
|:--------------|-------------:|-----------:|:---------|:---------------|:-----------------|----------------:|
| RESMOM20      |       626298 |   0.972217 | True     | 2016-04-01     | SH600009         |     -0.00661055 |
| RESREV5       |       630843 |   0.979272 | True     | 2016-03-11     | SH600009         |      0.00502296 |
| IVOL20        |       626298 |   0.972217 | True     | 2016-04-01     | SH600009         |      0.0130992  |

## M. Limitations

- Static CSI300 universe remains a limitation; historical point-in-time constituent membership was not added.
- PIT nominal-vs-adjusted stock price metadata remains unavailable; no `<100` filter was added.
- AkShare Tencent index endpoint is the project source in this run; the fetched series is retained as `benchmark_series.csv` with its hash and as-supplied adjustment metadata.
- No strategy, portfolio, execution, cost, label, model hyperparameter or production default was changed.
- No full F1/F3 formal promotion experiment was run.
