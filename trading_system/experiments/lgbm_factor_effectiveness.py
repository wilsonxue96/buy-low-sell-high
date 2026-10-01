"""Unified walk-forward LGBM factor-set evaluation.

This module deliberately measures model-level incremental value rather than
ranking single factors by an in-sample IC.  All candidate libraries are
evaluated on a common panel index and compared with paired daily RankIC.
"""

from __future__ import annotations

import json
import hashlib
import gc
import subprocess
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterable, Mapping, Sequence

import numpy as np
import pandas as pd

from trading_system.contracts.artifacts import DataSnapshotSpec
from trading_system.factors.alpha_pulse import AlphaPulseGenerator
from trading_system.factors.ops import date_level, instrument_level
from trading_system.factors.quant_edge import QuantEdgeGenerator
from trading_system.factors.registry import (
    build_factor_manifest,
    infer_family,
    validate_factor_manifest,
)
from trading_system.factors.library import FactorLibraryArtifact, build_library_from_frame
from trading_system.factors.registry import FactorRegistry
from trading_system.labels import forward_close_return
from trading_system.validation import WalkForwardSplit, make_purged_walk_forward_splits


FACTOR_SET_NAMES = (
    "alpha158",
    "pulse",
    "quant_edge",
    "all_custom",
    "alpha158_pulse",
    "alpha158_quant_edge",
    "alpha158_all_custom",
    "n1_shuffled_custom",
    "n2_duplicate_alpha158",
)


def register_factor_library_sets(
    factor_sets: Mapping[str, pd.DataFrame],
    *,
    data_snapshot_id: str,
) -> dict[str, FactorLibraryArtifact]:
    """Register effectiveness frames as immutable library artifacts.

    The harness still accepts DataFrames for compatibility, but every
    candidate now has a stable library ID and ordered factor definitions before
    model evaluation starts.
    """
    # The snapshot is recorded by the experiment manifest; library identity
    # remains reusable across snapshots because it describes definitions only.
    _ = data_snapshot_id
    artifacts: dict[str, FactorLibraryArtifact] = {}
    for name, features in factor_sets.items():
        # Candidate libraries may contain the same column name with a
        # different source/version (for example Alpha158 inside a combined
        # set).  Each immutable candidate has its own registry namespace;
        # sharing one registry would incorrectly reject that valid comparison.
        registry = FactorRegistry()
        source = (
            "alpha158"
            if name == "alpha158"
            else "alpha158_control"
            if name == "n2_duplicate_alpha158"
            else "custom_control"
            if name == "n1_shuffled_custom"
            else "custom"
        )
        version = (
            "qlib_alpha158_v1"
            if source == "alpha158"
            else "control_duplicate_v1"
            if name == "n2_duplicate_alpha158"
            else "control_shuffle_v1"
            if name == "n1_shuffled_custom"
            else "corrected_panel_v1"
        )
        artifact = build_library_from_frame(
            name,
            features,
            registry,
            source=source,
            formula_version=version,
            required_fields=()
            if source.startswith("alpha158")
            else ("open", "close", "high", "low", "volume", "amount"),
        )
        artifacts[name] = artifact
    return artifacts


def validate_oof_predictions(predictions: pd.DataFrame) -> str:
    """Validate and hash the shared OOF index used for candidate comparison."""
    required = {"factor_set", "seed", "fold", "date", "symbol", "prediction", "label"}
    missing = sorted(required - set(predictions.columns))
    if missing:
        raise ValueError(f"OOF predictions are missing columns: {missing}")
    frame = predictions.copy()
    frame["date"] = pd.to_datetime(frame["date"])
    key = ["factor_set", "seed", "fold", "date", "symbol"]
    if frame.duplicated(key).any():
        raise ValueError("OOF predictions contain duplicate factor_set/seed/fold rows")
    index_sets = {
        name: set(map(tuple, group[["seed", "fold", "date", "symbol"]].itertuples(index=False, name=None)))
        for name, group in frame.groupby("factor_set", sort=True)
    }
    if index_sets:
        reference = next(iter(index_sets.values()))
        mismatched = [name for name, values in index_sets.items() if values != reference]
        if mismatched:
            raise ValueError(f"OOF index is not shared across factor sets: {mismatched}")
    return hashlib.sha256(
        pd.util.hash_pandas_object(
            frame.sort_values(key), index=False
        ).to_numpy().tobytes()
    ).hexdigest()

DEFAULT_LGBM_PARAMS = {
    "objective": "regression",
    "learning_rate": 0.03,
    "num_leaves": 31,
    "max_depth": 6,
    "min_child_samples": 100,
    "colsample_bytree": 0.8,
    "subsample": 0.8,
    "subsample_freq": 1,
    "reg_alpha": 0.1,
    "reg_lambda": 1.0,
    "n_jobs": -1,
    "verbosity": -1,
}


def normalize_panel(data: pd.DataFrame) -> pd.DataFrame:
    """Normalize raw CSV or Qlib-like data to ``(date, symbol)``."""
    frame = data.copy()
    if not isinstance(frame.index, pd.MultiIndex):
        date_col = "date" if "date" in frame.columns else "datetime"
        symbol_col = "symbol" if "symbol" in frame.columns else "instrument"
        frame[date_col] = pd.to_datetime(frame[date_col])
        frame = frame.set_index([date_col, symbol_col])
    date = date_level(frame.index)
    symbol = instrument_level(frame.index)
    frame.index = pd.MultiIndex.from_arrays(
        [
            pd.to_datetime(frame.index.get_level_values(date)),
            frame.index.get_level_values(symbol),
        ],
        names=["date", "symbol"],
    )
    return frame.sort_index()


def normalize_features(features: pd.DataFrame) -> pd.DataFrame:
    """Normalize feature indexes emitted by either Qlib or custom code."""
    frame = features.copy()
    if not isinstance(frame.index, pd.MultiIndex) or frame.index.nlevels < 2:
        raise TypeError("feature data must have a two-level MultiIndex")
    date = date_level(frame.index)
    symbol = instrument_level(frame.index)
    frame = frame.reorder_levels([date, symbol]).sort_index()
    frame.index = frame.index.set_names(["date", "symbol"])
    # The full Alpha158 + custom panel is large enough that keeping duplicate
    # float64 copies causes a worker to be killed between outer folds.  Factor
    # values do not need float64 precision for LightGBM or RankIC, so normalize
    # to float32 at the single boundary shared by every experiment.
    return frame.replace([np.inf, -np.inf], np.nan).astype(np.float32)


def _release_model(model: object) -> None:
    """Release LightGBM's native training dataset before the next model."""
    booster = getattr(model, "booster_", None)
    if booster is not None:
        try:
            booster.free_dataset()
        except (AttributeError, RuntimeError):
            pass


def build_custom_factor_sets(
    data: pd.DataFrame,
    *,
    market_index: pd.Series | pd.DataFrame | None = None,
    industry: pd.Series | None = None,
) -> dict[str, pd.DataFrame]:
    """Generate corrected Pulse/QuantEdge libraries from the full warm-up panel.

    Residual and industry-neutral factors are generated only when the caller
    supplies external market/industry data.  A cross-sectional mean of the
    research universe is not a point-in-time market index and must not be used
    as a silent fallback.
    """
    pulse = AlphaPulseGenerator(data, use_turnover=True).compute_all(
        flip_negative=False,
        include_experimental=False,
    )
    quant_edge = QuantEdgeGenerator(
        data,
        market_index=market_index,
        industry=industry,
        use_turnover=True,
    ).compute_all()
    pulse = normalize_features(pulse)
    quant_edge = normalize_features(quant_edge)
    custom = pd.concat([pulse, quant_edge], axis=1)
    if not custom.columns.is_unique:
        raise ValueError("Pulse and QuantEdge produced duplicate factor names")
    return {
        "pulse": pulse,
        "quant_edge": quant_edge,
        "all_custom": custom,
    }


def _shuffle_within_date(features: pd.DataFrame, seed: int = 2026) -> pd.DataFrame:
    """Shuffle a feature family within each date, preserving its marginals."""
    rng = np.random.default_rng(seed)
    shuffled = features.copy()
    for _, group in features.groupby(level="date", sort=False):
        positions = group.index.to_numpy()
        permutation = rng.permutation(len(positions))
        shuffled.loc[positions, :] = group.iloc[permutation].to_numpy()
    return shuffled


def load_alpha158_features(data_start: str, data_end: str, market: str) -> pd.DataFrame:
    """Load Alpha158 through the repository's Qlib factory."""
    from run_backtest import load_factor_alpha158

    # The legacy loader only uses the dates/market to construct Qlib's handler;
    # custom factors are computed from the caller's full CSV panel separately.
    return normalize_features(load_factor_alpha158(pd.DataFrame(), data_start, data_end))


