# L20 inference confirmation v1

run: l20_inference_confirmation_v1_20260923_234240
TASK_STATUS = COMPLETE
L20Inference_v1 = NOT_QUALIFIED
LabelHorizon_v1 = NO_QUALIFIED_SLOWER_HORIZON
ROUND2_ROUTE = SLOWER_ALPHA_FACTOR_STUDY
promotion_recommendation = RETAIN_CURRENT_PRODUCTION

## A. Executive conclusion

L20Inference_v1 = NOT_QUALIFIED
LabelHorizon_v1 = NO_QUALIFIED_SLOWER_HORIZON
ROUND2_ROUTE = SLOWER_ALPHA_FACTOR_STUDY
The exact saved L5 and L20 OOF rows reproduce the prior common-date RankIC summaries. The specified date-block bootstrap reproduces both prior percentile intervals. L20's lower endpoint remains below zero, so the preregistered H3 gate fails.

## B. Source artifact audit

Source run: experiment_store/slower_horizon_label_v1_20260922_234123
Source manifest SHA-256: ab8280dc5c9f368abdcb965a20d7cd268baf6179ba1758e680e0d29cc60036da
COMMON_OOF_DATES SHA-256: 323f317a35c54e2fdb8829b9b1882ab6306c394d54ebcb196c9d8b1c333c456b
Common dates: 1192 (expected 1192); source audit: PASS.
Prediction file hashes: L5 6949d0666f8d31e4cfc876bcf9ffab6e580cb67aa199be3eb97629ebe8362264; L20 797dc01bb923ba4f4d9d7ad72dbad9aca6a23ab4ee4054b0920106d3b87f7daa.
Frozen factor library, model family/capacity, expanding window, LightGBM parameters, seed set, and bootstrap settings match the source configuration.

## C. Daily RankIC reproduction

L5_DAILY_RANKIC_REPRODUCTION = PASS
L20_DAILY_RANKIC_REPRODUCTION = PASS
Each daily value is Spearman correlation across the saved per-instrument mean prediction (arithmetic mean of seeds 17, 42, 2026) and its saved aligned label. The source run did not include daily RankIC files, so the reconstructed ordered series was checked against the saved COMMON aggregate, year, seed, and top-tail summaries.
L5 daily series SHA-256: 93d349861896d7ea2182cb566756ddfc8cbf8df3eee0560e535ba5a35dcf709d; mean RankIC 0.012300900579.
L20 daily series SHA-256: fe3b9b8cf7400cba29cdbfc14704118a69cdf28e3eaf4527d25b00e0ce21807d; mean RankIC 0.028621734914.

## D. Bootstrap implementation audit

Sampling uses ordered daily RankIC values, consecutive non-overlapping 20-day blocks (including the final 12-date block), 60 block draws with replacement per resample, 2000 resamples, and NumPy default_rng seed 20260815. Each sampled mean uses the full concatenated blocks. The 2.5% and 97.5% endpoints use numpy.quantile's default linear method.

## E. Full bootstrap distribution

| Horizon | Mean | Std | 2.5% | 97.5% | Frac >0 | Frac <=0 | Prior CI lower | Prior CI upper |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L5 | 0.012348615 | 0.008153669 | -0.003732658 | 0.028238066 | 0.933000 | 0.067000 | -0.003732658 | 0.028238066 |
| L20 | 0.028531681 | 0.015041366 | -0.000817379 | 0.057643881 | 0.971000 | 0.029000 | -0.000817379 | 0.057643881 |

All 4000 sample means (2000 for each horizon) are saved in bootstrap_sample_means.csv.
bootstrap_std is the sample standard deviation (ddof=1). Fractions use direct Boolean counts over the saved sample means; gt-zero plus le-zero equals 1 for each horizon.

## F. Prior probability-field audit

PRIOR_BOOTSTRAP_PROBABILITY_FIELD = BUGGED_CALCULATION

| Field | Prior Value | Intended Meaning | Actual Calculation | Correct Recomputed Value | Audit Result |
|---|---:|---|---|---:|---|
| P(mean RankIC > 0) | 0.0 | Fraction of bootstrap means strictly above zero | int((means > 0).mean()), then positive_count / N_BOOTSTRAPS (runtime intermediate type int) | 0.971000 | BUGGED_CALCULATION |

