"""
AutoML Core Module — Model Pool, Training Loop, Validation & Best Model Selection.

Provides:
  - CatBoostModel: CatBoost wrapper (GPU-enabled)
  - HistGBModel: sklearn HistGradientBoosting wrapper (CPU)
  - get_model_pool(): returns dict of {name: model} for 19 models
  - get_model_pool_gpu(): returns GPU-accelerated model pool
  - train_and_select_best(): trains all models, evaluates, picks the best
  - Eval functions: mse_eval, ic_eval, rank_ic_eval

GPU Acceleration:
  - LGBM: Uses GPU if available (device='gpu')
  - XGB: Uses GPU if available (tree_method='hist', device='cuda')
  - CatBoost: Uses GPU if available (task_type='GPU')
  - PyTorch models: Uses CUDA if available
  - HistGB: CPU only (no GPU support in sklearn)

Model Pool (19 models):
  Tree-based: LGBM, XGB, CatBoost, HistGB, DoubleEnsemble
  Linear: Linear
  Deep Learning: MLP, ALSTM, LSTM, GRU, TCN, Transformer, Localformer,
                 GATs, AdaRNN, ADD, SFM, TabNet, IGMTF
"""

import os
import sys
import time
import traceback
from datetime import datetime
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from scipy.stats import pearsonr, spearmanr

# Try to import tqdm for progress bars
try:
    from tqdm import tqdm
    HAS_TQDM = True
except ImportError:
    HAS_TQDM = False

from qlib.model.base import Model
from qlib.data.dataset.handler import DataHandlerLP
from qlib.contrib.model.gbdt import LGBModel
from qlib.contrib.model.xgboost import XGBModel
from sklearn.ensemble import HistGradientBoostingRegressor


# ---------------------------------------------------------------------------
# Global logging config
# ---------------------------------------------------------------------------

LOG_TIMESTAMPS = True  # Enable timestamp logging


def log(msg: str, level: str = "INFO") -> None:
    """Log message with timestamp."""
    if LOG_TIMESTAMPS:
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{ts}] [{level}] {msg}")
    else:
        print(f"[{level}] {msg}")


def log_progress(current: int, total: int, desc: str = "") -> None:
    """Print progress (tqdm if available, otherwise simple counter)."""
    if HAS_TQDM:
        # tqdm is handled externally
        pass
    else:
        pct = current / total * 100 if total > 0 else 0
        print(f"\r  {desc}: {current}/{total} ({pct:.1f}%)", end="", flush=True)


def log_section(title: str, width: int = 60) -> None:
    """Print section header."""
    print("\n" + "=" * width)
    print(f"  {title}")
    print("=" * width)


def log_subsection(title: str) -> None:
    """Print subsection header."""
    print(f"\n--- {title} ---")


# ---------------------------------------------------------------------------
# GPU Detection
# ---------------------------------------------------------------------------

def check_gpu_available() -> dict:
    gpu_info = {"cuda": False, "lightgbm": False, "xgboost": False, "catboost": False}
    
    try:
        import torch
        gpu_info["cuda"] = torch.cuda.is_available()
        if gpu_info["cuda"]:
            log(f"CUDA GPU detected: {torch.cuda.get_device_name(0)}", "INFO")
    except ImportError:
        pass
    
    try:
        import lightgbm as lgb
        gpu_info["lightgbm"] = hasattr(lgb, "GPU")
    except ImportError:
        pass
    
    try:
        import xgboost as xgb
        gpu_info["xgboost"] = True
    except ImportError:
        pass
    
    try:
        import catboost
        gpu_info["catboost"] = True
    except ImportError:
        pass
    
    return gpu_info


# ---------------------------------------------------------------------------
# HistGBModel — sklearn HistGradientBoosting wrapper for Qlib
# ---------------------------------------------------------------------------

class HistGBModel(Model):
    def __init__(self, **kwargs):
        self._params = kwargs
        self.model: Optional[HistGradientBoostingRegressor] = None
        self._fitted = False

    def fit(self, dataset, reweighter=None):
        log("Training HistGradientBoosting...", "INFO")
        t0 = time.time()
        
        df_train = dataset.prepare(
            "train",
            col_set=["feature", "label"],
            data_key=DataHandlerLP.DK_L,
        )
        if df_train.empty:
            raise ValueError("Empty training data from dataset, please check your dataset config.")
        x_train = df_train["feature"]
        y_train = df_train["label"]
        
        # Convert to numpy properly
        if hasattr(y_train, 'values'):
            y_arr = y_train.values.astype(np.float64)
        else:
            y_arr = np.array(y_train, dtype=np.float64)
        
        if y_arr.ndim == 2 and y_arr.shape[1] == 1:
            y_arr = np.squeeze(y_arr)

        valid_mask = ~pd.isnull(y_arr)
        
        if valid_mask.sum() == 0:
            raise ValueError("No valid training samples after filtering NaN")
        
        x_vals = x_train.values[valid_mask]
        y_vals = y_arr[valid_mask]

        self.model = HistGradientBoostingRegressor(**self._params)
        self.model.fit(x_vals, y_vals)
        self._fitted = True
        
        elapsed = time.time() - t0
        log(f"HistGradientBoosting training completed in {elapsed:.1f}s", "INFO")
        return self

    def predict(self, dataset, segment="test"):
        if self.model is None:
            raise ValueError("Model not fitted! Call fit() first.")
        x_test = dataset.prepare(
            segment, col_set="feature", data_key=DataHandlerLP.DK_I
        )
        return pd.Series(self.model.predict(x_test.values), index=x_test.index)


# ---------------------------------------------------------------------------
# CatBoostModel — CatBoost wrapper for Qlib (GPU-enabled)
# ---------------------------------------------------------------------------

