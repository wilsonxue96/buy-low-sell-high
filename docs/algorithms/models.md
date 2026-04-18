# 模型池 (Model Pool)

> 当前版本: v4.1 | Qlib 数据集支持: Alpha158 / Alpha360

---

## 概览

系统内置 **20+ 模型**，分为四大类别，支持 GPU 加速：

| 类别 | 模型数量 | 数据集 | 训练模式 |
|------|---------|--------|---------|
| GBDT 系列 | 5 | Alpha158 | 截面回归 |
| 深度学习 (Flat) | 2 | Alpha158 | 截面回归 |
| 深度学习 (时序) | 11 | Alpha360 | 时序回归 |
| 线性模型 | 1 | Alpha158 | 截面回归 |

---

## 1. GBDT 系列

基于梯度提升决策树的模型，适用于扁平特征输入。

### 1.1 LightGBM

```python
from qlib.contrib.model.gbdt import LGBModel

model = LGBModel(
    loss="mse",
    learning_rate=0.05,
    max_depth=8,
    num_leaves=210,
    num_threads=4,
    device="gpu"  # GPU加速（需编译支持）
)
```

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `learning_rate` | 0.05 | 学习率 |
| `max_depth` | 8 | 树的最大深度 |
| `num_leaves` | 210 | 叶子节点数 |
| `device` | cpu | `gpu` 或 `cpu` |

> **实测性能**: IC ≈ 0.045（噪声级别）

### 1.2 XGBoost

```python
from trading_system.model_trainer import SafeXGBModel

model = SafeXGBModel(
    use_gpu=True,
    max_depth=8,
    learning_rate=0.05,
    objective="reg:squarederror",
    tree_method="hist",  # 直方图加速
)
```

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `use_gpu` | False | 启用 CUDA 加速 |
| `max_depth` | 8 | 树的最大深度 |
| `learning_rate` | 0.05 | 学习率 |
| `tree_method` | hist | 直方图优化算法 |

> **实测性能**: IC ≈ 0.050（XGBoost 在 A 股 2016-2024 区间表现优于 LGBM）

### 1.3 CatBoost

```python
from trading_system.model_trainer import CatBoostModel

model = CatBoostModel(
    iterations=200,
    learning_rate=0.05,
    depth=8,
    task_type="GPU",  # 或 "CPU"
    verbose=0,
    random_state=42,
)
```

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `iterations` | 200 | 迭代次数 |
| `learning_rate` | 0.05 | 学习率 |
| `depth` | 8 | 树的深度 |
| `task_type` | GPU | GPU/CPU 训练 |
| `verbose` | 0 | 日志输出级别 |

> **实测性能**: IC ≈ 0.048

### 1.4 HistGradientBoosting (HistGB)

```python
from trading_system.model_trainer import HistGBModel

model = HistGBModel(
    max_iter=200,
    learning_rate=0.05,
    max_depth=8,
    random_state=42,
)
```

> sklearn 内置实现，无需额外依赖，支持缺失值。

> **实测性能**: IC ≈ 0.052（**最佳 Tree 模型**）

### 1.5 DoubleEnsemble

```python
from qlib.contrib.model.double_ensemble import DEnsembleModel

model = DEnsembleModel(
    loss="mse",
    num_models=3,
    enable_sr=True,   # Sample Reweighting
    enable_fs=True,   # Feature Sampling
    epochs=100,
    early_stopping_rounds=50,
)
```

> Qlib 原生集成学习模型，组合多个 GBDT 子模型。

---

## 2. 深度学习模型 (Alpha158)

适用于扁平截面特征，输出个股横截面排序分数。

### 2.1 MLP (DNN)

```python
from qlib.contrib.model.pytorch_nn import DNNModelPytorch

model = DNNModelPytorch(
    loss="mse",
    optimizer="adam",
    lr=0.001,
    max_steps=100,
    early_stop_rounds=15,
    batch_size=4096,
    GPU=0,
    pt_model_kwargs={
        "input_dim": 158,
        "layers": (256, 128),
    },
)
```

