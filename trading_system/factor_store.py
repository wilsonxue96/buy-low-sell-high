"""
Factor Store

Central cache for factor evaluation results.
- Saves factor metrics, selected factor lists, metadata after evaluation
- Loads cached results for downstream training (no re-computation)
- Lists all available factor runs for experiment comparison

Directory structure:
    factor_store/
    ├── latest/                  # symlink or copy of most recent run
    ├── run_20260405_103022/     # timestamped run
    │   ├── metrics.csv          # per-factor IC/RankIC/IR metrics
    │   ├── metadata.json        # parameters, timestamp, data range
    │   ├── selected.csv         # selected factors after screening
    │   ├── dropped.csv          # dropped factors
    │   └── factor_list.txt      # simple list of factor names
    └── ...
"""

import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd

from .common import FACTOR_STORE, ensure_dirs


FACTOR_STORE.mkdir(exist_ok=True)
LATEST_LINK = FACTOR_STORE / "latest"


def _new_run_dir() -> Path:
    """Create a new timestamped run directory."""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    d = FACTOR_STORE / f"run_{ts}"
    d.mkdir(exist_ok=True)
    return d


def save_factor_run(
    metrics_df: pd.DataFrame,
    *,
    selected_df: pd.DataFrame = None,
    dropped_df: pd.DataFrame = None,
    metadata: dict = None,
    factor_list: list[str] = None,
) -> Path:
    """
    Save a full factor evaluation run to factor_store/.

    Args:
        metrics_df: Full per-factor metrics DataFrame
        selected_df: Factors that passed screening (optional)
        dropped_df: Factors that failed screening (optional)
        metadata: Run metadata dict (market, label_days, etc.)
        factor_list: Plain list of factor names included in the run.
                     Defaults to metrics_df["factor_name"].

    Returns:
        Path to the run directory.
    """
    run_dir = _new_run_dir()

    # Always save metrics
    metrics_df.to_csv(run_dir / "metrics.csv", index=False, float_format="%.6f")

    # Selected / dropped
    if selected_df is not None:
        selected_df.to_csv(run_dir / "selected.csv", index=False, float_format="%.6f")
    if dropped_df is not None:
        dropped_df.to_csv(run_dir / "dropped.csv", index=False, float_format="%.6f")

    # Factor list
    if factor_list is None:
        factor_list = metrics_df["factor_name"].tolist()
    (run_dir / "factor_list.txt").write_text("\n".join(factor_list) + "\n", encoding="utf-8")

    # Metadata
    meta = metadata or {}
    meta.setdefault("created_at", datetime.now().isoformat())
    meta.setdefault("n_factors", len(factor_list))
    meta.setdefault("n_samples", len(metrics_df))
    (run_dir / "metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    # Update "latest" link
    _update_latest(run_dir)

    return run_dir


def _update_latest(run_dir: Path):
    """Point 'latest' to the most recent run (copy-based, Windows-friendly)."""
    if LATEST_LINK.exists():
        shutil.rmtree(LATEST_LINK, ignore_errors=True)
    shutil.copytree(str(run_dir), str(LATEST_LINK))


def load_latest() -> dict:
    """
    Load the latest factor evaluation run.

    Returns:
        dict with keys: metrics, selected, dropped, metadata, factor_list, run_dir
    """
    if not LATEST_LINK.exists():
        # Try to find any run
        runs = sorted(FACTOR_STORE.glob("run_*"))
        if not runs:
            raise FileNotFoundError("No factor runs found in factor_store/")
        return load_run(runs[-1])
    return load_run(LATEST_LINK)


def load_run(run_dir: Path) -> dict:
    """Load a specific factor evaluation run."""
    run_dir = Path(run_dir)

    metrics = pd.read_csv(run_dir / "metrics.csv")

    selected = None
    sel_path = run_dir / "selected.csv"
    if sel_path.exists():
        selected = pd.read_csv(sel_path)

    dropped = None
    drop_path = run_dir / "dropped.csv"
    if drop_path.exists():
        dropped = pd.read_csv(drop_path)

    metadata = json.loads((run_dir / "metadata.json").read_text(encoding="utf-8")) if (run_dir / "metadata.json").exists() else {}
    factor_list = (run_dir / "factor_list.txt").read_text(encoding="utf-8").strip().split("\n") if (run_dir / "factor_list.txt").exists() else []

    return {
        "metrics": metrics,
        "selected": selected,
        "dropped": dropped,
        "metadata": metadata,
        "factor_list": factor_list,
        "run_dir": str(run_dir),
    }


def list_runs() -> list[dict]:
    """List all factor evaluation runs, newest first."""
    runs = sorted(FACTOR_STORE.glob("run_*"), reverse=True)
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
            "n_factors": meta.get("n_factors", "?"),
            "market": meta.get("market", "?"),
        })
    return result


def get_factor_names_from_latest() -> list[str]:
    """Convenience: get factor names from latest run for downstream training."""
    data = load_latest()
    return data["factor_list"]


def get_metrics_from_latest() -> pd.DataFrame:
    """Convenience: get full metrics from latest run."""
    data = load_latest()
    return data["metrics"]
