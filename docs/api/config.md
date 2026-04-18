# 配置系统 (Config)

> 当前版本: v4.1 | 模块: `trading_system.config`

---

## 概览

配置系统是整个系统的核心，通过 `TaskConfig` 数据类统一管理训练任务的所有参数。

```mermaid
classDiagram
    class DataConfig {
        +str QLIB_DIR
        +str RAW_DIR
        +str CSV_DIR
        +str MODEL_PATH
        +str SIGNALS_OUTPUT
    }

    class TimeConfig {
        +str TRAIN_START
        +str TRAIN_END
        +str VALID_START
        +str VALID_END
        +str TEST_START
        +str TEST_END
        +resolve_time_config()
    }

    class TaskType {
        <<enumeration>>
        CROSS_SECTIONAL
    }

    class EvalMetric {
        <<enumeration>>
        IC
        IC_IR
        RANK_IC
        RANK_IC_IR
    }

    class TaskConfig {
        +TaskType task_type
        +str market
        +str label_expr
        +EvalMetric eval_metric
        +str train_start
        +str train_end
        +str valid_start
        +str valid_end
        +str test_start
        +str test_end
        +str dataset_type
        +bool use_gpu
        +list model_pool
        +str objective
        +int rank_bins
        +bool preprocess
    }

    TaskConfig --> TaskType
    TaskConfig --> EvalMetric
```

---

## TaskConfig

### 类定义

```python
@dataclass
class TaskConfig:
    """
    Unified training task configuration.

    Controls dataset, model pool, evaluation metric, and output settings.
    """
    # ========== Task type ==========
    task_type: TaskType = TaskType.CROSS_SECTIONAL

    # ========== Market & instruments ==========
    market: str = "csi300"

    # ========== Label expression ==========
    label_expr: Optional[str] = None

    # ========== Evaluation metric ==========
    eval_metric: EvalMetric = EvalMetric.IC

    # ========== Time ranges (yyyy-mm-dd) ==========
    train_start: str = "2016-06-01"
    train_end: str = "2023-12-29"
    valid_start: str = "2024-01-02"
    valid_end: str = "2024-12-31"
    test_start: str = "2025-01-02"
    test_end: str = "2025-12-31"

    # ========== Dataset type ==========
    dataset_type: str = "alpha158"  # "alpha158" or "alpha360"

    # ========== Model training ==========
    use_gpu: bool = True
    model_pool: list[str] = field(default_factory=lambda: [
        "LGBM", "XGB", "CatBoost", "HistGB", "DoubleEnsemble",
        "Linear", "MLP", "ALSTM", "LSTM", "GRU", "TCN",
        "Transformer", "Localformer", "GATs", "AdaRNN", "ADD",
        "SFM", "TabNet", "IGMTF",
    ])

    # ========== Factor selection ==========
    factor_source: Optional[str] = None  # "latest", "selected", "custom", or None
    selected_factors: Optional[list[str]] = None

    # ========== Preprocessing ==========
    preprocess: bool = True
    winsorize: bool = True
    zscore: bool = True
    neutralize_market_cap: bool = True
    neutralize_industry: bool = True

    # ========== Ranking objective ==========
    objective: str = "regression"  # "regression", "lambdarank", "rank_xendcg"
    rank_bins: int = 5

    # ========== Output ==========
    save_artifact: bool = True
    output_path: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
```

---

## TaskType 枚举

任务类型枚举，用于区分不同的训练任务。

```python
class TaskType(str, Enum):
    """Task type for model training."""
    CROSS_SECTIONAL = "cross_sectional"  # Cross-sectional ranking (IC/Rank IC)
```

| 值 | 说明 |
|---|------|
| `CROSS_SECTIONAL` | 截面排序任务（默认），预测个股相对收益排名 |

> 当前版本仅支持 `CROSS_SECTIONAL`，未来可能扩展时序预测等任务。

---

## EvalMetric 枚举

评估指标枚举，用于选择模型选择的标准。

```python
class EvalMetric(str, Enum):
    """Evaluation metric for model selection."""
    IC = "ic"             # Pearson Information Coefficient
    IC_IR = "ic_ir"       # IC Information Ratio (mean IC / std IC)
    RANK_IC = "rank_ic"   # Spearman Rank Information Coefficient
    RANK_IC_IR = "rank_ic_ir"  # Rank IC Information Ratio (默认推荐)
```

| 值 | 说明 | 推荐场景 |
|---|------|---------|
| `IC` | Pearson 相关系数 | 线性相关评估 |
| `IC_IR` | IC 均值 / IC 标准差 | IC 稳定性评估 |
| `RANK_IC` | Spearman 秩相关系数 | 排序能力评估 |
| `RANK_IC_IR` | Rank IC 均值 / Rank IC 标准差 | **默认推荐**，综合排序+稳定性 |

---

## cross_sectional_config()

截面训练任务配置工厂函数，提供便捷的参数预设。

### 函数签名

