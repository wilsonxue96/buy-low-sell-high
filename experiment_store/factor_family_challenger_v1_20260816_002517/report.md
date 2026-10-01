# Factor Family Challenger v1 正式实验报告

生成时间：2026-08-16T00:43:59
run：`factor_family_challenger_v1_20260816_002517`

## A. Executive conclusion

基线为 Alpha158-only；E1–E4 只增加对应的单一 factor family。

| family   | features                                    |   baseline_rank_ic |   candidate_rank_ic |   candidate_pearson_ic |   rank_ic_ir |   delta_rank_ic |     ci_lower |    ci_upper |   positive_years |   worst_year_delta |    seed_std | decision   |
|:---------|:--------------------------------------------|-------------------:|--------------------:|-----------------------:|-------------:|----------------:|-------------:|------------:|-----------------:|-------------------:|------------:|:-----------|
| F1       | RESMOM20,RESMOM40,RESMOM60,RESREV5,RESREV10 |          0.0335368 |           0.0335368 |              0.0564306 |     0.216616 |     0           |  0           | 0           |                0 |        0           | 0           | FAIL       |
| F2       | FIP_ID20,FIP_ID40,POS_RATIO20               |          0.0335368 |           0.0334713 |              0.0567546 |     0.215035 |    -6.54301e-05 | -0.00113882  | 0.000955684 |                2 |       -0.000886774 | 0.000494525 | RESEARCH   |
| F3       | VOL20,VOL60,IVOL20,IVOL60,MAX20             |          0.0335368 |           0.0344871 |              0.0541838 |     0.231854 |     0.000950302 | -0.00387275  | 0.00543645  |                2 |       -0.00166863  | 0.00047341  | RESEARCH   |
| F4       | AMIHUD20,TURN20,TURN_PERSIST20              |          0.0335368 |           0.0422258 |              0.0623935 |     0.282421 |     0.00868901  |  0.000251255 | 0.0167719   |                4 |       -0.0082041   | 0.000626892 | RESEARCH   |

Promotion decisions: F1: FAIL, F2: RESEARCH, F3: RESEARCH, F4: RESEARCH

## B. Factor definitions and leakage audit

公式、窗口、依赖、min_periods、return_price_field、adjustment_type 和 missing policy 见 `factor_definitions.json`。
所有 rolling/shift/pct_change 按 instrument 隔离；外部 market benchmark 缺失时 F1/IVOL 为 NaN，没有横截面平均 fallback。
future perturbation、cross-instrument isolation、column determinism 由 `tests/unit/test_factor_family_challenger.py` 覆盖。

## C. Data and coverage

market benchmark: market_benchmark_return_unavailable; F1 and IVOL remain NaN by policy
price_lt_100_diagnostic: unavailable（supplied local panel does not version PIT nominal versus adjusted price）

| scope   |   year | family   | factor_name    |   valid_ratio |   valid_rows |   rows | missing_reason                      |
|:--------|-------:|:---------|:---------------|--------------:|-------------:|-------:|:------------------------------------|
| overall |    nan | F1       | RESMOM20       |      0        |            0 | 582956 | market_benchmark_return_unavailable |
| overall |    nan | F1       | RESMOM40       |      0        |            0 | 582956 | market_benchmark_return_unavailable |
| overall |    nan | F1       | RESMOM60       |      0        |            0 | 582956 | market_benchmark_return_unavailable |
| overall |    nan | F1       | RESREV5        |      0        |            0 | 582956 | market_benchmark_return_unavailable |
| overall |    nan | F1       | RESREV10       |      0        |            0 | 582956 | market_benchmark_return_unavailable |
| overall |    nan | F2       | FIP_ID20       |      0.990634 |       577496 | 582956 | available_or_native_nan             |
| overall |    nan | F2       | FIP_ID40       |      0.981268 |       572036 | 582956 | available_or_native_nan             |
| overall |    nan | F2       | POS_RATIO20    |      0.991102 |       577769 | 582956 | available_or_native_nan             |
| overall |    nan | F3       | VOL20          |      0.990634 |       577496 | 582956 | available_or_native_nan             |
| overall |    nan | F3       | VOL60          |      0.971902 |       566576 | 582956 | available_or_native_nan             |
| overall |    nan | F3       | IVOL20         |      0        |            0 | 582956 | market_benchmark_return_unavailable |
| overall |    nan | F3       | IVOL60         |      0        |            0 | 582956 | market_benchmark_return_unavailable |
| overall |    nan | F3       | MAX20          |      0.990634 |       577496 | 582956 | available_or_native_nan             |
| overall |    nan | F4       | AMIHUD20       |      0.990634 |       577496 | 582956 | available_or_native_nan             |
| overall |    nan | F4       | TURN20         |      0.991102 |       577769 | 582956 | available_or_native_nan             |
| overall |    nan | F4       | TURN_PERSIST20 |      0.997658 |       581591 | 582956 | available_or_native_nan             |

## D. Frozen training capacity

每个 fold × seed 的 `best_iteration` 只由 Alpha158-only 内层验证决定；该值被复用于 E0–E4。详见 `best_iterations.csv`。

