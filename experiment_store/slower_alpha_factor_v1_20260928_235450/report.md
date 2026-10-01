# Round 2/3 — Slower-alpha factor qualification v1

## A. Executive conclusion

```text
SlowAlphaFactor_v1 = NO_QUALIFIED_SLOW_FACTOR
FactorLibrary_v3 = NOT_CREATED
LabelHorizon_v2 = NOT_PROMOTED
ROUND3_ROUTE = FINAL_PROGRAM_CLOSURE_QUALIFICATION
TASK_STATUS = COMPLETE
```

B0 reproduced on the frozen 1,192 common dates. The exact canonical implementations for all three preregistered candidates could not be uniquely resolved. They are recorded as UNAVAILABLE, and no formulas or prediction files were fabricated.

## B. Three-round governance status

Research Round 2 of 3 is recorded. One research round remains; Round 3 is mandatory and final. No Round 4 is allowed. Since no candidate passed provenance gate G1, Round 3 routes to final program closure qualification. Round 3 was not executed.

## C. Frozen research state

Alpha158 + AMIHUD20 + IVOL20; execution-aligned L20 label `close(t+20)/open(t+1)-1`; LightGBM regression; expanding window; frozen seeds 17/42/2026; 2021–2025 outer years; daily median fill, MAD winsorization and daily z-score; existing neutralization behavior disabled. The L20 purge audit was reused unchanged.

## D. B0 L20 reproduction

Source run: `experiment_store/slower_horizon_label_v1_20260922_234123`. The saved OOF file hash matches exactly; the source inference confirmation reports 1192 common dates. All baseline comparisons passed the registered tolerances. The lower absolute bootstrap CI remains negative, so B0 itself is not qualified under the original H3 rule.

| metric                             | observed               | expected        | result |
| ---------------------------------- | ---------------------- | --------------- | ------ |
| rank_ic                            | 0.028621734914092454   | 0.028621734914  | PASS   |
| rank_ic_ir                         | 0.1877120487800588     | 0.187712        | PASS   |
| worst_year_rank_ic                 | 0.0025245622686875     | 0.002524562     | PASS   |
| top_minus_bottom_decile_spread     | 0.023014949474252      | 0.023014949     | PASS   |
| adjacent_date_rank_autocorrelation | 0.9125578123878438     | 0.912558        | PASS   |
| top5_membership_turnover           | 0.3289672544080604     | 0.328967        | PASS   |
| bootstrap_ci_lower                 | -0.0008173791768358841 | -0.000817379177 | PASS   |

## E. Candidate provenance

No exact canonical implementation was found for MOM40_SKIP5 or ER40. `HIGH120` has a nearby prior feature, `DIST_HIGH120`, but no alias record resolves the different name; other current implementations also differ in input field/window. Per the task rule this is ambiguous and remains UNAVAILABLE.

## F. Primitive coverage / redundancy

All candidate primitive and redundancy metrics are NOT COMPUTED because the candidate implementations are unavailable. No candidate-specific preprocessing was applied.

## G. Common-date model comparison

| model_variant | candidate   | status      | rank_ic              | rank_ic_ir         | prediction_coverage | worst_year_rank_ic | positive_years | positive_seeds | top5_turnover      | adjacent_date_rank_autocorrelation |
| ------------- | ----------- | ----------- | -------------------- | ------------------ | ------------------- | ------------------ | -------------- | -------------- | ------------------ | ---------------------------------- |
| B0            | BASE        | REPRODUCED  | 0.028621734914092454 | 0.1877120487800588 | 1.0                 | 0.0025245622686875 | 5.0            | 3.0            | 0.3289672544080604 | 0.9125578123878438                 |
| B1            | MOM40_SKIP5 | UNAVAILABLE | —                    | —                  | —                   | —                  | —              | —              | —                  | —                                  |
| B2            | ER40        | UNAVAILABLE | —                    | —                  | —                   | —                  | —              | —              | —                  | —                                  |
| B3            | HIGH120     | UNAVAILABLE | —                    | —                  | —                   | —                  | —              | —              | —                  | —                                  |

