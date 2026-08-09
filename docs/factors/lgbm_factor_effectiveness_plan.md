# Alpha158 + AlphaPulse + QuantEdge 因子库的 LGBM 有效性诊断与改进计划

> 审阅日期：2026-08-05  
> 适用范围：只研究因子对 LGBM 截面预测的有效性，不研究选股策略、持仓、调仓、成本或成交。  
> 执行对象：Luna。执行时必须按阶段顺序推进，不能跳过 P0/P1 直接新增因子。

## 1. 结论先行

当前仓库还不能可靠回答“158 + Pulse + QuantEdge 是否比 Alpha158 更适合 LGBM”。最主要的原因不是缺少新因子，而是自定义因子的时间序列计算、标签、训练切分和模型评估存在会改变结论的基础问题。

现阶段应采用以下判断：

1. 旧报告中“Alpha158 + Custom 的 RankIC 为 0.0339”“Alpha158 + Pulse + QuantEdge 的 RankIC 为 0.032”等结果只能作为待复现线索，不能作为生产结论。
2. AlphaPulse 和 QuantEdge 大部分 `shift`、`pct_change`、`rolling` 没有按股票分组。在当前 `(date, symbol)` 排序的长表上，窗口会跨股票滚动；这会使一个股票的因子依赖同一天其他股票的价格。
3. QuantEdge 的“残差”和“行业中性”在默认调用中没有真实市场指数和行业数据，实际退化为普通收益、截面去中位数或其缩放版本；它们与 AlphaPulse 内部因子高度重复。
4. 旧 LGBM 对照主要计算整个面板的一次 Spearman，而不是每日截面 RankIC 的均值；部分训练和验证样本还发生重叠。
5. 当前最值得做的不是扩大 280 个左右的特征集合，而是先修正计算，再用相同样本、相同模型容量、时间滚动的 OOF 预测测量各因子族相对 Alpha158 的增量。

在完成 P0 和 P1 之前，RSRS、Pulse、QuantEdge 均应标记为 `unverified`；Alpha158 只作为基线，不代表它已经通过当前数据管道的完整审计。

## 2. 当前因子库盘点

### 2.1 实际组成

| 因子源 | 当前角色 | 当前观察 | 初步判断 |
|---|---|---|---|
| Alpha158 | 158 个 Qlib 技术因子，作为基线 | 价量、趋势、波动、位置类窗口很多，内部相关性高 | 可用作基线；不应仅凭单因子 IC 删减 |
| AlphaPulse | 第一批自定义价量因子 | 动量、波动、量价、均线、隔夜/日内、高低价位置 | 概念覆盖广，但与 Alpha158 重叠大，且时间序列计算错误 |
| QuantEdge | 第二批自定义因子 | 残差、流动性、风险、彩票/显著性；基本面函数为空 | 多个名称与实现不一致；默认残差化未发生；重复严重 |
| RSRS | 可选因子族 | 当前默认组合未启用；旧报告结论冲突 | 核心 rolling 同样跨股票，修复前隔离 |
| Fundamental | QuantEdge 文档声称支持 | `_value_factors`、`_profitability_factors`、`_investment_factors` 全部返回空字典 | 当前并不存在，不计入因子库 |

当前数量也发生了漂移：文档中曾出现 Custom=102/114、组合=260/272，2026-08-03 的实际评估为 Custom=122、组合=280，2026-08-05 的实验为 279。必须引入版本化 manifest，不能继续用“Custom”这个名称代表一个不固定的集合。

### 2.2 两条训练路径没有统一

- `run_backtest.py` 手工拼接 Alpha158、AlphaPulse、QuantEdge，并直接训练 `LGBMRegressor`。
- `trading_system/pipeline.py` 的主要数据集仍是 Qlib Alpha158；`factor_source` 更多是在记录筛选信息，并未形成统一的自定义特征 Dataset。
- `compare_lgbm.py`、`compare_lgbm_with_rsrs.py`、`evaluate_new_factors.py` 又各自实现了不同的标签、缺失值处理和指标。

本计划要求新增一个唯一的“因子集 × LGBM”研究入口。不要继续在旧脚本中分别修补并产生第四种口径。

## 3. 会使旧有效性结论失真的问题

### 3.1 P0：时间序列运算跨股票串线

`run_backtest.prepare_data_for_factors` 将数据排成 `(date, symbol)` 并 `sort_index()`。在这种顺序下，下面的调用都会沿“同日股票代码顺序”移动，而不是沿某只股票的交易日移动：

