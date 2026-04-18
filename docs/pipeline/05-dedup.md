# 去重与预处理 (Deduplication & Preprocessing)

## 文档目的

描述因子相关性去重算法、增量去重策略，以及预处理选项（Winsorize/Zscore/Neutralization）。

---

## 去重概述

```mermaid
flowchart TB
    subgraph INPUT["输入"]
        A[筛选后因子集<br/>50-80个]
    end

    subgraph STAGE1["Stage 1: 相关性去重"]
        B[计算相关矩阵]
        C{因子对相关性<br/>> 0.85?}
        D[保留 IR 最高]
        E[剔除其他]
    end

    subgraph STAGE2["Stage 2: 增量去重"]
        F[按 IR 排序]
        G[逐步加入因子]
        H{增量 IC<br/>> 阈值?}
        I[保留]
        J[跳过]
    end

    subgraph OUTPUT["输出"]
        K[去重后因子集<br/>30-50个]
    end

    A --> B
    B --> C
    C -->|是| D
    C -->|否| I
    D --> E
    E --> F
    F --> G
    G --> H
    H -->|是| I
    H -->|否| J
    I --> K
    J --> G
```

---

## Stage 1: 相关性去重

### 算法原理

```
对于高度相关的因子对 (corr > threshold):
  1. 计算两个因子的 RankIC_IR
  2. 保留 IR 较高的因子
  3. 剔除 IR 较低的因子
```

### 相关系数阈值

| 阈值 | 效果 | 保留因子数 |
|------|------|-----------|
| 0.95 | 宽松 | 40-60 |
| **0.85** | **平衡** | **30-50** |
| 0.70 | 严格 | 20-30 |

### 去重示例

| 保留因子 | 剔除因子 | 相关系数 | 保留 IR | 剔除 IR |
|----------|----------|----------|---------|---------|
| MIN5 | MIN10 | 0.952 | 0.1234 | 0.1156 |
| ROC5 | ROC10 | 0.913 | 0.0987 | 0.0876 |
| MA20 | MA60 | 0.889 | 0.0765 | 0.0698 |

---

## Stage 2: 增量去重

### 算法原理

```
1. 按 RankIC_IR 降序排列因子
2. 依次加入因子:
   - 计算加入后的整体 IC
   - 若增量 IC > threshold: 保留
   - 否则: 跳过
3. 直到所有因子遍历完毕
```

### 增量阈值

| 阈值 | 效果 | 说明 |
|------|------|------|
| 0.001 | 宽松 | 保留更多因子 |
| **0.0005** | **平衡** | **推荐** |
| 0.0001 | 严格 | 只保留最强因子 |

---

## CLI 命令

### 去重操作

```bash
# 默认参数 (阈值 0.85)
python -m cli.factor dedup

# 自定义阈值 (更严格)
python -m cli.factor dedup --threshold 0.7

# 宽松阈值
python -m cli.factor dedup --threshold 0.95

# 两阶段去重
python -m cli.factor dedup --mode corr_incremental
```

### 组合参数

```bash
# 相关性去重 + 增量去重
python -m cli.factor dedup --mode corr_incremental --threshold 0.85

# 仅相关性去重
python -m cli.factor dedup --mode corr

# 自定义增量阈值
python -m cli.factor dedup --mode corr_incremental --inc-threshold 0.001
```

---

## 命令行参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--threshold` | 相关系数阈值 | 0.85 |
| `--mode` | 去重模式 | corr |
| `--inc-threshold` | 增量 IC 阈值 | 0.0005 |
| `--run` | 指定评估运行 ID | latest |
| `--verbose` | 详细日志 | False |

### 去重模式

| 模式 | 说明 | 保留因子数 |
|------|------|------------|
| corr | 仅相关性去重 | 40-60 |
| **corr_incremental** | **两阶段去重** | **30-50** |

---

## 预处理选项

```mermaid
flowchart LR
    subgraph INPUT["原始因子"]
        F[因子值<br/>Raw Factor]
    end

    subgraph PROCESS["预处理步骤"]
        W[Winsorize<br/>异常值裁剪]
        Z[Z-Score<br/>标准化]
        N[Neutralization<br/>中性化]
    end

    subgraph OUTPUT["处理后因子"]
        P[干净因子<br/>Clean Factor]
    end

    F --> W
    W --> Z
    Z --> N
    N --> P
```

---

## Winsorize (异常值裁剪)

### 算法原理

```
使用 MAD (Median Absolute Deviation) 方法:

  MAD = median(|x - median(x)|)
  threshold = median(x) + k * MAD

  其中 k = 3 (默认)
```

### 效果示意

| 原始值 | 裁剪前 | 裁剪后 |
|--------|--------|--------|
| -5.2σ | 异常低 | -3σ |
| 3.8σ | 异常高 | +3σ |
| 0.2σ | 正常 | 0.2σ |

### 参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--winsorize` | 启用 winsorize | True |
| `--winsorize-k` | MAD 系数 | 3.0 |

---

## Z-Score (标准化)

### 算法原理

```
按交易日横截面标准化:

  z = (x - mean(x)) / std(x)

  其中 mean 和 std 按当日所有股票计算
```

### 效果

| 股票 | 原始 TURN5 | Z-Score TURN5 |
|------|-----------|---------------|
| A | 35.2% | 2.1 |
| B | 8.5% | -0.3 |
| C | 12.3% | 0.1 |

