# 模型训练 (Model Training)

## 文档目的

描述模型训练的时间切分、模型池配置、优化目标选择和 CLI 命令。

---

## 时间切分

```mermaid
flowchart Gantt
    dateFormat YYYY-MM-DD
    axisFormat %Y

    section 数据集
    Train (2016-2022)    :train, 2016-01-04, 2022-12-30
    Valid (2023-2024)    :valid, 2023-01-03, 2024-12-31
    Test (2025-2026)    :test, 2025-01-02, 2026-12-31

    section 用途
    模型参数学习       :train, 2016-01-04, 2022-12-30
    超参调优/模型选择  :valid, 2023-01-03, 2024-12-31
    最终预测评估       :test, 2025-01-02, 2026-12-31
```

### 时间范围详情

| 数据集 | 时间范围 | 交易日数 | 用途 |
|--------|----------|----------|------|
| **Train** | 2016-01-04 ~ 2022-12-30 | ~1700 天 | 模型参数学习 |
| **Valid** | 2023-01-03 ~ 2024-12-31 | ~500 天 | 超参调优/模型选择 |
| **Test** | 2025-01-02 ~ 2026-12-31 | ~500 天 | 最终预测评估 |

---

## 模型池概览

```mermaid
flowchart TB
    subgraph GBDT["GBDT 模型 (4个)"]
        A[LGBM<br/>LightGBM]
        B[XGB<br/>XGBoost]
        C[CatBoost<br/>类别特征]
        D[HistGB<br/>HistGradient]
    end

    subgraph DL["深度学习模型 (3个)"]
        E[TabNet<br/>深度表格]
        F[MLP<br/>多层感知机]
        G[DoubleEnsemble<br/>集成模型]
    end

    subgraph LINEAR["线性模型 (1个)"]
        H[Linear<br/>OLS回归]
    end

    subgraph OUTPUT["输出"]
        I[预测分数<br/>Score]
        J[模型排名<br/>Ranking]
    end

    A --> I
    B --> I
    C --> I
    D --> I
    E --> I
    F --> I
    G --> I
    H --> I
    I --> J
```

---

## GBDT 模型

### 模型对比

| 模型 | 全称 | 优势 | 适用场景 |
|------|------|------|----------|
| **LGBM** | LightGBM | 速度快、内存低 | **首选** |
| **XGB** | XGBoost | 稳定性高 | 备选 |
| **CatBoost** | CatBoost | 类别特征好 | 有分类特征时 |
| **HistGB** | HistGradientBoosting | sklearn 集成 | 快速原型 |

### LGBM 参数配置

```python
lgbm_params = {
    "learning_rate": 0.05,
    "num_leaves": 31,
    "max_depth": 6,
    "min_child_samples": 20,
    "feature_fraction": 0.8,
    "bagging_fraction": 0.8,
    "bagging_freq": 5,
    "reg_alpha": 0.1,
    "reg_lambda": 0.1,
    "n_estimators": 500,
}
```

---

## 深度学习模型

### 模型对比

| 模型 | 类型 | 优势 | 适用场景 |
|------|------|------|----------|
| **TabNet** | DL | 可解释性 | 特征重要性分析 |
| **MLP** | DL | 简单高效 | 快速实验 |
| **DoubleEnsemble** | Ensemble | 稳定性 | 集成策略 |

### TabNet 参数配置

```python
tabnet_params = {
    "n_d": 32,
    "n_a": 32,
    "n_steps": 5,
    "gamma": 1.5,
    "n_independent": 2,
    "n_shared": 2,
    "lambda_sparse": 1e-4,
    "optimizer_fn": "Adam",
    "optimizer_params": {"lr": 0.02},
    "scheduler_fn": "StepLR",
    "scheduler_params": {"step_size": 10, "gamma": 0.9},
    "mask_type": "entmax",
}
```

---

## 优化目标