- `alpha_pulse.py:99-103` 的动量；
- `alpha_pulse.py:113-163` 的收益、波动和量价；
- `alpha_pulse.py:213-229` 的均线；
- `alpha_pulse.py:253` 的昨收与隔夜收益；
- `alpha_pulse.py:289-307` 的隔夜滚动统计；
- `alpha_pulse.py:421-446` 的高低价窗口；
- `quant_edge.py` 中几乎全部 `pct_change/shift/rolling/cov/corr`；
- `rsrs.py:151-161` 的 beta 和 R²。只有后续 z-score 按 instrument 分组，输入 beta 已经错误。

这可以解释当前报告中的几个异常现象：

- 需要 20/60 日历史的因子在评估窗口几乎立即达到 `valid_ratio=1.0`；
- `MOM5`、`MOM10` 等因子表现很强，但它们实际比较的常常是相邻股票的价格；
- 改变股票池或股票代码排序会改变单只股票的因子值。

这是阻断项。修复前不允许做任何 LGBM 因子集优劣结论。

### 3.2 P0：标签方向和标签定义不统一

- `run_backtest.py:378` 使用 `pct_change(-5)`，得到的是 `close[t] / close[t+5] - 1`，与常规未来收益方向相反。
- `scripts/evaluate_custom_factors_oos.py:34-39` 使用 `close[t+5] / close[t] - 1`。
- `cross_sectional_config(label_days=5)` 使用 `Ref($close, -5) / Ref($close, -1) - 1`，预测区间是另一种定义。
- Qlib Alpha158 默认 1 日标签又是另一套默认表达式。

不同报告的数值不能横向比较。主研究标签统一为：

```text
y[t, i] = close[t+5, i] / close[t, i] - 1
```

辅助稳健性标签为 1 日和 10 日，同样使用 `close[t+h] / close[t] - 1`。所有产物必须记录完整表达式，禁止只写 `5d label`。

### 3.3 P0：训练/验证泄漏与非截面评估

- `run_backtest.py:393-395` 的 validation 是训练区间的大子集，模型已经看过验证样本。
- `run_backtest.py:422`、旧 compare 脚本对整个面板计算一次 Spearman。这会把跨日期的量纲变化和时间效应混入截面排序能力。
- 5 日标签相邻日期高度重叠；普通 t 检验把每日 IC 当成独立样本，会显著高估显著性。
- `evaluate_new_factors.py:352-358` 按真实未来收益 `y_valid` 自身分组，所谓 long-short spread 与模型预测无关，因此各因子集结果几乎相同。该字段不得用于判断 LGBM。
- 旧实验常把 validation 同时用于模型选择和最终报告，没有真正锁定的 test。

主指标必须是逐日截面 Spearman：先对每天的 prediction 和 label 算 RankIC，再跨日期聚合。因子集比较使用同一天上的配对 `ΔRankIC_day`。

### 3.4 P0：股票池不是严格的历史 CSI300

`data_fetcher.create_instrument_files` 对 `csi300` 的实现是把本地所有非 ETF 的沪深股票写入文件，并没有写入逐日历史成分。下载入口又以调用当日的 CSI300 成分为主。由此带来：

- 名称为 `csi300`，实际可能是“当前成分股的历史数据”或“本地所有股票”；
- 退市、早期被剔除的股票可能缺失，产生幸存者偏差；
- Custom-only 和 Alpha158/common-sample 的股票池可能不同。

如果暂时无法获得 point-in-time 成分，实验必须显式命名为 `static_current_constituents`，并在所有因子集上使用完全相同的 `(date, symbol)` 样本。不能把结果写成历史 CSI300 结论。

### 3.5 因子名义与实现不一致

| 名称/家族 | 当前实现问题 | 对 LGBM 的影响 |
|---|---|---|
| `RES_REV_*`、`RES_MOM_*` | 默认未传 `market_index`，退化为普通收益反转/动量 | 与 Pulse/Alpha158 重复，不是新增残差信息 |
| `IND_NEUTRAL_REV_*` | 用全市场截面中位数代替行业；截面减常数不改变当日排序 | 名称误导，RankIC 与基础收益因子几乎相同 |
| `IVOL_*` | 无市场数据时退化成总波动 | 与 `VOLAT*`、`RESID_VOL_*` 重复 |
| `SKEW_RET_*` / `RET_SKEW_*` | 完全相同的 rolling skew | 精确重复 |
| `ON_MEANn` / `ON_SUMn` | 固定窗口下只差常数倍 | 对树模型提供相同排序切分 |
| `RSn` / `RES_REV_n` | 经硬编码 flip 后通常是单调等价 | 最新 OOS 指标几乎逐项相同 |
| `ID_RET` / `ID_REV` | 精确相反 | 对 LGBM 信息等价 |
| `TURN` / `TURN_PCT` | 精确常数倍 | 对 LGBM 信息等价 |
| `DAY_SPLIT` | `on_ret + id_ret` 并不等于完整日收益，缺少乘积项 | 公式错误且与已有收益接近 |
| `GOLDEN_REV` | 只有日 OHLC，却把常数 0.618 解释为 10 点分割 | 经济含义没有被输入数据支持 |
| `VPCORR*` | return 与“成交量变化的 rolling mean”再做 rolling corr | 与常规定义不一致，窗口被重复平滑 |
| `Fundamental` | 空实现 | 不应出现在组合描述中 |

