# 因子—因子库—模型—策略研究与回测平台架构说明

> 状态：基础架构改造已完成，进入业务迁移期  
> 面向执行者：Luna  
> 编写日期：2026-08-09  
> 适用仓库：`buy-low-sell-high`

> 当前实施进度（2026-08-09）：P0—P5 的基础能力已落地：contracts、不可变 artifact store、数据快照、版本化因子库/矩阵缓存、模型/OOF/预测产物、ScorePanel→TargetWeightPanel、风险 overlay、tradability、执行约束、BacktestRunArtifact、真实回放、统一生命周期 CLI 和 legacy 只读清单均已接入。P6 的旧脚本物理搬迁仍保留为兼容层；旧链路不会再被当作正式研究基准。

当前实现的边界是：Qlib 大规模训练仍由兼容的 `TrainPipeline` 驱动，新的 `ModelRunArtifact` 服务可独立承载训练结果和 OOF；正式生产晋级仍必须通过显式 alias promote，不会由训练或回测自动更新。

## 2026-10-01 最终策略选择

项目负责人已选择 T3 `C1_BREACH_ONLY_GUARD` 作为最终策略架构。该架构使用 Alpha158 + AMIHUD20 + IVOL20 冻结预测、每月最多 2 个自主替换决策、25% 单名 / 50% Top3 breach-only 减仓，减仓款保留现金。Round 3 的 S8 对 T3 判定 FAIL：实现用官方收盘价确认超限后又以同一收盘价成交，与本架构下文“不得在收盘信号产生后使用同日收盘成交”的执行原则冲突。该策略选择没有改变门槛结果，也没有更新生产 alias；当前实盘启用状态为 BLOCKED。见[最终策略选择记录](../strategy/final-stage-selection.md)。

## 2026-08-15 收尾执行状态

本次收尾已完成并由单元测试覆盖：

- `StrategyBase` 的正式边界为 `ScorePanel → TargetWeightPanel`；策略不保存模型或因子存储。旧 `generate_signals` 仅作为兼容适配器；registry 支持从 `StrategySpec` 创建策略。
- 因子矩阵可作为不可变 artifact 持久化和重新加载；模型训练配置支持显式 `factor_library_id`，预测阶段校验 feature hash 和 preprocessing contract。
- 正式 artifact CLI 支持 alias 解析、strategy、backtest 和 replay 阶段，并拒绝将 `latest` 作为正式运行引用。
- 新增小型完整链路验收：数据快照 → 因子库/矩阵 → 模型 → 预测 → 两个策略 → 回测 → replay。

仍未完成的迁移项见 [架构收尾清单](architecture_completion_checklist.md)：主要是 Qlib 训练/预测的完整 artifact-ID CLI、Qlib smoke test，以及历史入口的完整分类清单。

## 1. 文档目的

本文档定义本项目下一阶段的目标架构和迁移路径，使以下研究任务可以通过统一、可复现、可比较的流程完成：

1. 单因子分析；
2. 因子家族分析；
3. 因子库组合、消融和版本管理；
4. 同一因子库上的多模型比较；
5. 同一模型预测上的多策略比较；
6. 带 A 股交易约束的可信回测；
7. 任意历史实验的查询、比较和回放；
8. 研究产物经过明确审批后晋级为生产默认版本。

本次改造的重点不是增加更多因子、模型或策略，而是建立贯穿数据、因子库、模型、预测、策略和回测的统一契约与产物血缘。

## 2. 总体结论

当前仓库已经具备多数独立组件，但尚未形成可信的统一平台。现在实际存在两条彼此脱节的链路：

- 新研究链路：`labels.py`、`validation.py`、`experiments/lgbm_factor_effectiveness.py`，已经具备较正确的标签、purged walk-forward、共享 OOF 和审计产物；
- 旧训练/回测链路：`run_backtest.py`、`trading_system/pipeline.py`、`cli/experiment.py`，仍有数据切分、特征传递、执行语义和回放方面的问题。

目标是把新研究链路中的正确性能力提取为公共基础设施，并让训练、预测、策略和回测全部消费同一组不可变产物。

目标依赖链如下：

```text
DataSnapshot
    ↓
FactorDefinition
    ↓
FactorLibraryArtifact
    ↓
FactorMatrixArtifact
    ↓
ModelRunArtifact
    ↓
PredictionArtifact
    ↓
StrategyRunArtifact
    ↓
BacktestRunArtifact
```

所有下游产物必须保存上游产物 ID，禁止依赖含义不稳定的“当前 latest”。

## 3. 改造目标

### 3.1 必须实现的能力

- 每个因子具有唯一 ID、公式版本、参数、家族、依赖字段和最小回看期；
- 每个因子库是不可变的因子 ID 集合，不仅是一份字符串名称列表；
- 模型训练必须真实使用指定因子库及其预处理规则；
- 模型预测必须自动重建训练时完全一致的特征矩阵；
- 策略只消费标准化预测，不自行加载或重算因子；
- 回测只消费目标权重和 point-in-time 行情/可交易状态；
- 所有比较使用明确一致的数据、股票池、标签、切分和 OOF 样本；
- 每个运行具有 `running/completed/failed/cancelled` 状态、PID、开始和结束时间；
- 只有 `completed` 产物可以参与比较或晋级；
- 历史实验可以从保存的配置和上游产物 ID 完整回放；
- 研究默认与生产默认分离，晋级必须显式执行。

