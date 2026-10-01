# 变更日志 (Changelog)

## 2026-10-01：T3 日常操作链路

- Git 检查点 `c0719e8` 保存重构前工作区。
- 新增 `cli.t3` 数据更新、最终模型评分、收盘计划、开盘约束检查、成交回填及异常恢复。
- 修复增量日线更新覆盖历史数据的问题；前复权数据采用全历史刷新以处理除权重算。
- 交付 T3 LightGBM 三种子最终模型与日常手册。历史同收盘风险成交 S8 门槛未改写，新下一开盘流程尚无历史收益回测。

> 历史版本记录；当前日常入口见 [T3 操作手册](cli/t3.md)。

---

## 2026-10-01 最终策略选择记录

- 项目负责人选择 T3 `C1_BREACH_ONLY_GUARD` 作为最终策略架构。
- 保留 Round 3 S8 FAIL 及未启用状态：冻结实现存在收盘 breach 检测后同收盘成交的时序问题。
- Stage-1 风险控制活动例外记为 TRUE；严格 2–4 单/月目标仍为 FAIL。
- 未更新生产 alias。完整决策见[最终策略选择记录](strategy/final-stage-selection.md)。

## v4.2 (当前版本)

> 发布日期: 2026-04-19

### 新增功能

#### 1. JSON 配置文件支持

新增 `trading_system.config_loader` 模块，支持 JSON 配置文件定义完整参数：

```bash
# 使用默认配置
python run_backtest.py

# 指定配置文件
python run_backtest.py --config my_config.json

# 保存当前配置
python run_backtest.py --save-config backup.json
```

配置文件结构：
```json
{
  "version": 1,
  "factor": {"type": "custom", "params": {}},
  "model": {"type": "lgbm", "params": {"n_estimators": 200}},
  "strategy": {"type": "weekly_top5", "top_n": 5},
  "backtest": {
    "train_start": "2021-01-01",
    "initial_capital": 10000000
  }
}
```

#### 2. 配置数据类

新增 `trading_system.backtest_config` 模块，提供类型安全的配置访问：

```python
from trading_system.backtest_config import BacktestConfig

config = BacktestConfig.from_dict(config_dict)
config_dict = config.to_dict()
```

### 新增文件

| 文件 | 说明 |
|------|------|
| `configs/best.json` | 默认最佳配置模板 |
| `trading_system/config_loader.py` | 配置加载器 |
| `trading_system/backtest_config.py` | 配置数据类 |
| `tests/unit/test_config_loader.py` | 配置加载器测试 (13个) |
| `tests/unit/test_backtest_config.py` | 配置数据类测试 (6个) |

### 测试

- 新增 19 个单元测试，覆盖正常加载、错误处理、边界情况
- 集成测试验证配置文件加载和保存功能

---

## v4.1 (上一版本)

> 发布日期: 2026-04-18

### 新增功能

#### 1. 因子预处理模块

新增 `trading_system.factors.preprocess` 模块，支持以下预处理：

| 功能 | 说明 |
|------|------|
| Winsorize | 截断极端值（默认 ±3σ） |
| Z-score | 标准化到均值 0，标准差 1 |
| 市值中性化 | 回归市值取残差 |
| 行业中性化 | 回归行业哑变量取残差 |

```python
from trading_system.factors.preprocess import FactorPreprocessor

processor = FactorPreprocessor(
    winsorize=True,
    zscore=True,
    median_fill=True,
    neutralize_market_cap=True,
    neutralize_industry=True,
)

processed = processor.fit_transform(feature_df)
```

#### 2. 因子存储系统

新增 `trading_system.factor_store` 模块，规范化因子评估结果管理：

- `save_factor_run()`: 保存评估结果
- `load_latest()`: 加载最新评估
- `list_runs()`: 列出所有历史运行
- `factor_store/latest/`: 自动同步最新结果

#### 3. 排序目标支持

新增 LambdaRank 和 Rank XENDCG 排序目标：

```python
from trading_system.config import cross_sectional_config

task = cross_sectional_config(
    objective="lambdarank",   # 或 "rank_xendcg"
    rank_bins=5,
)
```

#### 4. NDCG@K 评估

在 Pipeline 中新增 NDCG@10 评估指标：

```python
# Pipeline 自动计算
# 输出: NDCG@10: 0.6542
```

### 配置变更