硬编码 `_flip_negative_factors` 对 LGBM 没有新增信息：决策树可以在正负任一方向切分。它只会改变单因子榜单和基于 IC 的筛选，且方向来自旧样本，容易引入选择偏差。LGBM 主实验一律使用 `flip_negative=False`；若需要方向统一，仅在报告展示层处理，不修改模型输入。

### 3.6 现有去重方法不适合截面 LGBM

`factors/dedup.py:45-48` 先对每天所有股票取因子均值，再对这些日均值计算相关性。这测量的是因子随时间的市场均值关系，不是每天股票之间的截面冗余。旧报告中“dedup 有害”只能说明当前算法和当前实验有害，不能证明冗余永远有益。

对 LGBM 而言，高相关本身不会像线性模型那样导致系数不稳定，但会：

- 分散 gain importance；
- 在 `colsample_bytree` 下让同一信息被重复抽中；
- 占用有限树深和 split budget；
- 让不同 seed/折的入选因子非常不稳定。

因此先删除精确/仿射/当日排序完全相同的副本，再通过家族消融决定是否进一步聚类，不做基于单因子 IC 的激进去重。

### 3.7 模型比较没有隔离“因子增量”

现有实验还有这些混杂因素：

- 有的脚本删除任何一列含 NaN 的整行，有的让 LGBM 原生处理 NaN；不同因子集训练样本不同。
- 组合从 158 增到约 280 列后仍使用同一 `colsample_bytree` 和树数，模型容量与每列被抽中的概率发生变化。
- 手工脚本没有有效 early stopping；`eval_set` 本身不会自动启用早停。
- 只有一个 seed。当前 `subsample=0.8` 未同时设置 `subsample_freq>0` 时通常不会执行行采样。
- gain importance 偏向连续值和高基数特征；相关因子之间会任意分摊重要性。
- `RankLGBModel` 必须验证样本是否按 date 连续排序、ranking label 是否按原 index 回填。LightGBM 的 group 只给长度，不会自动重排样本。

## 4. “对 LGBM 有效”的统一定义

### 4.1 主问题

不是问“某因子自己的 RankIC 是否大于 0”，而是问：

> 在相同日期、相同股票、相同标签、相同 LGBM 容量和相同训练信息下，加入该因子或因子家族后，OOF 逐日截面 RankIC 是否稳定高于 Alpha158 基线？

### 4.2 指标

主指标：

- `RankIC_mean`：OOF 每日截面 Spearman 的均值；
- `Delta_RankIC_mean`：候选因子集减 Alpha158，按日配对后取均值；
- `RankIC_IR`：每日 RankIC 均值 / 标准差；
- `positive_fold_ratio`：候选相对 baseline 改善的 outer fold 比例；
- `seed_std`：不同 seed 的 `RankIC_mean` 标准差；
- `worst_year_delta`：最差年份的增量。

统计区间：对 `Delta_RankIC_day` 做按日期连续块 bootstrap，block 长度 20 个交易日，2,000 次抽样。不要使用普通独立样本 t 检验作为唯一证据。

诊断指标：

- Pearson IC、每日预测覆盖率、每折样本数；
- 每日 prediction 标准差和唯一值数，防止模型退化；
- 家族级 held-out permutation importance；
- 各家族 gain importance 的跨折/跨 seed 稳定性，仅作解释，不作保留依据。

### 4.3 晋级门槛

一个新增家族进入候选主库，至少同时满足：

1. 五个 outer fold 中至少四个 `Delta_RankIC_mean > 0`；
2. 合并 OOF 的 `Delta_RankIC_mean >= 0.0010`；
3. block-bootstrap 95% CI 下界大于 0，或下界虽略低于 0但平均增量至少 0.0020且五折全正；
4. 三个 seed 中至少两个为正，`seed_std <= 0.0015`；
5. 增量不能有超过 50% 来自单一 outer fold；
6. 默认覆盖率不低于 80%。低覆盖率因子必须单列为 specialized family，不能靠删除全体缺失行取得虚假提升；
7. 加入 shuffled control 后不应出现类似幅度的稳定提升。