B1–B3 prediction artifacts were omitted under the explicit unavailable-candidate rule. No fourth candidate, variant, bundle, or strategy backtest was run.

## H. Year robustness

| model_variant | candidate   | year | rank_ic            | rank_ic_ir         | positive_rank_ic | top5_future_label_mean | top10_future_label_mean | top_decile_mean      | bottom_decile_mean    | top_minus_bottom_spread | status      |
| ------------- | ----------- | ---- | ------------------ | ------------------ | ---------------- | ---------------------- | ----------------------- | -------------------- | --------------------- | ----------------------- | ----------- |
| B0            | BASE        | 2021 | 0.0319663624390081 | 0.1788268776372832 | True             | 0.04466200524510154    | 0.037633170465871175    | 0.02612322566519024  | 0.0015180905138003787 | 0.024605135151389856    | REPRODUCED  |
| B0            | BASE        | 2022 | 0.071246113837869  | 0.4410869375893411 | True             | 0.020126867452355566   | 0.01408447677195877     | 0.015350508288089839 | -0.01272911758075544  | 0.02807962586884528     | REPRODUCED  |
| B0            | BASE        | 2023 | 0.0071468273597851 | 0.051767780246894  | True             | 0.01936964238368804    | 0.01904338364809475     | 0.012439667545568203 | -0.006045030826776119 | 0.018484698372344323    | REPRODUCED  |
| B0            | BASE        | 2024 | 0.0025245622686875 | 0.0168209408128224 | True             | 0.04870302955073229    | 0.03974805682046471     | 0.0337871258504823   | 0.019850605456056682  | 0.013936520394425618    | REPRODUCED  |
| B0            | BASE        | 2025 | 0.0303463950944596 | 0.2642438062221086 | True             | 0.035606900682496424   | 0.03689535829519247     | 0.04418799213437523  | 0.013633877651407146  | 0.03055411448296808     | REPRODUCED  |
| B1            | MOM40_SKIP5 | 2021 | —                  | —                  | —                | —                      | —                       | —                    | —                     | —                       | UNAVAILABLE |
| B1            | MOM40_SKIP5 | 2022 | —                  | —                  | —                | —                      | —                       | —                    | —                     | —                       | UNAVAILABLE |
| B1            | MOM40_SKIP5 | 2023 | —                  | —                  | —                | —                      | —                       | —                    | —                     | —                       | UNAVAILABLE |
| B1            | MOM40_SKIP5 | 2024 | —                  | —                  | —                | —                      | —                       | —                    | —                     | —                       | UNAVAILABLE |
| B1            | MOM40_SKIP5 | 2025 | —                  | —                  | —                | —                      | —                       | —                    | —                     | —                       | UNAVAILABLE |
| B2            | ER40        | 2021 | —                  | —                  | —                | —                      | —                       | —                    | —                     | —                       | UNAVAILABLE |
| B2            | ER40        | 2022 | —                  | —                  | —                | —                      | —                       | —                    | —                     | —                       | UNAVAILABLE |
| B2            | ER40        | 2023 | —                  | —                  | —                | —                      | —                       | —                    | —                     | —                       | UNAVAILABLE |
| B2            | ER40        | 2024 | —                  | —                  | —                | —                      | —                       | —                    | —                     | —                       | UNAVAILABLE |
| B2            | ER40        | 2025 | —                  | —                  | —                | —                      | —                       | —                    | —                     | —                       | UNAVAILABLE |
| B3            | HIGH120     | 2021 | —                  | —                  | —                | —                      | —                       | —                    | —                     | —                       | UNAVAILABLE |
| B3            | HIGH120     | 2022 | —                  | —                  | —                | —                      | —                       | —                    | —                     | —                       | UNAVAILABLE |
| B3            | HIGH120     | 2023 | —                  | —                  | —                | —                      | —                       | —                    | —                     | —                       | UNAVAILABLE |
| B3            | HIGH120     | 2024 | —                  | —                  | —                | —                      | —                       | —                    | —                     | —                       | UNAVAILABLE |
| B3            | HIGH120     | 2025 | —                  | —                  | —                | —                      | —                       | —                    | —                     | —                       | UNAVAILABLE |

