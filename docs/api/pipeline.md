# Pipeline API

> 当前版本: v4.1 | 模块: `trading_system.pipeline`

---

## 概览

Pipeline 模块提供端到端的训练与预测接口，是系统的核心入口。

```mermaid
classDiagram
    class TrainPipeline {
        +TaskConfig task
        +run() ModelArtifact
        -_train_multi()
        -_train_model_group()
        -_build_ensemble()
    }

    class PredictPipeline {
        +str model_path
        +Optional~TaskConfig~ task
        +Optional~ModelArtifact~ artifact
        +Optional~pd.Series~ predictions
        +run() pd.Series
        +get_latest_rank(top_n) pd.DataFrame
    }

    TrainPipeline --> TaskConfig
    PredictPipeline --> ModelArtifact
    ModelArtifact --> Model

    class train {
        +static
        +run(TaskConfig) ModelArtifact
    }

    class predict {
        +static
        +run(str, Optional~TaskConfig~) pd.Series
    }
```

---

## TrainPipeline

端到端训练管线：初始化 → 因子加载 → 数据集创建 → 多模型训练 → 集成学习 → 模型保存。

### 类签名

```python
class TrainPipeline:
    """Unified training pipeline for single-stock and cross-sectional tasks."""

    def __init__(self, task_config: TaskConfig):
        """
        Initialize the training pipeline.

        Args:
            task_config: TaskConfig instance with all training parameters.
        """
        self.task = task_config
```

### run() 方法

```python
def run(self) -> ModelArtifact:
    """
    Execute the full training pipeline.

    Returns:
        ModelArtifact: Trained model with metadata and evaluation results.
    """
```

### 执行流程

```mermaid
flowchart TD
    A[TrainPipeline.run] --> B[Init Qlib]
    B --> C[Factor Source Resolution]
    C --> D{selected_factors provided?}
    D -->|Yes| E[Load from factor_store]
    D -->|No| F[Use full Alpha158]
    E --> G[Create Dataset]
    F --> G
    G --> H{preprocess enabled?}
    H -->|Yes| I[Apply Preprocessing]
    H -->|No| J[Skip]
    I --> K[Train Alpha158 Models]
    J --> K
    K --> L[Train Alpha360 Models]
    L --> M{multiple models?}
    M -->|Yes| N[Build Ensemble]
    M -->|No| O[Select Best]
    N --> P[Save ModelArtifact]
    O --> P
```

### 完整示例

```python
from trading_system.config import cross_sectional_config
from trading_system.pipeline import TrainPipeline

# 创建配置
task = cross_sectional_config(
    label_days=5,
    model_pool=["LGBM", "XGB", "CatBoost"],
    use_gpu=True,
)

# 训练
pipeline = TrainPipeline(task)
artifact = pipeline.run()

# 访问结果
print(f"Best model: {artifact.model_name}")
print(f"Eval score: {artifact.eval_score}")
```

---

## PredictPipeline

预测管线：加载模型 → 生成预测信号 → 排名输出。

### 类签名

```python
class PredictPipeline:
    """Prediction pipeline: load model, generate rankings."""

    def __init__(
        self,
        model_path: str,
        task_config: Optional[TaskConfig] = None
    ):
        """
        Initialize the prediction pipeline.

        Args:
            model_path: Path to the saved model artifact (.pkl file).
            task_config: Optional TaskConfig for custom dataset config.
        """
        self.model_path = model_path
        self.task = task_config
        self.model = None
        self.artifact: Optional[ModelArtifact] = None
        self.predictions: Optional[pd.Series] = None
```

### run() 方法

```python
def run(self) -> pd.Series:
    """
    Execute prediction on the test set.

    Returns:
        pd.Series: Predictions with MultiIndex (datetime, instrument).
    """
```

### get_latest_rank() 方法

```python
def get_latest_rank(self, top_n: int = 50) -> pd.DataFrame:
    """
    Get top-N ranked instruments for the latest date.

    Args:
        top_n: Number of top instruments to return.

    Returns:
        pd.DataFrame with columns: instrument, score, rank
    """
```

### 使用示例

```python
from trading_system.pipeline import PredictPipeline

# 加载模型并预测
pipeline = PredictPipeline(model_path="./model.pkl")
predictions = pipeline.run()

# 获取 Top-50 排名
top_stocks = pipeline.get_latest_rank(top_n=50)
print(top_stocks)

# 输出示例:
#    instrument     score  rank
# 0   600519     0.0521     1
# 1   000858     0.0489     2
# 2   601318     0.0456     3
```

---

## 便捷函数

### train()

```python
def train(task_config: TaskConfig) -> ModelArtifact:
    """
    Train a model using the specified configuration.

    This is a convenience wrapper around TrainPipeline.

    Args:
        task_config: TaskConfig instance.

    Returns:
        ModelArtifact: Trained model artifact.
    """
    return TrainPipeline(task_config).run()
```

### predict()