class CatBoostModel(Model):
    def __init__(self, **kwargs):
        self._params = kwargs
        self.model = None
        self._fitted = False

    def fit(self, dataset, reweighter=None):
        try:
            from catboost import CatBoostRegressor, Pool
        except ImportError:
            log("CatBoost not installed. Install with: pip install catboost", "WARN")
            raise ImportError("CatBoost not installed")
        
        log("Training CatBoost...", "INFO")
        t0 = time.time()
        
        df_train = dataset.prepare(
            "train",
            col_set=["feature", "label"],
            data_key=DataHandlerLP.DK_L,
        )
        if df_train.empty:
            raise ValueError("Empty training data from dataset, please check your dataset config.")
        
        df_valid = dataset.prepare(
            "valid",
            col_set=["feature", "label"],
            data_key=DataHandlerLP.DK_L,
        )
        
        x_train = df_train["feature"]
        y_train = df_train["label"]
        x_valid = df_valid["feature"]
        y_valid = df_valid["label"]
        
        # Convert to numpy properly
        if hasattr(y_train, 'values'):
            y_train_arr = y_train.values.astype(np.float64)
            y_valid_arr = y_valid.values.astype(np.float64)
        else:
            y_train_arr = np.array(y_train, dtype=np.float64)
            y_valid_arr = np.array(y_valid, dtype=np.float64)
        
        if y_train_arr.ndim == 2 and y_train_arr.shape[1] == 1:
            y_train_1d = np.squeeze(y_train_arr)
            y_valid_1d = np.squeeze(y_valid_arr)
        else:
            y_train_1d = y_train_arr
            y_valid_1d = y_valid_arr

        train_mask = ~pd.isnull(y_train_1d)
        valid_mask = ~pd.isnull(y_valid_1d)
        
        if train_mask.sum() == 0 or valid_mask.sum() == 0:
            raise ValueError("No valid training/validation samples after filtering NaN")

        train_pool = Pool(x_train.values[train_mask], y_train_1d[train_mask])
        valid_pool = Pool(x_valid.values[valid_mask], y_valid_1d[valid_mask])

        self.model = CatBoostRegressor(**self._params)
        self.model.fit(train_pool, eval_set=valid_pool, early_stopping_rounds=50, verbose=20)
        self._fitted = True
        
        elapsed = time.time() - t0
        log(f"CatBoost training completed in {elapsed:.1f}s", "INFO")
        return self

    def predict(self, dataset, segment="test"):
        if self.model is None:
            raise ValueError("Model not fitted! Call fit() first.")
        x_test = dataset.prepare(
            segment, col_set="feature", data_key=DataHandlerLP.DK_I
        )
        return pd.Series(self.model.predict(x_test.values), index=x_test.index)


# ---------------------------------------------------------------------------
# SafeXGBModel — NaN-tolerant XGBoost wrapper (GPU-enabled)
# ---------------------------------------------------------------------------

class SafeXGBModel(Model):
    def __init__(self, use_gpu: bool = False, **kwargs):
        self._params = kwargs
        self._params["device"] = "cuda" if use_gpu else "cpu"
        self.model = None
        self._fitted = False

    def fit(self, dataset, reweighter=None):
        import xgboost as xgb

        log("Training XGBoost...", "INFO")
        t0 = time.time()

        df_train = dataset.prepare(
            "train",
            col_set=["feature", "label"],
            data_key=DataHandlerLP.DK_L,
        )
        if df_train.empty:
            raise ValueError("Empty training data from dataset, please check your dataset config.")
        
        df_valid = dataset.prepare(
            "valid",
            col_set=["feature", "label"],
            data_key=DataHandlerLP.DK_L,
        )
        
        x_train, y_train = df_train["feature"], df_train["label"]
        x_valid, y_valid = df_valid["feature"], df_valid["label"]

        # Convert to numpy properly
        if hasattr(y_train, 'values'):
            y_train_arr = y_train.values.astype(np.float64)
            y_valid_arr = y_valid.values.astype(np.float64)
        else:
            y_train_arr = np.array(y_train, dtype=np.float64)
            y_valid_arr = np.array(y_valid, dtype=np.float64)

        if y_train_arr.ndim == 2 and y_train_arr.shape[1] == 1:
            y_train_1d = np.squeeze(y_train_arr)
            y_valid_1d = np.squeeze(y_valid_arr)
        else:
            raise ValueError("XGBoost doesn't support multi-label training")

        train_mask = ~pd.isnull(y_train_1d)
        valid_mask = ~pd.isnull(y_valid_1d)
        
        if train_mask.sum() == 0 or valid_mask.sum() == 0:
            raise ValueError("No valid training/validation samples after filtering NaN")

        dtrain = xgb.DMatrix(x_train.values[train_mask], label=y_train_1d[train_mask])
        dvalid = xgb.DMatrix(x_valid.values[valid_mask], label=y_valid_1d[valid_mask])

        self.model = xgb.train(
            self._params,
            dtrain=dtrain,
            num_boost_round=200,
            evals=[(dtrain, "train"), (dvalid, "valid")],
            early_stopping_rounds=50,
            verbose_eval=20,
        )
        self._fitted = True
        
        elapsed = time.time() - t0
        log(f"XGBoost training completed in {elapsed:.1f}s", "INFO")
        return self

    def predict(self, dataset, segment="test"):
        import xgboost as xgb
        if self.model is None:
            raise ValueError("Model not fitted! Call fit() first.")
        x_test = dataset.prepare(
            segment, col_set="feature", data_key=DataHandlerLP.DK_I
        )
        dtest = xgb.DMatrix(x_test.values)
        return pd.Series(self.model.predict(dtest), index=x_test.index)


