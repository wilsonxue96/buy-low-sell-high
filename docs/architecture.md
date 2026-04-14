# 架构文档 (v4.0)

## 概述

v4.0 采用**精简版架构**，专注于截面模型训练和预测。删除了策略和回测模块，仅保留核心训练管线。

## 数据流

```
AkShare 下载 A 股日线数据 (2016→至今)
    ↓
Qlib 二进制格式存储（含 amount/vwap）
    ↓
    ├─ Alpha158 因子库 → 158 个截面技术特征（DatasetH）
    │    ├─ Tree 模型: LGBM, XGB, CatBoost, HistGB
    │    └─ DL 模型: TabNet, MLP, DoubleEnsemble, Linear
    │
    └─ Alpha360 因子库 → 360 个时序特征（TSDatasetH, 60日窗口）
         ├─ 可用: ALSTM, LSTM, GRU
         └─ 不可用: TCN, Transformer, Localformer, GATs, AdaRNN, ADD, SFM, IGMTF
    ↓
Label: Ref($close,-N)/Ref($close,-1)-1  (默认 N=1)
    ↓
特征处理: DropnaLabel
    ↓
Train (2016~2023) → 训练多个模型
    ↓
Valid (2024) → 计算 IC/IC IR/Rank IC/Rank IC IR，按指定指标排序选最佳 + 自动集成（仅 Alpha158 模型）
    ↓
Test (2025) → 生成预测 score
    ↓
排名 Top N → 输出
```

## 模块职责

| 模块 | 职责 |
|------|------|
| `config.py` | 配置 (DataConfig, TimeConfig, TaskConfig, 工厂函数) |
| `qlib_setup.py` | Qlib 初始化 + dataset factory (Alpha158/Alpha360) |
| `model_trainer.py` | 模型池 + 训练 + 评估函数 (MSE/IC/Rank IC) |
| `eval_registry.py` | 评估函数注册 |
| `model_artifact.py` | 统一模型保存/加载格式 |
| `pipeline.py` | TrainPipeline / PredictPipeline |
| `data_fetcher.py` | 数据下载/转换 |
| `dump_bin_wrapper.py` | CSV → Qlib 二进制转换 |
| `utils.py` | 工具函数 |

## CLI 模块

| 模块 | 职责 |
|------|------|
| `cli/env.py` | 环境检查 |
| `cli/data.py` | 数据管理 |
| `cli/train.py` | 模型训练 |
| `cli/predict.py` | 预测/排名 |

## 模型池

### Alpha158 模型（截面特征，DatasetH）

| 模型 | 类型 | 说明 |
|------|------|------|
| LGBM | GBDT | LightGBM，轻量级梯度提升树 |
| XGB | GBDT | XGBoost，梯度提升树 |
| CatBoost | GBDT | 类别特征处理优秀 |
| HistGB | GBDT | sklearn HistGradientBoosting |
| TabNet | DL | 深度表格模型 |
| DoubleEnsemble | GBDT | 集成 GBDT（需数据质量高） |
| Linear | Linear | OLS 线性模型 |
| MLP | DL | 多层感知机 |

### Alpha360 模型（时序特征，TSDatasetH）

| 模型 | 类型 | 说明 |
|------|------|------|
| ALSTM | DL | 注意力 LSTM（最佳模型，IC=0.0309） |
| LSTM | DL | 标准 LSTM |
| GRU | DL | 门控循环单元 |
| TCN | DL | 时序卷积网络 |
| Transformer | DL | 自注意力时序模型 |
| Localformer | DL | 局部注意力时序模型 |
| GATs | DL | 图注意力时序模型 |
| AdaRNN | DL | 自适应 RNN |
| ADD | DL | 自适应分布对齐 |
| SFM | DL | 状态频率内存 |
| IGMTF | DL | 图交互多尺度时序 |

## 时间划分

| 集合 | 时间范围 | 用途 |
|------|---------|------|
| Train | 2016-01-04 ~ 2022-12-30 | 训练模型 (~280 只股票 × 2400+ 行) |
| Valid | 2023-01-03 ~ 2024-12-31 | 选择最佳模型 |
| Test  | 2025-01-02 ~ 2026-12-31 | 生成预测信号 |

## 设计原则

- **专注于截面模型训练** — 精简策略层，仅保留数据→训练→预测核心链路
- **TaskConfig 驱动** — 训练参数统一通过 TaskConfig 配置
- **统一 artifact** — 所有模型保存带 metadata，支持新旧格式兼容加载
- **统一 eval** — MSE/IC/Rank IC 通过注册表管理
- **自动集成** — 多模型训练后自动构建 IC 加权集成模型
- **报告输出** — `--report` 生成所有模型详细指标 CSV/Markdown

## 已知限制

1. **IC 整体偏低** — 最佳模型 ALSTM 的 IC=0.0309，刚刚跨入可用门槛（行业 0.03）。根因：1 日收益标签信噪比低、数据截至 2022 年、仅技术面因子。
2. **8 个 Alpha360 DL 模型不可用** — TCN/Transformer/Localformer/GATs/AdaRNN/ADD/SFM/IGMTF 在 qlib 库级别与 TSDatasetH 不兼容，需 qlib 库级修复。
3. **集成模型仅限 Alpha158** — Alpha360 模型无法在 Alpha158 数据上进行重预测，集成只能使用 Alpha158 模型。
