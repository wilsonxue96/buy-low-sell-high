# 模型训练器 (Model Trainer)

> 当前版本: v4.1 | 模块: `trading_system.model_trainer`

---

## 概览

模型训练器模块提供模型池管理、训练循环、评估函数和最佳模型选择。

```mermaid
classDiagram
    class HistGBModel {
        +fit(dataset)
        +predict(dataset, segment)
    }

    class CatBoostModel {
        +fit(dataset)
        +predict(dataset, segment)
    }

    class SafeXGBModel {
        +fit(dataset)
        +predict(dataset, segment)
    }

    class SafeALSTMModel {
        +fit(dataset)
        +predict(dataset, segment)
    }

    Model <|-- HistGBModel
    Model <|-- CatBoostModel
    Model <|-- SafeXGBModel
    Model <|-- SafeALSTMModel

    note for Model "Qlib base class"
```

---

## get_model_pool()

获取模型池，返回模型名称到模型实例的映射。

### 函数签名

```python
def get_model_pool(
    use_gpu: bool = False,
    dataset=None
) -> Dict[str, Model]:
    """
    Return a dict mapping model name → fresh model instance.

    Args:
        use_gpu: Enable GPU acceleration if available.
        dataset: Optional dataset for auto-detecting feature dimension.

    Returns:
        Dict mapping model name to model instance.

    Models (20):
        Tree-based: LGBM, XGB, CatBoost, HistGB, DoubleEnsemble
        Linear: Linear
        Deep Learning: MLP, ALSTM, LSTM, GRU, TCN, Transformer,
                       Localformer, GATs, AdaRNN, ADD, SFM,
                       TabNet, IGMTF
    """
```

### 返回值

```python
{
    "LGBM": <qlib.contrib.model.gbdt.LGBModel>,
    "XGB": <trading_system.model_trainer.SafeXGBModel>,
    "CatBoost": <trading_system.model_trainer.CatBoostModel>,
    "HistGB": <trading_system.model_trainer.HistGBModel>,
    "DoubleEnsemble": <qlib.contrib.model.double_ensemble.DEnsembleModel>,
    "Linear": <qlib.contrib.model.linear.LinearModel>,
    "MLP": <qlib.contrib.model.pytorch_nn.DNNModelPytorch>,
    "ALSTM": <qlib.contrib.model.pytorch_alstm_ts.ALSTM>,
    "LSTM": <qlib.contrib.model.pytorch_lstm_ts.LSTM>,
    "GRU": <qlib.contrib.model.pytorch_gru_ts.GRU>,
    "TCN": <qlib.contrib.model.pytorch_tcn.TCN>,
    "Transformer": <qlib.contrib.model.pytorch_transformer.TransformerModel>,
    "Localformer": <qlib.contrib.model.pytorch_localformer.LocalformerModel>,
    "GATs": <qlib.contrib.model.pytorch_gats.GATs>,
    "AdaRNN": <qlib.contrib.model.pytorch_adarnn.ADARNN>,
    "ADD": <qlib.contrib.model.pytorch_add.ADD>,
    "SFM": <qlib.contrib.model.pytorch_sfm.SFM>,
    "TabNet": <qlib.contrib.model.pytorch_tabnet.TabnetModel>,
    "IGMTF": <qlib.contrib.model.pytorch_igmtf.IGMTF>,
}
```

### 使用示例

```python
from trading_system.model_trainer import get_model_pool

# 获取完整模型池
pool = get_model_pool(use_gpu=True)

# 访问单个模型
lgb_model = pool["LGBM"]
lgb_model.fit(dataset)

# 获取模型名称列表
print(list(pool.keys()))
# ['LGBM', 'XGB', 'CatBoost', 'HistGB', 'DoubleEnsemble', 'Linear', 'MLP', ...]
```

---

## train_and_select_best()

训练模型池中的所有模型，选择最佳模型。

### 函数签名

```python
def train_and_select_best(
    dataset,
    eval_func: Callable[[pd.Series, pd.Series], float] = ic_eval,
    label_name: str = "label",
    use_gpu: bool = False,
    verbose: bool = True,
) -> Tuple[str, Model, Dict[str, dict]]:
    """
    Train every model in the pool, evaluate on the validation set,
    and return the best model.

    Args:
        dataset: Qlib dataset instance.
        eval_func: Evaluation function (ic_eval, rank_ic_eval, mse_eval).
        label_name: Label column name.
        use_gpu: Enable GPU acceleration.
        verbose: Print progress and results.

    Returns:
        Tuple of (best_model_name, best_model, all_results_dict)
    """
```