### 参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--zscore` | 启用 z-score | True |

---

## Neutralization (中性化)

### 1. 市值中性化

```
对市值因子回归，取残差:

  factor_residual = factor - β × market_cap
  β = cov(factor, market_cap) / var(market_cap)
```

### 2. 行业中性化

```
对行业 dummy 回归，取残差:

  factor_residual = factor - mean(factor_by_industry)
```

### 效果示意

| 因子 | 原始 IC | 市值中性 IC | 行业中性 IC |
|------|---------|-------------|-------------|
| TURN5 | 0.032 | 0.028 | 0.031 |
| VOLAT20 | 0.018 | 0.015 | 0.017 |
| MOM10 | 0.025 | 0.022 | 0.024 |

### 参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--neutralize-size` | 市值中性化 | True |
| `--neutralize-industry` | 行业中性化 | True |

---

## 完整预处理命令

```bash
# 默认预处理 (全部启用)
python -m cli.train cross-sectional --preprocess

# 仅 Winsorize
python -m cli.train cross-sectional --preprocess --no-zscore --no-neutralize-size --no-neutralize-industry

# 仅 Z-Score
python -m cli.train cross-sectional --preprocess --no-winsorize

# 无中性化
python -m cli.train cross-sectional --preprocess --no-neutralize-size --no-neutralize-industry

# 全部禁用 (原始因子)
python -m cli.train cross-sectional --no-winsorize --no-zscore
```

---

## 预处理参数速查

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--preprocess` | 启用预处理 | False |
| `--winsorize-k` | Winsorize 系数 | 3.0 |
| `--zscore` | Z-Score 标准化 | True |
| `--neutralize-size` | 市值中性化 | True |
| `--neutralize-industry` | 行业中性化 | True |
| `--no-winsorize` | 禁用 Winsorize | - |
| `--no-zscore` | 禁用 Z-Score | - |
| `--no-neutralize-size` | 禁用市值中性化 | - |
| `--no-neutralize-industry` | 禁用行业中性化 | - |

---

## 去重流程图

```mermaid
flowchart TB
    subgraph CORR_DEDUP["相关性去重"]
        A[计算因子相关矩阵] --> B{因子对相关性<br/>> 0.85?}
        B -->|是| C[比较 IR]
        B -->|否| F[保留两者]
        C --> D{IR_A > IR_B?}
        D -->|是| E[保留 A]
        D -->|否| G[保留 B]
        E --> H[标记剔除]
        G --> H
    end

    subgraph INC_DEDUP["增量去重"]
        I[按 IR 降序排列] --> J[取第一个因子]
        J --> K[依次加入因子]
        K --> L{增量 IC<br/>>> 0.0005?}
        L -->|是| M[保留]
        L -->|否| N[跳过]
        M --> O{还有因子?}
        N --> O
        O -->|是| K
        O -->|否| P[最终因子集]
    end

    H --> I
    F --> I
```

---

## 输出示例

```
============================================================
Factor Dedup  threshold=0.85
============================================================
  >> Loading latest factor evaluation
     Loaded run: E:\CODE\trading\factor_store\run_20260418_150000
     Total factors: 158
  >> Loading Alpha158 dataset for correlation matrix
  >> Computing correlation-based deduplication
     Kept: 45/158
     Dropped: 113
  >> Top correlation clusters
  ---+----------+-------+----------+----------+-------------
     Survivor       |  Dropped     |  Corr  |  Survivor_IR  |  Dropped_IR
  ---+----------+-------+----------+----------+-------------
     MIN5           |  MIN10       |  0.952 |  0.1234       |  0.1156
     ROC5           |  ROC10       |  0.913 |  0.0987       |  0.0876
     MA20           |  MA60        |  0.889 |  0.0765       |  0.0698
     ...
  >> Running incremental deduplication
     Incremental IC threshold: 0.0005
     Final factors: 32

============================================================
Final Summary
============================================================
  Original: 158
  After corr dedup: 45
  After inc dedup: 32
  Saved to: E:\CODE\trading\factor_store\run_20260418_152000
```

---

## 注意事项

### 1. 去重阈值选择

- **A 股市场**: 建议 0.85-0.90
- **成熟市场**: 建议 0.70-0.80

### 2. 预处理开销

| 预处理 | 时间开销 | 内存开销 |
|--------|----------|----------|
| Winsorize | +5% | +10% |
| Z-Score | +10% | +20% |
| Neutralization | +15% | +30% |

### 3. 预处理顺序

```
推荐顺序:
  1. Winsorize (异常值处理)
  2. Z-Score (标准化)
  3. Neutralization (中性化)
```

### 4. 因子类型敏感性

| 因子类型 | Winsorize | Z-Score | Neutralization |
|----------|-----------|---------|----------------|
| 动量类 | 重要 | 重要 | 中等 |
| 换手类 | 重要 | 重要 | 重要 |
| 波动类 | 中等 | 重要 | 中等 |
| 估值类 | 中等 | 中等 | 重要 |

---

## 相关文档

- [概览](./overview.md) - Pipeline 完整流程
- [04-因子选择](./04-factor-selection.md) - 筛选规则
- [06-模型训练](./06-training.md) - 训练配置
- [因子优化指南](../factor_optimization.md) - 完整去重流程
