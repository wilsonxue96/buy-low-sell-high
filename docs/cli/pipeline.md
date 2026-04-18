# pipeline - 流水线

一站式执行完整量化流程，整合因子挖掘、筛选、去重和模型训练。

## 命令

### 全流程

完整流程：因子评估 → 筛选 → 去重 → 模型训练：

```bash
python -m cli.pipeline full
python -m cli.pipeline full --label 5
python -m cli.pipeline full --flip
```

### 训练（含缓存）

使用缓存的因子结果训练模型：

```bash
python -m cli.pipeline train
python -m cli.pipeline train --objective lambdarank
```

### 状态查看

查看缓存的因子和模型状态：

```bash
python -m cli.pipeline show
```

## 参数

### full 子命令

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--gpu` | 启用 GPU 加速 | False |
| `--label` | 预测 N 天后收益 | 1 |
| `--eval` | 评估指标 | rank_ic_ir |
| `--output` | 模型输出路径 | ./model.pkl |
| `--market` | 市场/股票池 | csi300 |
| `--train-start` | 训练集开始日期 | 2016-06-01 |
| `--train-end` | 训练集结束日期 | 2023-12-29 |
| `--flip` | 创建翻转因子版本 | False |
| `--dedup-mode` | 去重模式：corr/corr_incremental | corr |
| `--dedup-threshold` | 相关性阈值 | 0.85 |
| `--with-interactions` | 包含交互因子 | False |
| `--preprocess` | 启用预处理 | False |
| `--no-winsorize` | 禁用截尾 | False |
| `--no-zscore` | 禁用 Z-score 标准化 | False |
| `--no-neutralize-size` | 禁用市值中性化 | False |
| `--no-neutralize-industry` | 禁用行业中性化 | False |
| `--objective` | 目标函数 | regression |
| `--rank-bins` | 排序标签分箱数 | 5 |

### train 子命令

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--gpu` | 启用 GPU 加速 | False |
| `--label` | 预测 N 天后收益 | 1 |
| `--eval` | 评估指标 | rank_ic_ir |
| `--output` | 模型输出路径 | ./model.pkl |
| `--factor-source` | 因子来源：latest/selected/custom | None |
| `--factors` | 自定义因子列表 | None |
| `--preprocess` | 启用预处理 | False |
| `--no-winsorize` | 禁用截尾 | False |
| `--no-zscore` | 禁用 Z-score 标准化 | False |
| `--no-neutralize-size` | 禁用市值中性化 | False |
| `--no-neutralize-industry` | 禁用行业中性化 | False |
| `--objective` | 目标函数 | regression |
| `--rank-bins` | 排序标签分箱数 | 5 |

### show 子命令

无参数。

## 流程说明

### full（全流程）

```
┌─────────────────────────────────────────────────────────┐
│  PHASE 1: Factor Evaluation                             │
│  - Load Alpha158 dataset                                │
│  - Evaluate all 158 factors                             │
│  - Calculate IC/RankIC/LS metrics                      │
└─────────────────────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────┐
│  PHASE 2: Factor Selection & Dedup                    │
│  - Screen factors (positive IC, RankIC_IR >= 0.1)      │
│  - Flip candidates (optional)                          │
│  - Correlation-based deduplication                    │
└─────────────────────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────┐
│  PHASE 3: Model Training                               │
│  - Use selected factors                                │
│  - Train multiple models                               │
│  - Save best model                                     │
└─────────────────────────────────────────────────────────┘
```

### train（缓存训练）

```
┌─────────────────────────────────────────────────────────┐
│  Check Factor Cache                                     │
│  - Load latest factor evaluation results               │
│  - Use filtered factor set (if available)              │
└─────────────────────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────┐
│  Model Training                                        │
│  - Train with cached factors                           │
│  - Generate model report                               │
└─────────────────────────────────────────────────────────┘
```

## 目标函数选项

| 值 | 说明 | 适用模型 |
|------|------|----------|
| `regression` | 回归（默认） | 所有模型 |
| `lambdarank` | LambdaMART 排序 | LGBM |
| `rank_xendcg` | XGBoost 排序 | XGB |

## 预处理选项