阈值是研究治理规则，不是经济收益承诺。若所有自定义家族都未达标，应接受 `Alpha158-only` 结论，不得降低门槛迁就已有因子。

## 5. 固定实验协议

### 5.1 数据和标签

- 首选有 point-in-time membership 的股票池；没有时统一使用明确标注的静态股票池。
- 所有因子先在包含足够 warm-up 的完整历史上计算，再切 evaluation window；不得先切 2021 年再算 60 日因子。
- 主标签：`close[t+5] / close[t] - 1`。
- 每个 outer split 在训练尾部 purge 5 个交易日，避免训练标签跨入验证期。
- 所有因子集使用相同的 label-valid index。特征 NaN 交给 LGBM；禁止 `DataFrame.dropna()` 删除“任一长窗口因子缺失”的整行。
- 每天样本权重设为 `1 / 当日有效股票数`，使不同日期对目标函数权重相同。

### 5.2 Walk-forward 切分

数据允许时使用以下 expanding folds：

| Fold | Train | Purge | Validate |
|---|---|---|---|
| F1 | 2016-01 至 2020-12 | 验证前 5 个交易日 | 2021 |
| F2 | 2016-01 至 2021-12 | 验证前 5 个交易日 | 2022 |
| F3 | 2016-01 至 2022-12 | 验证前 5 个交易日 | 2023 |
| F4 | 2016-01 至 2023-12 | 验证前 5 个交易日 | 2024 |
| F5 | 2016-01 至 2024-12 | 验证前 5 个交易日 | 2025 |

2026 年数据只作为额外 forward diagnostic，不参与阈值或超参数选择。仓库过去已经多次查看 2021-2026 的结果，因此当前没有真正未被研究者看过的历史 holdout；报告必须诚实写为 nested walk-forward evidence，而不是 pristine test。

如果某折数据不足，不得静默跳过。输出 `skipped_reason` 并把晋级要求改为“至少 4 个有效年度折，且除最早 warm-up 折外不得缺失”。

### 5.3 LGBM 固定设置

第一轮只比较 `LGBMRegressor`，不同时改变因子集与 objective：

```python
FIXED_PARAMS = {
    "objective": "regression",
    "n_estimators": 800,
    "learning_rate": 0.03,
    "num_leaves": 31,
    "max_depth": 6,
    "min_child_samples": 100,
    "colsample_bytree": 0.8,
    "subsample": 0.8,
    "subsample_freq": 1,
    "reg_alpha": 0.1,
    "reg_lambda": 1.0,
    "n_jobs": -1,
    "verbosity": -1,
}
SEEDS = [17, 42, 2026]
```

在每个 outer fold 的训练区间内部留最后一年作为 inner validation。只用 Alpha158 基线确定 `best_iteration`，然后对该 outer fold 的所有候选因子集冻结相同 `best_iteration`。这样测量的是固定模型预算下的特征增量。

第二轮才做“各因子集独立调参后的最佳能力”比较；其结果必须与第一轮分表展示，不能混在一起。

`lambdarank` 和 `rank_xendcg` 属于 P3 稳健性实验。开始前必须通过以下断言：

- 输入严格按 `(date, symbol)` 排序；
- 每个 group 在矩阵中连续；
- `sum(group_sizes) == len(X)`；
- ranking relevance label 与原 index 一一对齐；
- 打乱输入行后重新排序，模型输入和 label 完全一致。

### 5.4 第一轮因子集矩阵

| ID | 因子集 | 用途 |
|---|---|---|
| A | Alpha158 | 唯一 baseline |
| B | corrected AlphaPulse | 判断 Pulse 独立能力，不与 Alpha158 混淆 |
| C | corrected QuantEdge | 判断 QuantEdge 独立能力 |
| D | Alpha158 + corrected AlphaPulse | 测 Pulse 增量 |
| E | Alpha158 + corrected QuantEdge | 测 QuantEdge 增量 |
| F | Alpha158 + corrected AlphaPulse + corrected QuantEdge | 测完整组合 |
| G | F + corrected RSRS | RSRS 隔离实验，不进入默认组合 |
| N1 | Alpha158 + shuffled custom family | 负对照 |
| N2 | Alpha158 + duplicated Alpha158 columns | 冗余对照 |

所有组合必须共享相同 OOF evaluation index。训练时可由 LGBM 原生处理各集合自己的特征 NaN，但报告必须同时给出 common-index 结果和 native-missing 结果；主结论使用 common-index 配对结果。

## 6. Luna 执行计划