```python
def predict(
    model_path: str,
    task_config: Optional[TaskConfig] = None
) -> pd.Series:
    """
    Generate predictions using a saved model.

    This is a convenience wrapper around PredictPipeline.

    Args:
        model_path: Path to the saved model artifact.
        task_config: Optional TaskConfig for custom settings.

    Returns:
        pd.Series: Predictions with MultiIndex.
    """
    return PredictPipeline(model_path, task_config).run()
```

### 使用示例

```python
from trading_system.config import cross_sectional_config
from trading_system.pipeline import train, predict

# 训练
task = cross_sectional_config(label_days=5)
artifact = train(task)

# 预测
predictions = predict(model_path="./model.pkl")
```

---

## 集成学习

当训练多个模型时，系统自动构建集成模型：

```mermaid
flowchart TD
    A[All Models] --> B{IC > 0?}
    B -->|Yes| C[Keep Model]
    B -->|No| D[Discard]
    C --> E{>= 2 models?}
    E -->|Yes| F[Build Ensemble]
    E -->|No| G[Use Single Best]
    F --> H[Softmax Weighting]
    H --> I[ensemble_pred = Σ w_i × pred_i]
    I --> J{score > best_single?}
    J -->|Yes| K[Use Ensemble]
    J -->|No| L[Use Best Single]
```

### 集成权重计算

```python
# 筛选 IC > 0 的模型
positive = {k: v for k, v in results.items() if v["score"] > 0}

# softmax 加权
scores = np.array([v["score"] for v in positive.values()])
weights = np.exp(scores * 100)  # 放大差异
weights = weights / weights.sum()

# 加权预测
ensemble_pred = sum(w * model.predict(...) for (name, model, w) in ensemble_models)
```

---

## ModelArtifact

训练完成后返回的模型工件对象，包含模型和元数据。

```python
@dataclass
class ModelArtifact:
    model: Any
    model_name: str
    task_type: str
    market: str
    label_expr: str
    eval_metric: str
    eval_score: float
    train_start: str
    train_end: str
    valid_start: str
    valid_end: str
    test_start: str
    test_end: str
    created_at: str
    version: str
    metadata: Dict[str, Any]
```

### 访问元数据

```python
# 打印结果摘要
for model_name, result in artifact.metadata["model_details"].items():
    print(f"{model_name}: {result}")

# 输出:
# LGBM: {'status': 'OK', 'score': 0.42, 'ic': 0.045, 'ic_ir': 0.31, ...}
# XGB:  {'status': 'OK', 'score': 0.48, 'ic': 0.050, 'ic_ir': 0.35, ...}
```

---

## 预处理选项

TrainPipeline 支持自动预处理（由 `TaskConfig.preprocess` 控制）：

| 选项 | 说明 |
|------|------|
| `winsorize` | 截断极端值（默认 ±3σ） |
| `zscore` | Z-score 标准化 |
| `neutralize_market_cap` | 市值中性化（回归市值取残差） |
| `neutralize_industry` | 行业中性化（回归行业哑变量取残差） |

```python
# 禁用预处理
task = cross_sectional_config(
    preprocess=False,  # 跳过预处理
)

# 部分预处理
task = cross_sectional_config(
    winsorize=True,
    zscore=True,
    neutralize_market_cap=False,  # 不做市值中性化
    neutralize_industry=False,
)
```

---

## 常见用法

### 1. 基础训练与预测

```python
from trading_system.config import cross_sectional_config
from trading_system.pipeline import train, predict

# 训练
task = cross_sectional_config(label_days=5)
artifact = train(task)

# 预测
predictions = predict(model_path="./model.pkl")
```

### 2. 自定义模型池

```python
task = cross_sectional_config(
    model_pool=["LGBM", "XGB", "CatBoost", "HistGB"],
)
artifact = train(task)
```

### 3. GPU 加速

```python
task = cross_sectional_config(
    use_gpu=True,  # 默认 True
)
```

### 4. LambdaRank 排序

```python
task = cross_sectional_config(
    label_days=1,
    objective="lambdarank",
    rank_bins=5,
    model_pool=["LGBM"],  # 只训练一个 Ranking 模型
)
```

### 5. 使用选定的因子

```python
task = cross_sectional_config(
    factor_source="latest",  # 从 factor_store 加载
    selected_factors=["KMID", "KLEN", "ROC5", "ROC10"],
)
```

### 6. 生成日度排名

```python
from trading_system.pipeline import PredictPipeline

pipeline = PredictPipeline(model_path="./model.pkl")
pipeline.run()

# 获取最新日期 Top-50
latest_rank = pipeline.get_latest_rank(top_n=50)

# 获取指定日期 Top-100
latest_dt = pipeline.predictions.index.get_level_values("datetime").max()
dt_rank = (pipeline.predictions
            .loc[pd.IndexSlice[latest_dt, :]]
            .dropna()
            .sort_values(ascending=False)
            .head(100))
```
