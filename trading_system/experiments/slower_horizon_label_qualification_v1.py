"""Qualification of execution-aligned slower-horizon labels.

The experiment in this module has one free axis only: the label horizon.  The
factor matrix, LightGBM configuration, expanding folds, seeds and universe are
all inherited from the frozen FactorLibrary_v2 model artifact.  The runner is
deliberately self-contained so that the label formula and the horizon-specific
purge audit are easy to inspect.

No strategy or production artifact is changed by this module.
"""

from __future__ import annotations

import gc
import hashlib
import json
import subprocess
import warnings
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Mapping

import numpy as np
import pandas as pd
from scipy.stats import rankdata

from trading_system.data import load_market_data
from trading_system.experiments.factor_family_challenger import (
    DEFAULT_LGBM_PARAMS,
    _date_mask,
    _fit_model,
    _release_model,
)
from trading_system.experiments.factor_library_v2 import _new_output_dir
from trading_system.validation import WalkForwardSplit, make_purged_walk_forward_splits


HORIZONS = (5, 10, 20)
SEEDS = (17, 42, 2026)
VALIDATION_YEARS = (2021, 2022, 2023, 2024, 2025)
MAX_ESTIMATORS = 800
BLOCK_SIZE = 20
N_BOOTSTRAPS = 2000
BOOTSTRAP_SEED = 20260815
PRICE_LT_100_FILTER_STATUS = "BLOCKED"
FROZEN_MODEL_RUN = Path(
    "experiment_store/lgbm_capacity_qualification_v2_20260820_234840"
)


class LeakageFailure(RuntimeError):
    """Raised when a label end timestamp reaches the validation boundary."""


def _json_default(value: object) -> object:
    if isinstance(value, (np.integer, np.floating)):
        return value.item()
    if isinstance(value, (pd.Timestamp, datetime)):
        return value.isoformat()
    if isinstance(value, np.ndarray):
        return value.tolist()
    raise TypeError(f"not JSON serializable: {type(value).__name__}")


def _write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, default=_json_default),
        encoding="utf-8",
    )


def _git_metadata() -> dict[str, Any]:
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL
        ).strip()
        status = subprocess.check_output(
            ["git", "status", "--short"], text=True, stderr=subprocess.DEVNULL
        )
        return {"commit": commit, "dirty": bool(status.strip())}
    except (OSError, subprocess.CalledProcessError):
        return {"commit": None, "dirty": None}


def _normalise_raw(raw: pd.DataFrame) -> pd.DataFrame:
    """Return the project-wide ``date/symbol`` panel without changing values."""
    if isinstance(raw.index, pd.MultiIndex):
        result = raw.copy()
        names = list(result.index.names)
        date_name = "date" if "date" in names else "datetime"
        symbol_name = "symbol" if "symbol" in names else "instrument"
        result.index = result.index.set_names([date_name, symbol_name])
        if date_name != "date" or symbol_name != "symbol":
            result.index = result.index.set_names(["date", "symbol"])
        return result.sort_index()
    required = {"date", "symbol"}
    missing = sorted(required - set(raw.columns))
    if missing:
        raise ValueError(f"raw panel is missing columns: {missing}")
    result = raw.copy()
    result["date"] = pd.to_datetime(result["date"])
    return result.set_index(["date", "symbol"]).sort_index()


def _normalise_features(features: pd.DataFrame) -> pd.DataFrame:
    if not isinstance(features.index, pd.MultiIndex) or features.index.nlevels != 2:
        raise TypeError("frozen features must use a two-level panel MultiIndex")
    result = features.copy()
    result.index = result.index.set_names(["date", "symbol"])
    result.index = pd.MultiIndex.from_arrays(
        [pd.to_datetime(result.index.get_level_values("date")),
         result.index.get_level_values("symbol").astype(str)],
        names=["date", "symbol"],
    )
    if not result.columns.is_unique:
        raise ValueError("frozen feature matrix contains duplicate columns")
    return result.sort_index()


def execution_aligned_label(
    raw: pd.DataFrame,
    horizon: int,
) -> tuple[pd.Series, pd.Series]:
    """Build ``close[t+H] / open[t+1] - 1`` instrument by instrument.

    The second returned series contains the actual signal-to-exit timestamp for
    each row.  It is used for the purge audit rather than inferred from a
    calendar offset.
    """
    if horizon not in HORIZONS:
        raise ValueError(f"only horizons {HORIZONS} are registered")
    panel = _normalise_raw(raw)
    for column in ("open", "close"):
        if column not in panel.columns:
            raise KeyError(f"raw panel must contain {column}")
    open_next = panel["open"].groupby(level="symbol", sort=False).shift(-1)
    close_end = panel["close"].groupby(level="symbol", sort=False).shift(-horizon)
    end_dates = pd.Series(
        panel.index.get_level_values("date"), index=panel.index, name="label_end_date"
    ).groupby(level="symbol", sort=False).shift(-horizon)
    labels = close_end.div(open_next.replace(0.0, np.nan)).sub(1.0)
    labels.name = f"L{horizon}"
    labels = labels.replace([np.inf, -np.inf], np.nan)
    end_dates = pd.to_datetime(end_dates)
    valid = labels.notna() & end_dates.notna()
    return labels.loc[valid].sort_index(), end_dates.loc[valid].sort_index()


def _label_audit_frame(
    raw: pd.DataFrame,
    horizon: int,
    labels: pd.Series,
    end_dates: pd.Series,
    sample_size: int = 100,
) -> pd.DataFrame:
    """Create a deterministic row-level formula audit for one horizon."""
    panel = _normalise_raw(raw)
    valid_index = labels.index.intersection(panel.index).sort_values()
    if len(valid_index) < sample_size:
        raise RuntimeError(f"L{horizon} has fewer than {sample_size} audit rows")
    positions = np.linspace(0, len(valid_index) - 1, sample_size, dtype=int)
    sampled = valid_index[positions]
    rows = []
    for date, symbol in sampled:
        signal_date = pd.Timestamp(date)
        instrument_rows = panel.xs(symbol, level="symbol").sort_index()
        dates = instrument_rows.index
        signal_pos = dates.get_loc(signal_date)
        open_value = float(instrument_rows.iloc[signal_pos + 1]["open"])
        close_value = float(instrument_rows.iloc[signal_pos + horizon]["close"])
        computed = close_value / open_value - 1.0
        label_value = float(labels.loc[(signal_date, symbol)])
        end_date = pd.Timestamp(end_dates.loc[(signal_date, symbol)])
        rows.append(
            {
                "horizon": horizon,
                "instrument": str(symbol),
                "signal_date": signal_date,
                "open_t1": open_value,
                "close_tH": close_value,
                "label_end_date": end_date,
                "computed_label": computed,
                "label_value": label_value,
                "audit_error": computed - label_value,
                "audit_pass": bool(np.isclose(computed, label_value, atol=1e-12, rtol=1e-12)),
            }
        )
    result = pd.DataFrame(rows)
    if not bool(result["audit_pass"].all()):
        raise RuntimeError(f"L{horizon} label audit failed")
    return result


def build_label_set(
    raw: pd.DataFrame,
    *,
    sample_size: int = 100,
) -> tuple[dict[int, pd.Series], dict[int, pd.Series], pd.DataFrame]:
    """Build exactly L5/L10/L20 and their deterministic audit rows."""
    labels: dict[int, pd.Series] = {}
    end_dates: dict[int, pd.Series] = {}
    audits: list[pd.DataFrame] = []
    for horizon in HORIZONS:
        label, end_date = execution_aligned_label(raw, horizon)
        labels[horizon] = label
        end_dates[horizon] = end_date
        audits.append(_label_audit_frame(raw, horizon, label, end_date, sample_size))
    return labels, end_dates, pd.concat(audits, ignore_index=True)