### 返回值

| 字段 | 类型 | 说明 |
|------|------|------|
| `best_model_name` | str | 最佳模型名称 |
| `best_model` | Model | 最佳模型实例 |
| `all_results` | dict | 所有模型的评估结果 |

### results 字典结构

```python
{
    "LGBM": {
        "status": "OK",
        "score": 0.42,          # eval_func 返回值
        "error": None,
        "time": 45.2,            # 训练时间（秒）
        "ic": 0.045,
        "ic_ir": 0.31,
        "rank_ic": 0.052,
        "rank_ic_ir": 0.38,
    },
    "XGB": {
        "status": "OK",
        "score": 0.48,
        ...
    },
    "ALSTM": {
        "status": "FAIL",
        "score": None,
        "error": "...",
        "time": 3.1,
    }
}
```

### 使用示例

```python
from trading_system.model_trainer import (
    get_model_pool,
    train_and_select_best,
    ic_eval,
    rank_ic_eval,
)

# 训练并选择最佳模型（按 IC）
best_name, best_model, results = train_and_select_best(
    dataset,
    eval_func=ic_eval,
    use_gpu=True,
)

# 按 RankIC 选择
best_name, best_model, results = train_and_select_best(
    dataset,
    eval_func=rank_ic_eval,
)
```

---

## train_single_model()

训练单个模型。

### 函数签名

```python
def train_single_model(
    dataset,
    model_name: str = "LGBM",
    use_gpu: bool = False,
    selected_factors: list[str] = None,
) -> Tuple[Model, dict]:
    """
    Train a single model and return it with training metadata.

    Args:
        dataset: Qlib dataset instance.
        model_name: Model name from model pool.
        use_gpu: Enable GPU acceleration.
        selected_factors: Optional list of factor names for filtering.

    Returns:
        Tuple of (model, training_info_dict)
    """
```

### 使用示例

```python
from trading_system.model_trainer import train_single_model

model, info = train_single_model(
    dataset,
    model_name="LGBM",
    use_gpu=True,
)

print(f"Status: {info['status']}")
print(f"Time: {info['time']}s")

# 使用模型预测
pred = model.predict(dataset, segment="valid")
```

---

## 评估函数

### ic_eval()

计算 Pearson IC（用于模型选择）。

```python
def ic_eval(pred: pd.Series, label: pd.Series) -> float:
    """
    Compute mean daily IC (Pearson correlation).

    Groups by datetime level, computes Pearson per day,
    returns mean of valid daily ICs.

    Returns:
        float: Mean daily IC, or 0.0 on insufficient data.
    """
```

### rank_ic_eval()

计算 Rank IC（Spearman，用于模型选择）。

```python
def rank_ic_eval(pred: pd.Series, label: pd.Series) -> float:
    """
    Compute mean daily Rank IC (Spearman correlation).

    Returns:
        float: Mean daily Rank IC.
    """
```

### ic_ir_eval()

计算 IC Information Ratio。

```python
def ic_ir_eval(pred: pd.Series, label: pd.Series) -> float:
    """
    IC Information Ratio: mean(daily IC) / std(daily IC).

    When std is near-zero, return mean IC * 100 as a proxy.
    """
```

### rank_ic_ir_eval()

计算 Rank IC Information Ratio。

```python
def rank_ic_ir_eval(pred: pd.Series, label: pd.Series) -> float:
    """
    Rank IC Information Ratio: mean(daily Rank IC) / std(daily Rank IC).

    Default metric for model selection.
    """
```

### mse_eval()

计算负 MSE（越大越好）。

```python
def mse_eval(pred: pd.Series, label: pd.Series) -> float:
    """
    Compute negative MSE: -mean((pred - label)^2).

    Returns:
        float: Negative MSE (larger = better).
    """
```

---

## 带详细信息的评估函数

### ic_with_details()

```python
def ic_with_details(pred: pd.Series, label: pd.Series) -> dict:
    """
    Compute daily IC with detailed statistics.

    Returns:
        dict with keys:
            - mean_ic: float
            - ic_std: float
            - ic_ir: float
            - valid_days: int
            - daily_ics: list[float]
    """
```

### rank_ic_with_details()