### P0：修正正确性并冻结旧结论

#### Task P0.1：新增时间序列不变量测试

新增：

- `tests/unit/test_factor_time_series_isolation.py`
- 如有需要，`trading_system/factors/ops.py`

测试必须覆盖 AlphaPulse、QuantEdge、RSRS：

1. 构造至少 80 个交易日、3 只股票，每只股票完全不同的确定性价格路径。
2. 只保留股票 A 计算一次；A+B+C 一起计算一次。股票 A 的全部时间序列因子必须完全相同。
3. 改变 B/C 的股票代码和输入行顺序，A 的结果不得改变。
4. 对 `MOM5`、`ON_RET`、`MADIST20`、`VOLAT20`、`AMIHUD_20`、`RES_MOM_20`、`RSRS_BETA_18` 与手工单股票公式逐点核对。
5. 断言 60 日窗口在每只股票历史不足时保持 NaN，而不是在同一天累计 60 只股票后变为有效。

验收命令：

```bash
pytest tests/unit/test_factor_time_series_isolation.py -v
```

在旧代码上测试应失败；修复后通过。不得只写“列存在、shape 相同”测试。

#### Task P0.2：统一按股票的时间序列算子

实现一个小型公共层，统一识别：

- 日期 level：`date` 或 `datetime`；
- 股票 level：`symbol` 或 `instrument`。

所有 time-series 算子必须先按股票、日期排序，计算后 reindex 回原始 index。建议封装 `group_shift`、`group_pct_change`、`group_rolling`；不要在每个因子里复制难以审计的 `groupby.apply`。

修改：

- `trading_system/factors/alpha_pulse.py`
- `trading_system/factors/quant_edge.py`
- `trading_system/factors/rsrs.py`
- `trading_system/factors/ops.py`（新增）

额外要求：

- 所有除法把 0 分母转为 NaN；输出统一把正负 infinity 转为 NaN。
- `pct_change(..., fill_method=None)`，不得隐式前向填充停牌/缺失值。
- `min_periods` 显式等于窗口长度，除非 manifest 中说明特例。
- 不修改任何 strategy/backtest 模块。

#### Task P0.3：修正公式和命名

必须完成：

- `DAY_SPLIT = (1 + ON_RET) * (1 + ID_RET) - 1`；
- `VPCORR_n = rolling_corr(daily_ret, volume_pct_change, n)`，不对第二项预先 rolling mean；
- `compute_all` 不再默认 flip；LGBM 研究入口显式 `flip_negative=False`；
- 没有行业数据时不生成 `IND_NEUTRAL_*`，不得用市场中位数冒充行业；
- 没有市场收益时不生成 `RES_*`、`IVOL_*`、`BETA_*`，或将 fallback 改名为准确名称；推荐 fail-fast 并由调用者提供市场序列；
- `GOLDEN_REV` 更名为描述公式的名称，或者放入 `experimental_unsupported` 家族；
- 基本面空家族从当前 manifest 移除。

#### Task P0.4：统一标签与无泄漏切分

新增公共函数，例如：

- `trading_system/labels.py::forward_close_return(data, horizon)`；
- `trading_system/validation.py::make_purged_walk_forward_splits(...)`。

修改研究脚本只调用公共函数。给标签写以下测试：

- 单股票 close `[100, 110, 121, ...]` 的 1/5/10 日标签与手算一致；
- 最后 h 行为 NaN；
- 标签方向为未来/当前减 1；
- split 的 train/valid 无交集；
- 任一 train label 的结束日期早于 valid 首日。

#### Task P0.5：数据与 universe 审计

新增只读审计输出 `data_audit.json`，至少包括：

- 数据最早/最晚日期、股票数、每日股票数分布；
- 每列缺失/零值/无限值比例；
- 股票池定义文件及其 hash；
- 是否 point-in-time membership；
- Alpha158 与 custom 的共同样本比例；
- 每个因子的首次有效日期和覆盖率；
- 复权方式与数据更新时间。

如果股票池不是历史 CSI300，运行可以继续，但 experiment name 和报告必须写 `static_universe`。

P0 完成定义：所有 isolation/formula/label/split 测试通过，并生成审计文件。此时重新计算的因子指标很可能与旧报告明显不同，这是预期结果，不得为了复现旧数字恢复错误实现。

### P1：建立唯一的 LGBM 因子有效性基准

#### Task P1.1：因子 manifest

新增 `trading_system/factors/registry.py` 或等价结构。每个因子记录：

```text
factor_name, source, family, formula_version, lookback,
required_fields, min_periods, availability, experimental
```

