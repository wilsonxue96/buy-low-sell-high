# Pipeline 概览

## 完整流程

```
数据层 → 因子层 → 模型层 → 策略层 → 回测层 → 报告层
```

### 历史兼容入口

```bash
# 仅用于兼容验证；不作为正式研究基准
python run_backtest.py
```

正式因子有效性研究应使用统一的实验产物和 purged walk-forward 协议。当前默认研究基线为 `Alpha158-only`；旧入口的历史 custom 收益结果需要重新验证后才能引用。

## 当前最终策略

项目负责人于 2026-10-01 选择 T3 `C1_BREACH_ONLY_GUARD` 作为最终策略架构，使用 Alpha158 + AMIHUD20 + IVOL20 的冻结预测和 E1 replacement-only 基线。S8 因收盘确认 breach 后同收盘成交而失败，因此当前是“策略已选定、实盘启用受阻”；不要把下方通用 `weekly_top5` API 示例当作 T3 的实现。完整决策和数据见[最终策略选择记录](../strategy/final-stage-selection.md)。

统一生命周期入口（正式主链路）：

```bash
python -m cli --help
python -m cli run list
python -m cli artifact verify <run_id>
python -m cli run replay <backtest_run_id>
python -m cli artifact resolve <alias>
python -m cli pipeline strategy --prediction-run-id <prediction_run_id>
python -m cli pipeline backtest --strategy-run-id <strategy_run_id> --prices prices.pkl
```

---

## 流程详解

### 1. 数据层

| 项目 | 说明 |
|------|------|
| 数据源 | qlib 二进制格式 |
| 数据路径 | `C:\Users\Wilson\.qlib\qlib_data\cn_data` |
| 股票池 | CSI300 |
| 更新命令 | `python -m cli.data update --pool csi300` |

### 2. 因子层

| 因子类型 | 因子数 | 说明 |
|----------|--------|------|
| `alpha158` | 158 | Qlib 标准因子，正式研究基线 |
| `pulse` / `quant_edge` | 研究库 | AlphaPulse / QuantEdge，research candidate |
| `alpha158_pulse` / `alpha158_quant_edge` | 研究库 | 组合库，必须按统一 OOF 协议复核 |

### 3. 模型层

当前仅支持 **LGBM 回归**。

```python
lgbm_params = {
    "n_estimators": 200,
    "learning_rate": 0.05,
    "max_depth": 8,
    "num_leaves": 31,
    "min_child_samples": 20,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "random_state": 42,
}
```

### 4. 策略层

**weekly_top5** — 通用策略接口示例：周频精选 N 只股票，周二调仓。当前最终策略为独立实验架构 T3，正式接口示例不代表 T3 已接入该 runner。正式接口是
`ScorePanel → TargetWeightPanel`；策略不加载模型或因子。

```python
from trading_system.strategies import create_strategy, generate_target_weight_panel
from trading_system.contracts import StrategySpec

strategy = create_strategy(StrategySpec(strategy_type="weekly_top5"))
targets = generate_target_weight_panel(strategy, score_panel)
```

### 5. 回测层

| 功能 | 说明 |
|------|------|
| T+1 交易 | 当日买入，次日可卖 |
| 涨跌停过滤 | 不交易涨跌停股票 |
| 滑点 | 默认 0（可配置） |
| 手续费 | 默认 0.0008 |

### 6. 报告层

新链路输出到 `artifact_store/runs/<run_id>/`；旧兼容链路仍输出到 `experiment_store/run_YYYYMMDD_HHMMSS/`：

```
├── config.json          # 实验配置
├── model.pkl           # 旧链路兼容模型文件
├── report.md           # 实验报告
├── equity_curve.csv    # 净值曲线
├── trades.csv          # 交易记录
├── signals.csv         # 调仓信号
├── factor_list.txt    # 因子列表
└── charts/            # 图表
```

---

## 数据时间切分

| 数据集 | 时间范围 | 用途 |
|--------|----------|------|
| Train | 2021-01-01 ~ 2023-12-31 | 模型训练 |
| Valid | 2023-01-01 ~ 2023-12-31 | 验证/早停 |
| Test | 2024-01-01 ~ 2024-12-31 | 回测评估 |

> 默认配置，可通过命令行参数覆盖。

---

## CLI 命令速查

```bash
# 旧链路回测（仅兼容验证）
python run_backtest.py                           # 默认配置
python run_backtest.py --factor alpha158          # 使用 Alpha158
python run_backtest.py --factor custom_combo      # 使用组合因子
python run_backtest.py --top-n 10                 # 持仓 10 只

# 数据管理
python -m cli.data update --pool csi300           # 增量更新
python -m cli.data full --pool csi300             # 全量下载

# 实验管理
python -m cli.experiment list                     # 列出实验
python -m cli.experiment show --run-id xxx        # 查看实验

# 环境检查
python -m cli.env                                  # 检查环境
```

---

## 相关文档

- [01-数据获取](./01-data.md) — 数据来源与更新
- [02-因子生成](./02-factors.md) — 因子体系详解
- [03-因子评估](./03-factor-evaluation.md) — 评估指标
- [06-模型训练](./06-training.md) — 模型配置