### 3.2 非目标

本轮架构改造暂不包含：

- 新增 AlphaPulse、QuantEdge 或 RSRS 因子公式；
- 调整 weekly_top5 的选股逻辑；
- 引入实时交易、券商接口或实时行情；
- 构建复杂 Web UI；
- 用新框架包装所有历史一次性脚本；
- 在基础正确性未验收前优化历史回测收益。

## 4. 当前结构与已知问题

### 4.1 多套入口并存

当前同时存在：

- 根目录 `run_backtest.py`、`compare_*.py`、`evaluate_*.py`；
- `cli/factor.py`、`cli/pipeline.py`、`cli/experiment.py`；
- `scripts/evaluate_lgbm_factor_sets.py`；
- `trading_system/pipeline.py`；
- `trading_system/experiments/lgbm_factor_effectiveness.py`。

这些入口使用不同的数据处理、标签、切分、因子组合和产物格式。相同名称的实验不一定具有相同语义。

### 4.2 旧推荐回测入口存在正确性问题

`run_backtest.py` 当前包括以下问题：

- 标签使用 `pct_change(-5)`，不是标准的 `close[t+5] / close[t] - 1`；
- 训练集与验证集区间重叠；
- 没有在训练/验证边界执行 horizon purge；
- 对完整特征矩阵执行 `dropna()`，任一特征缺失都会删除整行；
- 验证 IC 使用全样本 Spearman，而不是每日横截面 RankIC；
- 默认配置和 README 仍推荐 custom 因子库，与最新正式因子有效性结论不一致。

在这些问题修复并重新运行前，README 中旧的策略收益不能作为可信基准。

### 4.3 因子选择未真实进入模型

`TrainPipeline` 虽然从 `factor_store` 读取 selected factors，但创建的仍是完整 Alpha158 dataset。当前日志也明确表示 selected factors 只被追踪，没有实际过滤模型特征。

预处理逻辑同样只计算并打印，没有把结果写回实际训练数据。

结果是“因子分析结果”和“模型实际输入”不一致。

### 4.4 训练与预测特征不一致

现有 `generate_signals` 接收 `factor_names`，但没有使用该参数，而是重新创建硬编码的 Alpha158/CSI300 数据集。模型产物也没有强制保存以下信息：

- `factor_library_id`；
- 因子有序列表及 hash；
- 因子公式版本；
- 预处理 pipeline 及其 fitted state；
- 数据快照和股票池版本；
- 标签、horizon、purge 和切分 ID。

因此当前无法保证训练和推理使用完全相同的输入。

### 4.5 策略、信号和目标权重概念混用

现有代码中 `signals` 有时表示模型预测分数，有时表示目标权重 DataFrame。回测引擎默认把输入当作目标权重，实验 CLI 却可能直接把预测结果传给回测。

目标架构必须区分：

- `ScorePanel`：模型输出分数；
- `TargetWeightPanel`：策略输出目标权重；
- `Order/Trade`：执行引擎生成的委托和成交。

三者禁止使用同一个模糊的 `signals` 类型。

### 4.6 回测执行语义不完整

当前本地回测引擎存在以下问题：

- 仅遍历新目标中的股票，掉出目标的旧持仓不会自动卖出；
- `execution_delay_days` 声明后未执行；
- 买入股票当天即加入 `holdable`，T+1 状态语义不正确；
- 缺少涨跌幅字段时填充为 0，静默跳过真实涨跌停判断；
- convenience backtest 只加载 CSI300 前 50 只；
- 静态 CSV 股票集合不等于 point-in-time CSI300；
- 尚未完整处理停牌、ST/非 ST 涨跌幅、退市、上市未满期、复权和成交量约束；
- 盈亏比没有使用配对成交或持仓成本计算。

### 4.7 因子去重口径不正确

旧版 `FactorDedup` 曾先计算每天所有股票的因子均值，再对日均值做时间序列相关；当前实现已改为每日截面 rank correlation。`IncrementalDedup` 提供 `score_fn` 接口用于真实 OOF 模型增量选择；未提供该函数时会明确标记为 `rank_ic_heuristic_not_model_incremental`，不会伪装成模型选择。

### 4.8 Store 缺少血缘和不可变性

`factor_store`、`model_store` 和 `experiment_store` 各自维护 `latest` 副本，存在以下风险：

- 下游只知道 `latest`，不知道真实上游 run；
- latest 被覆盖后历史配置无法准确重放；
- 副本与源目录可能发生漂移；
- `list_runs()` 对 copy-based latest 的识别不可靠；
- 部分失败或被中断的目录看起来与成功产物相同；
- 模型 store 只保存文本形式的 factor source，没有强引用具体因子库。

### 4.9 编排和运行状态不可靠

旧版编排曾使用读取源码并 `exec` 的方式规避循环依赖，也曾复制配置冒充 replay。当前新入口使用普通 import、统一 RunManifest、PID/heartbeat、原子发布和 backtest replay；旧 `cli.experiment replay` 对 legacy 目录只读并明确拒绝伪回放。

### 4.10 集成测试覆盖不足

当前测试已增加 artifact contract 链路和真实小型 backtest/replay 边界，仍不把大规模 Qlib 训练放进默认单元测试：

```text
因子库 → 模型训练 → 预测 → 策略权重 → 成交 → 净值
```

因此即使测试全绿，也不能证明端到端链路使用了正确因子、正确时间切分或正确交易规则。

