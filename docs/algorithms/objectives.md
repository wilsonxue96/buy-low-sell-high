# 优化目标 (Objectives)

> 当前版本: v4.1

---

## 概览

系统支持三种优化目标，通过 `TaskConfig.objective` 参数指定：

| 目标 | 说明 | 适用场景 | 模型 |
|------|------|---------|------|
| `regression` | 标准回归（默认） | 连续收益预测 | LGBM, XGB, CatBoost, Linear |
| `lambdarank` | LambdaRank 成对排序 | Top-K 选股 | LGBM RankER |
| `rank_xendcg` | XENDCG 列表排序 | 组合优化 | LGBM RankER |

---

## 1. Regression（默认）

### 原理

将股票收益率预测视为标准回归问题，最小化均方误差（MSE）：

```
Loss = Σ(y_true - y_pred)² / n
```

模型输出连续分数，分数越高表示预期收益越高，截面排序后选择 Top-K。

### 配置

```python
from trading_system.config import cross_sectional_config

task = cross_sectional_config(
    objective="regression",  # 默认
    rank_bins=5,             # 仅影响标签离散化（用于 LambdaRank）
)
```

### 输出

- 预测分数：`pd.Series`（MultiIndex: datetime × instrument）
- 分数可直接用于截面排序
- 支持 `NDCG@K` 事后评估

### 适用模型

| 模型 | 说明 |
|------|------|
| LGBM | `loss="mse"` |
| XGBoost | `objective="reg:squarederror"` |
| CatBoost | 回归模式 |
| Linear | OLS 回归 |
| MLP | MSE 损失 |
| ALSTM/LSTM/GRU | MSE 损失 |

---

## 2. LambdaRank

### 原理

LambdaRank 是一种成对学习排序（Learning to Rank, LTR）算法，核心思想：

1. **成对比较**：对同一交易日内的股票对 (i, j)，若 `label_i > label_j`，模型应满足 `score_i > score_j`
2. **梯度加权**：根据排序位置的重要性加权，Top-K 靠前的错误排序惩罚更大
3. **无需离散化标签**：LambdaRank 可以直接处理连续标签

**梯度项**：

```
λ_ij = -σ · (1 - ΔNDCG_ij) · [I(score_i > score_j) - P_ij]
```

其中 `ΔNDCG_ij` 表示交换 (i, j) 位置后的 NDCG 变化。

### 配置

```python
from trading_system.config import cross_sectional_config

task = cross_sectional_config(
    objective="lambdarank",
    rank_bins=5,          # 将连续标签离散化为 5 档
)
```

### LambdaRank 特点

| 特性 | 说明 |
|------|------|
| 排序感知 | 直接优化排序指标（NDCG） |
| 成对学习 | 每次更新考虑一对样本的相对顺序 |
| Top-K 友好 | 靠前位置的排序错误受到更大惩罚 |
| 标签离散化 | 可选地将连续标签分档（如 5 档） |

---

## 3. Rank XCENDCG

### 原理

XENDCG（Cross-Entropy Normalized DCG）是 Qlib 实现的列表级排序指标，结合了：

1. **列表级优化**：直接优化整个排序列表，而非成对
2. **交叉熵正则化**：防止模型过度自信
3. **NDCG 目标**：以 NDCG 为最终优化目标

```python
# Qlib 中的实现（LGBMRanker）
model = LGBMRanker(
    objective="rank_xendcg",
    label_gain=[0, 1, 2, 3, 4],  # 5 档标签的增益
)
```

### 配置

```python
from trading_system.config import cross_sectional_config

task = cross_sectional_config(
    objective="rank_xendcg",
    rank_bins=5,
)
```

### Rank XENDCG 特点

| 特性 | 说明 |
|------|------|
| 列表级优化 | 一次性考虑整个排序列表 |
| 交叉熵正则 | 防止过拟合，提高泛化性 |
| NDCG 优化 | 直接最大化 NDCG@K |
| 标签分档 | 需要离散化标签（如 5 档 rank_bins） |

---

## 4. 标签离散化

当使用 `lambdarank` 或 `rank_xendcg` 时，连续收益率标签会被离散化为分档：

```python
rank_bins = 5  # 默认

# 原始标签：连续收益率（如 0.05, -0.02, 0.10）
# 离散化后：1, 2, 3, 4, 5（从低收益到高收益）
```

### 分档数量选择

| rank_bins | 说明 | 适用场景 |
|-----------|------|---------|
| 3 | 粗分档（跌/平/涨） | 高噪声市场 |
| 5 | 中分档（默认） | 平衡精度与噪声 |
| 10 | 细分档 | 低噪声、数据充足 |