def _inner_dates(
    split: WalkForwardSplit,
    horizon: int,
) -> tuple[pd.DatetimeIndex, pd.DatetimeIndex]:
    """Use the frozen time-ordered inner split with a horizon-specific purge."""
    train_dates = split.train_dates
    inner_valid_start = train_dates[-min(252, max(1, len(train_dates) // 5))]
    before = train_dates[train_dates < inner_valid_start]
    if len(before) <= horizon:
        return train_dates[:-horizon], train_dates[-1:]
    return before[:-horizon], train_dates[train_dates >= inner_valid_start]


def _safe_spearman(left: np.ndarray, right: np.ndarray) -> float:
    valid = np.isfinite(left) & np.isfinite(right)
    if valid.sum() < 3:
        return np.nan
    x = left[valid]
    y = right[valid]
    if np.unique(x).size < 2 or np.unique(y).size < 2:
        return np.nan
    return float(np.corrcoef(rankdata(x, method="average"), rankdata(y, method="average"))[0, 1])


def _date_weights(index: pd.MultiIndex) -> np.ndarray:
    counts = pd.Series(index.get_level_values("date"), index=index).groupby(level="date").transform("size")
    return 1.0 / counts.to_numpy(dtype=float)


def _daily_metrics(prediction: pd.Series, label: pd.Series) -> pd.DataFrame:
    common = prediction.index.intersection(label.index).sort_values()
    frame = pd.DataFrame({"prediction": prediction.reindex(common), "label": label.reindex(common)})
    rows: list[dict[str, Any]] = []
    for date, group in frame.groupby(level="date", sort=True):
        valid = group.replace([np.inf, -np.inf], np.nan).dropna()
        rank_ic = _safe_spearman(valid["prediction"].to_numpy(), valid["label"].to_numpy())
        pearson = np.nan
        if len(valid) >= 3 and valid["prediction"].nunique() > 1 and valid["label"].nunique() > 1:
            pearson = float(valid["prediction"].corr(valid["label"]))
        rows.append(
            {
                "date": pd.Timestamp(date),
                "rank_ic": rank_ic,
                "pearson_ic": pearson,
                "prediction_coverage": float(group["prediction"].notna().mean()),
                "score_std": float(valid["prediction"].std(ddof=0)) if len(valid) else np.nan,
                "unique_score_count": int(valid["prediction"].nunique()),
                "n_rows": int(len(group)),
            }
        )
    return pd.DataFrame(rows)


def _mean_rank_ic(prediction: pd.Series, label: pd.Series) -> float:
    values = _daily_metrics(prediction, label)["rank_ic"].dropna()
    return float(values.mean()) if len(values) else np.nan


def _causal_train_mask(
    index: pd.MultiIndex,
    end_dates: pd.Series,
    train_dates: pd.DatetimeIndex,
    validation_start: pd.Timestamp,
) -> np.ndarray:
    """Keep only train rows whose actual label end precedes validation."""
    signal_mask = index.get_level_values("date").isin(train_dates)
    end_values = pd.to_datetime(end_dates.reindex(index)).to_numpy()
    return signal_mask & pd.notna(end_values) & (end_values < validation_start)


def _tree_structure_stats(booster: Any, iteration: int) -> dict[str, float]:
    """Return actual tree geometry for the selected prefix of a booster."""
    try:
        dumped = booster.dump_model(num_iteration=iteration)
    except TypeError:
        dumped = booster.dump_model()
    depths: list[int] = []
    leaves: list[int] = []
    max_depths: list[int] = []

    def walk(node: Mapping[str, Any], depth: int) -> int:
        if "leaf_value" in node:
            return 1
        depths.append(depth)
        return walk(node["left_child"], depth + 1) + walk(node["right_child"], depth + 1)

    for tree in dumped.get("tree_info", []):
        before = len(depths)
        leaves.append(walk(tree["tree_structure"], 0))
        tree_depths = depths[before:]
        max_depths.append(max(tree_depths, default=0))
    return {
        "selected_tree_count": float(iteration),
        "actual_average_leaves": float(np.mean(leaves)) if leaves else 0.0,
        "actual_max_depth": float(max(max_depths, default=0)),
        "average_split_depth": float(np.mean(depths)) if depths else 0.0,
    }


def _fit_inner(
    features: pd.DataFrame,
    labels: pd.Series,
    end_dates: pd.Series,
    split: WalkForwardSplit,
    horizon: int,
    seed: int,
) -> tuple[int, float]:
    train_dates, valid_dates = _inner_dates(split, horizon)
    train_mask = _causal_train_mask(
        features.index, end_dates, train_dates, pd.Timestamp(valid_dates[0])
    )
    valid_mask = _date_mask(features.index, valid_dates)
    x_train = features.loc[train_mask]
    y_train = labels.reindex(x_train.index).dropna()
    x_train = x_train.reindex(y_train.index)
    x_valid = features.loc[valid_mask]
    y_valid = labels.reindex(x_valid.index).dropna()
    x_valid = x_valid.reindex(y_valid.index)
    if len(x_train) < 100 or len(x_valid) < 30:
        return MAX_ESTIMATORS, np.nan
    model = _fit_model(
        x_train,
        y_train,
        seed=seed,
        n_estimators=MAX_ESTIMATORS,
        params=dict(DEFAULT_LGBM_PARAMS),
        eval_set=(x_valid, y_valid),
    )
    iteration = max(1, int(getattr(model, "best_iteration_", MAX_ESTIMATORS) or MAX_ESTIMATORS))
    prediction = pd.Series(model.predict(x_valid, num_iteration=iteration), index=x_valid.index)
    inner_rank_ic = _mean_rank_ic(prediction, y_valid)
    _release_model(model)
    del model, prediction
    gc.collect()
    return iteration, inner_rank_ic


def _fit_outer(
    horizon: int,
    features: pd.DataFrame,
    labels: pd.Series,
    end_dates: pd.Series,
    splits: list[WalkForwardSplit],
    iterations: Mapping[tuple[str, int], tuple[int, float]],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    predictions: list[dict[str, Any]] = []
    complexity: list[dict[str, Any]] = []
    importance: list[dict[str, Any]] = []
    for split in splits:
        train_mask = _causal_train_mask(
            features.index, end_dates, split.train_dates, pd.Timestamp(split.valid_dates[0])
        )
        valid_mask = _date_mask(features.index, split.valid_dates)
        for seed in SEEDS:
            x_train = features.loc[train_mask]
            y_train = labels.reindex(x_train.index).dropna()
            x_train = x_train.reindex(y_train.index)
            x_valid = features.loc[valid_mask]
            y_valid = labels.reindex(x_valid.index).dropna()
            x_valid = x_valid.reindex(y_valid.index)
            iteration, inner_rank_ic = iterations[(split.fold, seed)]
            iteration = int(iteration)
            model = _fit_model(
                x_train,
                y_train,
                seed=seed,
                n_estimators=iteration,
                params=dict(DEFAULT_LGBM_PARAMS),
            )
            train_prediction = pd.Series(
                model.predict(x_train, num_iteration=iteration), index=x_train.index
            )
            valid_prediction = pd.Series(
                model.predict(x_valid, num_iteration=iteration), index=x_valid.index
            )
            train_rank_ic = _mean_rank_ic(train_prediction, y_train)
            outer_rank_ic = _mean_rank_ic(valid_prediction, y_valid)
            booster = getattr(model, "booster_", None)
            structure = _tree_structure_stats(booster, iteration) if booster is not None else {
                "selected_tree_count": float(iteration),
                "actual_average_leaves": np.nan,
                "actual_max_depth": np.nan,
                "average_split_depth": np.nan,
            }
            if booster is not None:
                gains = booster.feature_importance(importance_type="gain")
                splits_used = booster.feature_importance(importance_type="split")
                names = list(booster.feature_name())
                gain_total = float(gains.sum())
                split_total = float(splits_used.sum())
                gain_order = np.argsort(-gains, kind="stable")
                split_order = np.argsort(-splits_used, kind="stable")
                gain_rank = np.empty(len(gains), dtype=int)
                split_rank = np.empty(len(splits_used), dtype=int)
                gain_rank[gain_order] = np.arange(1, len(gains) + 1)
                split_rank[split_order] = np.arange(1, len(splits_used) + 1)
                for position, feature in enumerate(names):
                    importance.append(
                        {
                            "horizon": horizon,
                            "fold": split.fold,
                            "seed": seed,
                            "feature": feature,
                            "gain": float(gains[position]),
                            "gain_share": float(gains[position] / gain_total) if gain_total else 0.0,
                            "gain_rank": int(gain_rank[position]),
                            "split": int(splits_used[position]),
                            "split_share": float(splits_used[position] / split_total) if split_total else 0.0,
                            "split_rank": int(split_rank[position]),
                        }
                    )
            valid_frame = valid_prediction.rename("prediction").to_frame()
            valid_frame["label"] = y_valid
            valid_frame = valid_frame.reset_index().rename(columns={"symbol": "instrument"})
            valid_frame["horizon"] = horizon
            valid_frame["fold"] = split.fold
            valid_frame["seed"] = seed
            predictions.extend(valid_frame.to_dict("records"))
            train_metrics = _daily_metrics(train_prediction, y_train)
            valid_metrics = _daily_metrics(valid_prediction, y_valid)
            complexity.append(
                {
                    "horizon": horizon,
                    "fold": split.fold,
                    "seed": seed,
                    "selected_tree_count": int(iteration),
                    "actual_average_leaves": structure["actual_average_leaves"],
                    "actual_max_depth": structure["actual_max_depth"],
                    "average_split_depth": structure["average_split_depth"],
                    "train_rank_ic": float(train_metrics["rank_ic"].mean()),
                    "inner_validation_rank_ic": inner_rank_ic,
                    "outer_oof_rank_ic": float(valid_metrics["rank_ic"].mean()),
                    "train_inner_gap": float(train_metrics["rank_ic"].mean() - inner_rank_ic),
                    "inner_outer_gap": float(inner_rank_ic - valid_metrics["rank_ic"].mean()),
                }
            )
            _release_model(model)
            del model, train_prediction, valid_prediction, valid_frame
            gc.collect()
    return pd.DataFrame(predictions), pd.DataFrame(complexity), pd.DataFrame(importance)


def _mean_seed_predictions(predictions: pd.DataFrame) -> pd.DataFrame:
    keys = ["horizon", "date", "instrument"]
    result = (
        predictions.groupby(keys, as_index=False, sort=True)
        .agg(prediction=("prediction", "mean"), label=("label", "first"))
    )
    result["date"] = pd.to_datetime(result["date"])
    result = result.set_index(["date", "instrument"]).sort_index()
    result.index = result.index.set_names(["date", "instrument"])
    return result


def _scope_frame(predictions: pd.DataFrame, dates: pd.DatetimeIndex | None) -> pd.DataFrame:
    if dates is None:
        return predictions
    return predictions[predictions["date"].isin(dates)]


def _rank_metrics(frame: pd.DataFrame) -> dict[str, Any]:
    frame = frame.copy()
    if "date" in frame.columns:
        frame["date"] = pd.to_datetime(frame["date"])
    index = pd.MultiIndex.from_frame(frame[["date", "instrument"]])
    prediction = pd.Series(frame["prediction"].to_numpy(), index=index)
    label = pd.Series(frame["label"].to_numpy(), index=index)
    daily = _daily_metrics(prediction, label)
    rank = daily["rank_ic"].dropna()
    pearson = daily["pearson_ic"].dropna()
    return {
        "rank_ic": float(rank.mean()) if len(rank) else np.nan,
        "rank_ic_ir": float(rank.mean() / rank.std(ddof=1)) if len(rank) > 1 and rank.std(ddof=1) > 0 else np.nan,
        "pearson_ic": float(pearson.mean()) if len(pearson) else np.nan,
        "daily_rank_ic_std": float(rank.std(ddof=1)) if len(rank) > 1 else np.nan,
        "prediction_coverage": float(daily["prediction_coverage"].mean()) if len(daily) else 0.0,
        "score_std": float(daily["score_std"].mean()) if len(daily) else np.nan,
        "unique_score_count": float(daily["unique_score_count"].mean()) if len(daily) else 0.0,
        "n_rows": int(len(frame)),
        "n_days": int(frame["date"].nunique()),
        "daily": daily,
    }


def _top_tail(frame: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for date, group in frame.groupby("date", sort=True):
        values = group.replace([np.inf, -np.inf], np.nan).dropna(subset=["prediction", "label"])
        if len(values) < 3:
            continue
        ordered = values.sort_values(["prediction", "instrument"], ascending=[False, True])
        n = len(ordered)
        top5 = ordered.head(min(5, n))["label"]
        top10 = ordered.head(min(10, n))["label"]
        top_decile_n = max(1, int(np.ceil(n * 0.10)))
        top_decile = ordered.head(top_decile_n)["label"]
        bottom_decile = ordered.tail(top_decile_n)["label"]
        universe = float(ordered["label"].mean())
        rows.append(
            {
                "date": pd.Timestamp(date),
                "top5_future_label_mean": float(top5.mean()),
                "top10_future_label_mean": float(top10.mean()),
                "top_decile_future_label_mean": float(top_decile.mean()),
                "bottom_decile_future_label_mean": float(bottom_decile.mean()),
                "top_minus_bottom_decile_spread": float(top_decile.mean() - bottom_decile.mean()),
                "top5_minus_universe_mean": float(top5.mean() - universe),
                "top10_minus_universe_mean": float(top10.mean() - universe),
            }
        )
    return pd.DataFrame(rows)


def _persistence(frame: pd.DataFrame) -> dict[str, float]:
    daily = {
        pd.Timestamp(date): group.set_index("instrument")["prediction"]
        for date, group in frame.groupby("date", sort=True)
    }
    dates = sorted(daily)
    adjacent: list[float] = []
    lag5: list[float] = []
    lag10: list[float] = []
    decile_turnover: list[float] = []
    top5_turnover: list[float] = []
    for position, date in enumerate(dates):
        for lag, target in ((1, adjacent), (5, lag5), (10, lag10)):
            if position < lag:
                continue
            aligned = pd.concat([daily[dates[position - lag]], daily[date]], axis=1).dropna()
            if len(aligned) >= 3:
                target.append(_safe_spearman(aligned.iloc[:, 0].to_numpy(), aligned.iloc[:, 1].to_numpy()))
        if position == 0:
            continue
        previous = daily[dates[position - 1]].dropna()
        current = daily[date].dropna()
        common = previous.index.intersection(current.index)
        if len(common) < 3:
            continue
        prev_n = len(previous)
        curr_n = len(current)
        prev_decile = set(previous.nlargest(max(1, int(np.ceil(prev_n * 0.10)))).index)
        curr_decile = set(current.nlargest(max(1, int(np.ceil(curr_n * 0.10)))).index)
        prev_top5 = set(previous.nlargest(min(5, prev_n)).index)
        curr_top5 = set(current.nlargest(min(5, curr_n)).index)
        decile_turnover.append(1.0 - len(prev_decile & curr_decile) / max(1, len(curr_decile)))
        top5_turnover.append(1.0 - len(prev_top5 & curr_top5) / max(1, len(curr_top5)))
    return {
        "adjacent_date_rank_autocorrelation": float(np.nanmean(adjacent)) if adjacent else np.nan,
        "5_day_lag_rank_correlation": float(np.nanmean(lag5)) if lag5 else np.nan,
        "10_day_lag_rank_correlation": float(np.nanmean(lag10)) if lag10 else np.nan,
        "top_decile_membership_turnover": float(np.nanmean(decile_turnover)) if decile_turnover else np.nan,
        "top5_membership_turnover": float(np.nanmean(top5_turnover)) if top5_turnover else np.nan,
    }


def _bootstrap_rankic(values: Iterable[float]) -> tuple[float, float, float, int]:
    series = np.asarray(list(values), dtype=float)
    series = series[np.isfinite(series)]
    if len(series) < 2:
        return np.nan, np.nan, np.nan, int(len(series))
    blocks = [series[start : start + BLOCK_SIZE] for start in range(0, len(series), BLOCK_SIZE)]
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    means = np.empty(N_BOOTSTRAPS, dtype=float)
    for position in range(N_BOOTSTRAPS):
        chosen = rng.integers(0, len(blocks), size=len(blocks))
        means[position] = np.concatenate([blocks[index] for index in chosen]).mean()
    return (
        float(series.mean()),
        float(np.quantile(means, 0.025)),
        float(np.quantile(means, 0.975)),
        int((means > 0).mean()),
    )


def _overlap_pair(left: pd.DataFrame, right: pd.DataFrame, left_name: str, right_name: str) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    left_dates = {pd.Timestamp(date): group.set_index("instrument")["prediction"] for date, group in left.groupby("date")}
    right_dates = {pd.Timestamp(date): group.set_index("instrument")["prediction"] for date, group in right.groupby("date")}
    for date in sorted(set(left_dates) & set(right_dates)):
        left_scores = left_dates[date]
        right_scores = right_dates[date]
        aligned = pd.concat([left_scores, right_scores], axis=1).dropna()
        if len(aligned) < 3:
            continue
        k5 = min(5, len(aligned))
        k10 = min(10, len(aligned))
        top5_left = set(aligned.iloc[:, 0].nlargest(k5).index)
        top5_right = set(aligned.iloc[:, 1].nlargest(k5).index)
        top10_left = set(aligned.iloc[:, 0].nlargest(k10).index)
        top10_right = set(aligned.iloc[:, 1].nlargest(k10).index)
        rows.append(
            {
                "left_horizon": left_name,
                "right_horizon": right_name,
                "date": date,
                "spearman": _safe_spearman(aligned.iloc[:, 0].to_numpy(), aligned.iloc[:, 1].to_numpy()),
                "top5_overlap": len(top5_left & top5_right) / max(1, k5),
                "top10_overlap": len(top10_left & top10_right) / max(1, k10),
            }
        )
    return pd.DataFrame(rows)


def _purge_audit(
    labels: Mapping[int, pd.Series],
    end_dates: Mapping[int, pd.Series],
    splits_by_horizon: Mapping[int, list[WalkForwardSplit]],
    features_index: pd.MultiIndex,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    for horizon in HORIZONS:
        for split in splits_by_horizon[horizon]:
            train_index = features_index[features_index.get_level_values("date").isin(split.train_dates)]
            all_train_end = end_dates[horizon].reindex(train_index).dropna()
            valid_dates = split.valid_dates
            first_valid = pd.Timestamp(valid_dates[0])
            overlap_rows = all_train_end[all_train_end >= first_valid]
            train_end = all_train_end[all_train_end < first_valid]
            last_signal = (
                pd.Timestamp(train_end.index.get_level_values("date").max())
                if len(train_end)
                else pd.NaT
            )
            last_label_end = pd.Timestamp(train_end.max()) if len(train_end) else pd.NaT
            overlap = bool(pd.notna(last_label_end) and last_label_end >= first_valid)
            pre_filter_overlap = bool(len(overlap_rows))
            extra_dates = pd.DatetimeIndex(
                overlap_rows.index.get_level_values("date").unique()
            )
            base_purge_dates = set(pd.DatetimeIndex(split.purge_dates))
            actual_purge_days = max(
                horizon,
                len(base_purge_dates | set(extra_dates)),
            )
            row = {
                "horizon": horizon,
                "fold": split.fold,
                "last_training_signal_date": last_signal,
                "last_training_label_end_date": last_label_end,
                "first_validation_signal_date": first_valid,
                "purge_trading_days": int(actual_purge_days),
                "required_purge_trading_days": int(horizon),
                "pre_filter_overlap_rows": int(len(overlap_rows)),
                "extra_purged_signal_dates": int(len(set(extra_dates) - base_purge_dates)),
                "training_rows_removed_for_overlap": int(len(overlap_rows)),
                "actual_training_rows": int(len(train_end)),
                "overlap_check": "FAIL" if overlap else "PASS",
                "pre_filter_overlap_found": "YES" if pre_filter_overlap else "NO",
                "label_end_before_validation": bool(not overlap),
            }
            rows.append(row)
            if overlap:
                failures.append(row)
    if failures:
        raise LeakageFailure(f"LEAKAGE_FAILURE: {failures}")
    return pd.DataFrame(rows)


def _prepare_features(features: pd.DataFrame) -> pd.DataFrame:
    """Apply the frozen daily preprocessing contract in deterministic order.

    The project preprocessor expresses the contract with pandas ``groupby``
    transforms.  On this 580k-row snapshot that implementation is needlessly
    slow because it calls a Python function once per date/column.  The block
    implementation below is algebraically identical: median fill, 5-MAD clip,
    then sample-standard-deviation daily z-score, with no neutralization.
    """
    frame = _normalise_features(features)
    values = frame.replace([np.inf, -np.inf], np.nan).to_numpy(dtype=np.float32, copy=True)
    dates = frame.index.get_level_values("date").to_numpy()
    boundaries = np.flatnonzero(dates[1:] != dates[:-1]) + 1
    starts = np.concatenate(([0], boundaries))
    stops = np.concatenate((boundaries, [len(frame)]))
    for start, stop in zip(starts, stops):
        block = values[start:stop]
        with warnings.catch_warnings(), np.errstate(all="ignore"):
            warnings.simplefilter("ignore", RuntimeWarning)
            medians = np.nanmedian(block, axis=0)
        missing = np.isnan(block)
        fillable = missing & np.isfinite(medians)[None, :]
        if fillable.any():
            block[fillable] = np.broadcast_to(medians, block.shape)[fillable]
        with warnings.catch_warnings(), np.errstate(all="ignore"):
            warnings.simplefilter("ignore", RuntimeWarning)
            mad = np.nanmedian(np.abs(block - medians[None, :]), axis=0)
        clip_columns = np.isfinite(mad) & (mad >= 1e-15)
        if clip_columns.any():
            lower = medians - 5.0 * mad
            upper = medians + 5.0 * mad
            block[:, clip_columns] = np.clip(
                block[:, clip_columns], lower[clip_columns], upper[clip_columns]
            )
        with warnings.catch_warnings(), np.errstate(all="ignore"):
            warnings.simplefilter("ignore", RuntimeWarning)
            means = np.nanmean(block, axis=0)
            scales = np.nanstd(block, axis=0, ddof=1)
        valid_columns = np.isfinite(means) & np.isfinite(scales) & (scales >= 1e-15)
        if valid_columns.any():
            block[:, valid_columns] = (
                block[:, valid_columns] - means[valid_columns]
            ) / scales[valid_columns]
        centered_columns = np.isfinite(means) & np.isfinite(scales) & (scales < 1e-15)
        if centered_columns.any():
            block[:, centered_columns] = block[:, centered_columns] - means[centered_columns]
    return pd.DataFrame(values, index=frame.index, columns=frame.columns)


def load_frozen_inputs(
    frozen_model_run: Path = FROZEN_MODEL_RUN,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Load the approved factor matrix and its matching static snapshot prices."""
    feature_path = frozen_model_run / "frozen_factor_matrix.pkl"
    snapshot_path = frozen_model_run / "data_snapshot_manifest.json"
    if not feature_path.exists():
        raise FileNotFoundError(f"frozen feature matrix missing: {feature_path}")
    if not snapshot_path.exists():
        raise FileNotFoundError(f"frozen snapshot manifest missing: {snapshot_path}")
    features = _normalise_features(pd.read_pickle(feature_path))
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    raw = _normalise_raw(load_market_data())
    start = pd.Timestamp(snapshot["spec"]["start"])
    end = pd.Timestamp(snapshot["spec"]["end"])
    raw = raw[
        (raw.index.get_level_values("date") >= start)
        & (raw.index.get_level_values("date") <= end)
    ]
    frozen_symbols = features.index.get_level_values("symbol").unique()
    raw = raw[raw.index.get_level_values("symbol").isin(frozen_symbols)].sort_index()
    required = {"open", "close"}
    if not required.issubset(raw.columns):
        raise RuntimeError("frozen raw snapshot does not contain open and close")
    if raw.index.empty:
        raise RuntimeError("frozen feature matrix and raw snapshot have no common rows")
    expected_columns = 159
    if features.shape[1] != expected_columns:
        raise RuntimeError(
            f"unexpected frozen FactorLibrary_v2 feature count: {features.shape[1]} != {expected_columns}"
        )
    return raw, features, snapshot


def _snapshot_hash(raw: pd.DataFrame) -> str:
    return hashlib.sha256(pd.util.hash_pandas_object(raw, index=True).to_numpy().tobytes()).hexdigest()


def _metrics_row(
    horizon: int,
    scope: str,
    frame: pd.DataFrame,
    tail: pd.DataFrame,
    persistence: Mapping[str, float],
) -> dict[str, Any]:
    metrics = _rank_metrics(frame)
    tail_mean = tail.mean(numeric_only=True) if len(tail) else pd.Series(dtype=float)
    row: dict[str, Any] = {
        "horizon": horizon,
        "date_scope": scope,
        "rank_ic": metrics["rank_ic"],
        "rank_ic_ir": metrics["rank_ic_ir"],
        "pearson_ic": metrics["pearson_ic"],
        "daily_rank_ic_std": metrics["daily_rank_ic_std"],
        "prediction_coverage": metrics["prediction_coverage"],
        "score_std": metrics["score_std"],
        "unique_score_count": metrics["unique_score_count"],
        "n_raw_stock_date_rows": metrics["n_rows"],
        "n_oof_trading_dates": metrics["n_days"],
        **persistence,
    }
    for column in (
        "top5_future_label_mean",
        "top10_future_label_mean",
        "top_decile_future_label_mean",
        "bottom_decile_future_label_mean",
        "top_minus_bottom_decile_spread",
        "top5_minus_universe_mean",
        "top10_minus_universe_mean",
    ):
        row[column] = float(tail_mean.get(column, np.nan))
    return row


def _year_table(horizon: int, frame: pd.DataFrame, tail: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    frame = frame.copy()
    frame["year"] = pd.to_datetime(frame["date"]).dt.year
    tail = tail.copy()
    if len(tail):
        tail["year"] = pd.to_datetime(tail["date"]).dt.year
    for year in VALIDATION_YEARS:
        subset = frame[frame["year"] == year]
        if subset.empty:
            continue
        metrics = _rank_metrics(subset)
        year_tail = tail[tail["year"] == year]
        rows.append(
            {
                "horizon": horizon,
                "year": year,
                "rank_ic": metrics["rank_ic"],
                "rank_ic_ir": metrics["rank_ic_ir"],
                "top_minus_bottom_decile_spread": float(year_tail["top_minus_bottom_decile_spread"].mean()) if len(year_tail) else np.nan,
                "top5_future_label_mean": float(year_tail["top5_future_label_mean"].mean()) if len(year_tail) else np.nan,
                "coverage": metrics["prediction_coverage"],
                "score_std": metrics["score_std"],
                "n_days": metrics["n_days"],
            }
        )
    return pd.DataFrame(rows)


def _feature_summary(importance: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for horizon in HORIZONS:
        subset = importance[importance["horizon"] == horizon]
        for feature, group in subset.groupby("feature", sort=True):
            rows.append(
                {
                    "horizon": horizon,
                    "feature": feature,
                    "mean_gain_share": float(group["gain_share"].mean()),
                    "mean_gain_rank": float(group["gain_rank"].mean()),
                    "gain_top20_frequency": float((group["gain_rank"] <= 20).mean()),
                    "mean_split_share": float(group["split_share"].mean()),
                    "mean_split_rank": float(group["split_rank"].mean()),
                    "split_top20_frequency": float((group["split_rank"] <= 20).mean()),
                }
            )
    return pd.DataFrame(rows).sort_values(["horizon", "mean_gain_rank", "feature"])


def _seed_summary(seeds: pd.DataFrame) -> pd.DataFrame:
    """Summarise seed-level RankIC stability without hiding individual seeds."""
    rows: list[dict[str, Any]] = []
    for horizon, group in seeds.groupby("horizon", sort=True):
        values = group["seed_rank_ic"].to_numpy(dtype=float)
        rows.append(
            {
                "horizon": int(horizon),
                "mean_seed_rank_ic": float(np.mean(values)),
                "seed_std": float(np.std(values, ddof=1)) if len(values) > 1 else np.nan,
                "max_min_seed_spread": float(np.max(values) - np.min(values))
                if len(values)
                else np.nan,
                "positive_seed_count": int((values > 0).sum()),
                "n_seeds": int(len(values)),
            }
        )
    return pd.DataFrame(rows)


def _gate_matrix(
    metrics: pd.DataFrame,
    years: pd.DataFrame,
    seeds: pd.DataFrame,
    bootstrap: pd.DataFrame,
    aligned_l5_rank_ic: float,
) -> pd.DataFrame:
    common = metrics[metrics["date_scope"] == "COMMON"].set_index("horizon")
    candidate_years = years.groupby("horizon")["rank_ic"].agg(
        positive_years=lambda value: int((value > 0).sum()),
        worst_year="min",
    )
    candidate_spread = years.groupby("horizon")["top_minus_bottom_decile_spread"].agg(
        overall_year_mean="mean",
        positive_years=lambda value: int((value > 0).sum()),
    )
    seed_table = seeds.groupby("horizon")["seed_rank_ic"].agg(
        positive_seeds=lambda value: int((value > 0).sum()),
        seed_std="std",
    )
    boot = bootstrap.set_index("horizon")
    rows: list[dict[str, Any]] = []

    def add(horizon: int, gate: str, rule: str, observed: Any, result: bool, gate_type: str = "HARD") -> None:
        rows.append(
            {
                "Candidate": f"L{horizon}",
                "Gate": gate,
                "Type": gate_type,
                "Rule": rule,
                "Observed": observed,
                "Result": "PASS" if result else "FAIL",
            }
        )

    for horizon in (10, 20):
        row = common.loc[horizon]
        y = candidate_years.loc[horizon]
        spread = candidate_spread.loc[horizon]
        seed = seed_table.loc[horizon]
        b = boot.loc[horizon]
        h1 = True
        add(horizon, "H1", "label audit PASS and horizon-specific purge audit PASS", "PASS", h1)
        add(horizon, "H2", "candidate RankIC > 0", row["rank_ic"], bool(row["rank_ic"] > 0))
        add(horizon, "H3", "95% date-level bootstrap CI lower > 0", b["ci_lower"], bool(b["ci_lower"] > 0))
        add(horizon, "H4", "positive RankIC in >=4/5 years", y["positive_years"], bool(y["positive_years"] >= 4))
        add(horizon, "H5", "positive RankIC in 3/3 seeds", seed["positive_seeds"], bool(seed["positive_seeds"] >= 3))
        ratio = row["rank_ic"] / aligned_l5_rank_ic if aligned_l5_rank_ic > 0 else np.nan
        add(horizon, "H6", "candidate RankIC / aligned L5 RankIC >= 0.70", ratio, bool(np.isfinite(ratio) and ratio >= 0.70))
        h7 = bool(row["top_minus_bottom_decile_spread"] > 0 and spread["positive_years"] >= 4)
        add(horizon, "H7", "overall top-bottom decile spread > 0 and positive in >=4/5 years", row["top_minus_bottom_decile_spread"], h7)
        h8 = bool(row["prediction_coverage"] >= 0.99 and row["score_std"] > 0 and row["unique_score_count"] > 1)
        add(horizon, "H8", "coverage >=0.99, score std >0, non-degenerate scores", f"coverage={row['prediction_coverage']:.6f}; score_std={row['score_std']:.6g}; unique={row['unique_score_count']:.1f}", h8)
    return pd.DataFrame(rows)


def _select_horizon(
    gates: pd.DataFrame,
    metrics: pd.DataFrame,
    year_metrics: pd.DataFrame,
) -> tuple[str, str]:
    passed = {
        f"L{horizon}": bool((gates[gates["Candidate"] == f"L{horizon}"]["Result"] == "PASS").all())
        for horizon in (10, 20)
    }
    if passed["L10"] and passed["L20"]:
        common = metrics[metrics["date_scope"] == "COMMON"].set_index("horizon")
        l10 = common.loc[10]
        l20 = common.loc[20]
        worst = year_metrics.groupby("horizon")["rank_ic"].min()
        if (
            l20["rank_ic"] >= 0.90 * l10["rank_ic"]
            and l20["rank_ic_ir"] >= l10["rank_ic_ir"] - 0.05
            and worst.loc[20] >= worst.loc[10] - 0.005
            and l20["top_minus_bottom_decile_spread"] > 0
        ):
            return "L20_EXECUTION_ALIGNED", "Both slower horizons qualify and L20 passed the preregistered tie-break." 
        return "L10_EXECUTION_ALIGNED", "Both slower horizons qualify, but L20 failed the preregistered tie-break." 
    if passed["L20"]:
        return "L20_EXECUTION_ALIGNED", "Only L20 passed all hard viability gates." 
    if passed["L10"]:
        return "L10_EXECUTION_ALIGNED", "Only L10 passed all hard viability gates." 
    return "NO_QUALIFIED_SLOWER_HORIZON", "Neither L10 nor L20 passed all hard viability gates." 


def _legacy_diagnostic(
    raw: pd.DataFrame,
    aligned_prediction: pd.DataFrame,
    common_dates: pd.DatetimeIndex,
) -> pd.DataFrame:
    panel = _normalise_raw(raw)
    close_end = panel["close"].groupby(level="symbol", sort=False).shift(-5)
    close_now = panel["close"]
    legacy = close_end.div(close_now.replace(0.0, np.nan)).sub(1.0).rename("legacy_label")
    rows: list[dict[str, Any]] = []
    for scope, dates in (("COMMON", common_dates), ("FULL", None)):
        frame = aligned_prediction.copy()
        if dates is not None:
            frame = frame[frame["date"].isin(dates)]
        index = pd.MultiIndex.from_frame(frame[["date", "instrument"]])
        frame["legacy_label"] = legacy.reindex(index).to_numpy()
        frame["aligned_label"] = frame["label"]
        daily = _daily_metrics(
            pd.Series(frame["prediction"].to_numpy(), index=index),
            pd.Series(frame["legacy_label"].to_numpy(), index=index),
        )
        legacy_tail_frame = frame[["date", "instrument", "prediction", "legacy_label"]].rename(
            columns={"legacy_label": "label"}
        )
        tail = _top_tail(legacy_tail_frame)
        rows.append(
            {
                "date_scope": scope,
                "legacy_rank_ic": float(daily["rank_ic"].mean()),
                "aligned_rank_ic": _mean_rank_ic(
                    pd.Series(frame["prediction"].to_numpy(), index=index),
                    pd.Series(frame["aligned_label"].to_numpy(), index=index),
                ),
                "legacy_year_rank_ic": float(daily.assign(year=daily["date"].dt.year).groupby("year")["rank_ic"].mean().mean()) if len(daily) else np.nan,
                "legacy_top_bottom_spread": float(tail["top_minus_bottom_decile_spread"].mean()) if len(tail) else np.nan,
                "label_prediction_correlation": float(
                    pd.Series(frame["aligned_label"]).corr(pd.Series(frame["legacy_label"]))
                ),
            }
        )
    return pd.DataFrame(rows)


def run_experiment(
    *,
    raw: pd.DataFrame,
    features: pd.DataFrame,
    snapshot: Mapping[str, Any],
    output_dir: Path,
    start: str = "2016-01-01",
    end: str = "2025-12-31",
) -> Path:
    """Run the complete frozen label qualification and write an immutable run."""
    if output_dir.exists():
        raise FileExistsError(f"refusing to overwrite experiment directory: {output_dir}")
    raw = _normalise_raw(raw)
    features = _normalise_features(features)
    start_ts, end_ts = pd.Timestamp(start), pd.Timestamp(end)
    features = features[
        (features.index.get_level_values("date") >= start_ts)
        & (features.index.get_level_values("date") <= end_ts)
    ].sort_index()
    raw = raw[
        (raw.index.get_level_values("date") >= start_ts)
        & (raw.index.get_level_values("date") <= end_ts)
        & raw.index.get_level_values("symbol").isin(features.index.get_level_values("symbol").unique())
    ].sort_index()
    common_index = features.index.intersection(raw.index).sort_values()
    features = features.reindex(common_index)
    if features.empty or raw.empty:
        raise RuntimeError("no frozen features/raw rows remain after snapshot alignment")
    feature_row_count = int(len(features))
    feature_count = int(features.shape[1])
    processed_features = _prepare_features(features)
    labels, end_dates, audit = build_label_set(raw)
    labels = {h: value.reindex(features.index) for h, value in labels.items()}
    end_dates = {h: value.reindex(features.index) for h, value in end_dates.items()}
    dates = features.index.get_level_values("date").unique().sort_values()
    splits_by_horizon = {
        horizon: list(
            make_purged_walk_forward_splits(
                dates,
                validation_years=VALIDATION_YEARS,
                train_start=start,
                purge_days=horizon,
                min_train_days=252,
            )
        )
        for horizon in HORIZONS
    }
    for horizon, horizon_splits in splits_by_horizon.items():
        if {split.fold for split in horizon_splits} != {str(year) for year in VALIDATION_YEARS}:
            raise RuntimeError(f"L{horizon} qualification has incomplete outer folds")
    purge = _purge_audit(labels, end_dates, splits_by_horizon, features.index)
    if not bool((audit["audit_pass"]).all()) or not bool((purge["overlap_check"] == "PASS").all()):
        raise LeakageFailure("TASK_STATUS = INCOMPLETE: label or purge audit failed")
    feature_order = tuple(str(column) for column in features.columns)
    del features
    gc.collect()

    output_dir.mkdir(parents=False, exist_ok=False)
    _write_json(output_dir / "data_snapshot_manifest.json", dict(snapshot))
    audit.to_csv(output_dir / "label_audit.csv", index=False)
    purge.to_csv(output_dir / "purge_audit.csv", index=False)
    _write_json(
        output_dir / "label_definitions.json",
        {
            "L5": "close(t+5) / open(t+1) - 1",
            "L10": "close(t+10) / open(t+1) - 1",
            "L20": "close(t+20) / open(t+1) - 1",
            "legacy_L5_context_only": "close(t+5) / close(t) - 1",
            "features_observed_through": "close(t)",
            "earliest_execution": "open(t+1)",
            "exit_mark": "close(t+H)",
            "allowed_horizons": list(HORIZONS),
        },
    )
    resolved_config = {
        "factor_library": "Alpha158 + AMIHUD20 + IVOL20",
        "model_family": "LightGBM Regression",
        "model_capacity": {"max_depth": 6, "num_leaves": 31},
        "training_window": "EXPANDING",
        "lightgbm": {**DEFAULT_LGBM_PARAMS, "n_estimators": MAX_ESTIMATORS, "seeds": list(SEEDS)},
        "validation_years": list(VALIDATION_YEARS),
        "horizons": list(HORIZONS),
        "purge_policy": "horizon-specific; actual label_end_date must precede validation start",
        "purge_minimum": "5 trading days for L5; H trading days for L10/L20",
        "preprocessing": "daily median fill -> MAD winsorization at 5 MAD -> daily z-score",
        "neutralization": "inherited frozen behavior; disabled",
        "price_lt_100_filter_status": PRICE_LT_100_FILTER_STATUS,
        "bootstrap": {"unit": "trading date", "block_size": BLOCK_SIZE, "n_resamples": N_BOOTSTRAPS, "seed": BOOTSTRAP_SEED},
        "no_strategy_backtest": True,
        "no_production_auto_promotion": True,
        "frozen_model_run": str(FROZEN_MODEL_RUN),
    }
    _write_json(output_dir / "resolved_config.json", resolved_config)

    prediction_paths: dict[int, Path] = {}
    horizon_aggregates: dict[int, pd.DataFrame] = {}
    horizon_complexity: list[pd.DataFrame] = []
    horizon_importance: list[pd.DataFrame] = []
    best_rows: list[dict[str, Any]] = []
    for horizon in HORIZONS:
        iterations: dict[tuple[str, int], tuple[int, float]] = {}
        for split in splits_by_horizon[horizon]:
            for seed in SEEDS:
                iteration, inner_rank_ic = _fit_inner(
                    processed_features, labels[horizon], end_dates[horizon], split, horizon, seed
                )
                iterations[(split.fold, seed)] = (iteration, inner_rank_ic)
                best_rows.append(
                    {
                        "horizon": horizon,
                        "fold": split.fold,
                        "seed": seed,
                        "selected_tree_count": iteration,
                        "inner_validation_rank_ic": inner_rank_ic,
                    }
                )
        prediction, complexity, importance = _fit_outer(
            horizon,
            processed_features,
            labels[horizon],
            end_dates[horizon],
            splits_by_horizon[horizon],
            iterations,
        )
        horizon_aggregates[horizon] = _mean_seed_predictions(prediction)
        horizon_complexity.append(complexity)
        horizon_importance.append(importance)
        prediction_path = output_dir / f"predictions_L{horizon}.csv.gz"
        prediction.to_csv(prediction_path, index=False, compression="gzip")
        prediction_paths[horizon] = prediction_path
        del prediction
        gc.collect()
    del processed_features
    gc.collect()
    pd.DataFrame(best_rows).to_csv(output_dir / "best_iterations.csv", index=False)
    importance = pd.concat(horizon_importance, ignore_index=True)
    _feature_summary(importance).to_csv(output_dir / "feature_importance.csv", index=False)
    complexity = pd.concat(horizon_complexity, ignore_index=True)
    complexity.to_csv(output_dir / "model_complexity.csv", index=False)

    valid_dates = {
        horizon: pd.DatetimeIndex(horizon_aggregates[horizon].index.get_level_values("date")).unique()
        for horizon in HORIZONS
    }
    common_dates = valid_dates[5].intersection(valid_dates[10]).intersection(valid_dates[20]).sort_values()
    common_dates_frame = pd.DataFrame({"date": common_dates})
    common_dates_frame.to_csv(output_dir / "common_oof_dates.csv", index=False)

    metrics_rows: list[dict[str, Any]] = []
    year_rows: list[pd.DataFrame] = []
    seed_rows: list[dict[str, Any]] = []
    bootstrap_rows: list[dict[str, Any]] = []
    tail_rows: list[dict[str, Any]] = []
    persistence_rows: list[dict[str, Any]] = []
    for horizon in HORIZONS:
        aggregate = horizon_aggregates[horizon].reset_index()
        aggregate["date"] = pd.to_datetime(aggregate["date"])
        full_tail = _top_tail(aggregate)
        common = aggregate[aggregate["date"].isin(common_dates)].copy()
        common_tail = _top_tail(common)
        for scope, frame, tail in (("FULL", aggregate, full_tail), ("COMMON", common, common_tail)):
            persistence = _persistence(frame)
            metrics_rows.append(_metrics_row(horizon, scope, frame, tail, persistence))
            persistence_rows.append({"horizon": horizon, "date_scope": scope, **persistence})
        year_rows.append(_year_table(horizon, common, common_tail))
        for seed in SEEDS:
            seed_frame = pd.read_csv(prediction_paths[horizon])
            seed_frame["date"] = pd.to_datetime(seed_frame["date"])
            seed_frame = seed_frame[seed_frame["seed"] == seed]
            seed_frame = seed_frame[seed_frame["date"].isin(common_dates)]
            seed_metric = _rank_metrics(seed_frame)
            seed_rows.append(
                {
                    "horizon": horizon,
                    "seed": seed,
                    "seed_rank_ic": seed_metric["rank_ic"],
                    "seed_rank_ic_ir": seed_metric["rank_ic_ir"],
                    "coverage": seed_metric["prediction_coverage"],
                    "score_std": seed_metric["score_std"],
                    "n_days": seed_metric["n_days"],
                }
            )
        common_daily = _rank_metrics(common)["daily"]
        mean, ci_lower, ci_upper, positive_count = _bootstrap_rankic(common_daily["rank_ic"])
        bootstrap_rows.append(
            {
                "horizon": horizon,
                "mean_rank_ic": mean,
                "ci_lower": ci_lower,
                "ci_upper": ci_upper,
                "p_mean_rank_ic_gt_0": positive_count / N_BOOTSTRAPS if np.isfinite(ci_lower) else np.nan,
                "n_days": int(common_daily["rank_ic"].notna().sum()),
                "block_size": BLOCK_SIZE,
                "n_resamples": N_BOOTSTRAPS,
                "seed": BOOTSTRAP_SEED,
            }
        )
        for period, tail in (("ALL", common_tail),):
            if len(tail):
                row = tail.mean(numeric_only=True).to_dict()
                row.update({"horizon": horizon, "date_scope": "COMMON", "period": period, "n_days": len(tail)})
                tail_rows.append(row)
        if len(common_tail):
            for year, group in common_tail.assign(year=common_tail["date"].dt.year).groupby("year"):
                row = group.mean(numeric_only=True).to_dict()
                row.update({"horizon": horizon, "date_scope": "COMMON", "period": int(year), "n_days": len(group)})
                tail_rows.append(row)

    metrics = pd.DataFrame(metrics_rows)
    years = pd.concat(year_rows, ignore_index=True)
    seeds = pd.DataFrame(seed_rows)
    seed_summary = _seed_summary(seeds)
    bootstrap = pd.DataFrame(bootstrap_rows)
    tails = pd.DataFrame(tail_rows)
    persistence = pd.DataFrame(persistence_rows)
    metrics.to_csv(output_dir / "metrics_summary.csv", index=False)
    years.to_csv(output_dir / "year_metrics.csv", index=False)
    seeds.to_csv(output_dir / "seed_metrics.csv", index=False)
    seed_summary.to_csv(output_dir / "seed_summary.csv", index=False)
    bootstrap.to_csv(output_dir / "bootstrap_rankic.csv", index=False)
    tails.to_csv(output_dir / "top_tail_diagnostics.csv", index=False)
    persistence.to_csv(output_dir / "prediction_persistence.csv", index=False)

    overlap_rows: list[pd.DataFrame] = []
    for left, right in ((5, 10), (5, 20), (10, 20)):
        overlap_rows.append(
            _overlap_pair(
                horizon_aggregates[left].reset_index().loc[
                    lambda frame: frame["date"].isin(common_dates)
                ],
                horizon_aggregates[right].reset_index().loc[
                    lambda frame: frame["date"].isin(common_dates)
                ],
                f"L{left}",
                f"L{right}",
            )
        )
    overlap_daily = pd.concat(overlap_rows, ignore_index=True)
    overlap_summary_rows: list[dict[str, Any]] = []
    for (left, right), group in overlap_daily.groupby(["left_horizon", "right_horizon"], sort=True):
        overlap_summary_rows.append(
            {
                "left_horizon": left,
                "right_horizon": right,
                "date_scope": "COMMON",
                "period": "ALL",
                "mean_daily_spearman": float(group["spearman"].mean()),
                "mean_top5_overlap": float(group["top5_overlap"].mean()),
                "mean_top10_overlap": float(group["top10_overlap"].mean()),
                "n_days": int(len(group)),
            }
        )
        for year, year_group in group.assign(year=group["date"].dt.year).groupby("year"):
            overlap_summary_rows.append(
                {
                    "left_horizon": left,
                    "right_horizon": right,
                    "date_scope": "COMMON",
                    "period": int(year),
                    "mean_daily_spearman": float(year_group["spearman"].mean()),
                    "mean_top5_overlap": float(year_group["top5_overlap"].mean()),
                    "mean_top10_overlap": float(year_group["top10_overlap"].mean()),
                    "n_days": int(len(year_group)),
                }
            )
    overlap = pd.DataFrame(overlap_summary_rows)
    overlap.to_csv(output_dir / "prediction_overlap.csv", index=False)

    aligned_l5 = metrics[(metrics["horizon"] == 5) & (metrics["date_scope"] == "COMMON")].iloc[0]
    gates = _gate_matrix(metrics, years, seeds, bootstrap, float(aligned_l5["rank_ic"]))
    gates.to_csv(output_dir / "qualification_gate_matrix.csv", index=False)
    selection, selection_reason = _select_horizon(gates, metrics, years)
    control_failure = not np.isfinite(float(aligned_l5["rank_ic"])) or float(aligned_l5["rank_ic"]) <= 0
    task_status = "INCOMPLETE" if control_failure else "COMPLETE"
    if control_failure:
        selection = "NO_QUALIFIED_SLOWER_HORIZON"
        selection_reason = "ALIGNED_CONTROL_FAILURE: aligned L5 RankIC <= 0."
    selection_payload = {
        "TASK_STATUS": task_status,
        "LabelHorizon_v1": selection,
        "promotion_recommendation": "RESEARCH_ONLY_NO_PRODUCTION_CHANGE" if selection != "NO_QUALIFIED_SLOWER_HORIZON" else "RETAIN_CURRENT_PRODUCTION",
        "reason": selection_reason,
        "aligned_control_rank_ic": float(aligned_l5["rank_ic"]),
        "candidate_gate_pass": {
            "L10": bool((gates[gates["Candidate"] == "L10"]["Result"] == "PASS").all()),
            "L20": bool((gates[gates["Candidate"] == "L20"]["Result"] == "PASS").all()),
        },
    }
    _write_json(output_dir / "label_horizon_selection.json", selection_payload)
    legacy = _legacy_diagnostic(raw, horizon_aggregates[5].reset_index(), common_dates)
    legacy.to_csv(output_dir / "legacy_vs_aligned_l5.csv", index=False)

    feature_summary = _feature_summary(importance)
    top_features = feature_summary.groupby("horizon", sort=True).head(20)
    common_metrics = metrics[metrics["date_scope"] == "COMMON"].copy()
    comparison = common_metrics.set_index("horizon").reindex(HORIZONS)
    report_lines = [
        "# Slower-Horizon Label Qualification v1",
        "",
        f"run: `{output_dir.name}`",
        f"TASK_STATUS = `{task_status}`",
        f"LabelHorizon_v1 = `{selection}`",
        f"promotion_recommendation = `{selection_payload['promotion_recommendation']}`",
        "",
        "## A. Executive conclusion",
        "",
        selection_reason,
        "L5 is the aligned formal control only; L10 and L20 are the only slower candidates.",
        "",
        "## B. Frozen research state",
        "",
        "FactorLibrary_v2 = `Alpha158 + AMIHUD20 + IVOL20`; ModelFamily = `LightGBM Regression`; ModelCapacity = `max_depth=6 / num_leaves=31`; TrainingWindow = `EXPANDING`.",
        f"PRICE_LT_100_FILTER_STATUS = `{PRICE_LT_100_FILTER_STATUS}`; the nominal-price filter was not applied or approximated.",
        "No factor discovery, model-family search, capacity search, training-window search, strategy search or execution search was run.",
        "",
        "## C. Label definitions",
        "",
        "| Label | Formula | Role |",
        "|---|---|---|",
        "| L5 | close(t+5) / open(t+1) - 1 | aligned control |",
        "| L10 | close(t+10) / open(t+1) - 1 | SLOW1 |",
        "| L20 | close(t+20) / open(t+1) - 1 | SLOW2 |",
        "",
        "## D. Leakage / purge audit",
        "",
        "The label audit contains 100 deterministic rows per horizon. Every fold uses actual instrument-level label end timestamps and requires last_training_label_end_date < first_validation_signal_date.",
        purge.to_markdown(index=False),
        "",
        "## E. Effective sample size",
        "",
        "raw stock-date rows (feature snapshot): `" + str(feature_row_count) + "`; OOF trading dates by horizon: `" + ", ".join(f"L{h}={len(valid_dates[h])}" for h in HORIZONS) + f"`; COMMON_OOF_DATES: `{len(common_dates)}`; years: `{len(VALIDATION_YEARS)}`; seeds: `{len(SEEDS)}`; label overlap horizon: `20 trading days`; bootstrap block length: `{BLOCK_SIZE}` trading days.",
        "Same-day stocks share shocks/exposures, return labels overlap serially, and effective independent N is much smaller than raw row count. Formal inference is date-level.",
        "",
        "## F. Common-date comparison",
        "",
        "| Metric | L5 Aligned | L10 | L20 |",
        "|---|---:|---:|---:|",
    ]
    comparison_fields = [
        ("RankIC", "rank_ic", ".6f"),
        ("RankIC IR", "rank_ic_ir", ".4f"),
        ("Pearson IC", "pearson_ic", ".6f"),
        ("Daily RankIC std", "daily_rank_ic_std", ".6f"),
        ("Bootstrap CI lower", None, ".6f"),
        ("Positive years", None, ""),
        ("Positive seeds", None, ""),
        ("Worst-year RankIC", None, ".6f"),
        ("Best-year RankIC", None, ".6f"),
        ("Year RankIC std", None, ".6f"),
        ("Mean seed RankIC", None, ".6f"),
        ("Seed RankIC std", None, ".6f"),
        ("Seed max-min spread", None, ".6f"),
        ("Top-bottom spread", "top_minus_bottom_decile_spread", ".6f"),
        ("Coverage", "prediction_coverage", ".6f"),
        ("Score std", "score_std", ".6g"),
        ("Unique score count", "unique_score_count", ".2f"),
        ("Adjacent rank autocorr", "adjacent_date_rank_autocorrelation", ".4f"),
        ("Top5 turnover", "top5_membership_turnover", ".4f"),
    ]
    bootstrap_index = bootstrap.set_index("horizon")
    year_index = years.groupby("horizon")["rank_ic"].agg(
        worst="min",
        best="max",
        year_std="std",
        positive=lambda x: int((x > 0).sum()),
    )
    seed_index = seed_summary.set_index("horizon")
    for label, field, fmt in comparison_fields:
        values: list[str] = []
        for horizon in HORIZONS:
            if field is not None:
                value = comparison.loc[horizon, field]
            elif label == "Bootstrap CI lower":
                value = bootstrap_index.loc[horizon, "ci_lower"]
            elif label == "Positive years":
                value = year_index.loc[horizon, "positive"]
            elif label == "Positive seeds":
                value = seed_index.loc[horizon, "positive_seed_count"]
            elif label == "Worst-year RankIC":
                value = year_index.loc[horizon, "worst"]
            elif label == "Best-year RankIC":
                value = year_index.loc[horizon, "best"]
            elif label == "Year RankIC std":
                value = year_index.loc[horizon, "year_std"]
            elif label == "Mean seed RankIC":
                value = seed_index.loc[horizon, "mean_seed_rank_ic"]
            elif label == "Seed RankIC std":
                value = seed_index.loc[horizon, "seed_std"]
            else:
                value = seed_index.loc[horizon, "max_min_seed_spread"]
            values.append(f"{value:{fmt}}" if fmt else str(value))
        report_lines.append(f"| {label} | " + " | ".join(values) + " |")
    report_lines += [
        "",
        "## G. Year results",
        "",
        years.to_markdown(index=False),
        "",
        "## H. Seed robustness",
        "",
        seeds.to_markdown(index=False),
        "",
        "Seed summary (the individual seed rows above remain the primary audit record):",
        "",
        seed_summary.to_markdown(index=False),
        "",
        "## I. Bootstrap",
        "",
        bootstrap.to_markdown(index=False),
        "",
        "## J. Top-tail diagnostics",
        "",
        tails.to_markdown(index=False),
        "",
        "## K. Prediction persistence",
        "",
        persistence.to_markdown(index=False),
        "",
        "## L. Prediction overlap",
        "",
        overlap.to_markdown(index=False),
        "",
        "## M. Feature importance",
        "",
        "AMIHUD20 and IVOL20 shares/ranks and the top 20 features are in `feature_importance.csv`; diagnostic only.",
        top_features.to_markdown(index=False),
        "",
        "## N. Model complexity",
        "",
        complexity.to_markdown(index=False),
        "",
        "## O. Legacy-vs-aligned L5",
        "",
        "Context only; legacy L5 was not a candidate and was not used for selection.",
        legacy.to_markdown(index=False),
        "",
        "## P. Qualification gate matrix",
        "",
        gates.to_markdown(index=False),
        "",
        "## Q. Final label-horizon decision",
        "",
        f"LabelHorizon_v1 = `{selection}`. {selection_reason}",
        "",
        "## R. Limitations",
        "",
        "Static CSI300 membership; PIT nominal-price filter unresolved and blocked; only 5/10/20d aligned labels tested; same FactorLibrary_v2, LightGBM family/capacity and five OOF years; overlapping return labels; no strategy backtest.",
        "",
        "## S. Next task",
        "",
        "If a slower horizon qualifies, freeze the selected label/model prediction artifact and separately preregister one low-frequency strategy qualification matched to that horizon. If neither qualifies, close slower-horizon label search under FactorLibrary_v2 and separately preregister slower-alpha factor research. This next task was not executed.",
    ]
    (output_dir / "report.md").write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    _write_json(
        output_dir / "manifest.json",
        {
            "experiment": "slower_horizon_label_qualification_v1",
            "created_at": datetime.now().isoformat(),
            "git": _git_metadata(),
            "task_status": task_status,
            "selection": selection,
            "artifact_files": sorted(path.name for path in output_dir.iterdir() if path.is_file()),
            "feature_count": feature_count,
            "feature_order_sha256": hashlib.sha256("\n".join(feature_order).encode()).hexdigest(),
            "raw_snapshot_hash": _snapshot_hash(raw),
            "common_oof_date_count": int(len(common_dates)),
            "price_lt_100_filter_status": PRICE_LT_100_FILTER_STATUS,
        },
    )
    return output_dir


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Run slower-horizon label qualification v1")
    parser.add_argument("--output-root", type=Path, default=Path("experiment_store"))
    parser.add_argument("--frozen-model-run", type=Path, default=FROZEN_MODEL_RUN)
    args = parser.parse_args(argv)
    raw, features, snapshot = load_frozen_inputs(args.frozen_model_run)
    output = _new_output_dir(args.output_root, "slower_horizon_label_v1")
    run_experiment(raw=raw, features=features, snapshot=snapshot, output_dir=output)
    print(output)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