## 5. 架构原则

### 5.1 不可变产物

一旦产物被标记为 `completed`，其配置、上游引用和数据文件不得修改。任何变化都创建新 ID。

### 5.2 显式依赖

所有下游运行必须通过 ID 指向上游：

```text
model_run.factor_library_id
prediction_run.model_run_id
strategy_run.prediction_run_id
backtest_run.strategy_run_id
```

禁止在运行期间将 `latest` 隐式解析为上游依赖后却不保存解析结果。

### 5.3 训练与推理同构

训练和预测必须调用同一个 `FeatureProvider` 和同一个 fitted preprocessing artifact。推理时如果特征列、顺序、dtype 或 hash 不一致，应立即失败。

### 5.4 研究与交易解耦

模型负责生成横截面分数，策略负责将分数转换成目标权重，执行引擎负责把目标权重转为成交。每层可独立替换和比较。

### 5.5 配对比较优先

因子库和模型比较必须在共享 OOF index 上计算 paired delta。不能比较两个样本覆盖不同的单独均值后直接宣称增量。

### 5.6 无静默降级

以下情况必须失败或明确标记 skipped，不能静默 fallback：

- 找不到指定因子；
- 特征 hash 不一致；
- point-in-time universe 缺失但配置要求 CSI300 历史成分；
- 缺少涨跌停或可交易状态；
- 模型文件缺失；
- 运行目录已经存在；
- 预处理 fitted state 缺失；
- 回测输入是 ScorePanel 而不是 TargetWeightPanel。

### 5.7 单一事实来源

- 标签：`trading_system.labels`；
- 时间切分：`trading_system.validation`；
- 因子注册：统一 registry；
- 实验 manifest：统一 artifact store；
- CLI：统一入口。

旧脚本不得各自重新实现标签、切分和评估指标。

## 6. 目标项目目录

建议逐步迁移到以下结构：

```text
trading_system/
├── contracts/
│   ├── panel.py               # PanelSchema、ScorePanel、TargetWeightPanel
│   ├── artifacts.py           # 各类 artifact dataclass
│   └── ids.py                 # canonical JSON、hash、ID 生成
├── data/
│   ├── catalog.py             # 数据源和字段目录
│   ├── snapshot.py            # DataSnapshot 创建/读取
│   ├── universe.py            # point-in-time 股票池
│   └── provider.py            # 统一行情读取接口
├── factors/
│   ├── definitions/           # Alpha158/Pulse/QuantEdge/RSRS 定义
│   ├── registry.py            # FactorDefinition 注册与查询
│   ├── library.py             # FactorLibrarySpec/Artifact
│   ├── compute.py             # FeatureProvider/矩阵构建
│   ├── evaluate.py            # 单因子与家族评估
│   ├── dedup.py               # 确定性与截面相关去重
│   └── select.py              # 基于 OOF 增量的选择
├── models/
│   ├── spec.py                # ModelSpec
│   ├── trainer.py             # 统一模型训练
│   ├── predictor.py           # 统一模型推理
│   └── evaluator.py           # OOF 指标与模型比较
├── strategies/
│   ├── spec.py                # StrategySpec
│   ├── base.py                # ScorePanel → TargetWeightPanel
│   ├── weekly_top_n.py
│   └── overlays.py            # 风险开关、行业/仓位约束
├── backtest/
│   ├── spec.py                # BacktestSpec/ExecutionSpec
│   ├── engine.py              # 目标权重 → orders/trades
│   ├── execution.py           # T+1、涨跌停、停牌、费用
│   ├── portfolio.py           # 现金、持仓、估值
│   ├── metrics.py             # 收益与风险指标
│   └── recorder.py
├── experiments/
│   ├── spec.py                # ExperimentSpec
│   ├── runner.py              # DAG 编排与状态管理
│   ├── compare.py             # paired comparison
│   └── reports.py
├── store/
│   ├── artifact_store.py      # 不可变读写
│   ├── catalog.py             # SQLite/JSON 索引
│   └── aliases.py             # research/production alias
└── cli/
    └── main.py                # 唯一 CLI 路由

scripts/
├── migrations/                # 一次性迁移脚本
└── legacy/                    # 暂时保留的旧脚本
```

不要求一次完成目录搬迁。优先建立 contracts、store 和 runner，再逐步把旧模块接入。

## 7. 核心数据契约

### 7.1 PanelSchema

项目内部统一使用：

```text
index level 0: datetime, pandas datetime64[ns]
index level 1: instrument, str
index order: datetime ascending, instrument ascending
```

标准行情列：

```text
open, high, low, close, volume, amount
```

可选但对正式回测重要的列：

```text
factor, adj_factor, paused, is_st, limit_up, limit_down,
listed_days, universe_member, industry, market_cap
```

所有外部数据进入系统时先经过 `normalize_panel()`。内部算法不得同时兼容无限多组 level 名称；兼容逻辑只放在边界适配器。

### 7.2 DataSnapshot

`DataSnapshotSpec` 建议字段：

```python
@dataclass(frozen=True)
class DataSnapshotSpec:
    source: str
    start: str
    end: str
    fields: tuple[str, ...]
    universe_id: str
    adjustment: str
    calendar: str
```

`DataSnapshotArtifact` 必须保存：

- `data_snapshot_id`；
- canonical spec；
- 行数、交易日数、股票数；
- 字段 schema；
- 数据文件 hash；
- universe hash；
- 起止日期；
- 缺失率和首末有效日期；
- 数据源版本和生成时间。