```mermaid
flowchart LR
    subgraph OBJECTIVES["优化目标"]
        R[regression<br/>回归]
        LR[lambdarank<br/>Pairwise排序]
        RX[rank_xendcg<br/>Listwise排序]
    end

    subgraph METRICS["评估指标"]
        IC[IC]
        RankIC[RankIC]
        NDCG[NDCG@K]
    end

    R --> IC
    LR --> RankIC
    LR --> NDCG
    RX --> RankIC
    RX --> NDCG
```

### 目标函数对比

| 目标 | 算法 | 特点 | 推荐场景 |
|------|------|------|----------|
| **regression** | MSE/MAE | 简单稳定 | 基线模型 |
| **lambdarank** | Pairwise | 相对排序 | 排序任务 |
| **rank_xendcg** | Listwise | 全局最优 | 高级排序 |

### 1. Regression (回归)

```python
# 回归目标
objective = "regression"
metric = "mse"

# 损失函数
loss = mean((pred - label)²)
```

| 优势 | 劣势 |
|------|------|
| 简单稳定 | 不直接优化排序 |
| 收敛快 | 对异常值敏感 |
| 可解释性强 | 无法处理相对关系 |

### 2. LambdaRank (Pairwise)

```python
# LambdaRank 目标
objective = "lambdarank"
metric = "ndcg"
eval_at = [5, 10, 20]

# 排序分组
group_query = "date"  # 按日期分组
```

| 优势 | 劣势 |
|------|------|
| 优化相对排序 | 收敛较慢 |
| 对异常值稳健 | 实现复杂 |
| 适合金融数据 | 需要分组信息 |

### 3. RankXENDCG (Listwise)

```python
# Listwise 目标
objective = "rank_xendcg"
metric = "ndcg"
eval_at = [5, 10, 20]
```

| 优势 | 劣势 |
|------|------|
| 全局最优排序 | 计算开销大 |
| 适合 Top-K 选择 | 需要更多数据 |
| NDCG 最大化 | 收敛最慢 |

---

## CLI 命令

### 横截面训练

```bash
# 基本训练 (使用筛选后的因子)
python -m cli.train cross-sectional

# 指定因子源
python -m cli.train cross-sectional --factor-source selected

# 使用全量因子
python -m cli.train cross-sectional --factor-source all

# 自定义因子列表
python -m cli.train cross-sectional --factors MOM5 VOLAT20 TURN10
```

### 训练 + 优化目标

```bash
# Regression 目标 (默认)
python -m cli.train cross-sectional --objective regression

# LambdaRank 目标
python -m cli.train cross-sectional --objective lambdarank --rank-bins 5

# RankXENDCG 目标
python -m cli.train cross-sectional --objective rank_xendcg --rank-bins 10
```

### 训练 + 预处理

```bash
# 启用预处理
python -m cli.train cross-sectional --preprocess

# 部分预处理
python -m cli.train cross-sectional --preprocess --no-neutralize-industry
```

### GPU 加速

```bash
# GPU 训练 (深度学习模型)
python -m cli.train cross-sectional --gpu

# 指定 GPU 设备
python -m cli.train cross-sectional --gpu --gpu-id 0
```

### 组合参数

```bash
# 完整配置
python -m cli.train cross-sectional \
    --objective lambdarank \
    --rank-bins 5 \
    --factor-source selected \
    --preprocess \
    --gpu \
    --eval rank_ic_ir
```

---

## 命令行参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--objective` | 优化目标 | regression |
| `--rank-bins` | 排序标签档位 | 5 |
| `--factor-source` | 因子来源 | selected |
| `--preprocess` | 启用预处理 | False |
| `--gpu` | GPU 加速 | False |
| `--gpu-id` | GPU 设备号 | 0 |
| `--eval` | 评估指标 | rank_ic_ir |
| `--label` | 标签天数 | 1 |

### 优化目标选项

| 值 | 说明 |
|----|------|
| regression | 回归 (MSE) |
| lambdarank | Pairwise 排序 |
| rank_xendcg | Listwise 排序 |

### 因子来源选项

| 值 | 说明 |
|----|------|
| selected | 筛选后的因子 |
| all | 全量 Alpha158 |
| latest | 最近一次评估 |
| custom | 自定义列表 |

---

## 训练流程

