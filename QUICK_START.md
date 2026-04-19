# 快速开始 v4.2

## 操作流程

按以下顺序执行：环境检查 → 数据更新 → 回测 → 查看结果。

---

## 第一步：环境检查

```bash
conda activate trading
python -m cli.env
```

确认 qlib 数据路径正常即可。

---

## 第二步：数据更新（可选）

如果数据已存在，跳过此步。

```bash
# 首次安装：下载全量历史数据（约 2400+ 交易日）
python -m cli.data full --pool csi300

# 日常使用：增量更新最新交易日数据
python -m cli.data update --pool csi300
```

---

## 第三步：一键回测（推荐）

使用默认最佳配置：**AlphaPulse+QuantEdge 因子 + LGBM + weekly_top5**

```bash
python run_backtest.py
```

### 因子配置

| 参数 | 因子数 | 说明 |
|------|--------|------|
| `custom` | 114 | AlphaPulse(78) + QuantEdge(36)（**默认，推荐**） |
| `alpha158` | 158 | Qlib 标准因子（存在兼容性问题） |
| `custom_combo` | 272 | Alpha158 + 自定义组合（存在兼容性问题） |

### 示例

```bash
# 使用默认因子（推荐）
python run_backtest.py

# 持仓 10 只
python run_backtest.py --top-n 10

# 自定义时间范围
python run_backtest.py --train-start 2020-01-01 --test-end 2024-06-30
```

---

## 第四步：查看结果

```bash
# 查看最新实验报告
cat experiment_store/latest/report.md

# 查看净值曲线
cat experiment_store/latest/equity_curve.csv

# 查看交易记录
cat experiment_store/latest/trades.csv

# 查看调仓信号
cat experiment_store/latest/signals.csv

# 列出所有实验
python -m cli.experiment list

# 查看指定实验详情
python -m cli.experiment show --run-id run_20260418_120000
```

---

## 日常使用

### 每日收盘后

```bash
# 1. 更新数据
python -m cli.data update --pool csi300

# 2. 重新回测
python run_backtest.py
```

### 调整持仓数量

```bash
# 持仓 10 只
python run_backtest.py --top-n 10

# 持仓 20 只
python run_backtest.py --top-n 20
```

### 保存当前配置

```bash
python run_backtest.py --factor custom --top-n 10 --save-config my_config.json
```

### 使用保存的配置

```bash
python run_backtest.py --config my_config.json
```

---

## 回测结果（2024年测试集）

| 配置 | 年化收益 | Sharpe | 最大回撤 |
|------|----------|--------|----------|
| **custom** | **67.79%** | **1.67** | **-14.17%** |

---

## 完整文档

- [docs/index.md](docs/index.md) — 文档索引
- [docs/pipeline/overview.md](docs/pipeline/overview.md) — Pipeline 流程详解
- [docs/cli/index.md](docs/cli/index.md) — CLI 命令参考