生成 `factor_manifest.csv`。如果实际列不在 manifest、manifest 列未生成、列名重复，实验立即失败。

禁止依赖 `factor_store/latest`：当前 latest 含 `FACTOR0...FACTOR9` 这类测试数据且 metadata 只有 5 条样本，不能作为真实因子选择输入。

#### Task P1.2：唯一实验入口

新增：

- `scripts/evaluate_lgbm_factor_sets.py`
- 可复用逻辑放入 `trading_system/experiments/lgbm_factor_effectiveness.py`
- 单元测试 `tests/unit/test_lgbm_factor_effectiveness.py`

CLI 最少支持：

```bash
python scripts/evaluate_lgbm_factor_sets.py \
  --market csi300 \
  --horizon 5 \
  --factor-set alpha158 \
  --factor-set alpha158_pulse \
  --factor-set alpha158_quant_edge \
  --factor-set all_custom \
  --seeds 17 42 2026
```

每次运行写入独立目录，不更新 `factor_store/latest`，至少输出：

```text
config.json
data_audit.json
factor_manifest.csv
fold_metrics.csv
daily_rank_ic.parquet
oof_predictions.parquet
factor_set_comparison.csv
family_permutation.csv
report.md
```

`config.json` 必须包含 git commit、dirty 状态、数据 hash、universe hash、标签表达式、split、LGBM 参数、seed、实际因子列表。

#### Task P1.3：指标实现测试

测试要求：

- 两天的 toy panel 手算每日 RankIC 和均值；
- 将某天所有 prediction 乘常数不改变 RankIC；
- 改变日期间 prediction 量纲不改变逐日 RankIC，但可能改变全局 Spearman，用此测试防止旧算法回归；
- baseline/candidate 缺一行时必须先求共同 index，不能用 `zip(groupby(...))` 静默错配日期；
- shuffled label 的平均 RankIC 接近 0；
- candidate 与 baseline prediction 相同时 `Delta_RankIC=0`。

#### Task P1.4：运行第一轮矩阵

依次运行 A-F、N1、N2。先不跑 RSRS。输出一张总表：

```text
factor_set,n_features,n_oof_days,rank_ic_mean,rank_ic_ir,
delta_rank_ic,delta_ci_low,delta_ci_high,positive_folds,
seed_std,worst_year_delta,decision
```

P1 完成定义：可以只看一张总表回答 Pulse 和 QuantEdge 是否对 Alpha158 有稳定增量，并能从 OOF predictions 重算所有数字。

### P2：清理冗余并定位真正有效的家族

#### Task P2.1：确定性去重

只在训练折内识别并删除：

- 精确相同；
- 精确负数/常数倍；
- 每日截面 rank 完全相同；
- 全常数或有效唯一值过少。

优先核查：

- `SKEW_RET_*` vs `RET_SKEW_*`；
- `ON_MEAN*` vs `ON_SUM*`；
- `ID_RET` vs `ID_REV`；
- `TURN` vs `TURN_PCT`；
- `RS*` vs `RES_REV_*` / `RES_MOM_*`；
- `VOLAT*` vs fallback `IVOL_*` / `RESID_VOL_*`。

输出 `redundancy_clusters.csv`，每次删除都要记录 survivor、dropped、relationship、family。不要再用日均因子相关性。

#### Task P2.2：家族级 add-one 与 leave-one-family-out

在每个 outer fold 中执行：

- Add-one：`Alpha158 + family` 对比 Alpha158；
- LOFO：`all corrected - family` 对比 all corrected；
- 家族级 permutation：在验证集每个日期内打乱该家族的股票映射，保持时间状态和边际分布。

家族至少按以下粒度：

```text
pulse_momentum
pulse_volatility
pulse_volume_price
pulse_ma_position
pulse_overnight_intraday
pulse_high_low
qe_residual
qe_liquidity
qe_idiosyncratic_risk
qe_behavioral
```

只有 add-one 和 LOFO 至少一个稳定为正、且 permutation 明显降低验证 RankIC 的家族，才进入核心库。若某家族只在 Custom-only 有效、加入 Alpha158 后无增量，应标记为 `redundant_with_alpha158`，不是“有效新增因子”。

#### Task P2.3：轻度截面相关聚类

对每天计算因子两两 Spearman，再对日期取 `median(abs(corr_day))`。阈值先用 0.95，只用于生成候选 cluster；每个 cluster 保留哪个成员由 OOF 家族消融决定，而不是训练期单因子 RankIC 最大值决定。

分别比较：

- corrected full；
- deterministic dedup；
- corr 0.95 dedup。

如果去重后的固定预算 LGBM 不下降且 seed 更稳定，采用精简版；否则只删除确定性副本。