## I. Seed robustness

| model_variant | candidate   | seed | seed_rank_ic       | positive | coverage | score_std          | status      |
| ------------- | ----------- | ---- | ------------------ | -------- | -------- | ------------------ | ----------- |
| B0            | BASE        | 17   | 0.0285472148137909 | True     | 1.0      | 0.0130741319840109 | REPRODUCED  |
| B0            | BASE        | 42   | 0.0268646852720125 | True     | 1.0      | 0.012636891836322  | REPRODUCED  |
| B0            | BASE        | 2026 | 0.0300155678970927 | True     | 1.0      | 0.0122200912636678 | REPRODUCED  |
| B1            | MOM40_SKIP5 | 17   | —                  | —        | —        | —                  | UNAVAILABLE |
| B1            | MOM40_SKIP5 | 42   | —                  | —        | —        | —                  | UNAVAILABLE |
| B1            | MOM40_SKIP5 | 2026 | —                  | —        | —        | —                  | UNAVAILABLE |
| B2            | ER40        | 17   | —                  | —        | —        | —                  | UNAVAILABLE |
| B2            | ER40        | 42   | —                  | —        | —        | —                  | UNAVAILABLE |
| B2            | ER40        | 2026 | —                  | —        | —        | —                  | UNAVAILABLE |
| B3            | HIGH120     | 17   | —                  | —        | —        | —                  | UNAVAILABLE |
| B3            | HIGH120     | 42   | —                  | —        | —        | —                  | UNAVAILABLE |
| B3            | HIGH120     | 2026 | —                  | —        | —        | —                  | UNAVAILABLE |

## J. Absolute bootstrap

| model_variant | candidate   | mean                | std                  | q_0_025                | q_0_975             | fraction_mean_gt_zero | fraction_mean_le_zero | n_resamples | block_size | seed     | n_dates | status      |
| ------------- | ----------- | ------------------- | -------------------- | ---------------------- | ------------------- | --------------------- | --------------------- | ----------- | ---------- | -------- | ------- | ----------- |
| B0            | BASE        | 0.02853168145256167 | 0.015041365506141867 | -0.0008173791768358841 | 0.05764388070200152 | 0.971                 | 0.029                 | 2000        | 20         | 20260815 | 1192    | REPRODUCED  |
| B1            | MOM40_SKIP5 | —                   | —                    | —                      | —                   | —                     | —                     | 2000        | 20         | 20260815 | 1192    | UNAVAILABLE |
| B2            | ER40        | —                   | —                    | —                      | —                   | —                     | —                     | 2000        | 20         | 20260815 | 1192    | UNAVAILABLE |
| B3            | HIGH120     | —                   | —                    | —                      | —                   | —                     | —                     | 2000        | 20         | 20260815 | 1192    | UNAVAILABLE |

All 2,000 B0 sample means are saved. Bootstrap sign fractions use direct Boolean means: `mean(samples > 0)` and `mean(samples <= 0)`. Candidate absolute bootstraps were not run.

## K. Paired incremental bootstrap

| candidate   | mean_delta_rankic | ci_lower | ci_upper | fraction_delta_mean_gt_zero | n_resamples | block_size | seed     | status      |
| ----------- | ----------------- | -------- | -------- | --------------------------- | ----------- | ---------- | -------- | ----------- |
| MOM40_SKIP5 | —                 | —        | —        | —                           | 2000        | 20         | 20260815 | UNAVAILABLE |
| ER40        | —                 | —        | —        | —                           | 2000        | 20         | 20260815 | UNAVAILABLE |
| HIGH120     | —                 | —        | —        | —                           | 2000        | 20         | 20260815 | UNAVAILABLE |