> ⚠️ MLP 在部分环境可能因数据问题导致 NaN 损失，需确保 `optimizer="adam"` 而非 `"gd"`。

### 2.2 TabNet

```python
from qlib.contrib.model.pytorch_tabnet import TabnetModel

model = TabnetModel(
    d_feat=158,
    pretrain=False,
    n_epochs=50,
    lr=0.001,
    early_stop=15,
    batch_size=4096,
    vbs=256,  # virtual batch size
    GPU=0,
)
```

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `d_feat` | 158 | 特征维度 |
| `vbs` | 256 | 虚拟批次大小（不是 `virtual_batch_size`） |
| `pretrain` | False | 是否进行自监督预训练 |

> **实测性能**: IC ≈ -0.004（TabNet 在当前数据集上表现不稳定）

---

## 3. 深度学习模型 (Alpha360)

适用于时序数据，使用 `TSDatasetH` 数据集，`d_feat=360`（6 字段 × 60 天）。

### 3.1 ALSTM（推荐）

```python
from qlib.contrib.model.pytorch_alstm_ts import ALSTM

model = ALSTM(
    d_feat=360,
    hidden_size=64,
    num_layers=2,
    dropout=0.0,
    n_epochs=50,
    lr=0.001,
    early_stop=15,
    batch_size=2048,
    GPU=0,
    seed=42,
)
```

> **⚠️ 重要**: 使用 `_ts` 后缀的模块（`pytorch_alstm_ts`），而非 `pytorch_alstm`。

> **实测性能**: IC ≈ 0.031，IC_IR ≈ 0.22 — **唯一跨入可用门槛的模型**

### 3.2 LSTM

```python
from qlib.contrib.model.pytorch_lstm_ts import LSTM

model = LSTM(
    d_feat=360,
    hidden_size=64,
    num_layers=2,
    dropout=0.0,
    n_epochs=50,
    lr=0.001,
    early_stop=15,
    batch_size=2048,
    GPU=0,
    seed=42,
)
```

### 3.3 GRU

```python
from qlib.contrib.model.pytorch_gru_ts import GRU

model = GRU(
    d_feat=360,
    hidden_size=64,
    num_layers=2,
    dropout=0.0,
    n_epochs=50,
    lr=0.001,
    early_stop=15,
    batch_size=2048,
    GPU=0,
    seed=42,
)
```

### 3.4 TCN (Temporal Convolutional Network)

```python
from qlib.contrib.model.pytorch_tcn import TCN

model = TCN(
    d_feat=360,
    n_chans=64,
    kernel_size=5,
    num_layers=3,
    dropout=0.3,
    n_epochs=50,
    lr=0.001,
    early_stop=15,
    batch_size=2048,
    GPU=0,
    seed=42,
)
```

### 3.5 Transformer

```python
from qlib.contrib.model.pytorch_transformer import TransformerModel

model = TransformerModel(
    d_feat=360,
    d_model=64,
    nhead=4,
    num_layers=2,
    dropout=0.1,
    n_epochs=50,
    lr=0.001,
    early_stop=15,
    batch_size=2048,
    GPU=0,
    seed=42,
)
```

### 3.6 Localformer

```python
from qlib.contrib.model.pytorch_localformer import LocalformerModel

model = LocalformerModel(
    d_feat=360,
    d_model=64,
    nhead=4,
    num_layers=2,
    dropout=0.1,
    n_epochs=50,
    lr=0.001,
    early_stop=15,
    batch_size=2048,
    GPU=0,
    seed=42,
)
```

### 3.7 GATs (Graph Attention Networks)

```python
from qlib.contrib.model.pytorch_gats import GATs

model = GATs(
    d_feat=360,
    hidden_size=64,
    num_layers=2,
    dropout=0.0,
    n_epochs=50,
    lr=0.001,
    early_stop=15,
    batch_size=2048,
    GPU=0,
    seed=42,
)
```