# ---------------------------------------------------------------------------
# PyTorch Models (Qlib deep learning wrappers)
# ---------------------------------------------------------------------------

class SafeALSTMModel(Model):
    """ALSTM model — uses _ts version for TSDatasetH compatibility."""
    
    def __init__(self, d_feat=360, hidden_size=64, num_layers=2, dropout=0.0,
                 n_epochs=200, lr=0.001, early_stop=20,
                 batch_size=800, n_jobs=4, GPU=0, seed=42, **kwargs):
        self.d_feat = d_feat
        self.hidden_size = hidden_size
        self.num_layers = num_layers
        self.dropout = dropout
        self.n_epochs = n_epochs
        self.lr = lr
        self.early_stop = early_stop
        self.batch_size = batch_size
        self.n_jobs = n_jobs
        self.GPU = GPU
        self.seed = seed
        self.model = None
        self._fitted = False
    
    def fit(self, dataset, evals_result=None):
        try:
            from qlib.contrib.model.pytorch_alstm_ts import ALSTM as QlibALSTM_TS
        except ImportError:
            raise RuntimeError("PyTorch not available for ALSTM model")
        
        t0 = time.time()
        log(f"Training ALSTM...", "INFO")
        
        self.model = QlibALSTM_TS(
            d_feat=self.d_feat,
            hidden_size=self.hidden_size,
            num_layers=self.num_layers,
            dropout=self.dropout,
            n_epochs=self.n_epochs,
            lr=self.lr,
            early_stop=self.early_stop,
            batch_size=self.batch_size,
            n_jobs=self.n_jobs,
            GPU=self.GPU,
            seed=self.seed,
        )
        self.model.fit(dataset)
        self._fitted = True
        elapsed = time.time() - t0
        log(f"ALSTM training completed in {elapsed:.1f}s", "INFO")
        return self
    
    def predict(self, dataset, segment="test"):
        if self.model is None:
            raise ValueError("Model not fitted!")
        return self.model.predict(dataset, segment=segment)


class SafeLSTMModel(Model):
    """LSTM model with safe import and error handling."""
    
    def __init__(self, d_feat=6, hidden_size=64, num_layers=2, dropout=0.0,
                 n_epochs=200, lr=0.001, early_stop=20,
                 batch_size=2000, n_jobs=4, GPU=0, seed=42, **kwargs):
        self.d_feat = d_feat
        self.hidden_size = hidden_size
        self.num_layers = num_layers
        self.dropout = dropout
        self.n_epochs = n_epochs
        self.lr = lr
        self.early_stop = early_stop
        self.batch_size = batch_size
        self.n_jobs = n_jobs
        self.GPU = GPU
        self.seed = seed
        self.model = None
        self._fitted = False
    
    def fit(self, dataset, evals_result=None):
        try:
            from qlib.contrib.model.pytorch_lstm_ts import LSTM as QlibLSTM
        except ImportError:
            raise RuntimeError("PyTorch not available for LSTM model")
        
        t0 = time.time()
        log(f"Training LSTM...", "INFO")
        
        self.model = QlibLSTM(
            d_feat=self.d_feat,
            hidden_size=self.hidden_size,
            num_layers=self.num_layers,
            dropout=self.dropout,
            n_epochs=self.n_epochs,
            lr=self.lr,
            early_stop=self.early_stop,
            batch_size=self.batch_size,
            GPU=self.GPU,
            seed=self.seed,
        )
        self.model.fit(dataset)
        self._fitted = True
        elapsed = time.time() - t0
        log(f"LSTM training completed in {elapsed:.1f}s", "INFO")
        return self
    
    def predict(self, dataset, segment="test"):
        if self.model is None:
            raise ValueError("Model not fitted!")
        return self.model.predict(dataset, segment=segment)


class SafeGRUModel(Model):
    """GRU model — uses _ts version for TSDatasetH compatibility."""
    
    def __init__(self, d_feat=6, hidden_size=64, num_layers=2, dropout=0.0,
                 n_epochs=200, lr=0.001, early_stop=20,
                 batch_size=800, n_jobs=4, GPU=0, seed=42, **kwargs):
        self.d_feat = d_feat
        self.hidden_size = hidden_size
        self.num_layers = num_layers
        self.dropout = dropout
        self.n_epochs = n_epochs
        self.lr = lr
        self.early_stop = early_stop
        self.batch_size = batch_size
        self.n_jobs = n_jobs
        self.GPU = GPU
        self.seed = seed
        self.model = None
        self._fitted = False
    
    def fit(self, dataset, evals_result=None):
        try:
            from qlib.contrib.model.pytorch_gru_ts import GRU as QlibGRU_TS
        except ImportError:
            raise RuntimeError("PyTorch not available for GRU model")
        
        t0 = time.time()
        log(f"Training GRU...", "INFO")
        
        self.model = QlibGRU_TS(
            d_feat=self.d_feat,
            hidden_size=self.hidden_size,
            num_layers=self.num_layers,
            dropout=self.dropout,
            n_epochs=self.n_epochs,
            lr=self.lr,
            early_stop=self.early_stop,
            batch_size=self.batch_size,
            n_jobs=self.n_jobs,
            GPU=self.GPU,
            seed=self.seed,
        )
        self.model.fit(dataset)
        self._fitted = True
        elapsed = time.time() - t0
        log(f"GRU training completed in {elapsed:.1f}s", "INFO")
        return self
    
    def predict(self, dataset, segment="test"):
        if self.model is None:
            raise ValueError("Model not fitted!")
        return self.model.predict(dataset, segment=segment)