```python
def cross_sectional_config(
    label_days: int = 5,
    **overrides
) -> TaskConfig:
    """
    Cross-sectional model training config.

    Args:
        label_days: Number of days ahead to predict
            - 1 = next day return
            - 5 = 5-day return (higher signal-to-noise)
        overrides: Override any TaskConfig field.

    Returns:
        TaskConfig for cross-sectional training.
    """
```

### 参数说明

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `label_days` | int | 5 | 预测未来 N 日收益 |
| `**overrides` | dict | - | 覆盖任意 TaskConfig 字段 |

### 使用示例

```python
from trading_system.config import cross_sectional_config

# 1. 默认配置（5日收益，完整模型池）
task = cross_sectional_config()

# 2. 次日收益预测
task = cross_sectional_config(label_days=1)

# 3. 10日收益 + 自定义模型池
task = cross_sectional_config(
    label_days=10,
    model_pool=["LGBM", "XGB"],
)

# 4. 禁用 GPU + 调整时间范围
task = cross_sectional_config(
    label_days=5,
    use_gpu=False,
    train_end="2022-12-31",
    valid_start="2023-01-03",
    test_end="2024-12-31",
)

# 5. LambdaRank 排序目标
task = cross_sectional_config(
    label_days=1,
    objective="lambdarank",
    rank_bins=5,
)
```

### 默认值对照表

| 字段 | 默认值 |
|------|--------|
| `task_type` | `TaskType.CROSS_SECTIONAL` |
| `market` | `"csi300"` |
| `eval_metric` | `EvalMetric.IC` |
| `train_start` | `"2016-06-01"` |
| `train_end` | `"2023-12-29"` |
| `valid_start` | `"2024-01-02"` |
| `valid_end` | `"2024-12-31"` |
| `test_start` | `"2025-01-02"` |
| `test_end` | `"2025-12-31"` |
| `use_gpu` | `True` |
| `model_pool` | 20 个模型 |
| `preprocess` | `True` |
| `objective` | `"regression"` |
| `rank_bins` | `5` |
| `save_artifact` | `True` |

---

## resolve_time_config()

将 TaskConfig 转换为 Qlib 所需的 segments 格式。

### 函数签名

```python
def resolve_time_config(task: TaskConfig) -> Dict[str, tuple]:
    """Parse TaskConfig into Qlib segments dict."""
```

### 返回值

```python
{
    "train": (task.train_start, task.train_end),
    "valid": (task.valid_start, task.valid_end),
    "test":  (task.test_start,  task.test_end),
}
```

### 使用示例

```python
from trading_system.config import cross_sectional_config, resolve_time_config

task = cross_sectional_config(label_days=5)
segments = resolve_time_config(task)

# 传入 Qlib dataset
from trading_system.qlib_setup import create_alpha158_dataset

dataset = create_alpha158_dataset(
    start_time=task.train_start,
    end_time=task.test_end,
    fit_start_time=task.train_start,
    fit_end_time=task.train_end,
    market=task.market,
    segments=segments,
)
```

---

## DataConfig 与 TimeConfig

### DataConfig

```python
@dataclass
class DataConfig:
    """Data storage paths."""
    QLIB_DIR: str = os.path.expanduser("~/.qlib/qlib_data/cn_data")
    RAW_DIR: str = "./raw_stock_data"
    CSV_DIR: str = "./qlib_csv_data"
    MODEL_PATH: str = "./model.pkl"
    SIGNALS_OUTPUT: str = "./signals_output.csv"
```

### TimeConfig

```python
@dataclass
class TimeConfig:
    """
    Time range configuration.

    DEFAULT_START/END: Data download range (yyyymmdd).
    Train/Valid/Test: Qlib training split ranges (yyyy-mm-dd).
    """
    DEFAULT_START: str = "20160101"
    DEFAULT_END: str = "20260326"

    # Qlib training splits
    TRAIN_START: str = "2016-01-04"
    TRAIN_END: str = "2022-12-30"
    VALID_START: str = "2023-01-03"
    VALID_END: str = "2024-12-31"
    TEST_START: str = "2025-01-02"
    TEST_END: str = "2026-12-31"
```

---

## 完整使用流程

```python
# Step 1: 创建配置
from trading_system.config import cross_sectional_config, TaskConfig

task = cross_sectional_config(
    label_days=5,
    use_gpu=True,
    model_pool=["LGBM", "XGB", "CatBoost"],
    eval_metric="rank_ic_ir",
)

# Step 2: 验证配置
print(f"Model pool: {task.model_pool}")
print(f"Time range: {task.train_start} ~ {task.test_end}")

# Step 3: 传入 Pipeline
from trading_system.pipeline import TrainPipeline

pipeline = TrainPipeline(task)
artifact = pipeline.run()

# Step 4: 使用预测
from trading_system.pipeline import PredictPipeline

pred_pipeline = PredictPipeline(model_path="./model.pkl")
predictions = pred_pipeline.run()
```