### 3.8 AdaRNN

```python
from qlib.contrib.model.pytorch_adarnn import ADARNN

model = ADARNN(
    d_feat=360,
    hidden_size=64,
    num_layers=2,
    dropout=0.0,
    n_epochs=50,
    lr=0.001,
    early_stop=15,
    batch_size=2048,
    GPU=0,
    seed=42,
)
```

> ⚠️ Qlib 中的类名为 `ADARNN`（全大写）

### 3.9 ADD (Adaptive Dilated Decomposition)

```python
from qlib.contrib.model.pytorch_add import ADD

model = ADD(
    d_feat=360,
    hidden_size=64,
    num_layers=2,
    dropout=0.0,
    n_epochs=50,
    lr=0.001,
    early_stop=15,
    batch_size=2048,
    GPU=0,
    seed=42,
)
```

### 3.10 SFM (Stochastic Feature Model)

```python
from qlib.contrib.model.pytorch_sfm import SFM

model = SFM(
    d_feat=360,
    hidden_size=64,
    num_layers=2,
    dropout=0.0,
    n_epochs=50,
    lr=0.001,
    early_stop=15,
    batch_size=2048,
    GPU=0,
    seed=42,
)
```

### 3.11 IGMTF (Informer-based Model)

```python
from qlib.contrib.model.pytorch_igmtf import IGMTF

model = IGMTF(
    d_feat=360,
    hidden_size=64,
    num_layers=2,
    dropout=0.0,
    n_epochs=50,
    lr=0.001,
    early_stop=15,
    batch_size=2048,
    GPU=0,
    seed=42,
)
```

---

## 4. 线性模型

### 4.1 Linear (OLS)

```python
from qlib.contrib.model.linear import LinearModel

model = LinearModel()
```

> 普通最小二乘回归，适用于基准对比。

---

## 5. 通用参数

### GPU 配置

| 模型 | GPU 参数 | 说明 |
|------|---------|------|
| LGBM | `device="gpu"` | 需 LightGBM GPU 版本 |
| XGBoost | `use_gpu=True` + `tree_method="hist"` | CUDA 加速 |
| CatBoost | `task_type="GPU"` | 自动检测 CUDA |
| PyTorch | `GPU=0` | 指定 GPU 设备编号 |

### 检查 GPU 可用性

```python
from trading_system.model_trainer import check_gpu_available

gpu_info = check_gpu_available()
# {'cuda': True, 'lightgbm': True, 'xgboost': True, 'catboost': True}
```

---

## 6. 模型池快捷函数

```python
from trading_system.model_trainer import get_model_pool

# CPU 模式（全部 20 个模型）
pool = get_model_pool(use_gpu=False)

# GPU 模式（GPU 加速模型）
pool = get_model_pool(use_gpu=True)

# 访问单个模型
lgb_model = pool["LGBM"]
alstm_model = pool["ALSTM"]
```

### 按数据集分类

```python
# Alpha158 适用模型
alpha158_names = {"LGBM", "XGB", "CatBoost", "HistGB", "DoubleEnsemble",
                  "Linear", "MLP", "TabNet"}

# Alpha360 适用模型（时序）
alpha360_names = {"ALSTM", "LSTM", "GRU", "TCN", "Transformer", "Localformer",
                  "GATs", "AdaRNN", "ADD", "SFM", "IGMTF"}
```

---

## 7. 已知问题

| 模型 | 问题 | 状态 |
|------|------|------|
| MLP | 部分环境下 NaN 损失发散 | 确认使用 `optimizer="adam"` |
| TCN / Transformer / GATs / AdaRNN / ADD / SFM / IGMTF | 在 `model.fit()` 阶段崩溃（<3s） | Qlib 库级兼容性 bug，待修复 |
| TabNet | IC 接近零，表现不稳定 | 参数调优中 |

> 时序模型崩溃问题与数据无关，需等待 Qlib 官方修复或手动 patch。