| 字段 | 变更 | 说明 |
|------|------|------|
| `TaskConfig.factor_source` | 新增 | 因子来源配置 |
| `TaskConfig.selected_factors` | 新增 | 自定义因子列表 |
| `TaskConfig.preprocess` | 新增 | 预处理开关（默认 True） |
| `TaskConfig.winsorize` | 新增 | Winsorize 开关 |
| `TaskConfig.zscore` | 新增 | Z-score 开关 |
| `TaskConfig.neutralize_market_cap` | 新增 | 市值中性化开关 |
| `TaskConfig.neutralize_industry` | 新增 | 行业中性化开关 |
| `TaskConfig.objective` | 新增 | 优化目标（默认 regression） |
| `TaskConfig.rank_bins` | 新增 | 排序标签分档数 |

### Bug 修复

- 修复 PyTorch 时序模型在 `model.fit()` 阶段的兼容性问题
- 修复 XGBoost NaN 容忍问题（新增 SafeXGBModel）
- 修复 CatBoost GPU 设备检测

### 文档更新

- 新增 `docs/algorithms/` 目录（models.md, objectives.md, metrics.md, time-splits.md）
- 新增 `docs/api/` 目录（config.md, pipeline.md, model-trainer.md, factor-store.md）
- 扩展 `docs/testing.md`（测试结构与冒烟测试命令）

---

## v4.0 — AlphaPulse / QuantEdge 命名

> 发布日期: ~2026-04

### 重命名

系统从早期版本重命名为 **AlphaPulse/QuantEdge** 框架，并进行了架构重构。

### 核心变更

1. **模块重组**: 从单文件拆分为 `trading_system/` 包
2. **Pipeline 重构**: 引入 `TrainPipeline` 和 `PredictPipeline`
3. **配置系统**: 引入 `TaskConfig` 统一配置管理
4. **评估指标**: 引入 `EvalMetric` 枚举
5. **模型工件**: 引入 `ModelArtifact` 替代裸 pickle

### 目录结构变更

```
# v4.0
trading_system/
├── config.py
├── pipeline.py
├── model_trainer.py
├── qlib_setup.py
├── model_artifact.py
├── eval_registry.py
├── factor_store.py
└── factors/
    └── preprocess.py

# v3.x
train.py
predict.py
model.py
```

---

## v3.0 — Pipeline 重构

> 发布日期: ~2026-03

### 架构变更

从命令行脚本模式重构为 Pipeline 模式：

```python
# v3.x
python train.py --model LGBM --output ./model.pkl
python predict.py --model ./model.pkl --output ./signals.csv

# v4.0+
from trading_system.config import cross_sectional_config
from trading_system.pipeline import train

task = cross_sectional_config(label_days=5)
artifact = train(task)
```

### 新增功能

- 20 模型池支持（GBDT + 深度学习 + 线性）
- GPU 加速（LGBM, XGBoost, CatBoost, PyTorch）
- 多指标评估（IC, RankIC, IC_IR, RankIC_IR）
- 集成学习（softmax 加权）

### 数据集支持

- **Alpha158**: 截面数据，158 个技术因子
- **Alpha360**: 时序数据，6 字段 × 60 天

---

## 历史版本

> 更早的版本信息请参考 Git 历史记录。

---

## 迁移指南

### v3.x → v4.0

```python
# v3.x
from train import train_model
model = train_model(model_name="LGBM", dataset=dataset)

# v4.0
from trading_system.config import cross_sectional_config
from trading_system.pipeline import train

task = cross_sectional_config(model_pool=["LGBM"])
artifact = train(task)
model = artifact.model
```

### v4.0 → v4.1

v4.1 完全向后兼容 v4.0，无需代码修改。新增功能均为可选：

```python
# 使用新功能（可选）
task = cross_sectional_config(
    preprocess=True,           # 新增：启用预处理
    objective="lambdarank",     # 新增：排序目标
    factor_source="latest",     # 新增：使用因子存储
)

# 不使用新功能（保持 v4.0 行为）
task = cross_sectional_config()  # 默认关闭预处理，使用回归目标
```

---

## 版本策略

| 版本类型 | 说明 | 示例 |
|---------|------|------|
| **主版本** | 不兼容的 API 变更 | v3.0 → v4.0 |
| **次版本** | 向后兼容的新功能 | v4.0 → v4.1 |
| **补丁版本** | Bug 修复 | v4.1.0 → v4.1.1 |

> **当前版本策略**: 主版本暂不规划，优先保持 API 稳定性。