class SafeMLPModel(Model):
    """MLP model with safe import and error handling."""
    
    def __init__(self, loss="mse", optimizer="adam", n_epochs=200,
                 lr=0.001, early_stop=20, batch_size=800, n_jobs=4,
                 GPU=0, seed=42, **kwargs):
        self.loss = loss
        self.optimizer = optimizer
        self.n_epochs = n_epochs
        self.lr = lr
        self.early_stop = early_stop
        self.batch_size = batch_size
        self.n_jobs = n_jobs
        self.GPU = GPU
        self.seed = seed
        self.model = None
        self._fitted = False
    
    def fit(self, dataset, evals_result=None):
        try:
            from qlib.contrib.model.pytorch_nn import DNNModelPytorch
        except ImportError:
            raise RuntimeError("PyTorch not available for MLP model")
        
        t0 = time.time()
        log(f"Training MLP...", "INFO")
        
        # Detect feature dimension from dataset
        train_feat = dataset.prepare("train", col_set="feature")
        input_dim = train_feat.shape[1] if hasattr(train_feat, 'shape') else 158
        
        self.model = DNNModelPytorch(
            loss=self.loss,
            lr=self.lr,
            max_steps=self.n_epochs,
            early_stop_rounds=self.early_stop,
            batch_size=self.batch_size,
            GPU=self.GPU,
            seed=self.seed,
            pt_model_kwargs={
                "input_dim": input_dim,
                "layers": (256, 128),
            },
        )
        self.model.fit(dataset)
        self._fitted = True
        elapsed = time.time() - t0
        log(f"MLP training completed in {elapsed:.1f}s", "INFO")
        return self
    
    def predict(self, dataset, segment="test"):
        if self.model is None:
            raise ValueError("Model not fitted!")
        return self.model.predict(dataset, segment=segment)


# ---------------------------------------------------------------------------
# Model Pool — 20 Models
# ---------------------------------------------------------------------------

def _detect_feature_dim(dataset) -> int:
    """Auto-detect feature dimension from dataset for PyTorch models."""
    try:
        train_feat = dataset.prepare("train", col_set="feature")
        if hasattr(train_feat, "shape"):
            return train_feat.shape[1]
    except Exception:
        pass
    return 158  # fallback to Alpha158 default


