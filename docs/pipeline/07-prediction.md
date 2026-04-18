# 预测与排名 (Prediction & Ranking)

## 文档目的

描述如何使用训练好的模型进行预测、输出格式和报告生成。

---

## 预测流程

```mermaid
flowchart TB
    subgraph INPUT["输入"]
        A[训练好的模型]
        B[Test 数据集<br/>2025-2026]
        C[最新因子值]
    end

    subgraph PROCESS["预测过程"]
        D[加载模型]
        E[预测打分<br/>Model.predict]
        F[截面排名<br/>每日排序]
        G[Top-N 筛选]
    end

    subgraph OUTPUT["输出"]
        H[预测分数<br/>score.csv]
        I[股票排名<br/>rank.csv]
        J[详细报告<br/>report.md]
    end

    A --> D
    B --> D
    C --> E
    D --> E
    E --> F
    F --> G
    G --> H
    G --> I
    G --> J
```

---

## CLI 命令

### 预测排名

```bash
# 基本预测 (使用最新模型)
python -m cli.predict rank

# 指定 Top N
python -m cli.predict rank --top 20

# 指定日期范围
python -m cli.predict rank --start 2025-01-01 --end 2025-04-18

# 指定模型
python -m cli.predict rank --model run_20260418_160000
```

### 批量预测

```bash
# 预测多天
python -m cli.predict batch --start 2025-01-01 --end 2025-04-18

# 输出到指定目录
python -m cli.predict rank --output ./predictions/
```

### 报告生成

```bash
# 生成预测报告
python -m cli.predict report

# 生成详细 HTML 报告
python -m cli.predict report --format html

# 生成多模型对比报告
python -m cli.predict report --compare
```

---

## 命令行参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--top` | 输出 Top N | 50 |
| `--start` | 预测开始日期 | 2025-01-02 |
| `--end` | 预测结束日期 | 今天 |
| `--model` | 指定模型路径 | latest |
| `--output` | 输出目录 | ./predictions/ |
| `--format` | 输出格式 | csv |
| `--report` | 生成报告 | False |

---

## 输出格式

### 1. 预测分数 (score.csv)

```
date,instrument,score
2025-04-17,SH600000,0.8234
2025-04-17,SH600036,0.7567
2025-04-17,SH600519,0.7123
...
```

| 字段 | 类型 | 说明 |
|------|------|------|
| date | str | 交易日 |
| instrument | str | 股票代码 |
| score | float | 预测分数 (0-1) |

### 2. 股票排名 (rank.csv)

```
date,rank,instrument,score,industry,mktcap
2025-04-17,1,SH600000,0.8234,银行,12000亿
2025-04-17,2,SH600036,0.7567,银行,9800亿
2025-04-17,3,SH600519,0.7123,食品饮料,8500亿
...
```

| 字段 | 类型 | 说明 |
|------|------|------|
| date | str | 交易日 |
| rank | int | 排名 (1=最佳) |
| instrument | str | 股票代码 |
| score | float | 预测分数 |
| industry | str | 所属行业 |
| mktcap | float | 市值 (亿) |

### 3. Top-N 持仓 (portfolio.csv)

```
date,rank,instrument,score,weight
2025-04-17,1,SH600000,0.8234,0.05
2025-04-17,2,SH600036,0.7567,0.05
2025-04-17,3,SH600519,0.7123,0.04
...
```

| 字段 | 类型 | 说明 |
|------|------|------|
| date | str | 交易日 |
| rank | int | 排名 |
| instrument | str | 股票代码 |
| score | float | 预测分数 |
| weight | float | 等权权重 |

---

## 报告生成

### Markdown 报告 (默认)

```bash
python -m cli.predict report --format markdown
```

**报告结构:**

```markdown
# 预测报告

## 基本信息
- 预测日期: 2025-04-17
- 模型: LGBM
- 股票池: CSI300
- 因子数: 32

## Top 20 推荐

| 排名 | 股票代码 | 股票名称 | 预测分数 | 行业 | 市值(亿) |
|------|----------|----------|----------|------|----------|
| 1 | SH600000 | 浦发银行 | 0.8234 | 银行 | 12000 |
| 2 | SH600036 | 招商银行 | 0.7567 | 银行 | 9800 |
| ... | ... | ... | ... | ... | ... |

## 行业分布

| 行业 | 数量 | 平均分数 |
|------|------|----------|
| 银行 | 5 | 0.72 |
| 食品饮料 | 4 | 0.68 |
| ... | ... | ... |

## 模型信息
- 训练日期: 2026-04-18
- 验证 RankIC_IR: 0.6234
- 验证 IC: 0.0234
```