Evidence: trading_system/experiments/slower_horizon_label_qualification_v1.py lines 566-582 assign int((means > 0).mean()) to positive_count. The Boolean mean is numpy.float64, the cast value is int, and lines 1173-1181 map positive_count / N_BOOTSTRAPS into p_mean_rank_ic_gt_0. The mapped value is float. The source writes the CSV with bootstrap.to_csv(..., index=False) and the report table with bootstrap.to_markdown(index=False): the prior CSV shows 0.0 and Markdown shows 0. Formatting did not cause the calculation error; output mapping sends the bugged value to the intended column.

## G. CI reproduction

L5_BOOTSTRAP_CI_REPRODUCTION = PASS
L20_BOOTSTRAP_CI_REPRODUCTION = PASS
The recomputed endpoints match the prior values within 1e-12. Date order, block construction, RNG, and percentile convention match the recorded implementation.

## H. Original L20 gate reproduction

| Gate | Rule | Observed | Status |
|---|---|---:|---|
| H1 | label formula and horizon-specific purge audit pass | 100 label rows; 5 purged folds | PASS |
| H2 | candidate RankIC > 0 | 0.028621734914 | PASS |
| H3 | 95% date-level bootstrap CI lower > 0 | -0.000817379177 | FAIL |
| H4 | positive RankIC in >=4/5 years | 5/5; worst year 0.002524562 | PASS |
| H5 | positive RankIC in 3/3 seeds | 3/3; seed std 0.001576654 | PASS |
| H6 | candidate RankIC / aligned L5 RankIC >= 0.70 | 2.326799955 | PASS |
| H7 | overall top-bottom decile spread > 0 and positive in >=4/5 years | 0.023014949; positive years 5/5 | PASS |
| H8 | coverage >=0.99, score std >0, non-degenerate scores | coverage=1.000000; score_std=0.012540451; unique=265.458 | PASS |

## I. L20 near-qualification table

| Metric | Observed | Required | Status |
|---|---:|---:|---|
| RankIC | 0.028621735 | >0 | PASS |
| Positive years | 5/5 | >=4/5 | PASS |
| Positive seeds | 3/3 | 3/3 | PASS |
| RankIC retention vs L5 | 2.326800 | >=0.70 | PASS |
| Top-bottom spread | 0.023014949; 5/5 years | >0 and >=4/5 years | PASS |
| Coverage | 1.000000 | >=0.99 | PASS |
| Bootstrap CI lower | -0.000817379177 | >0 | FAIL |

H3 is the only failing formal gate. H1, H2, H4, H5, H6, H7, and H8 reproduce as PASS.

L20 diagnostics: RankIC IR 0.187712; worst-year RankIC 0.002525; positive years 5/5; positive seeds 3/3 (seed std 0.001576654); top-minus-bottom spread 0.023014949; coverage 1.000000; score std 0.012540451; adjacent rank autocorrelation 0.912558; Top5 turnover 0.328967.

## J. Formal inference decision

L20Inference_v1 = NOT_QUALIFIED
LabelHorizon_v1 = NO_QUALIFIED_SLOWER_HORIZON
TASK_STATUS = COMPLETE
The decision uses the unrounded recomputed lower endpoint and the unchanged strict gate CI lower > 0.
The L10, L20, and intermediate-horizon search axes are closed after this failed confirmation.

## K. Three-round closure status

RESEARCH_ROUNDS_USED = 1
RESEARCH_ROUNDS_REMAINING = 2

If L20 qualifies, Round 2 is one matched L20 strategy qualification and Round 3 is final production-readiness validation. If L20 fails, Round 2 is one slower-alpha factor study and Round 3 is one final integrated strategy qualification. No fourth round is permitted.

## L. Limitations

COMMON_OOF_DATES = 1192; years = 5; seeds = 3; bootstrap block = 20 trading days. Stock-date rows are not independent: same-day stocks share shocks, L20 labels overlap over 20 trading days, and inference is therefore performed at date level with a 20-day block bootstrap. The universe is static CSI300 membership; the point-in-time nominal-price filter remains blocked.

## M. Next task

SLOWER_ALPHA_FACTOR_STUDY

No Round 2 work or strategy backtest was run. No production label, model alias, or strategy alias was changed.