### 7.3 FactorDefinition

每个因子必须注册为结构化定义：

```python
@dataclass(frozen=True)
class FactorDefinition:
    factor_id: str
    name: str
    family: str
    source: str
    formula_version: str
    parameters: dict[str, object]
    required_fields: tuple[str, ...]
    lookback_days: int
    min_periods: int
    output_dtype: str
    experimental: bool
```

`factor_id` 应由以下内容的 canonical hash 生成：

```text
name + formula_version + sorted(parameters) + required_fields
```

因子名称可以相同，但公式版本或参数不同必须产生不同 factor ID。

### 7.4 FactorLibrarySpec

因子库不是一份非版本化名称列表。建议定义：

```python
@dataclass(frozen=True)
class FactorLibrarySpec:
    name: str
    factor_ids: tuple[str, ...]
    preprocessing: PreprocessSpec
    missing_policy: str
    direction_policy: str
    description: str
```

必须满足：

- `factor_ids` 有序且唯一；
- 方向翻转属于因子库配置，不修改原始因子；
- 预处理属于因子库配置并版本化；
- 去重结果创建新因子库，不覆盖旧因子库；
- library ID 由完整 spec hash 生成。

推荐内置库：

```text
alpha158
pulse
quant_edge
all_custom
alpha158_pulse
alpha158_quant_edge
alpha158_all_custom
```

正式默认库和研究候选库使用 alias 指向具体 ID：

```text
aliases/research_candidate.json
aliases/production_default.json
```

### 7.5 FactorMatrixArtifact

计算后的因子矩阵必须保存：

- `factor_matrix_id`；
- `data_snapshot_id`；
- `factor_library_id`；
- 有序列名和 factor ID；
- index hash、column hash；
- dtype；
- 每列覆盖率；
- warm-up 起点；
- parquet 文件及 hash；
- 计算耗时和峰值内存。

同一个 snapshot + library 应可缓存复用，避免每个模型重复计算因子。

### 7.6 LabelSpec 与 SplitSpec

统一标签：

```python
@dataclass(frozen=True)
class LabelSpec:
    kind: str = "forward_close_return"
    horizon: int = 5
    price_field: str = "close"
```

正式公式：

```text
close[t+horizon] / close[t] - 1
```

统一切分：

```python
@dataclass(frozen=True)
class SplitSpec:
    kind: str
    train_start: str
    validation_years: tuple[int, ...]
    purge_days: int
    min_train_days: int
```

要求：

- `purge_days >= horizon`，除非配置中明确给出理由；
- 不允许 train/valid/test 日期重叠；
- 保存每折实际交易日和样本数；
- OOF prediction 必须保存 fold；
- 所有候选比较共享同一 OOF index。

### 7.7 ModelSpec 与 ModelRunArtifact

```python
@dataclass(frozen=True)
class ModelSpec:
    model_type: str
    objective: str
    parameters: dict[str, object]
    seeds: tuple[int, ...]
    early_stopping: EarlyStoppingSpec
```

`ModelRunArtifact` 至少包含：

- `model_run_id`；
- `factor_matrix_id` 和 `factor_library_id`；
- `data_snapshot_id`；
- `label_spec` 和 `split_spec`；
- 完整 ModelSpec；
- feature IDs、列名、顺序和 hash；
- fitted preprocessing artifact；
- 每折/seed 模型文件；
- OOF predictions；
- 每日 IC/RankIC；
- coverage、prediction std、unique count；
- 训练耗时、峰值内存；
- Git metadata 和依赖版本；
- aggregate metrics 和 paired bootstrap 结果。

模型文件不得单独存在为仓库根目录 `model.pkl`。必须通过 model run 加载。

### 7.8 PredictionArtifact

预测是模型与策略之间的稳定边界：

```python
@dataclass(frozen=True)
class PredictionArtifact:
    prediction_run_id: str
    model_run_id: str
    data_snapshot_id: str
    segment: str
    start: str
    end: str
    score_schema_version: str
```

标准 `ScorePanel`：

```text
index: datetime, instrument
columns: score, rank, percentile, model_run_id
```

保存检查：

- feature hash 与训练一致；
- 预测覆盖率；
- 每日 score 方差和唯一值数量；
- 是否存在重复 index；
- 预测日期不得早于模型允许的 OOS 日期；
- 不允许策略重新调用模型内部特征构造。

### 7.9 StrategySpec 与 StrategyRunArtifact

策略接口统一为：

```python
class Strategy(Protocol):
    def generate_targets(
        self,
        scores: ScorePanel,
        market_state: MarketStatePanel,
        spec: StrategySpec,
    ) -> TargetWeightPanel:
        ...
```

`TargetWeightPanel`：

```text
index: decision_datetime, instrument
columns: target_weight, reason, rebalance_id
```

策略层只负责：

- 排名选股；
- 调仓频率；
- 持仓数量；
- 权重计算；
- 行业、单票、换手约束；
- 风险 overlay。

策略层不负责：

- 模型训练；
- 因子计算；
- 成交价格选择；
- 手续费；
- T+1；
- 涨跌停成交判断。

`StrategyRunArtifact` 必须引用 `prediction_run_id`，因此同一 PredictionArtifact 可以便捷地运行多个策略。

### 7.10 BacktestSpec 与 BacktestRunArtifact

`BacktestSpec` 建议拆分为：