### HTML 报告

```bash
python -m cli.predict report --format html --output ./reports/
```

生成可交互的 HTML 报告，包含：
- 排序表格
- 行业分布图
- 市值分布图
- 因子暴露度

---

## 预测评估

### 事后评估指标

```python
# 计算预测期 IC
from sklearn.metrics import mean_squared_error
from scipy.stats import spearmanr

def evaluate_predictions(pred_df, label_df):
    ic = spearmanr(pred_df.score, label_df.label)[0]
    rank_ic = spearmanr(pred_df.rank, label_df.label)[0]
    return {"IC": ic, "RankIC": rank_ic}
```

| 指标 | 计算方法 | 参考阈值 |
|------|----------|----------|
| IC | Spearman(pred, label) | > 0.02 |
| RankIC | Spearman(rank, label) | > 0.03 |
| HitRate | count(correct_top10) / 10 | > 0.4 |

### 预测质量监控

```bash
# 监控预测稳定性
python -m cli.predict monitor

# 输出预测分布统计
python -m cli.predict stats
```

---

## 完整预测流程图

```mermaid
flowchart TB
    subgraph DAILY["每日流程"]
        A[获取最新数据] --> B[计算当日因子]
        B --> C[模型预测打分]
        C --> D[截面排名排序]
        D --> E[输出 Top-N]
        E --> F[生成报告]
    end

    subgraph WEEKLY["每周流程"]
        G[收集一周预测]
        H[计算周度 IC]
        I[更新模型评估]
        I --> J[决定是否调仓]
    end

    subgraph MONTHLY["每月流程"]
        K[重训模型]
        L[更新因子库]
        M[调整阈值参数]
    end

    F --> G
    G --> H
    H --> I
    I --> K
    K --> L
    L --> M
```

---

## 输出目录结构

```
predictions/
├── 2025-04-17/
│   ├── score.csv           # 预测分数
│   ├── rank.csv            # 股票排名
│   ├── top20.csv           # Top 20 持仓
│   └── report.md           # 预测报告
├── 2025-04-16/
│   └── ...
├── summary/
│   ├── daily_stats.csv     # 每日统计
│   └── weekly_ic.csv       # 周度 IC
└── archive/
    └── ...
```

---

## 注意事项

### 1. 预测时机

| 场景 | 建议时间 | 说明 |
|------|----------|------|
| 盘前预测 | 09:00-09:15 | 使用前一日因子 |
| 盘中预测 | 14:30-14:55 | 可用最新因子 |
| 盘后预测 | 15:30+ | 使用当日因子 |

### 2. 数据延迟

```
因子计算延迟:
  - 日内因子: T+0 (盘中)
  - 日线因子: T+1 (次日可用)
  - 中期因子: T+5 (5日均线)
```

### 3. Top-N 选择

| 场景 | Top N | 换手率 | 风险 |
|------|-------|--------|------|
| 保守 | 10 | 低 | 低 |
| 平衡 | 20-30 | 中 | 中 |
| 激进 | 50 | 高 | 高 |

### 4. 风险控制

建议设置预警阈值：
```python
# 预警条件
alert_conditions = {
    "ic_drop": 0.5,      # IC 下降 50%
    "rank_ic_drop": 0.5,  # RankIC 下降 50%
    "turnover_high": 0.8, # 换手率 > 80%
}
```

---

## 快速参考

```bash
# 一键预测
python -m cli.predict rank --top 20

# 生成报告
python -m cli.predict report

# 查看最新排名
cat predictions/$(date +%Y-%m-%d)/top20.csv
```

---

## 相关文档

- [概览](./overview.md) - Pipeline 完整流程
- [06-模型训练](./06-training.md) - 训练配置
- [架构文档](../architecture.md) - 系统架构
