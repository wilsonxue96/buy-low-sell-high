"""
Model Store

Central cache for model training results.
- Saves training runs (scores, configs, timing) to model_store/
- Loads previous results for experiment comparison
- Lists all model runs

Directory structure:
    model_store/
    ├── latest/
    ├── run_20260405_103022/
    │   ├── results.csv         # per-model IC/IR/RankIC/IR/score/time
    │   ├── metadata.json       # task config, model pool, data range
    │   ├── best_model.pkl      # symlink/copy of best model
    │   └── factor_source.txt   # which factor set was used (latest or custom list)
    └── ...
"""

import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd

from .common import MODEL_STORE, ensure_dirs

MODEL_STORE.mkdir(exist_ok=True)
LATEST_LINK = MODEL_STORE / "latest"


def _new_run_dir() -> Path:
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    d = MODEL_STORE / f"run_{ts}"
    d.mkdir(exist_ok=True)
    return d


def save_model_run(
    results_df: pd.DataFrame,
    *,
    metadata: dict = None,
    best_model_path: str = None,
    factor_source: str = None,
) -> Path:
    """
    Save a model training run.

    Args:
        results_df: Per-model results (model_name, IC, RankIC, IR, score, time)
        metadata: Run config dict
        best_model_path: Path to the best model pickle (optional copy)
        factor_source: Description of factor set used

    Returns:
        Path to the run directory.
    """
    run_dir = _new_run_dir()

    results_df.to_csv(run_dir / "results.csv", index=False, float_format="%.6f")

    meta = metadata or {}
    meta.setdefault("created_at", datetime.now().isoformat())
    meta.setdefault("n_models", len(results_df))
    (run_dir / "metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    if factor_source:
        (run_dir / "factor_source.txt").write_text(factor_source, encoding="utf-8")

    if best_model_path and os.path.exists(best_model_path):
        dest = run_dir / "best_model.pkl"
        shutil.copy2(best_model_path, str(dest))

    # Update latest
    if LATEST_LINK.exists():
        shutil.rmtree(LATEST_LINK, ignore_errors=True)
    shutil.copytree(str(run_dir), str(LATEST_LINK))

    return run_dir


def load_latest() -> dict:
    """Load the latest model training run."""
    if not LATEST_LINK.exists():
        runs = sorted(MODEL_STORE.glob("run_*"))
        if not runs:
            raise FileNotFoundError("No model runs found in model_store/")
        return load_run(runs[-1])
    return load_run(LATEST_LINK)


def load_run(run_dir: Path) -> dict:
    """Load a specific model training run."""
    run_dir = Path(run_dir)
    results = pd.read_csv(run_dir / "results.csv")
    metadata = json.loads((run_dir / "metadata.json").read_text(encoding="utf-8")) if (run_dir / "metadata.json").exists() else {}
    factor_source = ""
    fs_path = run_dir / "factor_source.txt"
    if fs_path.exists():
        factor_source = fs_path.read_text(encoding="utf-8").strip()

    return {
        "results": results,
        "metadata": metadata,
        "factor_source": factor_source,
        "run_dir": str(run_dir),
    }


def list_runs() -> list[dict]:
    """List all model training runs, newest first."""
    runs = sorted(MODEL_STORE.glob("run_*"), reverse=True)
    result = []
    for r in runs:
        meta_path = r / "metadata.json"
        if not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        is_latest = (r == LATEST_LINK) if LATEST_LINK.exists() else False
        result.append({
            "dir": str(r),
            "name": r.name,
            "is_latest": is_latest,
            "created_at": meta.get("created_at", "unknown"),
            "n_models": meta.get("n_models", "?"),
            "market": meta.get("market", "?"),
            "eval_metric": meta.get("eval_metric", "?"),
        })
    return result