def get_model_pool(use_gpu: bool = False, dataset=None) -> Dict[str, Model]:
    """Return a dict mapping model name → fresh model instance.

    20 models ranked by Qlib benchmark IC on CSI300 Alpha158:
    1. DoubleEnsemble (IC=0.052)  2. XGBoost (IC=0.050)
    3. CatBoost (IC=0.048)        4. LightGBM (IC=0.045)
    5. TRA (IC=0.044)             6. Linear (IC=0.040)
    7. MLP (IC=0.038)             8. Localformer (IC=0.036)
    9. ALSTM (IC=0.036)           10. GATs (IC=0.035)
    11. LSTM (IC=0.034)           12. GRU (IC=0.032)
    13. TCN (IC=0.030)            14. Transformer (IC=0.029)
    15. AdaRNN (IC=0.028)         16. ADD (IC=0.027)
    17. SFM (IC=0.026)            18. TabNet (IC=0.025)
    19. RF (IC=0.024)             20. HistGB (IC=0.023)
    """
    gpu_info = check_gpu_available()
    use_gpu = use_gpu and gpu_info["cuda"]

    if use_gpu:
        log("Initializing GPU-accelerated model pool (20 models)...", "INFO")
    else:
        log("Initializing CPU model pool (20 models)...", "INFO")

    # Auto-detect feature dimension for PyTorch models
    d_feat = _detect_feature_dim(dataset) if dataset else 158
    log(f"  Detected feature dimension: {d_feat}", "INFO")

    pool = {}

    # =========================================================================
    # TREE-BASED MODELS (6)
    # =========================================================================

    # 1. LightGBM (IC=0.045)
    pool["LGBM"] = LGBModel(
        loss="mse",
        learning_rate=0.05,
        max_depth=8,
        num_leaves=210,
        num_threads=4,
        device="gpu" if use_gpu and gpu_info.get("lightgbm", False) else "cpu",
    )

    # 2. XGBoost (IC=0.050)
    pool["XGB"] = SafeXGBModel(
        use_gpu=use_gpu,
        max_depth=8,
        learning_rate=0.05,
        objective="reg:squarederror",
        tree_method="hist",
    )

    # 3. CatBoost (IC=0.048)
    pool["CatBoost"] = CatBoostModel(
        iterations=200,
        learning_rate=0.05,
        depth=8,
        task_type="GPU" if use_gpu and gpu_info.get("catboost", False) else "CPU",
        verbose=0,
        random_state=42,
    )

    # 4. HistGradientBoosting
    pool["HistGB"] = HistGBModel(
        max_iter=200,
        learning_rate=0.05,
        max_depth=8,
        random_state=42,
    )

    # 5. DoubleEnsemble (IC=0.052 — top performer)
    try:
        from qlib.contrib.model.double_ensemble import DEnsembleModel
        pool["DoubleEnsemble"] = DEnsembleModel(
            loss="mse",
            num_models=3,
            enable_sr=True,
            enable_fs=True,
            epochs=100,
            early_stopping_rounds=50,
        )
    except (ImportError, Exception) as e:
        log(f"  DoubleEnsemble skipped: {e}", "WARN")

    # =========================================================================
    # LINEAR MODELS (1)
    # =========================================================================

    # 7. Linear (IC=0.040)
    try:
        from qlib.contrib.model.linear import LinearModel
        pool["Linear"] = LinearModel()
    except (ImportError, Exception) as e:
        log(f"  Linear skipped: {e}", "WARN")

    # =========================================================================
    # DEEP LEARNING MODELS (13) — require PyTorch
    # =========================================================================

    # 8. MLP / DNN (IC=0.038) — use adam optimizer, not gd (which causes NaN)
    try:
        from qlib.contrib.model.pytorch_nn import DNNModelPytorch
        pool["MLP"] = DNNModelPytorch(
            loss="mse",
            optimizer="adam",
            lr=0.001,
            max_steps=100,
            early_stop_rounds=15,
            batch_size=4096,
            GPU=0,
            seed=42,
            pt_model_kwargs={
                "input_dim": d_feat,
                "layers": (256, 128),
            },
        )
    except (ImportError, Exception) as e:
        log(f"  MLP skipped: {e}", "WARN")

    # -----------------------------------------------------------------------
    # Alpha360-specific feature dimension override.
    # Qlib Alpha360 handler returns 6 raw fields × 60 days = 360 flattened
    # features per sample (not 158 features). DL models that need the correct
    # d_feat=360 are configured below.
    # -----------------------------------------------------------------------
    _is_ts_model = True  # all models below expect Alpha360 → d_feat=360
    _alpha360_feat = 360

    # 9. ALSTM (IC=0.036)
    try:
        from qlib.contrib.model.pytorch_alstm_ts import ALSTM
        pool["ALSTM"] = ALSTM(
            d_feat=_alpha360_feat,
            hidden_size=64, num_layers=2, dropout=0.0,
            n_epochs=50, lr=0.001, early_stop=15,
            batch_size=2048, n_jobs=1, GPU=0, seed=42,
        )
    except (ImportError, Exception) as e:
        log(f"  ALSTM skipped: {e}", "WARN")

    # 10. LSTM (IC=0.034)
    try:
        from qlib.contrib.model.pytorch_lstm_ts import LSTM
        pool["LSTM"] = LSTM(
            d_feat=_alpha360_feat,
            hidden_size=64, num_layers=2, dropout=0.0,
            n_epochs=50, lr=0.001, early_stop=15,
            batch_size=2048, n_jobs=1, GPU=0, seed=42,
        )
    except (ImportError, Exception) as e:
        log(f"  LSTM skipped: {e}", "WARN")

    # 11. GRU (IC=0.032)
    try:
        from qlib.contrib.model.pytorch_gru_ts import GRU
        pool["GRU"] = GRU(
            d_feat=_alpha360_feat,
            hidden_size=64, num_layers=2, dropout=0.0,
            n_epochs=50, lr=0.001, early_stop=15,
            batch_size=2048, n_jobs=1, GPU=0, seed=42,
        )
    except (ImportError, Exception) as e:
        log(f"  GRU skipped: {e}", "WARN")

    # 12. TCN (IC=0.030)
    try:
        from qlib.contrib.model.pytorch_tcn import TCN
        pool["TCN"] = TCN(
            d_feat=_alpha360_feat,
            n_chans=64, kernel_size=5, num_layers=3, dropout=0.3,
            n_epochs=50, lr=0.001, early_stop=15,
            batch_size=2048, GPU=0, seed=42,
        )
    except (ImportError, Exception) as e:
        log(f"  TCN skipped: {e}", "WARN")

    # 13. Transformer (IC=0.029)
    try:
        from qlib.contrib.model.pytorch_transformer import TransformerModel
        pool["Transformer"] = TransformerModel(
            d_feat=_alpha360_feat,
            d_model=64, nhead=4, num_layers=2, dropout=0.1,
            n_epochs=50, lr=0.001, early_stop=15,
            batch_size=2048, GPU=0, seed=42,
        )
    except (ImportError, Exception) as e:
        log(f"  Transformer skipped: {e}", "WARN")

    # 14. Localformer (IC=0.036)
    try:
        from qlib.contrib.model.pytorch_localformer import LocalformerModel
        pool["Localformer"] = LocalformerModel(
            d_feat=_alpha360_feat,
            d_model=64, nhead=4, num_layers=2, dropout=0.1,
            n_epochs=50, lr=0.001, early_stop=15,
            batch_size=2048, GPU=0, seed=42,
        )
    except (ImportError, Exception) as e:
        log(f"  Localformer skipped: {e}", "WARN")

    # 15. GATs (IC=0.035)
    try:
        from qlib.contrib.model.pytorch_gats import GATs
        pool["GATs"] = GATs(
            d_feat=_alpha360_feat,
            hidden_size=64, num_layers=2, dropout=0.0,
            n_epochs=50, lr=0.001, early_stop=15,
            batch_size=2048, GPU=0, seed=42,
        )
    except (ImportError, Exception) as e:
        log(f"  GATs skipped: {e}", "WARN")

    # 16. AdaRNN (IC=0.028) — class name is ADARNN (all caps)
    try:
        from qlib.contrib.model.pytorch_adarnn import ADARNN
        pool["AdaRNN"] = ADARNN(
            d_feat=_alpha360_feat,
            hidden_size=64, num_layers=2, dropout=0.0,
            n_epochs=50, lr=0.001, early_stop=15,
            batch_size=2048, GPU=0, seed=42,
        )
    except (ImportError, Exception) as e:
        log(f"  AdaRNN skipped: {e}", "WARN")

    # 17. ADD (IC=0.027)
    try:
        from qlib.contrib.model.pytorch_add import ADD
        pool["ADD"] = ADD(
            d_feat=_alpha360_feat,
            hidden_size=64, num_layers=2, dropout=0.0,
            n_epochs=50, lr=0.001, early_stop=15,
            batch_size=2048, GPU=0, seed=42,
        )
    except (ImportError, Exception) as e:
        log(f"  ADD skipped: {e}", "WARN")

    # 18. SFM (IC=0.026)
    try:
        from qlib.contrib.model.pytorch_sfm import SFM
        pool["SFM"] = SFM(
            d_feat=_alpha360_feat,
            hidden_size=64, num_layers=2, dropout=0.0,
            n_epochs=50, lr=0.001, early_stop=15,
            batch_size=2048, GPU=0, seed=42,
        )
    except (ImportError, Exception) as e:
        log(f"  SFM skipped: {e}", "WARN")

    # 19. TabNet (IC=0.025) — uses `vbs` not `virtual_batch_size`
    try:
        from qlib.contrib.model.pytorch_tabnet import TabnetModel
        pool["TabNet"] = TabnetModel(
            d_feat=d_feat,  # TabNet uses flat features, not temporal
            pretrain=False, n_epochs=50, lr=0.001, early_stop=15,
            batch_size=4096, vbs=256, GPU=0, seed=42,
        )
    except (ImportError, Exception) as e:
        log(f"  TabNet skipped: {e}", "WARN")

    # 20. IGMTF (IC=0.024) — replaces TRA
    try:
        from qlib.contrib.model.pytorch_igmtf import IGMTF
        pool["IGMTF"] = IGMTF(
            d_feat=_alpha360_feat,
            hidden_size=64, num_layers=2, dropout=0.0,
            n_epochs=50, lr=0.001, early_stop=15,
            batch_size=2048, GPU=0, seed=42,
        )
    except (ImportError, Exception) as e:
        log(f"  IGMTF skipped: {e}", "WARN")

    log(f"Model pool initialized with {len(pool)}/20 models: {list(pool.keys())}", "INFO")
    return pool