### P3：LGBM 适配与稳健性

#### Task P3.1：目标函数稳健性

在 P2 最终候选集上比较：

- regression + raw 5d return；
- regression + 每日 winsorized return；
- regression + 每日截面 rank label；
- lambdarank（5 档与 10 档）；
- rank_xendcg。

因子集选择仍以 P1 的固定 regression 结果为准，避免用多个 objective 反复挑最好结果。P3 只验证结论是否依赖特定目标函数。

#### Task P3.2：特征预处理稳健性

比较三种输入：

1. raw + LGBM native missing；
2. 每日截面 winsorize；
3. 每日截面 percentile rank。

禁止先用全期统计量 fit。树模型对单调变换通常不敏感，但每日 rank 可消除跨期量纲漂移；若它显著改善，说明原始因子的时间尺度不稳定，需要在 factor manifest 标注。

#### Task P3.3：模型容量敏感性

至少测试 small/default/large 三档树预算，判断新增因子是否只在更大模型中有效。若 Custom 的改善只来自给它单独更多树或更深树，不得写成纯因子增量。

#### Task P3.4：RSRS 隔离复验

只有在 RSRS isolation tests 通过、warm-up 覆盖率正确后才运行 G。分别报告 16/300、18/600、20/500，不把不同覆盖期混成平均结果。任何 `valid_ratio < 0.5` 的变体只作 specialized experiment。

### P4：在证据缺口上新增因子，而不是继续堆同类窗口

P1/P2 完成后，根据失败原因选择工作，不要一次全部实现。

#### 方向 A：真正的残差与行业信息

优先级最高。需要真实的市场收益、行业分类和可用市值：

- rolling market beta 后的 residual reversal/momentum；
- 行业内截面 rank 或行业回归残差；
- 对数市值与行业联合中性化；
- 对 Alpha158 代表因子/PCA 的截面残差，用来构造“相对 158 的新信息”。

每个 residual 因子必须有测试证明：改变市场序列会改变结果；没有外生序列时 fail-fast，而不是退化成普通动量。

#### 方向 B：数据单位正确的流动性

- 对 `amount` 单位做审计并使用 `log1p`；
- log-Amihud、成交额截面 rank、成交额变化与稳定性；
- 有真实流通股本后再启用 turnover；禁止用“全样本平均 volume”伪造换手率；
- 停牌、零成交、涨跌停日单独设 missing/flag，不用 0 当普通观测。

#### 方向 C：A 股日线可观测的独特信息

- 经正确昨收计算的隔夜 gap、隔夜累计与日内收益分解；
- 涨跌停触达/连续次数、价格位置与成交量状态；
- 只使用日线数据能支持的定义。没有分钟数据时不得声称“10 点后收益”或使用无依据黄金分割常数。

#### 方向 D：时间尺度和状态交互

- 使用指数趋势/波动状态作为公共特征，让 LGBM 学习条件关系；
- 对 reversal、liquidity、volatility 家族做 state-conditioned add-one；
- 状态只由 t 及以前数据计算，且状态阈值在训练折内确定。

新增因子每次只提交一个 family，先跑 add-one；未达到晋级门槛就停止扩展该 family。

## 7. 明确禁止 Luna 做的事

1. 不修改策略、回测、交易成本或信号生成代码。
2. 不以旧报告数字为测试快照；修复正确性后数字变化是正常的。
3. 不为了让报告好看而自动 flip 负因子。LGBM 不需要方向统一。
4. 不在全数据上选因子后再声称同一数据是 OOS；选择必须发生在每个训练折内部。
5. 不用 test/2026 数据调窗口、选家族或调 LGBM。
6. 不用全局 Spearman 代替每日截面 RankIC。
7. 不因某因子 gain importance 为 0 就直接删除；先看跨折家族 permutation 和 LOFO。
8. 不删除含任一 NaN 特征的整行；保持 LGBM native missing，并报告覆盖。
9. 不更新 `factor_store/latest`，直到真实实验产物与测试夹具完全隔离。
10. 不一次提交 P0-P4。每个阶段单独提交，前一阶段验收失败则停止。

## 8. 建议提交顺序与验收清单

### Commit 1：时间序列与公式正确性

- [ ] isolation tests 在旧实现失败、新实现通过
- [ ] AlphaPulse/QuantEdge/RSRS 不再跨股票 rolling
- [ ] 标签公式和 purged split 有单元测试
- [ ] 无市场/行业数据时不生成伪 residual/industry 因子
- [ ] 未触及策略和回测逻辑

### Commit 2：manifest 与数据审计