## E. Year and seed breakdown

| family   |   year |   baseline_rank_ic |   candidate_rank_ic |   delta_rank_ic |
|:---------|-------:|-------------------:|--------------------:|----------------:|
| F1       |   2021 |         0.0503738  |          0.0503738  |     0           |
| F1       |   2022 |         0.0430311  |          0.0430311  |     0           |
| F1       |   2023 |        -0.00234488 |         -0.00234488 |     0           |
| F1       |   2024 |         0.049969   |          0.049969   |     0           |
| F1       |   2025 |         0.0266138  |          0.0266138  |     0           |
| F2       |   2021 |         0.0503738  |          0.0506285  |     0.000254721 |
| F2       |   2022 |         0.0430311  |          0.042776   |    -0.000255144 |
| F2       |   2023 |        -0.00234488 |         -0.00126638 |     0.0010785   |
| F2       |   2024 |         0.049969   |          0.0490822  |    -0.000886774 |
| F2       |   2025 |         0.0266138  |          0.0260959  |    -0.000517909 |
| F3       |   2021 |         0.0503738  |          0.0489866  |    -0.00138711  |
| F3       |   2022 |         0.0430311  |          0.0413625  |    -0.00166863  |
| F3       |   2023 |        -0.00234488 |          0.00170464 |     0.00404952  |
| F3       |   2024 |         0.049969   |          0.0543066  |     0.00433762  |
| F3       |   2025 |         0.0266138  |          0.0260498  |    -0.000563983 |
| F4       |   2021 |         0.0503738  |          0.0576429  |     0.00726914  |
| F4       |   2022 |         0.0430311  |          0.0560068  |     0.0129757   |
| F4       |   2023 |        -0.00234488 |          0.0245591  |     0.026904    |
| F4       |   2024 |         0.049969   |          0.054545   |     0.00457596  |
| F4       |   2025 |         0.0266138  |          0.0184097  |    -0.0082041   |

| family   |   seed |   baseline_rank_ic |   candidate_rank_ic |   delta_rank_ic |
|:---------|-------:|-------------------:|--------------------:|----------------:|
| F1       |     17 |          0.0336395 |           0.0336395 |     0           |
| F1       |     42 |          0.0345387 |           0.0345387 |     0           |
| F1       |   2026 |          0.0324321 |           0.0324321 |     0           |
| F2       |     17 |          0.0336395 |           0.0331865 |    -0.000452999 |
| F2       |     42 |          0.0345387 |           0.0343038 |    -0.000234823 |
| F2       |   2026 |          0.0324321 |           0.0329236 |     0.000491532 |
| F3       |     17 |          0.0336395 |           0.0344188 |     0.000779266 |
| F3       |     42 |          0.0345387 |           0.0351248 |     0.000586179 |
| F3       |   2026 |          0.0324321 |           0.0339175 |     0.00148546  |
| F4       |     17 |          0.0336395 |           0.0423631 |     0.00872361  |
| F4       |     42 |          0.0345387 |           0.0425842 |     0.00804553  |
| F4       |   2026 |          0.0324321 |           0.04173   |     0.00929788  |

## F. IC decay, redundancy and controls

`factor_ic_decay.csv` 提供 1/3/5/10/20d primitive diagnostic IC；5–10d model-style diagnostic 位于 `style_compatibility.csv`。
`factor_redundancy.csv` 只使用每个 outer fold 的训练期，包含每个 challenger 与每一列 Alpha158 的平均横截面 Spearman、最大相关、重复/比例/每日 rank-equivalent 检查。
redundancy rows: 12560; decay rows: 80.
duplicate/shuffle engineering controls: `controls.json`。

## G. Limitations and failure analysis

本地面板的 CSI300 universe 是静态股票集合，不是历史 point-in-time 成分；成交额单位和复权元数据来自现有字段约定，adjustment 仍标记为 as_supplied_unverified。
没有在本轮重写 strategy、portfolio、execution、cost、标签 horizon 或模型超参数。MAX20 未做 PIT 涨跌停调整，limit_adjusted_MAX = not implemented。
任何 RESEARCH/FAIL 结论只按固定门槛解释为信息不足、跨年不稳定或数据不可用，不据此搜索组合；下一轮组合实验需另开 run。

## H. Failure analysis

- F1：implementation/data limitation。当前 snapshot 没有可用的 PIT CSI300 benchmark return，因此五个 residual factor 和两个 IVOL 保持 NaN；未用横截面均值替代。
- F2：weak raw signal / unstable across years。总体 ΔRankIC 略为负，只有 2/5 年和 1/3 seed 为正，bootstrap 区间跨 0。
- F3：coverage limitation / regime dependence。IVOL 因同一 benchmark 缺失不可用；VOL/MAX 的增量主要出现在 2023–2024，未通过 G1/G3/G6。
- F4：single-year concentration / market-regime dependence。2021–2024 为正但 2025 转负，正增量贡献超过 50%，因此即使 bootstrap 下界为正也保持 RESEARCH。