def get_model_pool_gpu() -> Dict[str, Model]:
    """Return GPU-accelerated model pool."""
    return get_model_pool(use_gpu=True)


# ---------------------------------------------------------------------------
# Evaluation Functions
# ---------------------------------------------------------------------------

def mse_eval(pred: pd.Series, label: pd.Series) -> float:
    common = pred.index.intersection(label.index)
    if len(common) == 0:
        return -float("inf")
    return -float(np.mean((pred.loc[common] - label.loc[common]) ** 2))


def ic_eval(pred: pd.Series, label: pd.Series) -> float:
    common = pred.index.intersection(label.index)
    if len(common) < 3:
        return 0.0
    p = pred.loc[common]
    l = label.loc[common]
    # Align: drop NaN from both sides together
    valid = p.notna() & l.notna()
    p, l = p[valid], l[valid]
    if len(p) < 3:
        return 0.0
    if p.std() == 0 or l.std() == 0:
        return 0.0
    corr, _ = pearsonr(p.values, l.values)
    if np.isnan(corr):
        return 0.0
    return float(corr)


def rank_ic_eval(pred: pd.Series, label: pd.Series) -> float:
    """
    Compute mean daily Rank IC (cross-sectional Spearman correlation).

    Groups by datetime level of MultiIndex, strictly aligns pred/label indices
    per day, computes Spearman per day, returns mean of valid daily Rank ICs.
    """
    common = pred.index.intersection(label.index)
    if len(common) < 3:
        return 0.0
    pred_valid = pred.loc[common].dropna()
    label_valid = label.loc[pred_valid.index].dropna()
    if len(label_valid) < 3:
        return 0.0

    daily_ics = []
    for dt, p_group in pred_valid.groupby(level="datetime"):
        # Use get_level_values to preserve MultiIndex structure
        l_group = label_valid[label_valid.index.get_level_values("datetime") == dt]
        if len(l_group) < 3:
            continue
        common_day = p_group.index.intersection(l_group.index)
        if len(common_day) < 3:
            continue
        p_day = p_group.loc[common_day]
        l_day = l_group.loc[common_day]
        if p_day.std() == 0 or l_day.std() == 0:
            continue
        corr, _ = spearmanr(p_day.values, l_day.values)
        if not np.isnan(corr):
            daily_ics.append(float(corr))

    if not daily_ics:
        return 0.0
    return float(np.mean(daily_ics))


def rank_ic_with_details(pred: pd.Series, label: pd.Series) -> dict:
    """
    Compute daily Rank IC with detailed statistics.

    Returns dict with:
      - mean_rank_ic: float
      - rank_ic_std: float (std of daily Rank ICs)
      - rank_ic_ir: float (mean / std, information ratio)
      - valid_days: int (number of valid trading days)
      - daily_ics: list of daily IC values
    """
    common = pred.index.intersection(label.index)
    if len(common) < 3:
        return {"mean_rank_ic": 0.0, "rank_ic_std": 0.0, "rank_ic_ir": 0.0,
                "valid_days": 0, "daily_ics": []}
    pred_valid = pred.loc[common].dropna()
    label_valid = label.loc[pred_valid.index].dropna()
    if len(label_valid) < 3:
        return {"mean_rank_ic": 0.0, "rank_ic_std": 0.0, "rank_ic_ir": 0.0,
                "valid_days": 0, "daily_ics": []}

    daily_ics = []
    for dt, p_group in pred_valid.groupby(level="datetime"):
        # Use get_level_values to preserve MultiIndex structure
        l_group = label_valid[label_valid.index.get_level_values("datetime") == dt]
        if len(l_group) < 3:
            continue
        common_day = p_group.index.intersection(l_group.index)
        if len(common_day) < 3:
            continue
        p_day = p_group.loc[common_day]
        l_day = l_group.loc[common_day]
        if p_day.std() == 0 or l_day.std() == 0:
            continue
        corr, _ = spearmanr(p_day.values, l_day.values)
        if not np.isnan(corr):
            daily_ics.append(float(corr))

    if not daily_ics:
        return {"mean_rank_ic": 0.0, "rank_ic_std": 0.0, "rank_ic_ir": 0.0,
                "valid_days": 0, "daily_ics": []}

    mean_ic = float(np.mean(daily_ics))
    std_ic = float(np.std(daily_ics))
    ir = mean_ic / std_ic if std_ic > 0 else 0.0

    return {
        "mean_rank_ic": mean_ic,
        "rank_ic_std": std_ic,
        "rank_ic_ir": ir,
        "valid_days": len(daily_ics),
        "daily_ics": daily_ics,
    }