- [ ] 每个实际列都有唯一 manifest 记录
- [ ] 因子数量不再靠文档手写
- [ ] universe、日期、字段、覆盖和 hash 可复现
- [ ] `factor_store/latest` 测试污染不进入实验

### Commit 3：LGBM walk-forward harness

- [ ] fixed regression、3 seeds、5 folds、5 日 purge
- [ ] 所有比较共享 OOF index
- [ ] 输出每日 RankIC 与 OOF prediction
- [ ] block bootstrap 和 paired delta 可复算
- [ ] negative controls 接近零增量

### Commit 4：A-F 基准报告

- [ ] Alpha158、Pulse、QuantEdge 及组合全部完成
- [ ] 报告区分单独能力与相对 Alpha158 增量
- [ ] 不引用策略收益
- [ ] 根据统一门槛给出 keep/drop/research 决策

### Commit 5：家族消融与确定性去重

- [ ] add-one、LOFO、within-date family permutation 完成
- [ ] 精确/仿射/rank duplicate 有审计记录
- [ ] 新核心库由 OOF 增量决定

### Commit 6：objective/预处理/RSRS 稳健性

- [ ] ranking group 与 label 对齐测试通过
- [ ] objective 变化不推翻主要家族结论，或报告明确说明依赖性
- [ ] RSRS 独立展示覆盖和 warm-up

## 9. 最终决策表模板

Luna 最终报告必须按以下格式给结论，不能只给 Top 20 importance：

| Family | Standalone RankIC | Add to 158 ΔRankIC | 95% CI | Positive folds | LOFO Δ | Permutation Δ | Coverage | Decision |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| pulse_momentum | | | | | | | | keep/drop/research |
| pulse_volatility | | | | | | | | keep/drop/research |
| pulse_volume_price | | | | | | | | keep/drop/research |
| pulse_ma_position | | | | | | | | keep/drop/research |
| pulse_overnight_intraday | | | | | | | | keep/drop/research |
| pulse_high_low | | | | | | | | keep/drop/research |
| qe_residual | | | | | | | | keep/drop/research |
| qe_liquidity | | | | | | | | keep/drop/research |
| qe_idiosyncratic_risk | | | | | | | | keep/drop/research |
| qe_behavioral | | | | | | | | keep/drop/research |
| rsrs | | | | | | | | keep/drop/research |

## 10. 对当前因子库的预期，但不是预设答案

修正后最可能出现的结构是：

- AlphaPulse 的 momentum、MA、high-low 与 Alpha158 高度重叠，独立表现可能尚可，但相对 158 的增量较小；
- 隔夜/日内因子是 Pulse 中较可能提供新信息的家族，但必须先修正昨收 shift；
- QuantEdge 当前“最佳”的 residual/industry 因子很可能在正确实现后大幅变化，因为旧版不是实际 residual/industry；
- skew、max return、真实流动性可能提供少量互补信息，但必须以家族消融确认；
- RSRS 的旧高 RankIC 很可能受错误 rolling、短有效期和市场状态集中影响，不能预设保留；
- 删除确定性重复通常会改善重要性稳定性，但相关窗口是否删除由 LGBM OOF 增量决定。

这些只是待验证假设。最终允许得到的答案包括“只有 Alpha158 有效”“Alpha158 + 一个很小的自定义子集有效”或“完整 custom 确有稳定增量”。实验框架的职责是让这三种答案都能被公平地证明。

## 11. 收尾状态与最终决策（2026-08-09）

本计划严格意义上尚未全部完成：P0 及核心组合的 P1 正式验证已完成，但 A-F/N1/N2 的全量矩阵、正式多 seed P2 家族消融，以及正式 P3 objective/预处理/RSRS 稳健性实验仍未全部落盘。P2 的既有结果只有单 seed/低树数的预研结果，P3 只有 smoke 结果，因此均不作为晋级依据。

已完成并用于最终决策的正式 P1 组合为：5 个外层年份（2021--2025）、3 个 seed（17/42/2026）、5 日 purge、800 棵树上限、每日截面 RankIC、20 日 block bootstrap（2,000 次）。详细结果见 `experiment_store/lgbm_factor_effectiveness_final_20260809/report.md`。

最终主库决策：保留 Alpha158-only 作为默认因子库；Alpha158+Pulse、Alpha158+QuantEdge 和 Alpha158+all_custom 均暂不晋级主库，保留为 research。Pulse 的平均增量最有希望，但增量主要集中在 2023 年；QuantEdge 与全量自定义组合的 bootstrap 置信区间下界仍跨过 0。静态本地股票面板也不能等同于 point-in-time CSI300，因此不能据此宣称历史 CSI300 结论。