```python
@dataclass(frozen=True)
class BacktestSpec:
    start: str
    end: str
    initial_capital: float
    benchmark_id: str | None
    execution: ExecutionSpec
    cost: CostSpec
```

`ExecutionSpec` 至少包括：

```text
decision_time
execution_delay
execution_price
enable_t1
lot_size
limit_rule
suspension_policy
missing_price_policy
max_participation_rate
```

执行顺序必须清晰：

```text
读取前一日持仓
→ 接收目标权重
→ 计算需卖出的旧持仓
→ 应用 T+1/跌停/停牌约束
→ 计算可用现金
→ 应用涨停/停牌/成交量约束买入
→ 计算费用和滑点
→ 更新持仓与现金
→ 用当日估值价记录净值
```

`BacktestRunArtifact` 必须保存：

- `backtest_run_id`；
- `strategy_run_id`；
- `data_snapshot_id`；
- 完整 BacktestSpec；
- target weights；
- orders、fills/trades；
- 每日 positions、cash、equity；
- constraint events；
- turnover、cost、exposure；
- benchmark 和 excess returns；
- performance metrics；
- per-year/per-month breakdown；
- run manifest 和数据 hash。

## 8. 统一 Artifact Store

### 8.1 目录布局

```text
artifact_store/
├── data/<data_snapshot_id>/
├── factor_libraries/<factor_library_id>/
├── factor_matrices/<factor_matrix_id>/
├── model_runs/<model_run_id>/
├── prediction_runs/<prediction_run_id>/
├── strategy_runs/<strategy_run_id>/
├── backtest_runs/<backtest_run_id>/
├── runs/<run_id>/
├── aliases/
│   ├── research_candidate.json
│   └── production_default.json
└── catalog.sqlite
```

大文件使用 parquet/pickle/native model format，索引和查询信息保存到 SQLite。不要把大型 DataFrame 存入 SQLite。

### 8.2 ID 生成

使用 canonical JSON：

- dict key 排序；
- 日期统一 ISO 格式；
- tuple/list 顺序保留；
- float 使用稳定序列化；
- 排除 `created_at`、PID、运行耗时等非确定字段；
- SHA-256 截取足够长度作为 ID。

相同 spec 和相同父产物应得到相同逻辑 ID。若要允许重复运行，应另设 `attempt_id`。

### 8.3 RunManifest

```json
{
  "schema_version": "1",
  "run_id": "run_...",
  "run_type": "model_train",
  "status": "completed",
  "pid": 12345,
  "created_at": "...",
  "started_at": "...",
  "completed_at": "...",
  "git_commit": "...",
  "git_dirty": true,
  "parent_artifact_ids": ["..."],
  "config_hash": "...",
  "outputs": [
    {"path": "oof_predictions.parquet", "sha256": "..."}
  ],
  "metrics": {},
  "error": null
}
```

### 8.4 原子发布

运行过程写入：

```text
artifact_store/.staging/<attempt_id>/
```

流程：

1. 创建 staging 和 `status=running`；
2. 写 PID、heartbeat；
3. 生成全部文件；
4. 校验 schema 和文件 hash；
5. 写 `status=completed`；
6. 原子 rename 到正式 artifact 目录；
7. 更新 catalog；
8. 可选更新 research alias，但禁止自动更新 production alias。

失败时保留 staging manifest 和错误日志，状态为 `failed`。失败目录不得被 `latest` 或 compare 自动选择。

### 8.5 运行管理

Runner 应支持：

```bash
python -m cli run status <run_id>
python -m cli run list --status running
python -m cli run cancel <run_id>
python -m cli run logs <run_id>
python -m cli run recover
```

`recover` 检查：

- PID 是否存在；
- heartbeat 是否超时；
- 已退出但 status 仍为 running 的任务标记为 failed；
- 输出完整且校验通过时允许显式 finalize；
- 不自动 kill 不属于本 run 的 PID。

长任务按 fold/seed 启动独立子进程，并限制并行数和内存。父 runner 汇总状态，避免单进程累积 LightGBM native memory。

## 9. 因子与因子库分析流程

### 9.1 单因子分析

每个因子至少输出：

- 每日 Pearson IC；
- 每日 Spearman RankIC；
- 均值、标准差、IR、t-stat；
- 正 IC 比例；
- 分位数组合收益；
- coverage、首末有效日期、warm-up；
- 因子自相关和换手；
- horizon decay：1/5/10 日；
- 分年份、市场状态结果；
- 极端值和分布审计。

禁止用全样本相关替代每日截面 IC。

### 9.2 因子家族分析

统一 factor family metadata，不再同时维护多套名称前缀映射。家族分析包括：

- standalone library；
- add-one to baseline；
- leave-one-family-out；
- within-date family permutation；
- family coverage；
- family feature count；
- paired OOF delta 及 block bootstrap CI。

### 9.3 去重

分三层执行：

1. 确定性重复：exact、affine、rank duplicate；
2. 统计冗余：每日截面 rank correlation 的时间聚合；
3. 模型冗余：add-one/LOFO/permutation 的 OOF 增量。

高相关不自动删除。最终 library 是否保留某因子或窗口，以模型 OOF 增量为主。

### 9.4 因子库晋级

建议保留当前严格门槛：

- 平均 paired ΔRankIC 达标；
- block bootstrap CI 下界大于 0；
- 至少 4/5 外层折为正；
- 多 seed 稳定；
- 增量不过度集中在单年；
- coverage 达标；
- negative control 接近 0。