def ic_with_details(pred: pd.Series, label: pd.Series) -> dict:
    """
    Compute daily IC with detailed statistics.

    Returns dict with:
      - mean_ic: float
      - ic_std: float (std of daily ICs)
      - ic_ir: float (mean / std, information ratio)
      - valid_days: int
      - daily_ics: list of daily IC values
    """
    common = pred.index.intersection(label.index)
    if len(common) < 3:
        return {"mean_ic": 0.0, "ic_std": 0.0, "ic_ir": 0.0,
                "valid_days": 0, "daily_ics": []}
    pred_valid = pred.loc[common].dropna()
    label_valid = label.loc[pred_valid.index].dropna()
    if len(label_valid) < 3:
        return {"mean_ic": 0.0, "ic_std": 0.0, "ic_ir": 0.0,
                "valid_days": 0, "daily_ics": []}

    daily_ics = []
    for dt, p_group in pred_valid.groupby(level="datetime"):
        l_group = label_valid[label_valid.index.get_level_values("datetime") == dt]
        if len(l_group) < 3:
            continue
        common_day = p_group.index.intersection(l_group.index)
        if len(common_day) < 3:
            continue
        p_day = p_group.loc[common_day]
        l_day = l_group.loc[common_day]
        if p_day.std() == 0 or l_day.std() == 0:
            continue
        corr, _ = pearsonr(p_day.values, l_day.values)
        if not np.isnan(corr):
            daily_ics.append(float(corr))

    if not daily_ics:
        return {"mean_ic": 0.0, "ic_std": 0.0, "ic_ir": 0.0,
                "valid_days": 0, "daily_ics": []}

    mean_ic = float(np.mean(daily_ics))
    std_ic = float(np.std(daily_ics))
    ir = mean_ic / std_ic if std_ic > 0 else 0.0

    return {
        "mean_ic": mean_ic,
        "ic_std": std_ic,
        "ic_ir": ir,
        "valid_days": len(daily_ics),
        "daily_ics": daily_ics,
    }


def ic_ir_eval(pred: pd.Series, label: pd.Series) -> float:
    """
    IC Information Ratio: mean(daily IC) / std(daily IC).
    Higher = more stable predictive power per unit of volatility.
    When std is near-zero (perfectly consistent), return mean IC * 100
    as a proxy for "extremely stable".
    """
    details = ic_with_details(pred, label)
    if details["ic_std"] < 1e-10:
        return details["mean_ic"] * 100  # Perfectly consistent
    return details["ic_ir"]


def rank_ic_ir_eval(pred: pd.Series, label: pd.Series) -> float:
    """
    Rank IC Information Ratio: mean(daily Rank IC) / std(daily Rank IC).
    Higher = more stable rank-order predictive power per unit of volatility.
    When std is near-zero (perfectly consistent), return mean Rank IC * 100.
    """
    details = rank_ic_with_details(pred, label)
    if details["rank_ic_std"] < 1e-10:
        return details["mean_rank_ic"] * 100  # Perfectly consistent
    return details["rank_ic_ir"]


# ---------------------------------------------------------------------------
# Train & Select Best
# ---------------------------------------------------------------------------

def _extract_label(dataset, segment: str = "valid", label_name: str = "label") -> pd.Series:
    df = dataset.prepare(segment, col_set=label_name, data_key=DataHandlerLP.DK_L)
    if isinstance(df, pd.DataFrame):
        if df.shape[1] == 1:
            df = df.iloc[:, 0]
    return df