```python
# 粗分档
task = cross_sectional_config(objective="lambdarank", rank_bins=3)

# 细分档
task = cross_sectional_config(objective="rank_xendcg", rank_bins=10)
```

---

## 5. Pipeline 中的实现

### 自动模型选择

在 `TrainPipeline.run()` 中，系统根据 `objective` 参数自动选择训练路径：

```mermaid
flowchart TD
    A[TaskConfig.objective] --> B{objective == 'lambdarank' or 'rank_xendcg'?}
    B -->|Yes| C[Train RankLGBModel]
    B -->|No| D[Train Standard Models]
    C --> E[Compute IC / RankIC / NDCG]
    D --> F[Compute IC / RankIC / Long-Short Spread]
    E --> G[Return ModelArtifact]
    F --> G
```

### 代码路径

```python
# pipeline.py - TrainPipeline.run()

if self.task.objective in ("lambdarank", "rank_xendcg"):
    from trading_system.models.ranker import RankLGBModel

    ranker = RankLGBModel(
        objective=self.task.objective,
        rank_bins=self.task.rank_bins,
        learning_rate=0.05,
        max_depth=8,
        num_leaves=210,
        use_gpu=use_gpu,
    )
    ranker.fit(dataset)

    # 评估
    pred = ranker.predict(dataset, segment="valid")
    ndcg_score = _compute_ndcg(pred, label, k=10)
```

---

## 6. NDCG 评估

无论使用哪种目标，系统都会在验证集上计算 **NDCG@K**（Normalized Discounted Cumulative Gain）：

```python
def _compute_ndcg(pred: pd.Series, label: pd.Series, k: int = 10) -> float:
    """
    计算每日 NDCG@K 的平均值。

    - 预测分数降序排列（Top-K 优先）
    - 实际收益转换为相关性分数（百分位 rank）
    - DCG = Σ (2^rel_i - 1) / log2(i + 1)
    - NDCG = DCG / IDCG（理想 DCG）
    """
```

### NDCG 解读

| NDCG@K | 质量 |
|--------|------|
| > 0.8 | 优秀 — 排序高度准确 |
| 0.6–0.8 | 良好 — 基本可用 |
| 0.4–0.6 | 一般 — 存在改进空间 |
| < 0.4 | 较差 — 模型预测能力弱 |

---

## 7. 多空组合评估

除 NDCG 外，系统还计算多空组合价差：

```python
def _compute_long_short_spread(pred: pd.Series, label: pd.Series) -> float:
    """
    计算 Top Decile 收益 - Bottom Decile 收益。
    每日做多预测最高 10% 股票，做空预测最低 10%，计算平均价差。
    """
```

> 多空价差 > 0 表示模型能够区分涨跌方向。

---

## 8. 使用示例

### Regression（默认，最常用）

```python
from trading_system.config import cross_sectional_config
from trading_system.pipeline import TrainPipeline

task = cross_sectional_config(
    objective="regression",
    model_pool=["LGBM", "XGB", "CatBoost"],
)

pipeline = TrainPipeline(task)
artifact = pipeline.run()
```

### LambdaRank（Top-K 排序优化）

```python
from trading_system.config import cross_sectional_config

task = cross_sectional_config(
    objective="lambdarank",
    rank_bins=5,
    model_pool=["LGBM"],  # 只训练一个 Ranking 模型
)

pipeline = TrainPipeline(task)
artifact = pipeline.run()
```

### Rank XENDCG（列表级优化）

```python
task = cross_sectional_config(
    objective="rank_xendcg",
    rank_bins=10,
)
```

---

## 9. 目标选择指南

```mermaid
flowchart LR
    A[目标] --> B{数据量}
    B -->|>10万 样本| C{噪声水平}
    C -->|低噪声| D[rank_xendcg<br/>列表级优化]
    C -->|中等噪声| E[lambdarank<br/>成对排序]
    C -->|高噪声| F[regression<br/>回归]
    B -->|<10万 样本| G[regression<br/>回归]
```

| 场景 | 推荐目标 |
|------|---------|
| 标准量化选股 | `regression` |
| Top-K 强调排序精度 | `lambdarank` |
| 组合层面 NDCG 优化 | `rank_xendcg` |
| 数据量小或噪声高 | `regression` |
| 因子相关性高（需防过拟合） | `lambdarank` |

> **注意**: LambdaRank 和 Rank XENDCG 目前仅支持 LGBM 模型（通过 `RankLGBModel`），其他模型的排序目标待实现。