晋级命令必须显式指定来源和目标：

```bash
python -m cli library promote \
  --library-id <id> \
  --alias production_default \
  --reason-file decision.md
```

## 10. 模型分析流程

### 10.1 公平比较

模型比较固定：

- 同一 DataSnapshot；
- 同一 FactorLibrary；
- 同一 LabelSpec；
- 同一 SplitSpec；
- 同一 OOF index；
- 相同 seed 集合或明确报告差异；
- 相同 early-stopping 数据边界。

### 10.2 输出指标

模型至少输出：

- daily IC/RankIC；
- IC/RankIC mean、IR；
- NDCG 或 top-k precision（ranking objective）；
- prediction coverage/std/unique count；
- long-short label spread，仅作为模型诊断；
- 分 fold、分 year、分 seed；
- paired delta 和 CI；
- feature importance、permutation、SHAP 可选；
- 训练时间、推理时间、内存。

策略收益不得作为因子或模型是否有效的唯一依据。

### 10.3 模型与策略复用

模型训练完成后先生成 PredictionArtifact。策略 sweep 只读取该 prediction：

```text
model_run_001
    └── prediction_run_001
        ├── weekly_top5
        ├── weekly_top10
        ├── monthly_top20
        └── weekly_top5_with_risk_overlay
```

这样策略参数变化不需要重新训练模型。

## 11. 策略与回测分析流程

### 11.1 策略分析维度

- top_n；
- rebalance frequency/day；
- equal/rank/score weights；
- hold buffer；
- max holding days；
- turnover cap；
- industry cap；
- single-name cap；
- cash buffer；
- risk overlay。

### 11.2 回测输出维度

- total/annual return；
- volatility、Sharpe、Sortino；
- max drawdown、drawdown duration；
- benchmark excess return、information ratio；
- turnover、cost drag；
- gross/net exposure；
- holdings count；
- constraint rejection counts；
- per-year/per-month performance；
- capacity proxy；
- trade-level realized PnL。

### 11.3 防止未来数据

必须明确以下时间点：

```text
feature_asof
prediction_time
decision_time
execution_time
valuation_time
```

例如收盘后生成分数的策略，不得使用同日收盘价无延迟成交。必须配置为下一可交易时点执行。

## 12. 统一 CLI

建议最终入口为 `python -m cli`，命令分组如下：

```bash
# 数据
python -m cli data snapshot create --spec configs/data/csi300.json
python -m cli data snapshot show <id>

# 因子定义和因子库
python -m cli factor list
python -m cli library build --spec configs/libraries/alpha158.json
python -m cli library evaluate --library-id <id> --protocol formal_p1
python -m cli library compare <id1> <id2>

# 模型
python -m cli model train --library-id <id> --spec configs/models/lgbm.json
python -m cli model predict --model-run-id <id> --segment test
python -m cli model compare <run1> <run2>

# 策略与回测
python -m cli strategy run --prediction-run-id <id> --spec configs/strategies/weekly_top5.json
python -m cli backtest run --strategy-run-id <id> --spec configs/backtests/cn_close_to_open.json
python -m cli backtest compare <run1> <run2>

# 运行和产物
python -m cli run list
python -m cli run show <id>
python -m cli run status <id>
python -m cli run replay <id>
python -m cli artifact verify <id>
```

CLI 只解析参数并调用 application service，不包含业务逻辑，不使用源码 `exec`，不直接修改全局 store 常量。

## 13. 配置体系

建议按领域拆分配置：

```text
configs/
├── data/
├── libraries/
├── labels/
├── splits/
├── models/
├── strategies/
├── backtests/
└── experiments/
```

组合实验配置只引用子 spec：

```json
{
  "schema_version": "1",
  "data": "data/csi300_pit_2016_2025.json",
  "library": "libraries/alpha158.json",
  "label": "labels/fwd_close_5d.json",
  "split": "splits/walk_forward_2021_2025.json",
  "model": "models/lgbm_regression.json",
  "strategy": "strategies/weekly_top5.json",
  "backtest": "backtests/cn_next_open.json"
}
```

所有配置加载后必须完成 schema validation，未知字段应报错，不能静默忽略。

## 14. 测试架构

### 14.1 Contract tests

- Panel index 名称、顺序和 dtype；
- FactorDefinition ID 稳定；
- FactorLibrary ID 与顺序稳定；
- ScorePanel 不能被当作 TargetWeightPanel；
- artifact hash roundtrip；
- schema version validation。

### 14.2 因子测试

- 每个 rolling/shift 只在 instrument 内执行；
- 标签公式和 horizon；
- 因子 warm-up；
- manifest 与实际列一一对应；
- deterministic duplicate；
- 每日截面相关去重；
- family mapping 唯一。

### 14.3 模型测试

- selected factor columns 真实进入 fit；
- 特征顺序变化时预测失败；
- preprocessing fitted state 被复用；
- train/valid/test 无重叠；
- purge 正确；
- OOF index 在候选间一致；
- ranking group 与日期截面对齐；
- ensemble artifact 保存的是可预测模型，而不是 prediction Series。

### 14.4 策略测试

- top_n 和权重和；
- 空输入；
- hold buffer；
- 掉出候选后的目标权重为 0；
- 行业和单票限制；
- 风险 overlay；
- 策略状态不跨独立 run 泄漏。

### 14.5 回测测试