No paired deltas can be formed without challenger predictions. The paired delta artifact records each common date with null candidate values and UNAVAILABLE status.

## L. Top-tail diagnostics

| model_variant | candidate   | period  | n_days | status      | top5_future_label_mean | top10_future_label_mean | top_decile_future_label_mean | bottom_decile_future_label_mean | top_minus_bottom_decile_spread | top5_minus_universe_mean | top10_minus_universe_mean |
| ------------- | ----------- | ------- | ------ | ----------- | ---------------------- | ----------------------- | ---------------------------- | ------------------------------- | ------------------------------ | ------------------------ | ------------------------- |
| B0            | BASE        | OVERALL | 1192.0 | REPRODUCED  | 0.033672394847614216   | 0.029369544710771835    | 0.026093601585712136         | 0.003078652111460039            | 0.023014949474252092           | 0.02271859570288713      | 0.018415745566044753      |
| B0            | BASE        | 2021    | 243.0  | REPRODUCED  | 0.04466200524510154    | 0.037633170465871175    | 0.02612322566519024          | 0.0015180905138003787           | 0.024605135151389856           | 0.03337379971239016      | 0.026344964933159805      |
| B0            | BASE        | 2022    | 242.0  | REPRODUCED  | 0.020126867452355566   | 0.01408447677195877     | 0.015350508288089839         | -0.01272911758075544            | 0.02807962586884528            | 0.01976232633734518      | 0.013719935656948378      |
| B0            | BASE        | 2023    | 242.0  | REPRODUCED  | 0.01936964238368804    | 0.01904338364809475     | 0.012439667545568203         | -0.006045030826776119           | 0.018484698372344323           | 0.0205477777367153       | 0.02022151900112201       |
| B0            | BASE        | 2024    | 242.0  | REPRODUCED  | 0.04870302955073229    | 0.03974805682046471     | 0.0337871258504823           | 0.019850605456056682            | 0.013936520394425618           | 0.02568920044500133      | 0.016734227714733752      |
| B0            | BASE        | 2025    | 223.0  | REPRODUCED  | 0.035606900682496424   | 0.03689535829519247     | 0.04418799213437523          | 0.013633877651407146            | 0.03055411448296808            | 0.013447986789765451     | 0.014736444402461494      |
| B1            | MOM40_SKIP5 | OVERALL | —      | UNAVAILABLE | —                      | —                       | —                            | —                               | —                              | —                        | —                         |
| B1            | MOM40_SKIP5 | 2021    | —      | UNAVAILABLE | —                      | —                       | —                            | —                               | —                              | —                        | —                         |
| B1            | MOM40_SKIP5 | 2022    | —      | UNAVAILABLE | —                      | —                       | —                            | —                               | —                              | —                        | —                         |
| B1            | MOM40_SKIP5 | 2023    | —      | UNAVAILABLE | —                      | —                       | —                            | —                               | —                              | —                        | —                         |
| B1            | MOM40_SKIP5 | 2024    | —      | UNAVAILABLE | —                      | —                       | —                            | —                               | —                              | —                        | —                         |
| B1            | MOM40_SKIP5 | 2025    | —      | UNAVAILABLE | —                      | —                       | —                            | —                               | —                              | —                        | —                         |
| B2            | ER40        | OVERALL | —      | UNAVAILABLE | —                      | —                       | —                            | —                               | —                              | —                        | —                         |
| B2            | ER40        | 2021    | —      | UNAVAILABLE | —                      | —                       | —                            | —                               | —                              | —                        | —                         |
| B2            | ER40        | 2022    | —      | UNAVAILABLE | —                      | —                       | —                            | —                               | —                              | —                        | —                         |
| B2            | ER40        | 2023    | —      | UNAVAILABLE | —                      | —                       | —                            | —                               | —                              | —                        | —                         |
| B2            | ER40        | 2024    | —      | UNAVAILABLE | —                      | —                       | —                            | —                               | —                              | —                        | —                         |
| B2            | ER40        | 2025    | —      | UNAVAILABLE | —                      | —                       | —                            | —                               | —                              | —                        | —                         |
| B3            | HIGH120     | OVERALL | —      | UNAVAILABLE | —                      | —                       | —                            | —                               | —                              | —                        | —                         |
| B3            | HIGH120     | 2021    | —      | UNAVAILABLE | —                      | —                       | —                            | —                               | —                              | —                        | —                         |
| B3            | HIGH120     | 2022    | —      | UNAVAILABLE | —                      | —                       | —                            | —                               | —                              | —                        | —                         |
| B3            | HIGH120     | 2023    | —      | UNAVAILABLE | —                      | —                       | —                            | —                               | —                              | —                        | —                         |
| B3            | HIGH120     | 2024    | —      | UNAVAILABLE | —                      | —                       | —                            | —                               | —                              | —                        | —                         |
| B3            | HIGH120     | 2025    | —      | UNAVAILABLE | —                      | —                       | —                            | —                               | —                              | —                        | —                         |