def build_factor_sets(
    data: pd.DataFrame,
    *,
    selected: Iterable[str],
    market: str,
    data_start: str,
    data_end: str,
) -> dict[str, pd.DataFrame]:
    """Build requested factor sets and always include Alpha158 as baseline."""
    names = list(dict.fromkeys(["alpha158", *selected]))
    unknown = sorted(set(names) - set(FACTOR_SET_NAMES))
    if unknown:
        raise ValueError(f"Unknown factor set(s): {unknown}")
    custom_sets = build_custom_factor_sets(data)
    alpha158: pd.DataFrame | None = None
    if any(name.startswith("alpha158") for name in names):
        alpha158 = load_alpha158_features(data_start, data_end, market)

    factor_sets: dict[str, pd.DataFrame] = {}
    for name in names:
        if name == "alpha158":
            assert alpha158 is not None
            factor_sets[name] = alpha158
        elif name in custom_sets:
            factor_sets[name] = custom_sets[name]
        elif name == "alpha158_pulse":
            assert alpha158 is not None
            factor_sets[name] = pd.concat([alpha158, custom_sets["pulse"]], axis=1)
        elif name == "alpha158_quant_edge":
            assert alpha158 is not None
            factor_sets[name] = pd.concat([alpha158, custom_sets["quant_edge"]], axis=1)
        elif name == "alpha158_all_custom":
            assert alpha158 is not None
            factor_sets[name] = pd.concat([alpha158, custom_sets["all_custom"]], axis=1)
        elif name == "n1_shuffled_custom":
            assert alpha158 is not None
            shuffled = _shuffle_within_date(custom_sets["all_custom"])
            factor_sets[name] = pd.concat([alpha158, shuffled], axis=1)
        elif name == "n2_duplicate_alpha158":
            assert alpha158 is not None
            duplicate = alpha158.copy()
            duplicate.columns = [f"{column}__duplicate" for column in duplicate.columns]
            factor_sets[name] = pd.concat([alpha158, duplicate], axis=1)
    for name, features in factor_sets.items():
        if not features.columns.is_unique:
            raise ValueError(f"{name} has duplicate factor names")
        factor_sets[name] = normalize_features(features.dropna(axis=1, how="all"))
    return factor_sets


def daily_rank_ic(prediction: pd.Series, label: pd.Series) -> pd.Series:
    """Calculate one Spearman RankIC per date on paired observations."""
    common = prediction.index.intersection(label.index)
    frame = pd.DataFrame({"prediction": prediction.loc[common], "label": label.loc[common]})
    frame = frame.replace([np.inf, -np.inf], np.nan).dropna()
    rows: list[tuple[pd.Timestamp, float]] = []
    for dt, group in frame.groupby(level="date", sort=True):
        if len(group) < 3 or group["prediction"].nunique() < 2 or group["label"].nunique() < 2:
            continue
        p_rank = group["prediction"].rank(method="average").to_numpy(dtype=float)
        y_rank = group["label"].rank(method="average").to_numpy(dtype=float)
        corr = np.corrcoef(p_rank, y_rank)[0, 1]
        if np.isfinite(corr):
            rows.append((pd.Timestamp(dt), float(corr)))
    return pd.Series(dict(rows), name="rank_ic").sort_index()


def daily_pearson_ic(prediction: pd.Series, label: pd.Series) -> pd.Series:
    """Calculate one Pearson IC per date on paired observations."""
    common = prediction.index.intersection(label.index)
    frame = pd.DataFrame({"prediction": prediction.loc[common], "label": label.loc[common]})
    frame = frame.replace([np.inf, -np.inf], np.nan).dropna()
    rows: list[tuple[pd.Timestamp, float]] = []
    for dt, group in frame.groupby(level="date", sort=True):
        if len(group) < 3 or group["prediction"].nunique() < 2 or group["label"].nunique() < 2:
            continue
        corr = np.corrcoef(
            group["prediction"].to_numpy(dtype=float),
            group["label"].to_numpy(dtype=float),
        )[0, 1]
        if np.isfinite(corr):
            rows.append((pd.Timestamp(dt), float(corr)))
    return pd.Series(dict(rows), name="pearson_ic").sort_index()


def _column_hash(values: pd.Series) -> str:
    """Return a stable hash for a feature including its missing-value mask."""
    clean = values.replace([np.inf, -np.inf], np.nan)
    # Hashing a frame rather than an ndarray keeps NaN positions in the digest.
    return hashlib.sha256(
        pd.util.hash_pandas_object(clean, index=True).to_numpy().tobytes()
    ).hexdigest()


def _proportional_relation(left: pd.Series, right: pd.Series) -> tuple[bool, float]:
    """Check whether two columns are exactly related by a non-zero constant."""
    pair = pd.concat([left, right], axis=1).replace([np.inf, -np.inf], np.nan).dropna()
    if len(pair) == 0:
        return False, float("nan")
    x = pair.iloc[:, 0].to_numpy(dtype=float)
    y = pair.iloc[:, 1].to_numpy(dtype=float)
    nonzero = np.abs(x) > 1e-14
    if not nonzero.any():
        return False, float("nan")
    ratios = y[nonzero] / x[nonzero]
    ratio = float(ratios[0])
    if not np.isfinite(ratio) or abs(ratio) < 1e-14:
        return False, float("nan")
    # A tolerance is used only for floating point representation; this is not
    # a statistical correlation test and therefore cannot call noisy columns
    # duplicates.
    proportional = np.allclose(y, ratio * x, rtol=1e-10, atol=1e-12)
    return bool(proportional), ratio


def _same_daily_rank(left: pd.Series, right: pd.Series) -> bool:
    """Check exact equality of cross-sectional ranks on every common date."""
    pair = pd.concat([left, right], axis=1).replace([np.inf, -np.inf], np.nan)
    valid_days = 0
    for _, group in pair.groupby(level="date", sort=False):
        group = group.dropna()
        if len(group) < 3:
            continue
        valid_days += 1
        lrank = group.iloc[:, 0].rank(method="average")
        rrank = group.iloc[:, 1].rank(method="average")
        if not np.array_equal(lrank.to_numpy(), rrank.to_numpy()):
            return False
    return valid_days > 0


def deterministic_deduplicate(
    features: pd.DataFrame,
    train_index: pd.MultiIndex | Sequence[tuple],
    *,
    min_unique: int = 2,
    check_rank_duplicates: bool = True,
) -> tuple[list[str], pd.DataFrame]:
    """Select deterministic feature survivors using *training rows only*.

    The operation deliberately has no access to validation rows.  It removes
    exact copies, exact affine-through-origin copies (including sign flips),
    date-wise rank copies, and columns with too few valid unique values.  A
    complete audit row is returned for every dropped column.
    """
    if not features.columns.is_unique:
        raise ValueError("Cannot deduplicate features with duplicate column names")
    train_index = pd.MultiIndex.from_tuples(list(train_index), names=features.index.names)
    train = features.reindex(train_index).replace([np.inf, -np.inf], np.nan)
    survivors: list[str] = []
    rows: list[dict[str, object]] = []
    # Cheap quality filters first.  They are deterministic and independent of
    # the order in which the other columns are compared.
    for name in map(str, features.columns):
        series = train[name]
        n_valid = int(series.notna().sum())
        n_unique = int(series.dropna().nunique())
        if n_unique < min_unique:
            rows.append({
                "survivor": None,
                "dropped": name,
                "relationship": "constant_or_low_unique",
                "family": infer_family(name, "custom"),
                "n_valid": n_valid,
                "n_unique": n_unique,
            })
            continue
        survivors.append(name)

    # Group exact byte-identical columns before pairwise checks.
    grouped: dict[str, list[str]] = {}
    for name in survivors:
        grouped.setdefault(_column_hash(train[name]), []).append(name)
    survivors = []
    for names in grouped.values():
        keeper = names[0]
        survivors.append(keeper)
        for dropped in names[1:]:
            rows.append({
                "survivor": keeper,
                "dropped": dropped,
                "relationship": "exact",
                "family": infer_family(dropped, "custom"),
                "n_valid": int(train[dropped].notna().sum()),
                "n_unique": int(train[dropped].nunique(dropna=True)),
            })

    # Pairwise relations are normally sparse (and therefore cheap after exact
    # hashing).  The first surviving column wins deterministically.
    final: list[str] = []
    for name in survivors:
        duplicate_of: tuple[str, str, float] | None = None
        for keeper in final:
            proportional, ratio = _proportional_relation(train[keeper], train[name])
            if proportional:
                relation = "constant_multiple" if ratio > 0 else "negative_multiple"
                duplicate_of = (keeper, relation, ratio)
                break
            if check_rank_duplicates and _same_daily_rank(train[keeper], train[name]):
                duplicate_of = (keeper, "daily_rank_duplicate", 1.0)
                break
        if duplicate_of is None:
            final.append(name)
            continue
        keeper, relation, ratio = duplicate_of
        rows.append({
            "survivor": keeper,
            "dropped": name,
            "relationship": relation,
            "family": infer_family(name, "custom"),
            "scale": ratio,
            "n_valid": int(train[name].notna().sum()),
            "n_unique": int(train[name].nunique(dropna=True)),
        })
    audit = pd.DataFrame(rows, columns=[
        "survivor", "dropped", "relationship", "family", "scale", "n_valid", "n_unique",
    ])
    return final, audit