```mermaid
flowchart TB
    A[加载 Qlib 数据] --> B[加载因子集]
    B --> C[预处理]
    C --> D[切分数据集]
    D --> E[Train Set]
    D --> F[Valid Set]
    D --> G[Test Set]
    E --> H[训练多模型]
    F --> I[验证选择]
    H --> J[模型集合]
    J --> K[保存模型]
    I --> K
```

---

## 输出示例

```
============================================================
Model Training  label=1  gpu=False
============================================================
  >> Checking factor cache
     Latest factor run: run_20260418_150000
     Factors: 32
     Market: csi300
     Created: 2026-04-18T15:00:00
  >> Using factor set: selected (32 factors)
  >> Starting training

============================================================
Training Progress
============================================================
  [1/8] LGBM          : 98.5s  IC=0.0234  RankIC=0.0312  ████████░░
  [2/8] XGB            : 112.3s IC=0.0218  RankIC=0.0298  ███████░░░
  [3/8] CatBoost       : 145.2s IC=0.0205  RankIC=0.0287  ███████░░░
  [4/8] HistGB         : 45.8s  IC=0.0192  RankIC=0.0256  ██████░░░░
  [5/8] TabNet         : 320.5s IC=0.0187  RankIC=0.0271  ██████░░░░
  [6/8] MLP            : 180.3s IC=0.0175  RankIC=0.0243  ██████░░░░
  [7/8] DoubleEnsemble: 280.1s IC=0.0198  RankIC=0.0268  ███████░░░
  [8/8] Linear         : 12.5s  IC=0.0156  RankIC=0.0198  █████░░░░░
  >> Best model: LGBM (RankIC_IR=0.6234)

============================================================
Model Ranking
============================================================
  ---+--------+--------+--------+--------+--------
     Model     |  Type  |  IC     |  RankIC  |  Time
  ---+--------+--------+--------+--------+--------
     LGBM     |  GBDT  |  0.0234 |  0.0312  |  98.5s
     XGB      |  GBDT  |  0.0218 |  0.0298  |  112.3s
     CatBoost |  GBDT  |  0.0205 |  0.0287  |  145.2s
     DoubleEn.|  Ens   |  0.0198 |  0.0268  |  280.1s
     TabNet   |  DL    |  0.0187 |  0.0271  |  320.5s
     HistGB   |  GBDT  |  0.0192 |  0.0256  |  45.8s
     MLP      |  DL    |  0.0175 |  0.0243  |  180.3s
     Linear   |  Lin   |  0.0156 |  0.0198  |  12.5s
  ============================================================
  >> Saving model
     Model store: E:\CODE\trading\model_store\run_20260418_160000
```

---

## 输出文件

| 文件 | 说明 |
|------|------|
| model.bin | 模型文件 |
| metadata.json | 训练配置 |
| feature_importance.csv | 特征重要性 |
| results.csv | 各模型评估结果 |
| ensemble.pkl | 集成模型 (可选) |

---

## 注意事项

### 1. 训练时间

| 模型 | CPU 时间 | GPU 时间 |
|------|----------|----------|
| LGBM | ~2 min | ~1 min |
| XGB | ~3 min | ~1.5 min |
| CatBoost | ~4 min | ~2 min |
| TabNet | ~15 min | ~5 min |
| MLP | ~8 min | ~3 min |

### 2. 内存需求

- GBDT: ~4 GB
- DL: ~8 GB (GPU)
- 完整训练: ~16 GB

### 3. 因子数量建议

| 因子数 | 推荐模型 | 说明 |
|--------|----------|------|
| 10-20 | 全部 | 快速训练 |
| 30-50 | GBDT + DL | 平衡配置 |
| 100+ | 仅 GBDT | 避免过拟合 |

### 4. 超参调优

建议使用 Valid 集调优：
```bash
# LGBM 调优
python -m cli.train cross-sectional --model lgbm --tune
```

---

## 相关文档

- [概览](./overview.md) - Pipeline 完整流程
- [05-去重与预处理](./05-dedup.md) - 预处理选项
- [07-预测与排名](./07-prediction.md) - 预测输出
- [架构文档](../architecture.md) - 模型池详情