## M. Prediction persistence / overlap

| model_variant | candidate   | adjacent_rank_autocorrelation | lag5_rank_correlation | lag10_rank_correlation | top5_turnover      | top10_turnover     | status      |
| ------------- | ----------- | ----------------------------- | --------------------- | ---------------------- | ------------------ | ------------------ | ----------- |
| B0            | BASE        | 0.9125578123878438            | 0.7367042296594294    | 0.6122977613667479     | 0.3289672544080604 | 0.2753148614609572 | REPRODUCED  |
| B1            | MOM40_SKIP5 | —                             | —                     | —                      | —                  | —                  | UNAVAILABLE |
| B2            | ER40        | —                             | —                     | —                      | —                  | —                  | UNAVAILABLE |
| B3            | HIGH120     | —                             | —                     | —                      | —                  | —                  | UNAVAILABLE |

Daily B0-versus-candidate prediction-map overlap is NOT EVALUABLE for every candidate.

## N. Feature importance

B0 importance is retained from the frozen source, including AMIHUD20/IVOL20 context. Candidate gain/split share and rank are unavailable because no challenger model was fit.

## O. Model complexity

B0 tree complexity is retained from the frozen source. Challenger complexity is unavailable because no challenger model was fit.

## P. Explicit G1–G10 matrix

