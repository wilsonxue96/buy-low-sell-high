# 评估指标 (Metrics)

> 当前版本: v4.1 | 模块: `trading_system.model_trainer`

---

## 概览

系统提供以下核心评估指标，用于模型选择与性能报告：

| 指标 | 全称 | 计算方式 | 用途 |
|------|------|---------|------|
| **IC** | Information Coefficient | Pearson 相关系数 | 线性相关 |
| **RankIC** | Rank Information Coefficient | Spearman 秩相关 | 排序相关 |
| **IC_IR** | IC Information Ratio | mean(IC) / std(IC) | IC 稳定性 |
| **RankIC_IR** | Rank IC Information Ratio | mean(RankIC) / std(RankIC) | RankIC 稳定性 |
| **LS_Sharpe** | Long-Short Sharpe | (Top - Bottom) ret / std | 多空组合 |
| **WinRate** | Win Rate | count(IC > 0) / total | 胜率 |

---

## 1. IC (Information Coefficient)

### 定义

```
IC = Pearson(pred, label)
```

预测分数与未来收益的 Pearson 相关系数，衡量**线性相关**能力。

### 日均 IC 计算

```python
import numpy as np
import pandas as pd
from scipy.stats import pearsonr

def compute_daily_ic(pred: pd.Series, label: pd.Series) -> list[float]:
    """逐日计算 IC，返回每日 IC 值列表。"""
    daily_ics = []
    common = pred.index.intersection(label.index)

    for dt, p_group in pred.loc[common].groupby(level="datetime"):
        l_group = label.loc[common]
        l_day = l_group[l_group.index.get_level_values("datetime") == dt]

        common_day = p_group.index.intersection(l_day.index)
        if len(common_day) < 3:
            continue

        p_day = p_group.loc[common_day]
        l_day = l_day.loc[common_day]

        if p_day.std() == 0 or l_day.std() == 0:
            continue

        corr, _ = pearsonr(p_day.values, l_day.values)
        if not np.isnan(corr):
            daily_ics.append(float(corr))

    return daily_ics
```

### IC 解读

| IC 范围 | 解读 |
|---------|------|
| IC > 0.10 | 优秀（行业顶级） |
| IC 0.03–0.10 | 可用（A 股普遍水平） |
| IC 0.01–0.03 | 勉强可用（接近噪声） |
| IC < 0.01 | 噪声（无预测能力） |

> **行业参考**: A 股 Alpha158 + GBDT 模型 IC 通常在 0.01–0.05 之间，远低于美股的 0.05–0.15。

### API

```python
from trading_system.model_trainer import ic_eval, ic_with_details

# 快速 IC
score = ic_eval(pred, label)  # -> float

# 带详细统计
details = ic_with_details(pred, label)
# {
#     'mean_ic': 0.031,
#     'ic_std': 0.142,
#     'ic_ir': 0.218,
#     'valid_days': 500,
#     'daily_ics': [0.05, -0.02, ...]
# }
```

---

## 2. RankIC (Rank Information Coefficient)

### 定义

```
RankIC = Spearman(pred, label)
```

预测排名与实际收益排名的 Spearman 秩相关系数，衡量**排序能力**。

### 特性

| 特性 | 说明 |
|------|------|
| 对异常值鲁棒 | 使用秩次而非原始值 |
| 排序相关 | 只关心相对顺序，不关心绝对大小 |
| 适合选股 | Top-K 选股只需排名正确 |

### API

```python
from trading_system.model_trainer import rank_ic_eval, rank_ic_with_details

# 快速 RankIC
score = rank_ic_eval(pred, label)

# 带详细统计
details = rank_ic_with_details(pred, label)
```

---

## 3. IC_IR (IC Information Ratio)

### 定义

```
IC_IR = mean(daily_IC) / std(daily_IC)
```

IC 的均值除以标准差，衡量 IC 的**稳定性/一致性**。

### 解读

| IC_IR | 解读 |
|-------|------|
| IC_IR > 1.0 | 优秀 — IC 非常稳定 |
| IC_IR 0.5–1.0 | 良好 — IC 相对稳定 |
| IC_IR 0.3–0.5 | 一般 — IC 波动较大 |
| IC_IR < 0.3 | 差 — IC 不稳定，可能随机 |

### 公式推导

```
IC_IR = IC_mean / IC_std

# 假设日 IC 服从 N(μ, σ²)
# 则 IC_IR = μ / σ

# 等价于年化 Sharpe（假设每日独立同分布）
# Sharpe_annual ≈ IC_IR × sqrt(252)
```

### 行业标准

> IC_IR > 0.5 的模型在实盘中表现更稳健，避免过拟合历史数据。

### API

```python
from trading_system.model_trainer import ic_ir_eval

ic_ir = ic_ir_eval(pred, label)

# 等价于:
details = ic_with_details(pred, label)
ic_ir = details['ic_ir'] if details['ic_std'] > 1e-10 else details['mean_ic'] * 100
```

---

## 4. RankIC_IR (Rank IC Information Ratio)

### 定义

```
RankIC_IR = mean(daily_RankIC) / std(daily_RankIC)
```

RankIC 的信息比率，**默认的模型选择指标**（综合考虑排序能力和稳定性）。

### 为什么优先使用 RankIC_IR？

1. **对异常值鲁棒**：Spearman 相关系数基于秩次，不受极端值影响
2. **稳定性加权**：IR 调整后的指标避免选择波动剧烈的模型
3. **选股场景匹配**：选股本质是排序问题，RankIC 比 IC 更直接

### API