def cross_sectional_correlation_deduplicate(
    features: pd.DataFrame,
    train_index: pd.MultiIndex | Sequence[tuple],
    *,
    threshold: float = 0.95,
    max_rows: int = 25_000,
) -> tuple[list[str], pd.DataFrame]:
    """Create candidate clusters from median daily cross-sectional rank corr.

    This is deliberately a *candidate* reducer.  It never uses labels or
    validation rows and does not decide which cluster member is economically
    useful; the OOF family analysis remains the authority for that decision.
    Sampling is deterministic for large panels to keep the audit tractable.
    """
    if not 0 < threshold <= 1:
        raise ValueError("threshold must be in (0, 1]")
    train_index = pd.MultiIndex.from_tuples(list(train_index), names=features.index.names)
    frame = features.reindex(train_index).replace([np.inf, -np.inf], np.nan)
    ranked = frame.groupby(level="date", sort=False).rank(method="average", pct=True)
    if len(ranked) > max_rows:
        ranked = ranked.sample(max_rows, random_state=2026).sort_index()
    corr = ranked.corr(method="pearson", min_periods=max(10, max_rows // 20))
    names = list(map(str, features.columns))
    parent = {name: name for name in names}

    def find(name: str) -> str:
        while parent[name] != name:
            parent[name] = parent[parent[name]]
            name = parent[name]
        return name

    def union(left: str, right: str) -> None:
        a, b = find(left), find(right)
        if a != b:
            parent[b] = a

    for i, left in enumerate(names):
        for right in names[i + 1:]:
            value = corr.at[left, right]
            if pd.notna(value) and abs(float(value)) >= threshold:
                union(left, right)
    clusters: dict[str, list[str]] = {}
    for name in names:
        clusters.setdefault(find(name), []).append(name)
    survivors = []
    rows: list[dict[str, object]] = []
    for members in clusters.values():
        keeper = members[0]
        survivors.append(keeper)
        for dropped in members[1:]:
            rows.append({
                "survivor": keeper,
                "dropped": dropped,
                "relationship": f"cross_sectional_rank_corr>={threshold}",
                "family": infer_family(dropped, "custom"),
                "correlation": float(corr.at[keeper, dropped]),
            })
    return survivors, pd.DataFrame(rows, columns=[
        "survivor", "dropped", "relationship", "family", "correlation",
    ])


def family_columns(features: pd.DataFrame, source: str = "custom") -> dict[str, list[str]]:
    """Group generated columns by the stable registry family name."""
    groups: dict[str, list[str]] = {}
    for name in map(str, features.columns):
        groups.setdefault(infer_family(name, source), []).append(name)
    return groups


def _concat_columns(*frames: pd.DataFrame) -> pd.DataFrame:
    """Concatenate feature frames while rejecting duplicate names."""
    result = pd.concat(frames, axis=1)
    if not result.columns.is_unique:
        dup = result.columns[result.columns.duplicated()].tolist()
        raise ValueError(f"Duplicate factor names are not allowed: {dup}")
    return normalize_features(result)


def _date_weights(index: pd.MultiIndex) -> np.ndarray:
    dates = index.get_level_values("date")
    counts = pd.Series(dates, index=index).groupby(level="date").transform("size")
    return 1.0 / counts.to_numpy(dtype=float)


def _fit_model(X: pd.DataFrame, y: pd.Series, *, seed: int, n_estimators: int, params: dict, eval_set=None):
    try:
        from lightgbm import LGBMRegressor, early_stopping
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise RuntimeError("lightgbm is required for the LGBM effectiveness experiment") from exc
    model_params = dict(params)
    model_params.update({
        "n_estimators": int(n_estimators),
        "random_state": seed,
        "feature_fraction_seed": seed,
        "bagging_seed": seed,
        "data_random_seed": seed,
    })
    model = LGBMRegressor(**model_params)
    fit_kwargs = {"sample_weight": _date_weights(X.index)}
    if eval_set is not None:
        x_valid, y_valid = eval_set
        # LightGBM 4.x keeps eval_set for compatibility but deprecates it in
        # favor of the explicit eval_X/eval_y form.
        fit_kwargs["eval_X"] = (x_valid,)
        fit_kwargs["eval_y"] = (y_valid,)
        fit_kwargs["callbacks"] = [early_stopping(50, verbose=False)]
    model.fit(X, y, **fit_kwargs)
    return model


def _mask_for_dates(index: pd.MultiIndex, dates: pd.DatetimeIndex) -> np.ndarray:
    return index.get_level_values("date").isin(dates)


def _best_iteration(
    baseline_features: pd.DataFrame,
    labels: pd.Series,
    split: WalkForwardSplit,
    *,
    seed: int,
    params: dict,
    max_estimators: int,
) -> int:
    """Select iterations on a baseline-only inner validation period."""
    train_dates = split.train_dates
    if len(train_dates) < 100:
        return max_estimators
    inner_valid_start = train_dates[-min(252, max(1, len(train_dates) // 5))]
    before = train_dates[train_dates < inner_valid_start]
    if len(before) <= 5:
        return max_estimators
    inner_train_dates = before[:-5]
    inner_valid_dates = train_dates[train_dates >= inner_valid_start]
    train_mask = _mask_for_dates(baseline_features.index, inner_train_dates)
    valid_mask = _mask_for_dates(baseline_features.index, inner_valid_dates)
    x_train = baseline_features.loc[train_mask]
    y_train = labels.reindex(x_train.index).dropna()
    x_train = x_train.reindex(y_train.index)
    x_valid = baseline_features.loc[valid_mask]
    y_valid = labels.reindex(x_valid.index).dropna()
    x_valid = x_valid.reindex(y_valid.index)
    if len(x_train) < 100 or len(x_valid) < 30:
        return max_estimators
    model = _fit_model(
        x_train,
        y_train,
        seed=seed,
        n_estimators=max_estimators,
        params=params,
        eval_set=(x_valid, y_valid),
    )
    best_iteration = max(1, int(getattr(model, "best_iteration_", max_estimators) or max_estimators))
    # LightGBM keeps a native booster allocation alive until the Python object
    # is collected.  This helper is called once per outer fold/seed, so do not
    # retain the inner-validation booster while fitting candidate sets.
    _release_model(model)
    del model
    gc.collect()
    return best_iteration


def _bootstrap_ci(values: np.ndarray, *, seed: int = 2026, block_size: int = 20, n_boot: int = 2000) -> tuple[float, float]:
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]
    if len(values) < 2:
        return (float("nan"), float("nan"))
    blocks = [values[i : i + block_size] for i in range(0, len(values), block_size)]
    rng = np.random.default_rng(seed)
    means = np.empty(n_boot, dtype=float)
    for i in range(n_boot):
        sampled = rng.integers(0, len(blocks), size=len(blocks))
        means[i] = np.concatenate([blocks[j] for j in sampled]).mean()
    return float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))


def summarize_daily_rank_ic(
    daily: pd.DataFrame,
    factor_sets: dict[str, pd.DataFrame],
) -> pd.DataFrame:
    """Summarize paired OOF RankIC without treating seeds as extra dates.

    Seeds are repeated predictions for the same date, not independent time
    observations.  The block bootstrap therefore operates on the per-date
    mean delta across seeds; seed dispersion is reported separately.
    """
    required = {"factor_set", "seed", "fold", "date", "rank_ic", "delta_rank_ic"}
    missing = sorted(required - set(daily.columns))
    if missing:
        raise ValueError(f"daily RankIC data is missing columns: {missing}")
    frame = daily.copy()
    frame["date"] = pd.to_datetime(frame["date"])
    names = list(factor_sets)
    summary_rows: list[dict] = []
    for name in names:
        subset = frame[frame["factor_set"] == name].copy()
        date_delta = subset.groupby("date", sort=True)["delta_rank_ic"].mean().dropna()
        ci_low, ci_high = _bootstrap_ci(
            date_delta.to_numpy(dtype=float),
            seed=2026 + names.index(name),
        )
        fold_day = subset.groupby(["fold", "date"], sort=True)["delta_rank_ic"].mean()
        fold_delta = fold_day.groupby(level="fold").mean()
        year_day = subset.assign(year=subset["date"].dt.year).groupby(
            ["year", "date"],
            sort=True,
        )["delta_rank_ic"].mean()
        year_delta = year_day.groupby(level="year").mean()
        seed_delta = subset.groupby("seed")["delta_rank_ic"].mean()
        summary_rows.append({
            "factor_set": name,
            "n_features": factor_sets[name].shape[1],
            "n_oof_days": int(date_delta.index.nunique()),
            "rank_ic_mean": float(subset["rank_ic"].mean()),
            "rank_ic_ir": float(
                subset["rank_ic"].mean() / subset["rank_ic"].std(ddof=1)
            ) if len(subset) > 1 and subset["rank_ic"].std(ddof=1) > 0 else np.nan,
            "delta_rank_ic": float(date_delta.mean()) if len(date_delta) else np.nan,
            "delta_ci_low": ci_low,
            "delta_ci_high": ci_high,
            "positive_folds": int((fold_delta > 0).sum()),
            "n_folds": int(len(fold_delta)),
            "seed_std": float(seed_delta.std(ddof=1)) if len(seed_delta) > 1 else np.nan,
            "worst_year_delta": float(year_delta.min()) if len(year_delta) else np.nan,
            "decision": "baseline" if name == "alpha158" else "preliminary_p1",
        })
    return pd.DataFrame(summary_rows)


def evaluate_factor_sets(
    factor_sets: dict[str, pd.DataFrame],
    labels: pd.Series,
    splits: list[WalkForwardSplit],
    *,
    seeds: Iterable[int] = (17, 42, 2026),
    max_estimators: int = 800,
    params: dict | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Train fixed-capacity LGBM models and return fold/daily/summary tables."""
    if "alpha158" not in factor_sets:
        raise ValueError("alpha158 baseline is required")
    params = dict(params or DEFAULT_LGBM_PARAMS)
    names = list(factor_sets)
    common = labels.index
    for features in factor_sets.values():
        common = common.intersection(features.index)
    labels = labels.loc[common].sort_index()
    factor_sets = {name: features.loc[common].sort_index() for name, features in factor_sets.items()}
    seed_values = list(seeds)
    daily_rows: list[dict] = []
    fold_rows: list[dict] = []
    iteration_cache: dict[tuple[str, int], int] = {}
    prediction_rows: list[tuple[object, ...]] = []

    for split in splits:
        train_mask = _mask_for_dates(labels.index, split.train_dates)
        valid_mask = _mask_for_dates(labels.index, split.valid_dates)
        for seed in seed_values:
            iteration_cache[(split.fold, seed)] = _best_iteration(
                factor_sets["alpha158"], labels, split, seed=seed, params=params, max_estimators=max_estimators
            )
            for name in names:
                features = factor_sets[name]
                x_train = features.loc[train_mask]
                y_train = labels.loc[train_mask]
                x_valid = features.loc[valid_mask]
                y_valid = labels.loc[valid_mask]
                valid_train = y_train.notna()
                valid_valid = y_valid.notna()
                x_train, y_train = x_train.loc[valid_train], y_train.loc[valid_train]
                x_valid, y_valid = x_valid.loc[valid_valid], y_valid.loc[valid_valid]
                model = _fit_model(
                    x_train,
                    y_train,
                    seed=seed,
                    n_estimators=iteration_cache[(split.fold, seed)],
                    params=params,
                )
                prediction = pd.Series(model.predict(x_valid), index=x_valid.index, name="prediction")
                rank_ic = daily_rank_ic(prediction, y_valid)
                pearson_ic = daily_pearson_ic(prediction, y_valid)
                daily_prediction_counts = prediction.groupby(level="date").nunique()
                for dt, value in rank_ic.items():
                    daily_rows.append({
                        "factor_set": name,
                        "seed": seed,
                        "fold": split.fold,
                        "date": dt,
                        "rank_ic": value,
                    })
                prediction_rows.extend(
                    (
                        name,
                        seed,
                        split.fold,
                        dt,
                        symbol,
                        float(value),
                        float(y_valid.loc[(dt, symbol)]),
                    )
                    for (dt, symbol), value in prediction.items()
                )
                fold_rows.append({
                    "factor_set": name,
                    "seed": seed,
                    "fold": split.fold,
                    "n_features": features.shape[1],
                    "n_train": len(x_train),
                    "n_valid": len(x_valid),
                    "best_iteration": iteration_cache[(split.fold, seed)],
                    "rank_ic_mean": float(rank_ic.mean()) if len(rank_ic) else np.nan,
                    "rank_ic_ir": float(rank_ic.mean() / rank_ic.std(ddof=1)) if len(rank_ic) > 1 and rank_ic.std(ddof=1) > 0 else np.nan,
                    "pearson_ic_mean": float(pearson_ic.mean()) if len(pearson_ic) else np.nan,
                    "prediction_coverage": float(prediction.notna().mean()),
                    "prediction_std": float(prediction.std(ddof=1)) if len(prediction) > 1 else np.nan,
                    "prediction_unique_mean": float(daily_prediction_counts.mean()) if len(daily_prediction_counts) else np.nan,
                })
                # Candidate sets and seeds are evaluated sequentially.  Release
                # the native LightGBM booster before the next candidate/seed.
                _release_model(model)
                del model
                del x_train, y_train, x_valid, y_valid, prediction, rank_ic, pearson_ic
                gc.collect()

    daily = pd.DataFrame(daily_rows)
    if daily.empty:
        raise RuntimeError("No valid OOF predictions were produced")
    daily["date"] = pd.to_datetime(daily["date"])
    baseline = daily[daily["factor_set"] == "alpha158"][["seed", "fold", "date", "rank_ic"]].rename(
        columns={"rank_ic": "baseline_rank_ic"}
    )
    daily = daily.merge(baseline, on=["seed", "fold", "date"], how="left")
    daily["delta_rank_ic"] = daily["rank_ic"] - daily["baseline_rank_ic"]
    summary = summarize_daily_rank_ic(daily, factor_sets)
    predictions = pd.DataFrame(prediction_rows, columns=[
        "factor_set", "seed", "fold", "date", "symbol", "prediction", "label",
    ])
    return pd.DataFrame(fold_rows), daily, summary, predictions


def build_family_ablation_sets(
    alpha158: pd.DataFrame,
    custom: pd.DataFrame,
) -> dict[str, pd.DataFrame]:
    """Build add-one and leave-one-family-out sets for P2.

    The names are intentionally explicit so a resulting CSV can be read
    without relying on the order of a Python dictionary.
    """
    families = family_columns(custom)
    result: dict[str, pd.DataFrame] = {"alpha158": alpha158}
    all_custom = list(custom.columns)
    result["all_corrected"] = _concat_columns(alpha158, custom)
    for family, columns in sorted(families.items()):
        result[f"add_one__{family}"] = _concat_columns(alpha158, custom[columns])
        remaining = [column for column in all_custom if column not in columns]
        result[f"lofo__{family}"] = _concat_columns(alpha158, custom[remaining])
    return result


def evaluate_family_ablation(
    alpha158: pd.DataFrame,
    custom: pd.DataFrame,
    labels: pd.Series,
    splits: list[WalkForwardSplit],
    *,
    seeds: Iterable[int] = (17, 42, 2026),
    max_estimators: int = 800,
    params: dict | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Run P2 add-one/LOFO models and return fold, daily, summary tables.

    Families are evaluated sequentially.  Keeping every 287-column candidate
    in memory at once can exceed the memory budget of a research workstation,
    while sequential evaluation gives exactly the same paired fold protocol.
    """
    families = family_columns(custom)
    all_features = _concat_columns(alpha158, custom)
    all_fold, all_daily, all_summary, _ = evaluate_factor_sets(
        {"alpha158": alpha158, "all_corrected": all_features}, labels, splits,
        seeds=seeds, max_estimators=max_estimators, params=params,
    )
    fold_frames = [all_fold]
    daily_frames = [all_daily]
    summary_frames = [all_summary]
    del all_features
    gc.collect()
    for family, columns in sorted(families.items()):
        add_features = _concat_columns(alpha158, custom[columns])
        remaining = [column for column in custom.columns if column not in columns]
        lofo_features = _concat_columns(alpha158, custom[remaining])
        fold, daily, summary, _ = evaluate_factor_sets(
            {"alpha158": alpha158, "add_one__" + family: add_features,
             "lofo__" + family: lofo_features},
            labels, splits, seeds=seeds, max_estimators=max_estimators, params=params,
        )
        fold_frames.append(fold)
        daily_frames.append(daily)
        summary_frames.append(summary)
        del add_features, lofo_features, fold, daily, summary
        gc.collect()
    return (
        pd.concat(fold_frames, ignore_index=True),
        pd.concat(daily_frames, ignore_index=True),
        pd.concat(summary_frames, ignore_index=True),
    )


def evaluate_family_permutation(
    alpha158: pd.DataFrame,
    custom: pd.DataFrame,
    labels: pd.Series,
    splits: list[WalkForwardSplit],
    *,
    seeds: Iterable[int] = (17, 42, 2026),
    max_estimators: int = 800,
    params: dict | None = None,
    permutation_seed: int = 2026,
) -> pd.DataFrame:
    """Measure within-date family permutation impact on held-out RankIC.

    A model is trained once per outer fold/seed on Alpha158 + all corrected
    custom factors.  On validation dates one family at a time is shuffled
    across symbols, preserving its date-level marginal distribution.
    """
    params = dict(params or DEFAULT_LGBM_PARAMS)
    features = _concat_columns(alpha158, custom)
    common = labels.index.intersection(features.index)
    labels = labels.loc[common].sort_index()
    features = features.loc[common].sort_index()
    families = family_columns(custom)
    rows: list[dict[str, object]] = []
    baseline_by_seed: dict[tuple[str, int], int] = {}
    for split in splits:
        train_mask = _mask_for_dates(labels.index, split.train_dates)
        valid_mask = _mask_for_dates(labels.index, split.valid_dates)
        for seed in seeds:
            best_iter = _best_iteration(
                alpha158.reindex(features.index), labels, split, seed=seed,
                params=params, max_estimators=max_estimators,
            )
            baseline_by_seed[(split.fold, int(seed))] = best_iter
            x_train = features.loc[train_mask]
            y_train = labels.loc[train_mask]
            x_valid = features.loc[valid_mask]
            y_valid = labels.loc[valid_mask]
            good_train, good_valid = y_train.notna(), y_valid.notna()
            x_train, y_train = x_train.loc[good_train], y_train.loc[good_train]
            x_valid, y_valid = x_valid.loc[good_valid], y_valid.loc[good_valid]
            model = _fit_model(
                x_train, y_train, seed=int(seed), n_estimators=best_iter, params=params,
            )
            original = pd.Series(model.predict(x_valid), index=x_valid.index)
            original_ic = daily_rank_ic(original, y_valid)
            for family, columns in sorted(families.items()):
                shuffled = x_valid.copy()
                shuffled_family = _shuffle_within_date(
                    shuffled[columns], seed=permutation_seed + int(seed) + len(rows)
                )
                shuffled.loc[:, columns] = shuffled_family
                permuted = pd.Series(model.predict(shuffled), index=shuffled.index)
                permuted_ic = daily_rank_ic(permuted, y_valid)
                common_dates = original_ic.index.intersection(permuted_ic.index)
                for dt in common_dates:
                    rows.append({
                        "family": family,
                        "fold": split.fold,
                        "seed": int(seed),
                        "date": pd.Timestamp(dt),
                        "original_rank_ic": float(original_ic.loc[dt]),
                        "permuted_rank_ic": float(permuted_ic.loc[dt]),
                        "permutation_delta_rank_ic": float(
                            permuted_ic.loc[dt] - original_ic.loc[dt]
                        ),
                        "n_valid": int(y_valid.loc[dt].notna().sum()),
                    })
            _release_model(model)
            del model
            gc.collect()
    result = pd.DataFrame(rows)
    if result.empty:
        return pd.DataFrame(columns=[
            "family", "permutation_delta_rank_ic", "permutation_delta_std",
            "n_folds", "positive_loss_folds", "coverage",
        ])
    grouped = result.groupby("family", sort=True)
    summary_rows: list[dict[str, object]] = []
    for family, group in grouped:
        fold_delta = group.groupby(["fold", "date"])["permutation_delta_rank_ic"].mean()
        fold_mean = fold_delta.groupby(level="fold").mean()
        summary_rows.append({
            "family": family,
            "permutation_delta_rank_ic": float(group["permutation_delta_rank_ic"].mean()),
            "permutation_delta_std": float(group["permutation_delta_rank_ic"].std(ddof=1)),
            "n_folds": int(len(fold_mean)),
            "positive_loss_folds": int((fold_mean < 0).sum()),
            "coverage": float(custom[family_columns(custom)[family]].notna().mean().mean()),
        })
    return result, pd.DataFrame(summary_rows)


def family_decision_table(
    ablation_summary: pd.DataFrame,
    permutation_summary: pd.DataFrame,
    custom: pd.DataFrame,
) -> pd.DataFrame:
    """Apply the plan's governance thresholds to family-level evidence."""
    families = family_columns(custom)
    rows: list[dict[str, object]] = []
    for family in sorted(families):
        add_name = f"add_one__{family}"
        lofo_name = f"lofo__{family}"
        add = ablation_summary[ablation_summary["factor_set"] == add_name]
        lofo = ablation_summary[ablation_summary["factor_set"] == lofo_name]
        perm = permutation_summary[permutation_summary["family"] == family]
        add_row = add.iloc[0].to_dict() if len(add) else {}
        lofo_row = lofo.iloc[0].to_dict() if len(lofo) else {}
        perm_row = perm.iloc[0].to_dict() if len(perm) else {}
        add_delta = float(add_row.get("delta_rank_ic", np.nan))
        add_low = float(add_row.get("delta_ci_low", np.nan))
        add_positive = int(add_row.get("positive_folds", 0))
        lofo_delta = float(
            ablation_summary.loc[
                ablation_summary["factor_set"] == "all_corrected", "rank_ic_mean"
            ].iloc[0]
            - lofo_row.get("rank_ic_mean", np.nan)
        ) if lofo_row else float("nan")
        perm_delta = float(perm_row.get("permutation_delta_rank_ic", np.nan))
        coverage = float(custom[families[family]].notna().mean().mean())
        stable_add = (
            np.isfinite(add_delta) and add_delta >= 0.001
            and np.isfinite(add_low) and add_low > 0
            and add_positive >= 4
        )
        evidence = int(stable_add) + int(np.isfinite(lofo_delta) and lofo_delta > 0) + int(
            np.isfinite(perm_delta) and perm_delta < 0
        )
        if stable_add and evidence >= 2 and coverage >= 0.8:
            decision = "keep"
        elif evidence >= 1:
            decision = "research"
        else:
            decision = "drop"
        rows.append({
            "family": family,
            "standalone_rank_ic": np.nan,
            "add_to_158_delta_rank_ic": add_delta,
            "add_ci_low": add_low,
            "add_ci_high": float(add_row.get("delta_ci_high", np.nan)),
            "positive_folds": add_positive,
            "lofo_delta": lofo_delta,
            "permutation_delta": perm_delta,
            "coverage": coverage,
            "decision": decision,
        })
    return pd.DataFrame(rows)


def run_p2_analysis(
    *,
    alpha158: pd.DataFrame,
    custom: pd.DataFrame,
    labels: pd.Series,
    splits: list[WalkForwardSplit],
    output_dir: Path,
    seeds: Iterable[int],
    max_estimators: int,
) -> pd.DataFrame:
    """Persist all P2 artifacts and return the final family decision table."""
    seeds = list(seeds)
    # Deterministic redundancy is audited separately for every outer fold.
    cluster_rows: list[pd.DataFrame] = []
    correlation_rows: list[pd.DataFrame] = []
    comparison_rows: list[dict[str, object]] = []
    for split in splits:
        train_index = custom.index[custom.index.get_level_values("date").isin(split.train_dates)]
        deterministic_survivors, clusters = deterministic_deduplicate(custom, train_index)
        if len(clusters):
            clusters.insert(0, "fold", split.fold)
            cluster_rows.append(clusters)
        correlation_survivors, correlation_clusters = cross_sectional_correlation_deduplicate(
            custom, train_index, threshold=0.95,
        )
        if len(correlation_clusters):
            correlation_clusters.insert(0, "fold", split.fold)
            correlation_rows.append(correlation_clusters)
        comparison_rows.append({
            "fold": split.fold,
            "full_features": int(custom.shape[1]),
            "deterministic_survivors": len(deterministic_survivors),
            "correlation_095_survivors": len(correlation_survivors),
            "deterministic_dropped": int(custom.shape[1] - len(deterministic_survivors)),
            "correlation_095_dropped": int(custom.shape[1] - len(correlation_survivors)),
        })
    clusters_frame = pd.concat(cluster_rows, ignore_index=True) if cluster_rows else pd.DataFrame(
        columns=["fold", "survivor", "dropped", "relationship", "family", "scale", "n_valid", "n_unique"]
    )
    clusters_frame.to_csv(output_dir / "redundancy_clusters.csv", index=False)
    correlation_frame = pd.concat(correlation_rows, ignore_index=True) if correlation_rows else pd.DataFrame(
        columns=["fold", "survivor", "dropped", "relationship", "family", "correlation"]
    )
    correlation_frame.to_csv(output_dir / "correlation_clusters.csv", index=False)
    pd.DataFrame(comparison_rows).to_csv(output_dir / "dedup_comparison.csv", index=False)
    del cluster_rows
    gc.collect()

    ablation_fold, ablation_daily, ablation_summary = evaluate_family_ablation(
        alpha158, custom, labels, splits, seeds=seeds, max_estimators=max_estimators,
    )
    ablation_fold.to_csv(output_dir / "family_ablation_fold_metrics.csv", index=False)
    ablation_daily.to_csv(output_dir / "family_ablation_daily_rank_ic.csv", index=False)
    ablation_summary.to_csv(output_dir / "family_ablation_summary.csv", index=False)
    permutation_daily, permutation_summary = evaluate_family_permutation(
        alpha158, custom, labels, splits, seeds=seeds, max_estimators=max_estimators,
    )
    permutation_daily.to_csv(output_dir / "family_permutation_daily.csv", index=False)
    permutation_summary.to_csv(output_dir / "family_permutation.csv", index=False)
    decisions = family_decision_table(ablation_summary, permutation_summary, custom)
    decisions.to_csv(output_dir / "family_decision_table.csv", index=False)
    return decisions


def _daily_preprocess(features: pd.DataFrame, mode: str) -> pd.DataFrame:
    """Apply a date-local feature transform without fitting on future dates."""
    # Use float64 output so percentile/rank transforms can be assigned back to
    # Qlib's float32 columns without pandas dtype warnings or truncation.
    frame = features.replace([np.inf, -np.inf], np.nan).astype(np.float64, copy=True)
    if mode == "raw":
        return frame
    if mode not in {"winsorized", "percentile_rank"}:
        raise ValueError(f"Unknown feature preprocessing mode: {mode}")
    result = frame.copy()
    for _, positions in frame.groupby(level="date", sort=False).groups.items():
        group = frame.loc[positions]
        if mode == "winsorized":
            low = group.quantile(0.01, numeric_only=True)
            high = group.quantile(0.99, numeric_only=True)
            result.loc[positions] = group.clip(lower=low, upper=high, axis="columns")
        else:
            result.loc[positions] = group.rank(pct=True, method="average")
    return result


def _relevance_labels(labels: pd.Series, bins: int) -> pd.Series:
    """Convert returns to within-date integer relevance labels for LGBMRanker."""
    if bins < 2:
        raise ValueError("rank_bins must be at least two")
    result = labels.copy().astype(float)
    for _, positions in labels.groupby(level="date", sort=False).groups.items():
        values = labels.loc[positions]
        ranks = values.rank(method="first", pct=True)
        result.loc[positions] = np.floor(ranks * bins).clip(0, bins - 1)
    return result.astype(int)


def _fit_model_variant(
    X: pd.DataFrame,
    y: pd.Series,
    *,
    seed: int,
    n_estimators: int,
    params: dict,
    objective: str = "regression",
    rank_bins: int = 5,
):
    """Fit regression or ranking LightGBM with explicit group invariants."""
    if objective == "regression":
        return _fit_model(X, y, seed=seed, n_estimators=n_estimators, params=params)
    try:
        from lightgbm import LGBMRanker
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise RuntimeError("lightgbm is required for ranking robustness experiments") from exc
    ordered_index = X.index
    if not ordered_index.equals(ordered_index.sort_values()):
        raise ValueError("Ranking inputs must be sorted by (date, symbol)")
    group_sizes = X.groupby(level="date", sort=False).size().to_numpy(dtype=int).tolist()
    if sum(group_sizes) != len(X):
        raise ValueError("sum(group_sizes) must equal the number of ranking rows")
    relevance = _relevance_labels(y, rank_bins)
    if not relevance.index.equals(X.index):
        raise ValueError("Ranking relevance labels are not aligned with feature index")
    rank_params = dict(params)
    rank_params.update({
        "objective": objective,
        "n_estimators": int(n_estimators),
        "random_state": seed,
        "feature_fraction_seed": seed,
        "bagging_seed": seed,
        "data_random_seed": seed,
    })
    model = LGBMRanker(**rank_params)
    model.fit(X, relevance, group=group_sizes)
    return model


def evaluate_robustness(
    factor_sets: Mapping[str, pd.DataFrame],
    labels: pd.Series,
    splits: list[WalkForwardSplit],
    *,
    seeds: Iterable[int] = (17, 42, 2026),
    max_estimators: int = 800,
    modes: Iterable[str] = ("raw", "winsorized", "percentile_rank"),
    objectives: Iterable[str] = ("regression", "lambdarank", "rank_xendcg"),
    capacities: Mapping[str, Mapping[str, object]] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Evaluate objective, preprocessing and capacity sensitivity (P3)."""
    capacities = capacities or {
        "small": {"num_leaves": 15, "max_depth": 4, "min_child_samples": 100},
        "default": {"num_leaves": 31, "max_depth": 6, "min_child_samples": 100},
        "large": {"num_leaves": 63, "max_depth": 8, "min_child_samples": 50},
    }
    common = labels.index
    for frame in factor_sets.values():
        common = common.intersection(frame.index)
    labels = labels.loc[common].sort_index()
    factor_sets = {
        name: frame.loc[common].sort_index()
        for name, frame in factor_sets.items()
    }
    daily_rows: list[dict[str, object]] = []
    fold_rows: list[dict[str, object]] = []
    # Only one transformed factor set is held at a time.  This matters for the
    # full local panel, where a single 287-column frame is already large.
    for mode in modes:
        for name, raw_features in factor_sets.items():
            features = _daily_preprocess(raw_features, mode)
            for capacity, capacity_params in capacities.items():
                for objective in objectives:
                    objective_params = dict(DEFAULT_LGBM_PARAMS)
                    objective_params.update(capacity_params)
                    objective_params["objective"] = objective
                    for split in splits:
                        train_mask = _mask_for_dates(labels.index, split.train_dates)
                        valid_mask = _mask_for_dates(labels.index, split.valid_dates)
                        for seed in seeds:
                            x_train = features.loc[train_mask]
                            y_train = labels.loc[train_mask]
                            x_valid = features.loc[valid_mask]
                            y_valid = labels.loc[valid_mask]
                            good_train, good_valid = y_train.notna(), y_valid.notna()
                            x_train, y_train = x_train.loc[good_train], y_train.loc[good_train]
                            x_valid, y_valid = x_valid.loc[good_valid], y_valid.loc[good_valid]
                            try:
                                model = _fit_model_variant(
                                    x_train, y_train, seed=int(seed),
                                    n_estimators=max_estimators, params=objective_params,
                                    objective=objective,
                                )
                                prediction = pd.Series(model.predict(x_valid), index=x_valid.index)
                                ic = daily_rank_ic(prediction, y_valid)
                                status, reason = "included", ""
                            except (ValueError, RuntimeError, TypeError) as exc:
                                ic = pd.Series(dtype=float)
                                status, reason = "skipped", str(exc)
                            finally:
                                # Ranking boosters allocate substantially more
                                # native memory than their Python wrapper size.
                                # Release each variant before moving on.
                                if "model" in locals():
                                    _release_model(model)
                                    del model
                                gc.collect()
                            for dt, value in ic.items():
                                daily_rows.append({
                                    "factor_set": name,
                                    "capacity": capacity,
                                    "preprocessing": mode,
                                    "objective": objective,
                                    "seed": int(seed),
                                    "fold": split.fold,
                                    "date": pd.Timestamp(dt),
                                    "rank_ic": float(value),
                                })
                            fold_rows.append({
                                "factor_set": name,
                                "capacity": capacity,
                                "preprocessing": mode,
                                "objective": objective,
                                "seed": int(seed),
                                "fold": split.fold,
                                "status": status,
                                "skipped_reason": reason,
                                "n_oof_days": int(len(ic)),
                                "rank_ic_mean": float(ic.mean()) if len(ic) else np.nan,
                            })
            del features
            gc.collect()
    daily = pd.DataFrame(daily_rows)
    folds = pd.DataFrame(fold_rows)
    if daily.empty:
        return folds, pd.DataFrame(columns=[
            "factor_set", "capacity", "preprocessing", "objective", "rank_ic_mean",
            "n_folds", "seed_std",
        ])
    summary = (
        daily.groupby(["factor_set", "capacity", "preprocessing", "objective"], sort=True)
        .agg(rank_ic_mean=("rank_ic", "mean"), n_oof_days=("date", "nunique"),
             seed_std=("rank_ic", "std"))
        .reset_index()
    )
    included = folds[folds["status"] == "included"]
    fold_count = included.groupby(
        ["factor_set", "capacity", "preprocessing", "objective"], sort=True
    )["fold"].nunique().rename("n_folds").reset_index()
    summary = summary.merge(fold_count, on=["factor_set", "capacity", "preprocessing", "objective"], how="left")
    return folds, summary


def run_p3_analysis(
    *,
    data: pd.DataFrame,
    alpha158: pd.DataFrame,
    custom: pd.DataFrame,
    labels: pd.Series,
    splits: list[WalkForwardSplit],
    output_dir: Path,
    seeds: Iterable[int],
    max_estimators: int,
) -> pd.DataFrame:
    """Persist P3 robustness experiments and the isolated RSRS comparison."""
    seeds = list(seeds)
    robustness_sets = {
        "alpha158": alpha158,
        "alpha158_all_custom": _concat_columns(alpha158, custom),
    }
    robustness_fold, robustness_summary = evaluate_robustness(
        robustness_sets, labels, splits, seeds=seeds, max_estimators=max_estimators,
    )
    robustness_fold.to_csv(output_dir / "robustness_fold_metrics.csv", index=False)
    robustness_summary.to_csv(output_dir / "robustness_summary.csv", index=False)

    from trading_system.factors.rsrs import RSRSFactorGenerator

    rsrs = normalize_features(RSRSFactorGenerator(data).compute_all())
    rsrs_sets = {
        "alpha158": alpha158,
        "alpha158_all_custom": _concat_columns(alpha158, custom),
        "alpha158_all_custom_rsrs": _concat_columns(alpha158, custom, rsrs),
    }
    rsrs_fold, rsrs_daily, rsrs_summary, _ = evaluate_factor_sets(
        rsrs_sets, labels, splits, seeds=seeds, max_estimators=max_estimators,
    )
    rsrs_fold.to_csv(output_dir / "rsrs_fold_metrics.csv", index=False)
    rsrs_daily.to_csv(output_dir / "rsrs_daily_rank_ic.csv", index=False)
    rsrs_summary.to_csv(output_dir / "rsrs_robustness.csv", index=False)
    coverage = pd.DataFrame({
        "factor_set": list(rsrs_sets),
        "n_features": [frame.shape[1] for frame in rsrs_sets.values()],
        "coverage": [float(frame.notna().mean().mean()) for frame in rsrs_sets.values()],
    })
    coverage.to_csv(output_dir / "rsrs_coverage.csv", index=False)
    return robustness_summary


def git_metadata() -> dict[str, str | bool]:
    """Capture reproducibility metadata without mutating the repository."""
    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        dirty = bool(subprocess.check_output(["git", "status", "--porcelain"], text=True).strip())
    except (OSError, subprocess.CalledProcessError):
        return {"commit": "unknown", "dirty": True}
    return {"commit": commit, "dirty": dirty}


def save_frame(frame: pd.DataFrame, path: Path) -> str:
    """Write parquet when available, otherwise a same-stem CSV fallback."""
    try:
        frame.to_parquet(path, index=False)
        return str(path)
    except (ImportError, ValueError):
        fallback = path.with_suffix(".csv")
        frame.to_csv(fallback, index=False)
        return str(fallback)


def write_report(
    output_dir: Path,
    summary: pd.DataFrame,
    metadata: dict,
    *,
    family_decisions: pd.DataFrame | None = None,
    robustness_summary: pd.DataFrame | None = None,
) -> Path:
    lines = [
        "# LGBM Factor Effectiveness Report",
        "",
        f"Generated: {metadata['generated_at']}",
        f"Label: `{metadata['label']}`",
        "",
        "## Factor-set comparison",
        "",
        summary.to_markdown(index=False),
        "",
        "Delta is paired daily OOF RankIC relative to Alpha158. The 95% CI uses a 20-trading-day block bootstrap (2,000 resamples) after averaging repeated seeds within each date.",
        "The universe is a static local panel unless point-in-time membership is supplied separately; this is not a historical CSI300 claim.",
        "",
        "## P2 family decisions",
        "",
        (
            family_decisions.to_markdown(index=False)
            if family_decisions is not None and not family_decisions.empty
            else "P2 was not run for this artifact; no family is promoted."
        ),
        "",
        "## P3 robustness",
        "",
        (
            robustness_summary.to_markdown(index=False)
            if robustness_summary is not None and not robustness_summary.empty
            else "P3 was not run for this artifact."
        ),
        "Trading strategy, portfolio, cost, and signal metrics are intentionally not included.",
    ]
    path = output_dir / "report.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def run_experiment(
    *,
    data: pd.DataFrame,
    factor_sets: dict[str, pd.DataFrame],
    start: str,
    end: str,
    validation_years: Iterable[int],
    output_dir: Path,
    seeds: Iterable[int],
    max_estimators: int,
    min_train_days: int,
    requested_factor_sets: list[str],
    horizon: int = 5,
    run_p2: bool = False,
    run_p3: bool = False,
) -> Path:
    """Run, persist and report one reproducible experiment."""
    validation_years = list(validation_years)
    seeds = list(seeds)
    labels = forward_close_return(data, horizon=horizon)
    labels = labels[(labels.index.get_level_values("date") >= pd.Timestamp(data.index.get_level_values("date").min()))
                    & (labels.index.get_level_values("date") <= pd.Timestamp(end))]
    label_samples_before_common = len(labels)
    common = labels.index
    for features in factor_sets.values():
        common = common.intersection(features.index)
    common = common[(common.get_level_values("date") >= pd.Timestamp(data.index.get_level_values("date").min()))
                    & (common.get_level_values("date") <= pd.Timestamp(end))]
    labels = labels.loc[common]
    splits = make_purged_walk_forward_splits(
        common.get_level_values("date").unique(),
        validation_years=validation_years,
        train_start=start,
        purge_days=5,
        min_train_days=min_train_days,
    )
    if not splits:
        raise RuntimeError("No walk-forward split satisfies the requested history")
    output_dir.mkdir(parents=True, exist_ok=False)
    snapshot = DataSnapshotSpec(
        source="effectiveness_panel",
        start=start,
        end=end,
        fields=tuple(map(str, data.select_dtypes(include=[np.number]).columns)),
        universe_id="static_panel",
        adjustment="as_supplied",
    )
    library_artifacts = register_factor_library_sets(
        factor_sets,
        data_snapshot_id=snapshot.snapshot_id,
    )
    (output_dir / "factor_libraries.json").write_text(
        json.dumps(
            {
                "data_snapshot_id": snapshot.snapshot_id,
                "libraries": {
                    name: artifact.to_manifest()
                    for name, artifact in library_artifacts.items()
                },
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    unique_dates = pd.DatetimeIndex(common.get_level_values("date").unique()).sort_values()
    split_lookup = {split.fold: split for split in splits}
    split_audit_rows = []
    for year in validation_years:
        fold = str(int(year))
        valid_dates = unique_dates[unique_dates.year == int(year)]
        split = split_lookup.get(fold)
        if split is not None:
            split_audit_rows.append({
                "fold": fold,
                "status": "included",
                "reason": "",
                "train_start": split.train_dates.min().date(),
                "train_end": split.train_dates.max().date(),
                "purge_start": split.purge_dates.min().date(),
                "purge_end": split.purge_dates.max().date(),
                "valid_start": split.valid_dates.min().date(),
                "valid_end": split.valid_dates.max().date(),
            })
            continue
        if len(valid_dates) == 0:
            reason = "no_validation_dates"
        else:
            pre_valid = unique_dates[unique_dates < valid_dates[0]]
            train_days = max(0, len(pre_valid) - 5)
            reason = "insufficient_pre_validation_dates" if len(pre_valid) <= 5 else (
                f"train_days_{train_days}_below_min_{min_train_days}"
            )
        split_audit_rows.append({
            "fold": fold,
            "status": "skipped",
            "reason": reason,
            "train_start": None,
            "train_end": None,
            "purge_start": None,
            "purge_end": None,
            "valid_start": valid_dates.min().date() if len(valid_dates) else None,
            "valid_end": valid_dates.max().date() if len(valid_dates) else None,
        })
    pd.DataFrame(split_audit_rows).to_csv(output_dir / "split_audit.csv", index=False)
    manifest_frames = []
    for name, features in factor_sets.items():
        source = (
            "alpha158"
            if name == "alpha158"
            else "alpha158_control"
            if name == "n2_duplicate_alpha158"
            else "custom_control"
            if name == "n1_shuffled_custom"
            else "custom"
        )
        formula_version = "qlib_alpha158" if source == "alpha158" else (
            "control_duplicate_v1" if name == "n2_duplicate_alpha158" else (
                "control_shuffle_v1" if name == "n1_shuffled_custom" else "corrected_panel_v1"
            )
        )
        manifest_frames.append(build_factor_manifest(
            features,
            source=source,
            formula_version=formula_version,
            required_fields="" if source.startswith("alpha158") else "open,close,high,low,volume,amount",
            experimental=name.startswith("n1_") or name.startswith("n2_"),
        ).assign(factor_set=name))
    manifest = pd.concat(manifest_frames, ignore_index=True)
    for name, features in factor_sets.items():
        validate_factor_manifest(features, manifest.loc[manifest["factor_set"] == name])
    manifest.to_csv(output_dir / "factor_manifest.csv", index=False)
    factor_coverage_rows = []
    for factor_set, features in factor_sets.items():
        for factor_name in features.columns:
            valid = features[factor_name].notna()
            dates = valid.groupby(level="date").any()
            valid_dates = dates[dates].index
            factor_coverage_rows.append({
                "factor_set": factor_set,
                "factor_name": factor_name,
                "availability": float(valid.mean()),
                "first_valid_date": valid_dates.min().date() if len(valid_dates) else None,
                "last_valid_date": valid_dates.max().date() if len(valid_dates) else None,
            })
    pd.DataFrame(factor_coverage_rows).to_csv(output_dir / "factor_coverage.csv", index=False)
    fold_metrics, daily, summary, predictions = evaluate_factor_sets(
        factor_sets,
        labels,
        splits,
        seeds=seeds,
        max_estimators=max_estimators,
    )
    oof_index_hash = validate_oof_predictions(predictions)
    fold_metrics.to_csv(output_dir / "fold_metrics.csv", index=False)
    daily.to_csv(output_dir / "daily_rank_ic.csv", index=False)
    save_frame(daily, output_dir / "daily_rank_ic.parquet")
    save_frame(predictions, output_dir / "oof_predictions.parquet")
    summary.to_csv(output_dir / "factor_set_comparison.csv", index=False)
    family_decisions = None
    robustness_summary = None
    alpha158_features = factor_sets.get("alpha158")
    custom_features = factor_sets.get("all_custom")
    if run_p2 and alpha158_features is not None and custom_features is not None:
        family_decisions = run_p2_analysis(
            alpha158=alpha158_features,
            custom=custom_features,
            labels=labels,
            splits=splits,
            output_dir=output_dir,
            seeds=seeds,
            max_estimators=max_estimators,
        )
    else:
        pd.DataFrame(columns=["family", "permutation_delta_rank_ic"]).to_csv(
            output_dir / "family_permutation.csv", index=False
        )
        if run_p2:
            (output_dir / "p2_skipped_reason.txt").write_text(
                "P2 requires both alpha158 and all_custom factor sets.\n", encoding="utf-8"
            )
    if run_p3 and alpha158_features is not None and custom_features is not None:
        robustness_summary = run_p3_analysis(
            data=data,
            alpha158=alpha158_features,
            custom=custom_features,
            labels=labels,
            splits=splits,
            output_dir=output_dir,
            seeds=seeds,
            max_estimators=max_estimators,
        )
    elif run_p3:
        (output_dir / "p3_skipped_reason.txt").write_text(
            "P3 requires both alpha158 and all_custom factor sets.\n", encoding="utf-8"
        )
    metadata = {
        **git_metadata(),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "label": f"close[t+{horizon}] / close[t] - 1",
        "requested_start": start,
        "requested_end": end,
        "validation_years": list(validation_years),
        "factor_sets": requested_factor_sets,
        "data_snapshot_id": snapshot.snapshot_id,
        "factor_library_ids": {
            name: artifact.library_id for name, artifact in library_artifacts.items()
        },
        "oof_index_hash": oof_index_hash,
        "common_samples": int(len(common)),
        "common_days": int(common.get_level_values("date").nunique()),
        "seeds": list(seeds),
        "max_estimators": max_estimators,
        "purge_days": 5,
        "horizon": horizon,
        "universe": "static_universe_requires_point_in_time_membership_audit",
        "lgbm_params": {**DEFAULT_LGBM_PARAMS, "n_estimators": max_estimators},
        "feature_lists": {
            name: [str(column) for column in features.columns]
            for name, features in factor_sets.items()
        },
        "feature_na_policy": "common_label_valid_index_plus_lgbm_native_missing",
        "weighting": "1 / valid_symbols_per_date",
        "completed_stages": {
            "p0": True,
            "p1": True,
            "p2": bool(family_decisions is not None),
            "p3": bool(robustness_summary is not None),
            "p4": False,
        },
        "panel_hash": hashlib.sha256(
            pd.util.hash_pandas_object(data.sort_index(), index=True).to_numpy().tobytes()
        ).hexdigest(),
        "universe_hash": hashlib.sha256(
            "\n".join(sorted(map(str, data.index.get_level_values("symbol").unique()))).encode()
        ).hexdigest(),
    }
    (output_dir / "config.json").write_text(json.dumps(metadata, indent=2, default=str), encoding="utf-8")
    numeric = data.select_dtypes(include=[np.number])
    daily_counts = data.reset_index().groupby("date")["symbol"].nunique()
    panel_hash = hashlib.sha256(
        pd.util.hash_pandas_object(data.sort_index(), index=True).to_numpy().tobytes()
    ).hexdigest()
    universe_hash = hashlib.sha256(
        "\n".join(sorted(map(str, data.index.get_level_values("symbol").unique()))).encode()
    ).hexdigest()
    factor_coverage = {}
    for name, features in factor_sets.items():
        valid_rows = features.notna().any(axis=1)
        valid_dates = valid_rows.groupby(level="date").any()
        factor_coverage[name] = {
            "n_features": int(features.shape[1]),
            "valid_ratio_mean": float(features.notna().mean().mean()),
            "first_valid_date": str(valid_dates[valid_dates].index.min().date()) if valid_dates.any() else None,
            "last_valid_date": str(valid_dates[valid_dates].index.max().date()) if valid_dates.any() else None,
        }
    audit = {
        "data_start": str(data.index.get_level_values("date").min().date()),
        "data_end": str(data.index.get_level_values("date").max().date()),
        "n_symbols": int(data.index.get_level_values("symbol").nunique()),
        "n_days": int(data.index.get_level_values("date").nunique()),
        "rows": int(len(data)),
        "panel_hash": panel_hash,
        "universe_hash": universe_hash,
        "columns": list(data.columns),
        "missing_ratio": data.isna().mean(numeric_only=False).to_dict(),
        "zero_ratio": (numeric == 0).mean().to_dict(),
        "infinite_ratio": np.isinf(numeric).mean().to_dict() if not numeric.empty else {},
        "daily_symbol_count": {
            "min": int(daily_counts.min()),
            "median": float(daily_counts.median()),
            "max": int(daily_counts.max()),
        },
        "universe": "static_universe_requires_point_in_time_membership_audit",
        "universe_definition": "symbol_union_in_the_supplied_local_panel",
        "universe_definition_file": None,
        "point_in_time_membership": False,
        "adjustment": "not_recorded_in_local_panel",
        "data_updated_at": None,
        "factor_coverage": factor_coverage,
        "common_sample_rows": int(len(common)),
        "common_sample_ratio_of_labels": float(len(common) / label_samples_before_common)
        if label_samples_before_common else 0.0,
    }
    (output_dir / "data_audit.json").write_text(json.dumps(audit, indent=2, default=str), encoding="utf-8")
    write_report(
        output_dir,
        summary,
        metadata,
        family_decisions=family_decisions,
        robustness_summary=robustness_summary,
    )
    return output_dir


__all__ = [
    "FACTOR_SET_NAMES",
    "build_factor_sets",
    "build_custom_factor_sets",
    "DEFAULT_LGBM_PARAMS",
    "daily_rank_ic",
    "daily_pearson_ic",
    "evaluate_factor_sets",
    "build_family_ablation_sets",
    "deterministic_deduplicate",
    "cross_sectional_correlation_deduplicate",
    "evaluate_family_ablation",
    "evaluate_family_permutation",
    "family_columns",
    "family_decision_table",
    "run_p2_analysis",
    "evaluate_robustness",
    "run_p3_analysis",
    "normalize_panel",
    "run_experiment",
    "summarize_daily_rank_ic",
]