| 参数 | 说明 |
|------|------|
| `--preprocess` | 启用预处理流程 |
| `--no-winsorize` | 不进行截尾处理 |
| `--no-zscore` | 不进行 Z-score 标准化 |
| `--no-neutralize-size` | 不进行市值中性化 |
| `--no-neutralize-industry` | 不进行行业中性化 |

## 输出示例

### full

```
============================================================
  Full Pipeline  label=1  gpu=False
============================================================

  ============================================================
  PHASE 1: Factor Evaluation
  ============================================================
    [Step 1] Loading Alpha158 dataset
      Result: Factors=158, Days=244

    [Step 2] Evaluating factors
      Result: Evaluated=158, Positive IC=142/158
      Result: Best=revenue_yoy_ratio (RankIC_IR=0.8234)

  ============================================================
  PHASE 2: Factor Selection & Dedup
  ============================================================
    [Step 1] Screening
      Selected: 87/158 (after screening)

    [Step 2] Flip candidates
      Result: Flip candidates=16

    [Step 3] Deduplication
      Result: Dedup mode=correlation only
      Result: Final factors=42

    Result: Factor store factor_store/20260418_151000

  ============================================================
  PHASE 3: Model Training
  ============================================================
    [Step 1] Starting training with selected features
      Result: Features used=42
      Result: Objective=regression
      Result: Preprocess=False

    Training LGBM model...
    Training XGB model...
    Training CatBoost model...

  ============================================================
  Pipeline Complete
  ============================================================
  --------------------------------------------------
  Best Model  Type     Score    RankIC   Time
  LGBM        Tree     0.4567   0.0823   45.2s
  XGB         Tree     0.4321   0.0789   52.1s
  CatBoost    Tree     0.4156   0.0756   61.3s
  --------------------------------------------------
    Result: Best model=LGBM
    Result: Best Score=0.4567
    Result: RankIC=0.0823
    Result: Factors saved factor_store/20260418_151000
    Result: Model saved model_store/20260418_151000
    Result: Summary reports/pipeline_summary_20260418_151000.csv
```

### train

```
============================================================
  Model Training  label=1  gpu=False
============================================================

    [Step 1] Checking factor cache
      Result: Factor store=20260418_151000
      Result: Using factor set=mine_full
      Result: Factor count=42

    [Step 2] Starting training
      Result: Objective=regression
      Result: Preprocess=False

    Training LGBM model...
    ...

  ============================================================
  Training Results
  ============================================================
  --------------------------------------------------
  Model   Type   Score    RankIC   RankIC_IR  Time
  LGBM    Tree   0.4567   0.0823   0.8234     45.2s
  XGB     Tree   0.4321   0.0789   0.7891     52.1s
  --------------------------------------------------
    Result: Saved to model_store/20260418_152000
```

### show

```
============================================================
  Cached Resources Status
============================================================

    [Step 1] Factor Store
      Result: Latest factor run=20260418_151000
      Result: Factors=42
      Result: Market=csi300
      Result: Created=2026-04-18 15:10:00

    [Step 2] Model Store
      Result: Latest model run=20260418_152000
      Result: Models=18
      Result: Created=2026-04-18 15:20:00

    [Step 3] Disk Usage
      Result: factor_store=1240 KB
      Result: model_store=567 KB
      Result: log=890 KB
      Result: reports=234 KB
```

## 与 factor 命令的关系

pipeline.full = factor.mine + model training

| 场景 | 推荐命令 |
|------|----------|
| 仅因子评估 | `python -m cli.factor eval` |
| 仅因子挖掘 | `python -m cli.factor mine` |
| 完整流程（因子 + 训练） | `python -m cli.pipeline full` |
| 缓存因子 + 训练 | `python -m cli.pipeline train` |

## 常见问题

**如何选择排序目标？**

对于选股任务，排序目标（lambdarank）通常优于回归：

```bash
python -m cli.pipeline full --objective lambdarank --rank-bins 10
```

**预处理的作用？**

预处理可提升模型表现：

- winsorize：去除极端值
- zscore：标准化因子
- neutralize：去除市值/行业偏见

```bash
python -m cli.pipeline full --preprocess
```

**两阶段去重**

`corr_incremental` 模式使用两阶段去重：

1. 基础相关性去重（threshold）
2. 增量贡献去重（incremental_threshold=0.01）

```bash
python -m cli.pipeline full --dedup-mode corr_incremental --dedup-threshold 0.85
```