```python
from trading_system.model_trainer import rank_ic_ir_eval

rank_ic_ir = rank_ic_ir_eval(pred, label)
```

### 配置为默认评估指标

```python
from trading_system.config import TaskConfig, EvalMetric

task = TaskConfig(
    eval_metric=EvalMetric.RANK_IC_IR,  # 默认值
)
```

---

## 5. LS_Sharpe (Long-Short Sharpe)

### 定义

```
LS_Sharpe = mean(daily_spread) / std(daily_spread)

其中:
  daily_spread = Top10% ret - Bottom10% ret
```

多空组合的日收益价差均值除以标准差。

### 计算过程

```python
def compute_ls_spread(pred: pd.Series, label: pd.Series) -> list[float]:
    spreads = []
    common = pred.index.intersection(label.index)

    for dt, p_group in pred.loc[common].groupby(level="datetime"):
        l_group = label.loc[common]
        l_day = l_group[l_group.index.get_level_values("datetime") == dt]

        if len(l_day) < 20:
            continue

        # Top / Bottom 10%
        n = max(1, len(p_group) // 10)
        top_ret = l_day.nlargest(n).mean()
        bottom_ret = l_day.nsmallest(n).mean()

        spreads.append(top_ret - bottom_ret)

    return spreads
```

### 解读

| LS_Sharpe | 解读 |
|-----------|------|
| > 1.0 | 优秀 — 多空组合收益显著且稳定 |
| 0.5–1.0 | 良好 — 有实用价值 |
| 0.3–0.5 | 一般 — 可用于辅助信号 |
| < 0.3 | 差 — 多空优势不明显 |

### API

```python
from trading_system.pipeline import _compute_long_short_spread

ls_spread = _compute_long_short_spread(pred, label)
```

---

## 6. WinRate (胜率)

### 定义

```
WinRate = count(daily_IC > 0) / total_valid_days
```

IC > 0 的交易日占比，衡量预测方向的一致性。

### 解读

| WinRate | 解读 |
|---------|------|
| > 60% | 优秀 |
| 50%–60% | 良好 |
| 45%–50% | 一般 |
| < 45% | 差 — 方向预测不稳定 |

> **注意**: WinRate > 50% 并不意味着盈利，因为幅度不对称（一次大跌可抵消多次小涨）。

### IC 分布重要性

| 指标 | 说明 |
|------|------|
| WinRate | IC > 0 的天数占比 |
| avg_pos | IC > 0 时的平均 IC |
| avg_neg | IC < 0 时的平均 IC |
| 理想状态 | WinRate > 55% 且 avg_pos > |avg_neg| |

---

## 7. NDCG@k (Normalized DCG)

### 定义

NDCG@K 衡量 Top-K 排序质量：

```
DCG@K = Σ (2^rel_i - 1) / log2(i + 1)   # 预测排序的 DCG
IDCG@K = Σ (2^rel_i - 1) / log2(i + 1) # 理想排序的 DCG
NDCG@K = DCG@K / IDCG@K
```

其中 `rel_i` 是第 i 位的相关性分数（基于实际收益的百分位排名）。

### Pipeline 实现

```python
from trading_system.pipeline import _compute_ndcg

ndcg = _compute_ndcg(pred, label, k=10)
```

### 解读

| NDCG@K | 质量 |
|--------|------|
| > 0.8 | 优秀 |
| 0.6–0.8 | 良好 |
| 0.4–0.6 | 一般 |
| < 0.4 | 较差 |

---

## 8. 完整评估函数接口

```python
# trading_system/model_trainer.py

def ic_eval(pred: pd.Series, label: pd.Series) -> float:
    """计算 IC（用于 model selection）"""

def rank_ic_eval(pred: pd.Series, label: pd.Series) -> float:
    """计算 Rank IC（用于 model selection）"""

def ic_ir_eval(pred: pd.Series, label: pd.Series) -> float:
    """计算 IC IR（用于 model selection）"""

def rank_ic_ir_eval(pred: pd.Series, label: pd.Series) -> float:
    """计算 Rank IC IR（用于 model selection）"""

def ic_with_details(pred: pd.Series, label: pd.Series) -> dict:
    """返回 IC + IC_IR + std + valid_days"""

def rank_ic_with_details(pred: pd.Series, label: pd.Series) -> dict:
    """返回 RankIC + RankIC_IR + std + valid_days"""
```

---

## 9. EvalMetric 枚举

```python
from trading_system.config import EvalMetric

# 可选值:
EvalMetric.IC         # Pearson IC
EvalMetric.IC_IR      # IC Information Ratio
EvalMetric.RANK_IC    # Spearman Rank IC
EvalMetric.RANK_IC_IR # Rank IC Information Ratio（默认）

# 使用方式:
task = TaskConfig(eval_metric=EvalMetric.RANK_IC_IR)
```

---

## 10. 综合评估报告

Pipeline 在训练完成后输出包含所有指标的对比表：

```
  Model         Status   IC      IC IR   RankIC  RankIC IR   Time
  ----------------------------------------------------------------
  LGBM          OK       0.0450  0.3120  0.0521  0.3850      45.2s
  XGB           OK       0.0501  0.3580  0.0580  0.4200      52.1s
  CatBoost      OK       0.0480  0.3300  0.0550  0.4000      68.5s
  HistGB        OK       0.0520  0.3700  0.0600  0.4400      30.2s
  DoubleEns...  OK       0.0550  0.4000  0.0630  0.4600     120.0s
  ALSTM         OK       0.0310  0.2180  0.0380  0.2800    1700.8s
  ...
```

> 系统默认选择 **RankIC_IR** 最高的模型作为最佳模型。
