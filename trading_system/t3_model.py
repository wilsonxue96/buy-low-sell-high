"""Frozen T3 factor and LightGBM interfaces for operational scoring."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np
import pandas as pd

from trading_system.experiments.lgbm_factor_effectiveness import normalize_features


FROZEN_RUN = Path("experiment_store/training_window_concept_drift_v3_20260822_124946")
SEEDS = (17, 42, 2026)


def _file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def train_frozen_model(source: Path, output: Path, *, n_jobs: int = 4) -> Dict[str, Any]:
    """Fit a deployable model from the approved factor matrix and mature labels.

    The historical walk-forward predictions are immutable. This is a new
    final-fit artifact, so the old backtest metrics do not describe its returns.
    """
    import lightgbm as lgb

    matrix_path = source / "frozen_factor_matrix.pkl"
    labels_path = source / "frozen_labels.pkl"
    x = normalize_features(pd.read_pickle(matrix_path))
    y = pd.read_pickle(labels_path).reindex(x.index)
    valid = y.notna() & np.isfinite(y)
    x = x.loc[valid]
    y = y.loc[valid].astype(float)
    if x.empty or len(x.columns) < 100 or x.index.get_level_values("date").max() >= pd.Timestamp.today().normalize():
        raise ValueError("frozen matrix or label cutoff is invalid")
    counts = pd.Series(1, index=x.index).groupby(level="date").transform("sum")
    weights = (1.0 / counts).to_numpy(dtype=float)
    config = json.loads((source / "resolved_config.json").read_text(encoding="utf-8"))
    params = dict(config["lightgbm_params"])
    params["n_jobs"] = n_jobs
    selected = pd.read_csv(source / "best_iterations.csv")
    selected = selected[selected["window"] == "W0_EXPANDING"]
    latest_fold = selected["fold"].max()
    iterations = {int(row.seed): int(row.best_iteration) for row in
                  selected[selected["fold"] == latest_fold].itertuples()}
    if set(iterations) != set(SEEDS):
        raise ValueError("frozen W0 best-iteration table is incomplete")
    output.mkdir(parents=True, exist_ok=True)
    models = []
    for seed in SEEDS:
        model = lgb.LGBMRegressor(**{**params, "n_estimators": iterations[seed]},
                                  random_state=seed, feature_fraction_seed=seed,
                                  bagging_seed=seed, data_random_seed=seed)
        model.fit(x, y, sample_weight=weights)
        filename = f"seed_{seed}.txt"
        model.booster_.save_model(str(output / filename))
        models.append(filename)
    metadata = {
        "strategy": "T3_C1_BREACH_ONLY_CONCENTRATION_GUARD",
        "factor_library": "Alpha158 + AMIHUD20 + IVOL20",
        "model": "LightGBM Regression W0 expanding final fit",
        "source": str(source), "feature_columns": list(x.columns),
        "training_end": str(x.index.get_level_values("date").max().date()),
        "training_rows": len(x), "seeds": list(SEEDS), "models": models,
        "model_hashes": {filename: _file_hash(output / filename) for filename in models},
        "best_iteration_source_fold": int(latest_fold),
        "selected_iterations": iterations,
        "source_hashes": {"matrix": _file_hash(matrix_path), "labels": _file_hash(labels_path)},
        "lightgbm_params": params,
    }
    (output / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata


def build_live_features(date: str, benchmark_csv: Path,
                        *, raw_csv_dir: Optional[Path] = None) -> pd.DataFrame:
    """Rebuild the exact factor family from updated Qlib and raw daily CSVs."""
    from trading_system.data import load_market_data
    from trading_system.experiments.factor_family_challenger import _prepare_raw
    from trading_system.factors.challenger import ChallengerFactorGenerator
    from run_backtest import load_factor_alpha158

    # The existing loader's CSV path is configurable, preserving the factor interface.
    if raw_csv_dir is not None:
        from trading_system.config import data_config
        data_config.CSV_DIR = str(raw_csv_dir)
    raw = _prepare_raw(load_market_data("csi300"))
    if raw.empty:
        raise RuntimeError("raw CSI300 CSV panel is empty; run update-data")
    last = raw.index.get_level_values("date").max()
    if last < pd.Timestamp(date):
        raise RuntimeError(f"raw CSV stale: latest {last.date()}, requested {date}")
    raw = raw.loc[(raw.index.get_level_values("date") >= pd.Timestamp(date) - pd.Timedelta(days=180))
                  & (raw.index.get_level_values("date") <= pd.Timestamp(date))]
    benchmark = pd.read_csv(benchmark_csv)
    if not {"date", "close"}.issubset(benchmark.columns):
        raise ValueError("benchmark CSV needs date,close")
    benchmark["date"] = pd.to_datetime(benchmark["date"])
    benchmark = benchmark.set_index("date")["close"].sort_index()
    if pd.Timestamp(date) not in benchmark.index:
        raise RuntimeError("benchmark is stale for requested date")
    custom = ChallengerFactorGenerator(raw, market_index=benchmark).compute_all()
    custom = normalize_features(custom[["AMIHUD20", "IVOL20"]])
    alpha = normalize_features(load_factor_alpha158(pd.DataFrame(), date, date))
    features = alpha.join(custom, how="inner")
    features = features[features.index.get_level_values("date") == pd.Timestamp(date)]
    if features.empty:
        raise RuntimeError("no factors for requested date")
    return features


def score_model(model_dir: Path, features: pd.DataFrame, date: str,
                *, verification_only: bool = False) -> pd.DataFrame:
    import lightgbm as lgb

    metadata = json.loads((model_dir / "metadata.json").read_text(encoding="utf-8"))
    for filename in metadata["models"]:
        if _file_hash(model_dir / filename) != metadata["model_hashes"][filename]:
            raise RuntimeError(f"model file checksum mismatch: {filename}")
    if pd.Timestamp(date) <= pd.Timestamp(metadata["training_end"]) and not verification_only:
        raise ValueError("score date must be later than model training end")
    expected = list(metadata["feature_columns"])
    missing = set(expected) - set(features.columns)
    if missing:
        raise ValueError(f"missing model features: {sorted(missing)}")
    data = normalize_features(features[expected])
    data = data.loc[data.index.get_level_values("date") == pd.Timestamp(date)]
    if len(data) < 250:
        raise RuntimeError(f"T3 CSI300 score coverage too low: {len(data)} < 250")
    values = np.mean([lgb.Booster(model_file=str(model_dir / file)).predict(data)
                      for file in metadata["models"]], axis=0)
    result = data.reset_index()[["date", "symbol"]]
    result["prediction"] = values
    result["model_training_end"] = metadata["training_end"]
    result["score_mode"] = "VERIFICATION_ONLY" if verification_only else "DAILY"
    return result.sort_values(["prediction", "symbol"], ascending=[False, True])