| Candidate   | Gate | Type | Rule                                                                    | Observed                                                 | Result        |
| ----------- | ---- | ---- | ----------------------------------------------------------------------- | -------------------------------------------------------- | ------------- |
| MOM40_SKIP5 | G1   | HARD | Exact canonical implementation resolved                                 | UNAVAILABLE: exact implementation unresolved             | FAIL          |
| MOM40_SKIP5 | G2   | HARD | Raw/post-preprocess coverage >=0.95 and nonzero-dispersion dates >=0.99 | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |
| MOM40_SKIP5 | G3   | HARD | Candidate absolute L20 RankIC > 0                                       | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |
| MOM40_SKIP5 | G4   | HARD | Absolute 95% date-bootstrap CI lower > 0                                | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |
| MOM40_SKIP5 | G5   | HARD | Positive candidate RankIC in 5/5 years                                  | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |
| MOM40_SKIP5 | G6   | HARD | Positive candidate RankIC in 3/3 seeds                                  | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |
| MOM40_SKIP5 | G7   | HARD | Positive top-minus-bottom spread overall and in 5/5 years               | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |
| MOM40_SKIP5 | G8   | HARD | Prediction coverage >=0.99, score std >0, non-degenerate scores         | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |
| MOM40_SKIP5 | G9   | HARD | Candidate RankIC - B0 RankIC > 0                                        | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |
| MOM40_SKIP5 | G10  | HARD | Paired 20-day block-bootstrap 95% CI lower for delta RankIC > 0         | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |
| ER40        | G1   | HARD | Exact canonical implementation resolved                                 | UNAVAILABLE: exact implementation unresolved             | FAIL          |
| ER40        | G2   | HARD | Raw/post-preprocess coverage >=0.95 and nonzero-dispersion dates >=0.99 | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |
| ER40        | G3   | HARD | Candidate absolute L20 RankIC > 0                                       | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |
| ER40        | G4   | HARD | Absolute 95% date-bootstrap CI lower > 0                                | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |
| ER40        | G5   | HARD | Positive candidate RankIC in 5/5 years                                  | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |
| ER40        | G6   | HARD | Positive candidate RankIC in 3/3 seeds                                  | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |
| ER40        | G7   | HARD | Positive top-minus-bottom spread overall and in 5/5 years               | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |
| ER40        | G8   | HARD | Prediction coverage >=0.99, score std >0, non-degenerate scores         | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |
| ER40        | G9   | HARD | Candidate RankIC - B0 RankIC > 0                                        | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |
| ER40        | G10  | HARD | Paired 20-day block-bootstrap 95% CI lower for delta RankIC > 0         | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |
| HIGH120     | G1   | HARD | Exact canonical implementation resolved                                 | UNAVAILABLE: exact implementation unresolved             | FAIL          |
| HIGH120     | G2   | HARD | Raw/post-preprocess coverage >=0.95 and nonzero-dispersion dates >=0.99 | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |
| HIGH120     | G3   | HARD | Candidate absolute L20 RankIC > 0                                       | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |
| HIGH120     | G4   | HARD | Absolute 95% date-bootstrap CI lower > 0                                | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |
| HIGH120     | G5   | HARD | Positive candidate RankIC in 5/5 years                                  | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |
| HIGH120     | G6   | HARD | Positive candidate RankIC in 3/3 seeds                                  | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |
| HIGH120     | G7   | HARD | Positive top-minus-bottom spread overall and in 5/5 years               | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |
| HIGH120     | G8   | HARD | Prediction coverage >=0.99, score std >0, non-degenerate scores         | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |
| HIGH120     | G9   | HARD | Candidate RankIC - B0 RankIC > 0                                        | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |
| HIGH120     | G10  | HARD | Paired 20-day block-bootstrap 95% CI lower for delta RankIC > 0         | NOT EVALUABLE: candidate has no canonical implementation | NOT_EVALUABLE |

G1 fails for each unresolved implementation; G2–G10 are NOT_EVALUABLE. These are the registered gates, with no additional qualification logic.

## Q. Final slow-factor decision

`SlowAlphaFactor_v1 = NO_QUALIFIED_SLOW_FACTOR`; `FactorLibrary_v3 = NOT_CREATED`; `LabelHorizon_v2 = NOT_PROMOTED`. Close slow-factor, L20 augmentation, and all factor/horizon research permanently.

## R. Round-3 route

`ROUND3_ROUTE = FINAL_PROGRAM_CLOSURE_QUALIFICATION`. Round 3 is the only remaining task and was not executed here.

## S. Limitations

Static CSI300; PIT nominal-price filter blocked; only the three preregistered slow candidates were considered and their exact implementations were unresolved; no factor combinations; L20 labels overlap 20 trading days; five OOF years; same LightGBM family/capacity/window. B0 inference is date-level, but this Round 2 did not fit challenger models.

## T. Next task

Execute `FINAL_PROGRAM_CLOSURE_QUALIFICATION` as Round 3. It is the final research round; do not execute a Round 4.

### Three-round closure status

```text
RESEARCH_ROUNDS_USED = 2
RESEARCH_ROUNDS_REMAINING = 1
ROUND3_IS_FINAL = TRUE
NO_ROUND4_ALLOWED = TRUE
PRICE_LT_100_FILTER_STATUS = BLOCKED
```
