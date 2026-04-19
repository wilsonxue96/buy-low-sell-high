# Pipeline 概览

## 完整流程

```
数据层 → 因子层 → 模型层 → 策略层 → 回测层 → 报告层
```

### 核心入口

```bash
# 一键回测（推荐）
python run_backtest.py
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
| `custom` | 114 | AlphaPulse(78) + QuantEdge(36)（**默认，推荐**） |
| `alpha158` | 158 | Qlib 标准因子（存在兼容性问题） |
| `custom_combo` | 272 | Alpha158 + 自定义组合（存在兼容性问题） |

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

**weekly_top5** — 周频精选 N 只股票，周二调仓。

```python
signals = generate_signals_weekly_top5(predictions, top_n=5)
```

### 5. 回测层

| 功能 | 说明 |
|------|------|
| T+1 交易 | 当日买入，次日可卖 |
| 涨跌停过滤 | 不交易涨跌停股票 |
| 滑点 | 默认 0（可配置） |
| 手续费 | 默认 0.0008 |

### 6. 报告层

输出到 `experiment_store/run_YYYYMMDD_HHMMSS/`：

```
├── config.json          # 实验配置
├── model.pkl           # 训练模型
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
# 回测（核心命令）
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
