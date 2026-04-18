# 快速开始 v4.2

## 5分钟上手

### 1. 激活环境

```bash
conda activate trading
```

### 2. 检查环境

```bash
python -m cli.env
```

### 3. 一键回测（推荐）

```bash
# 使用最佳配置（自定义因子 + LGBM + weekly_top5）
python run_backtest.py

# 查看结果
cat experiment_store/latest/report.md
```

---

## 快速命令参考

### 回测命令

```bash
# 默认配置
python run_backtest.py

# 使用 Alpha158 因子
python run_backtest.py --factor alpha158

# 使用组合因子
python run_backtest.py --factor custom_combo

# 持仓 10 只
python run_backtest.py --top-n 10

# 自定义时间范围
python run_backtest.py --train-start 2020-01-01 --test-end 2024-06-30
```

### 因子选择

| 参数 | 因子数 | 说明 |
|------|--------|------|
| `alpha158` | 158 | Qlib 标准因子 |
| `custom` | 114 | AlphaPulse + QuantEdge（**默认，最佳**） |
| `custom_combo` | 272 | Alpha158 + 自定义组合 |

### 查看结果

```bash
# 列出所有实验
ls experiment_store/run_*/

# 查看最新实验
ls experiment_store/latest/

# 查看净值曲线
cat experiment_store/latest/equity_curve.csv

# 查看交易记录
cat experiment_store/latest/trades.csv
```

---

## 完整回测流程

```bash
# 1. 默认回测（一条命令）
python run_backtest.py

# 2. 使用 Alpha158 因子对比
python run_backtest.py --factor alpha158

# 3. 使用组合因子
python run_backtest.py --factor custom_combo

# 4. 持仓 10 只
python run_backtest.py --top-n 10
```

---

## 历史命令（仍可用）

```bash
# 因子评估
python -m cli.factor eval

# 模型训练
python -m cli.train cross-sectional

# 实验管理
python -m cli.experiment list
python -m cli.experiment show --run-id run_YYYYMMDD_HHMMSS
```

---

## 回测结果参考（2024全年）

| 配置 | 年化收益 | Sharpe | 最大回撤 |
|------|----------|--------|----------|
| alpha158 | 12.28% | 0.17 | -35.08% |
| **custom** | **30.83%** | **0.70** | **-20.86%** |
| custom_combo | 37.47% | 0.86 | -20.95% |

---

## 更多信息

- 完整文档：[docs/index.md](./docs/index.md)
- CLI命令：[docs/cli/index.md](./docs/cli/index.md)
- 策略需求：[task_strategy_top5.md](./task_strategy_top5.md)