- 旧持仓不在目标中时卖出；
- 买入当日不可卖；
- 下一交易日可卖；
- 涨停不能买、跌停不能卖；
- 停牌不能交易但可估值；
- 100 股 lot；
- 手续费、印花税和滑点；
- 执行延迟和执行价格；
- 现金不为负；
- positions、cash、equity 守恒；
- 无价格时按配置 fail/skip，不静默使用 0；
- benchmark 对齐。

### 14.6 Golden end-to-end test

构造一个固定的小型 panel：

- 约 30 个交易日；
- 5 只股票；
- 已知因子、标签和预测顺序；
- 包含一次涨停、一次跌停、一次停牌；
- 包含一次目标股票替换；
- 包含 T+1 卖出尝试。

完整执行：

```text
DataSnapshot
→ FactorLibrary
→ FactorMatrix
→ ModelRun
→ Prediction
→ StrategyRun
→ BacktestRun
```

断言最终 trades、positions、cash、equity 和 artifact lineage。该测试必须是真正执行流程，不能只断言对象存在。

### 14.7 Replay test

同一个 completed run replay 后应满足：

- spec hash 相同；
- 输入 artifact ID 相同；
- 固定 seed 下 OOF predictions hash 相同或在允许浮点容差内；
- 策略目标权重一致；
- 回测成交和净值一致。

## 15. 迁移计划

### P0：冻结不可信默认入口

任务：

1. 在 README 和旧回测报告中标记旧收益为待复核；
2. 默认配置从 custom 改为明确 alias，但在正式晋级前不自动替换生产 alias；
3. 所有新代码统一使用 `forward_close_return()`；
4. 所有新模型评估统一使用 purged split 和每日截面 RankIC；
5. 给旧 `run_backtest.py` 增加 deprecation warning；
6. 禁止旧入口自动更新生产 latest。

验收：

- 仓库不存在新实现的 `pct_change(-horizon)` 标签；
- 训练/验证日期重叠测试失败即阻止运行；
- README 不再把旧 67.79% 当作已验证结论；
- 无研究任务自动更新生产 alias。

### P1：建立 contracts 和 artifact store

任务：

1. 实现 canonical JSON/hash；
2. 实现核心 spec/artifact dataclass；
3. 实现 RunManifest；
4. 实现 staging、atomic finalize、verify；
5. 实现 catalog；
6. 实现 alias，但仅允许显式 promote；
7. 实现 run status/PID/heartbeat。

验收：

- 相同 spec 产生稳定 ID；
- completed artifact 修改后 verify 失败；
- failed run 不进入正式目录；
- 可列出 running/failed/completed；
- 孤儿 PID 可以被识别但不会误杀其他进程。

### P2：统一因子定义与因子库

任务：

1. 将现有 factor manifest 升级为 FactorDefinition registry；
2. 将 Alpha158/Pulse/QuantEdge/RSRS 注册为定义；
3. 实现 FactorLibrarySpec；
4. 实现 FeatureProvider 和 FactorMatrix cache；
5. 合并重复 family mapping；
6. 修正相关去重和 incremental dedup 命名/实现；
7. 将现有 LGBM effectiveness harness 改为消费 factor library artifact。

验收：

- manifest 与生成列严格一致；
- library ID 可复算；
- 同一 snapshot+library 命中缓存；
- selected library 的列真实等于模型输入列；
- 不支持的 residual/industry 因子不会伪造生成。

### P3：统一模型训练和预测

任务：

1. 将训练入口改为 `factor_matrix_id + ModelSpec + LabelSpec + SplitSpec`；
2. 让 selected factors 和 preprocessing 真正生效；
3. 修复 ranking objective 被后续模型池覆盖的问题；
4. 修复 ensemble 保存 prediction 而非模型的问题；
5. 输出 ModelRunArtifact 和 OOF predictions；
6. 实现 PredictionArtifact；
7. 推理前强校验 feature hash 和 preprocessing state。

验收：

- 模型 artifact 中 feature list 非空；
- 训练和预测 feature hash 相同；
- 删除或重排特征后预测 fail fast；
- 相同 prediction 可被多个策略复用；
- paired model comparison 可生成统一报告。

### P4：策略和回测边界重构

任务：

1. 引入 ScorePanel/TargetWeightPanel；
2. 将 weekly_top5 改为纯 ScorePanel → TargetWeightPanel；
3. 将 risk overlay 从交易执行中分离；
4. 修复旧持仓清仓逻辑；
5. 正确实现 T+1 状态；
6. 实现 execution delay；
7. 加入 tradability panel；
8. 修复绩效指标和 trade PnL；
9. 输出完整 BacktestRunArtifact。

验收：

- golden backtest 全部通过；
- ScorePanel 直接传入引擎会报类型错误；
- 掉出目标股票能够按约束卖出；
- 交易约束事件可审计；
- 现金与持仓价值守恒；
- 同一 strategy run 可在不同成本假设下复用回测。

### P5：统一 runner、CLI 和 compare

任务：

1. 实现单一 CLI；
2. 删除 `exec` 源码加载；
3. 实现真实 replay；
4. 实现 library/model/strategy/backtest compare；
5. 实现任务取消和恢复；
6. 实现资源限制和 seed/fold 分片。

验收：

- 从 CLI 可完成完整 golden pipeline；
- replay 真实执行而不是复制配置；
- detached process 可以通过 run ID 追踪；
- compare 不允许混用不兼容的数据/切分，除非显式 override 并警告。

