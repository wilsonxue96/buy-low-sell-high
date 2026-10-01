"""
System Configuration

Centralized configuration for data paths, time ranges, and training parameters.
"""

import os
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Dict, Any


# ===========================================================================
# Path Configuration
# ===========================================================================

@dataclass
class DataConfig:
    """Data storage paths."""
    QLIB_DIR: str = os.path.expanduser("~/.qlib/qlib_data/cn_data")
    RAW_DIR: str = "./raw_stock_data"
    CSV_DIR: str = "./qlib_csv_data"
    # Compatibility model path; new model runs live under artifact_store/runs.
    MODEL_PATH: str = "./artifact_store/legacy/model.pkl"
    SIGNALS_OUTPUT: str = "./signals_output.csv"


# ===========================================================================
# Time Ranges
# ===========================================================================

@dataclass
class TimeConfig:
    """
    Time range configuration.

    DEFAULT_START/END: Data download range (yyyymmdd).
    Train/Valid/Test: Qlib training split ranges (yyyy-mm-dd).
    """
    DEFAULT_START: str = "20160101"   # Data download start
    DEFAULT_END: str = "20260326"     # Data download end

    # Qlib training splits
    TRAIN_START: str = "2016-01-04"
    TRAIN_END: str = "2022-12-30"
    VALID_START: str = "2023-01-03"
    VALID_END: str = "2024-12-31"
    TEST_START: str = "2025-01-02"
    TEST_END: str = "2026-12-31"


data_config = DataConfig()
time_config = TimeConfig()


# ===========================================================================
# Task Configuration
# ===========================================================================

class TaskType(str, Enum):
    """Task type for model training."""
    CROSS_SECTIONAL = "cross_sectional"  # Cross-sectional ranking (IC/Rank IC)


class EvalMetric(str, Enum):
    """Evaluation metric for model selection."""
    IC = "ic"             # Pearson Information Coefficient
    IC_IR = "ic_ir"       # IC Information Ratio (mean IC / std IC)
    RANK_IC = "rank_ic"   # Spearman Rank Information Coefficient
    RANK_IC_IR = "rank_ic_ir"  # Rank IC Information Ratio (mean Rank IC / std)


@dataclass
class TaskConfig:
    """
    Unified training task configuration.

    Controls dataset, model pool, evaluation metric, and output settings.
    """
    # Task type
    task_type: TaskType = TaskType.CROSS_SECTIONAL

    # Market & instruments
    market: str = "csi300"

    # Label expression (None = Alpha158 default)
    label_expr: Optional[str] = None

    # Evaluation metric
    eval_metric: EvalMetric = EvalMetric.IC

    # Time ranges (yyyy-mm-dd)
    train_start: str = "2016-06-01"
    train_end: str = "2023-12-29"
    valid_start: str = "2024-01-02"
    valid_end: str = "2024-12-31"
    test_start: str = "2025-01-02"
    test_end: str = "2025-12-31"

    # Dataset type
    dataset_type: str = "alpha158"  # "alpha158" or "alpha360"

    # Model training
    use_gpu: bool = True
    model_pool: list[str] = field(default_factory=lambda: [
        "LGBM", "XGB", "CatBoost", "HistGB", "DoubleEnsemble",
        "Linear", "MLP", "ALSTM", "LSTM", "GRU", "TCN",
        "Transformer", "Localformer", "GATs", "AdaRNN", "ADD",
        "SFM", "TabNet", "IGMTF",
    ])

    # Factor selection (NEW)
    factor_source: Optional[str] = None  # "latest", "selected", "custom", or None (use all)
    selected_factors: Optional[list[str]] = None  # Custom factor list
    # Explicit immutable factor-library artifact for formal training runs.
    factor_library_id: Optional[str] = None
    
    # Preprocessing options (NEW)
    preprocess: bool = True
    winsorize: bool = True
    zscore: bool = True
    neutralize_market_cap: bool = True
    neutralize_industry: bool = True
    
    # Ranking objective (NEW)
    objective: str = "regression"  # "regression", "lambdarank", "rank_xendcg"
    rank_bins: int = 5  # Number of bins for ranking labels

    # Output
    save_artifact: bool = True
    output_path: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


# ===========================================================================
# Preset Factory Functions
# ===========================================================================

def cross_sectional_config(label_days: int = 5, **overrides) -> TaskConfig:
    """
    Cross-sectional model training config.

    Args:
        label_days: Number of days ahead to predict (1=next day, 5=5-day return).
        overrides: Override any TaskConfig field.

    Returns:
        TaskConfig for cross-sectional training.

    Examples:
        # Next-day return prediction (default)
        cfg = cross_sectional_config()

        # 5-day return prediction (higher signal-to-noise)
        cfg = cross_sectional_config(label_days=5)

        # 10-day return with custom model pool
        cfg = cross_sectional_config(label_days=10, model_pool=["LGBM", "XGB"])
    """
    if label_days == 1:
        label_expr = None  # Use Alpha158 default 1-day return
    else:
        # Predict return from tomorrow's open to label_days-th future close
        label_expr = f"Ref($close, -{label_days}) / Ref($close, -1) - 1"

    defaults = dict(
        task_type=TaskType.CROSS_SECTIONAL,
        market="csi300",
        eval_metric=EvalMetric.IC,
        train_start="2016-06-01",
        train_end="2023-12-29",
        valid_start="2024-01-02",
        valid_end="2024-12-31",
        test_start="2025-01-02",
        test_end="2025-12-31",
        use_gpu=True,
        model_pool=[
            "LGBM", "XGB", "CatBoost", "HistGB", "DoubleEnsemble",
            "Linear", "MLP", "ALSTM", "LSTM", "GRU", "TCN",
            "Transformer", "Localformer", "GATs", "AdaRNN", "ADD",
            "SFM", "TabNet", "IGMTF",
        ],
        # NEW: Default preprocessing enabled
        preprocess=True,
        winsorize=True,
        zscore=True,
        neutralize_market_cap=True,
        neutralize_industry=True,
        # NEW: Default to regression (not ranking)
        objective="regression",
        rank_bins=5,
        save_artifact=True,
        output_path=None,
    )

    if label_expr is not None:
        defaults["label_expr"] = label_expr

    defaults.update(overrides)
    return TaskConfig(**defaults)  # type: ignore[call-arg]


# ===========================================================================
# Helper Functions
# ===========================================================================

def resolve_time_config(task: TaskConfig) -> Dict[str, tuple]:
    """Parse TaskConfig into Qlib segments dict."""
    return {
        "train": (task.train_start, task.train_end),
        "valid": (task.valid_start, task.valid_end),
        "test": (task.test_start, task.test_end),
    }