```python
def rank_ic_with_details(pred: pd.Series, label: pd.Series) -> dict:
    """
    Compute daily Rank IC with detailed statistics.

    Returns:
        dict with keys:
            - mean_rank_ic: float
            - rank_ic_std: float
            - rank_ic_ir: float
            - valid_days: int
            - daily_ics: list[float]
    """
```

### 使用示例

```python
from trading_system.model_trainer import ic_with_details, rank_ic_with_details

# 获取完整统计
ic_stats = ic_with_details(pred, label)
print(f"IC: {ic_stats['mean_ic']:.4f}")
print(f"IC IR: {ic_stats['ic_ir']:.4f}")
print(f"Valid days: {ic_stats['valid_days']}")

rankic_stats = rank_ic_with_details(pred, label)
print(f"RankIC: {rankic_stats['mean_rank_ic']:.4f}")
print(f"RankIC IR: {rankic_stats['rank_ic_ir']:.4f}")
```

---

## GPU 检测

### check_gpu_available()

```python
def check_gpu_available() -> dict:
    """
    Check GPU availability for each library.

    Returns:
        dict with keys:
            - cuda: bool (PyTorch CUDA)
            - lightgbm: bool
            - xgboost: bool
            - catboost: bool
    """
```

### 使用示例

```python
from trading_system.model_trainer import check_gpu_available

gpu_info = check_gpu_available()
print(gpu_info)
# {'cuda': True, 'lightgbm': True, 'xgboost': True, 'catboost': True}

if gpu_info["cuda"]:
    print("GPU available for PyTorch models")
```

---

## 完整训练流程示例

```python
from trading_system.config import cross_sectional_config
from trading_system.qlib_setup import init_qlib, create_alpha158_dataset
from trading_system.model_trainer import (
    get_model_pool,
    train_and_select_best,
    ic_eval,
)

# 初始化
init_qlib()

# 创建数据集
task = cross_sectional_config()
from trading_system.config import resolve_time_config
segments = resolve_time_config(task)

dataset = create_alpha158_dataset(
    start_time=task.train_start,
    end_time=task.test_end,
    fit_start_time=task.train_start,
    fit_end_time=task.train_end,
    market=task.market,
    segments=segments,
)

# 训练所有模型
best_name, best_model, results = train_and_select_best(
    dataset,
    eval_func=ic_eval,
    use_gpu=True,
)

# 打印结果
print(f"\n{'='*60}")
print(f"  Training Complete")
print(f"  Best model: {best_name}")
print(f"{'='*60}")

for name, r in sorted(results.items(), key=lambda x: -x[1].get("score", -999)):
    if r["status"] == "OK":
        print(f"  {name:<14} IC={r['ic']:.4f} RankIC={r['rank_ic']:.4f} "
              f"IR={r['rank_ic_ir']:.4f} ({r['time']:.1f}s)")
    else:
        print(f"  {name:<14} FAILED: {r.get('error', 'unknown')[:50]}")
```

---

## 模型包装类

### HistGBModel

sklearn HistGradientBoosting 的 Qlib 包装器。

```python
class HistGBModel(Model):
    def __init__(self, **kwargs):
        self.model: Optional[HistGradientBoostingRegressor] = None

    def fit(self, dataset, reweighter=None): ...
    def predict(self, dataset, segment="test"): pd.Series
```

### CatBoostModel

CatBoost 的 Qlib 包装器（支持 GPU）。

```python
class CatBoostModel(Model):
    def __init__(self, **kwargs):
        self.model = None

    def fit(self, dataset, reweighter=None): ...
    def predict(self, dataset, segment="test"): pd.Series
```

### SafeXGBModel

XGBoost 的安全包装器（NaN 容错、GPU 支持）。

```python
class SafeXGBModel(Model):
    def __init__(self, use_gpu: bool = False, **kwargs):
        self._params = kwargs
        self._params["device"] = "cuda" if use_gpu else "cpu"

    def fit(self, dataset, reweighter=None): ...
    def predict(self, dataset, segment="test"): pd.Series
```

### SafeALSTMModel / SafeLSTMModel / SafeGRUModel / SafeMLPModel

PyTorch 时序模型的包装器，自动使用 `_ts` 版本。

```python
class SafeALSTMModel(Model):
    def __init__(self, d_feat=360, hidden_size=64, num_layers=2,
                 dropout=0.0, n_epochs=200, lr=0.001, ...):
        ...

    def fit(self, dataset, evals_result=None): ...
    def predict(self, dataset, segment="test"): pd.Series
```