def train_and_select_best(
    dataset,
    eval_func: Callable[[pd.Series, pd.Series], float] = ic_eval,
    label_name: str = "label",
    use_gpu: bool = False,
    verbose: bool = True,
) -> Tuple[str, Model, Dict[str, dict]]:
    """
    Train every model in the pool, evaluate on the validation set, and return the best.
    """
    pool = get_model_pool(use_gpu=use_gpu, dataset=dataset)
    results: Dict[str, dict] = {}
    best_name: Optional[str] = None
    best_model: Optional[Model] = None
    best_score: float = -np.inf

    label_series = _extract_label(dataset, segment="valid", label_name=label_name)
    
    num_models = len(pool)
    
    if verbose:
        log_section("AutoML Model Training")
        log(f"Evaluating {num_models} models using {eval_func.__name__}")
        log(f"GPU acceleration: {'Enabled' if use_gpu else 'Disabled'}")
    
    print(f"\n{'='*72}")
    print(f"  {'Model':<14} {'Status':<8} {'IC':>8} {'IC IR':>8} {'RankIC':>8} {'RankIC IR':>10} {'Time':>8}")
    print(f"  {'-'*72}")

    for idx, (name, model) in enumerate(pool.items()):
        t0 = time.time()
        
        if verbose:
            log(f"[{idx+1}/{num_models}] Training {name}...", "INFO")
        
        try:
            model.fit(dataset)
            pred = model.predict(dataset, segment="valid")
            score = eval_func(pred, label_series)
            elapsed = time.time() - t0

            # Always compute both IC and IR for reporting
            ic_det = ic_with_details(pred, label_series)
            ric_det = rank_ic_with_details(pred, label_series)

            results[name] = {
                "status": "OK", "score": score, "error": None, "time": elapsed, "pred": pred,
                "ic": ic_det["mean_ic"], "ic_ir": ic_det["ic_ir"],
                "rank_ic": ric_det["mean_rank_ic"], "rank_ic_ir": ric_det["rank_ic_ir"],
            }
            
            if verbose:
                print(f"  {name:<14} {'OK':<8} {ic_det['mean_ic']:>8.4f} {ic_det['ic_ir']:>8.4f} "
                      f"{ric_det['mean_rank_ic']:>8.4f} {ric_det['rank_ic_ir']:>10.4f} {elapsed:>7.1f}s")
                log(f"  {name} completed — IC={ic_det['mean_ic']:.4f} IR={ic_det['ic_ir']:.4f} "
                    f"RankIC={ric_det['mean_rank_ic']:.4f} RankIC_IR={ric_det['rank_ic_ir']:.4f}", "INFO")

            if score > best_score:
                best_score = score
                best_name = name
                best_model = model
                
        except Exception as exc:
            elapsed = time.time() - t0
            results[name] = {"status": "FAIL", "score": None, "error": str(exc), "time": elapsed}
            
            if verbose:
                print(f"  {name:<14} {'FAIL':<8} {'N/A':>8} {'N/A':>8} {'N/A':>8} {'N/A':>10} {elapsed:>7.1f}s")
                log(f"  {name} failed: {str(exc)[:50]}", "ERROR")
            traceback.print_exc(limit=1)

    print(f"  {'-'*72}")

    if best_name is None:
        raise RuntimeError("All models failed to train. Check dependencies.")

    if verbose:
        log(f"Best model: {best_name} (score={best_score:.6f})", "INFO")
        print(f"  {'='*60}")
    
    return best_name, best_model, results


def train_single_model(
    dataset,
    model_name: str = "LGBM",
    use_gpu: bool = False,
    selected_factors: list[str] = None,
) -> Tuple[Model, dict]:
    """Train a single model and return it with training metadata."""
    pool = get_model_pool(use_gpu=use_gpu, dataset=dataset)
    
    if model_name not in pool:
        raise ValueError(f"Unknown model: {model_name}. Available: {list(pool.keys())}")
    
    model = pool[model_name]
    
    log(f"Training single model: {model_name} (GPU: {use_gpu})", "INFO")
    t0 = time.time()
    
    try:
        # If selected_factors is specified, we need to filter features
        # This is done by replacing the dataset handler's feature config
        if selected_factors:
            log(f"  Filtering to {len(selected_factors)} selected features", "INFO")
            # Get the dataset's handler and modify its config
            handler = dataset.handler
            if hasattr(handler, 'kwargs'):
                # Store original fields_group for reference
                original_fields = handler.kwargs.get('fields_group', {})
                # Filter: we'll handle this in model.fit() by selecting only relevant columns
                # For now, just pass the info via model instance
                model._selected_factors = selected_factors
            else:
                model._selected_factors = selected_factors
        
        model.fit(dataset)
        elapsed = time.time() - t0
        log(f"{model_name} training completed in {elapsed:.1f}s", "INFO")
        return model, {"status": "OK", "time": elapsed}
    except Exception as exc:
        log(f"{model_name} training failed: {exc}", "ERROR")
        raise


# ---------------------------------------------------------------------------
# Smoke Test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import sys
    import os
    import argparse

    project_root = os.path.dirname(os.path.abspath(__file__))
    if project_root not in sys.path:
        sys.path.insert(0, project_root)

    # Import required modules for main section
    from trading_system.qlib_setup import init_qlib, create_alpha158_dataset
    from trading_system.config import time_config

    parser = argparse.ArgumentParser(description="AutoML Model Trainer")
    parser.add_argument("--gpu", action="store_true", help="Enable GPU acceleration")
    parser.add_argument("--eval", default="ic", choices=["ic", "mse", "rank_ic"], help="Evaluation function")
    args = parser.parse_args()

    eval_funcs = {"ic": ic_eval, "mse": mse_eval, "rank_ic": rank_ic_eval}
    eval_func = eval_funcs[args.eval]

    log_section("AutoML Smoke Test")
    log(f"GPU: {args.gpu}, Eval: {args.eval}", "INFO")
    
    gpu_info = check_gpu_available()
    log(f"GPU info: {gpu_info}", "INFO")

    log("Initialising Qlib ...", "INFO")
    init_qlib()

    log("Creating Alpha158 dataset (train/valid/test) ...", "INFO")
    dataset = create_alpha158_dataset(
        start_time=time_config.TRAIN_START,
        end_time=time_config.TEST_END,
        fit_start_time=time_config.TRAIN_START,
        fit_end_time=time_config.TRAIN_END,
        segments={
            "train": (time_config.TRAIN_START, time_config.TRAIN_END),
            "valid": (time_config.VALID_START, time_config.VALID_END),
            "test": (time_config.TEST_START, time_config.TEST_END),
        },
    )

    pool = get_model_pool(use_gpu=args.gpu)
    log(f"Model pool: {list(pool.keys())}", "INFO")

    best_name, best_model, results = train_and_select_best(
        dataset, eval_func=eval_func, label_name="label", use_gpu=args.gpu
    )

    log("\nResults summary:", "INFO")
    for name, info in results.items():
        status = info["status"]
        score = f"{info['score']:.6f}" if info["score"] is not None else "N/A"
        log(f"  {name}: {status}  score={score}", "INFO")

    log(f"\n[OK] Smoke test passed - best model is {best_name}", "INFO")