### P6：迁移旧脚本和文档

任务：

1. 将可保留的根脚本改为薄 CLI wrapper；
2. 其他脚本移动到 `scripts/legacy/`；
3. 更新 README、QUICK_START 和 pipeline 文档；
4. 添加根目录 `.gitignore`；
5. 添加 `pyproject.toml` 和 console entry point；
6. 清理仓库中的 `__pycache__`、根模型、日志和生成产物跟踪；
7. 提供旧 store 到新 artifact store 的只读迁移工具。

验收：

- README 只推荐一个入口；
- 文档默认因子库与 production alias 一致；
- 生成产物不污染 git status；
- 历史产物不删除，能够通过 legacy catalog 查询；
- 全量测试通过。

## 16. 建议提交顺序

每个阶段拆成可独立验收的 commit，不要一次提交全部架构：

1. `contracts: add canonical schemas and stable ids`
2. `store: add immutable artifacts and run lifecycle`
3. `factors: add versioned factor libraries and matrix cache`
4. `models: enforce feature lineage in train and predict`
5. `strategies: separate scores from target weights`
6. `backtest: fix execution state and tradability contracts`
7. `experiments: add runner replay and comparisons`
8. `cli: route all workflows through application services`
9. `tests: add golden end-to-end and replay coverage`
10. `docs: deprecate legacy entry points and update defaults`

每个 commit 都应：

- 运行相关 unit/integration tests；
- 不修改无关用户产物；
- 不删除历史实验；
- 不自动更新 production alias；
- 在迁移期保留必要兼容层；
- 记录 schema version 变化。

## 17. Luna 执行约束

Luna 实施时必须遵守：

1. 先完成 P0/P1，再改业务模块；
2. 不在同一提交中同时重写因子公式和回测引擎；
3. 不使用旧回测收益作为重构正确性的断言；
4. 不删除现有 `factor_store`、`model_store`、`experiment_store`；
5. 不覆盖当前工作区中的用户改动；
6. 文件修改使用小步迁移和兼容适配器；
7. 新接口必须有类型提示和 schema validation；
8. 新运行默认写 staging，成功后原子发布；
9. 任何 fallback 必须在 manifest 中记录；
10. 每阶段结束给出完成项、未完成项、测试结果和迁移风险；
11. 若当前仍有实验进程运行，不修改其正在写入的产物目录；
12. 未达到阶段验收条件时，不进入下一阶段。

## 18. Definition of Done

整个架构改造完成的标准是：

- [x] 任一模型都能追溯到唯一 DataSnapshot 和 FactorLibrary；
- [x] 任一预测都能证明训练与推理特征完全一致；
- [x] 任一策略运行都只依赖 PredictionArtifact 和 StrategySpec；
- [x] 任一回测都能追溯到目标权重、交易规则和行情快照；
- [x] 因子库、模型、策略和回测可以分别比较；
- [x] 同一 PredictionArtifact 可以运行多个策略；
- [x] 同一 StrategyRun 可以运行多个成本/执行假设；
- [x] 所有正式比较使用共享 OOF index 或明确报告不兼容；
- [x] replay 能真实重建历史运行；
- [x] failed/running 任务不会被当作成功产物；
- [x] PID、heartbeat 和状态可查询；
- [x] 生产默认版本只能通过显式 promote 修改；
- [x] golden contract/e2e test 覆盖完整 artifact 链路；
- [x] README 已将旧收益标为待复核，并将 artifact CLI 作为生命周期入口；
- [x] 旧 67.79% 结果已明确归档为不可信旧结果；
- [x] 全量测试通过，且测试不污染正式 store。

## 19. 最终期望的使用体验

完成改造后，一个研究者应能按如下流程工作：

```bash
# 构建两个因子库
python -m cli library build --spec configs/libraries/alpha158.json
python -m cli library build --spec configs/libraries/alpha158_pulse.json

# 在同一协议下比较因子库
python -m cli library evaluate --library-id <alpha158_id> --protocol formal_p1
python -m cli library evaluate --library-id <pulse_id> --protocol formal_p1
python -m cli library compare <run_a> <run_b>

# 选择某一因子库训练两个模型
python -m cli model train --library-id <id> --spec configs/models/lgbm_regression.json
python -m cli model train --library-id <id> --spec configs/models/lgbm_ranker.json
python -m cli model compare <model_run_a> <model_run_b>

# 生成一次预测，运行多个策略
python -m cli model predict --model-run-id <id> --segment test
python -m cli strategy run --prediction-run-id <id> --spec configs/strategies/weekly_top5.json
python -m cli strategy run --prediction-run-id <id> --spec configs/strategies/weekly_top10.json

# 在统一执行假设下比较策略
python -m cli backtest run --strategy-run-id <id1> --spec configs/backtests/cn_next_open.json
python -m cli backtest run --strategy-run-id <id2> --spec configs/backtests/cn_next_open.json
python -m cli backtest compare <bt_run_1> <bt_run_2>
```

任何结果都可以回答四个问题：

1. 用了哪份数据和股票池？
2. 用了哪个不可变因子库和哪些真实特征？
3. 模型、预测、策略和执行参数分别是什么？
4. 能否在相同环境下完整复现？

当这四个问题都能从 RunManifest 和 artifact lineage 中直接得到答案时，本项目才真正具备方便、可信地进行“因子—因子库—模型—策略”分析和回测的能力。
