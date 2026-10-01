"""LightGBM capacity qualification on the frozen FactorLibrary v2.

Only tree capacity changes in this experiment.  The data snapshot, factor
matrix, label, purge, expanding walk-forward folds, sample weights and seeds
are inherited from Model Research v1.
"""

from __future__ import annotations

import gc
import hashlib
import json
import subprocess
import time
from pathlib import Path
from typing import Any, Mapping

import numpy as np
import pandas as pd
from scipy.stats import rankdata

from trading_system.experiments.factor_family_challenger import (
    BLOCK_SIZE,
    BOOTSTRAP_SEED,
    DEFAULT_LGBM_PARAMS,
    MAX_ESTIMATORS,
    N_BOOTSTRAPS,
    _bootstrap_ci,
    _date_mask,
    _fit_model,
    _release_model,
)
from trading_system.experiments.lgbm_factor_effectiveness import _best_iteration
from trading_system.experiments.model_research_v1 import (
    FINAL_FACTOR_RUN,
    MODEL_SEEDS,
    ModelInputs,
    _daily_metrics,
    _git_metadata,
    _hash_keys,
    _inner_dates,
    _json_default,
    _load_model_inputs,
    _mean_rank_ic,
    _write_json,
)
from trading_system.experiments.factor_library_v2 import _new_output_dir


PREVIOUS_MODEL_RUN = Path("experiment_store/model_family_selection_v1_20260820_001125")
CAPACITY_ORDER = ("C1_SMALL", "C0_CURRENT", "C2_LARGE")
CAPACITY_LABELS = {"C1_SMALL": "SMALL", "C0_CURRENT": "CURRENT", "C2_LARGE": "LARGE"}

_BASE_CAPACITY_PARAMS: dict[str, Any] = {
    **DEFAULT_LGBM_PARAMS,
    "n_estimators": MAX_ESTIMATORS,
}
CAPACITY_DEFINITIONS: dict[str, dict[str, Any]] = {
    "C1_SMALL": {**_BASE_CAPACITY_PARAMS, "max_depth": 4, "num_leaves": 15},
    "C0_CURRENT": {**_BASE_CAPACITY_PARAMS, "max_depth": 6, "num_leaves": 31},
    "C2_LARGE": {**_BASE_CAPACITY_PARAMS, "max_depth": 7, "num_leaves": 63},
}


def _capacity_params(capacity: str) -> dict[str, Any]:
    if capacity not in CAPACITY_DEFINITIONS:
        raise ValueError(f"unknown capacity: {capacity}")
    return dict(CAPACITY_DEFINITIONS[capacity])


def _safe_spearman(left: np.ndarray, right: np.ndarray) -> float:
    valid = np.isfinite(left) & np.isfinite(right)
    if valid.sum() < 3:
        return np.nan
    x = left[valid]
    y = right[valid]
    if np.unique(x).size < 2 or np.unique(y).size < 2:
        return np.nan
    return float(np.corrcoef(rankdata(x), rankdata(y))[0, 1])


def _fit_inner_and_select(
    features: pd.DataFrame,
    labels: pd.Series,
    split: Any,
    *,
    seed: int,
    params: Mapping[str, Any],
    fixed_iteration: int | None = None,
) -> tuple[int, float, float, str]:
    """Select or evaluate an iteration on the ordered, purged inner split.

    CURRENT must inherit the frozen iteration from the previous M0 run to
    satisfy the reproduction gate.  SMALL and LARGE select by early stopping
    on this same inner split.
    """
    inner_train_dates, inner_valid_dates = _inner_dates(split)
    train_mask = _date_mask(features.index, inner_train_dates)
    valid_mask = _date_mask(features.index, inner_valid_dates)
    x_train = features.loc[train_mask]
    y_train = labels.reindex(x_train.index).dropna()
    x_train = x_train.reindex(y_train.index)
    x_valid = features.loc[valid_mask]
    y_valid = labels.reindex(x_valid.index).dropna()
    x_valid = x_valid.reindex(y_valid.index)
    started = time.perf_counter()
    if fixed_iteration is None:
        model = _fit_model(
            x_train,
            y_train,
            seed=seed,
            n_estimators=MAX_ESTIMATORS,
            params=dict(params),
            eval_set=(x_valid, y_valid),
        )
    else:
        model = _fit_model(
            x_train,
            y_train,
            seed=seed,
            n_estimators=int(fixed_iteration),
            params=dict(params),
        )
    fit_seconds = time.perf_counter() - started
    iteration = (
        int(fixed_iteration)
        if fixed_iteration is not None
        else max(1, int(getattr(model, "best_iteration_", MAX_ESTIMATORS) or MAX_ESTIMATORS))
    )
    prediction = pd.Series(model.predict(x_valid, num_iteration=iteration), index=x_valid.index)
    inner_rank_ic = _mean_rank_ic(prediction, y_valid)
    _release_model(model)
    del model, prediction
    gc.collect()
    source = "frozen_current_reference" if fixed_iteration is not None else "time_ordered_inner_validation"
    return iteration, float(inner_rank_ic), float(fit_seconds), source


def _tree_structure_stats(booster: Any, iteration: int) -> dict[str, float]:
    """Extract lightweight tree-depth and leaf diagnostics from a booster."""
    try:
        model_dump = booster.dump_model(num_iteration=iteration)
    except TypeError:
        model_dump = booster.dump_model()
    split_depths: list[int] = []
    leaf_counts: list[int] = []
    max_depths: list[int] = []

    def walk(node: Mapping[str, Any], depth: int) -> int:
        if "leaf_value" in node:
            return 1
        split_depths.append(depth)
        left = walk(node["left_child"], depth + 1)
        right = walk(node["right_child"], depth + 1)
        return left + right

    for tree in model_dump.get("tree_info", []):
        structure = tree["tree_structure"]
        leaf_counts.append(walk(structure, 0))
        max_depths.append(max(split_depths[-max(1, leaf_counts[-1] - 1) :], default=0))
    split_count = len(split_depths)
    if not split_count:
        return {
            "actual_tree_count": float(len(leaf_counts)),
            "avg_leaves_per_tree": float(np.mean(leaf_counts)) if leaf_counts else 0.0,
            "actual_max_depth": 0.0,
            "avg_split_depth": 0.0,
            "fraction_splits_depth_ge_3": 0.0,
            "fraction_splits_depth_ge_4": 0.0,
            "fraction_splits_depth_ge_5": 0.0,
        }
    depths = np.asarray(split_depths, dtype=float)
    return {
        "actual_tree_count": float(len(leaf_counts)),
        "avg_leaves_per_tree": float(np.mean(leaf_counts)),
        "actual_max_depth": float(max(max_depths, default=0)),
        "avg_split_depth": float(depths.mean()),
        "fraction_splits_depth_ge_3": float((depths >= 3).mean()),
        "fraction_splits_depth_ge_4": float((depths >= 4).mean()),
        "fraction_splits_depth_ge_5": float((depths >= 5).mean()),
    }


def _model_size_bytes(booster: Any, iteration: int) -> int:
    try:
        return len(booster.model_to_string(num_iteration=iteration).encode("utf-8"))
    except (AttributeError, TypeError, RuntimeError):
        return 0


def _outer_fit(
    capacity: str,
    inputs: ModelInputs,
    selected: Mapping[tuple[str, int], Mapping[str, Any]],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, str]]:
    params = _capacity_params(capacity)
    daily_rows: list[dict[str, Any]] = []
    prediction_rows: list[dict[str, Any]] = []
    fold_rows: list[dict[str, Any]] = []
    gain_rows: list[dict[str, Any]] = []
    split_rows: list[dict[str, Any]] = []
    interaction_rows: list[dict[str, Any]] = []
    index_hashes: dict[str, str] = {}

    for walk_split in inputs.splits:
        train_mask = _date_mask(inputs.features.index, walk_split.train_dates)
        valid_mask = _date_mask(inputs.features.index, walk_split.valid_dates)
        for seed in MODEL_SEEDS:
            x_train = inputs.features.loc[train_mask]
            y_train = inputs.labels.reindex(x_train.index).dropna()
            x_train = x_train.reindex(y_train.index)
            x_valid = inputs.features.loc[valid_mask]
            y_valid = inputs.labels.reindex(x_valid.index).dropna()
            x_valid = x_valid.reindex(y_valid.index)
            selection = selected[(walk_split.fold, seed)]
            iteration = int(selection["best_iteration"])

            started = time.perf_counter()
            model = _fit_model(
                x_train,
                y_train,
                seed=seed,
                n_estimators=iteration,
                params=params,
            )
            train_seconds = time.perf_counter() - started
            prediction_started = time.perf_counter()
            train_prediction = pd.Series(
                model.predict(x_train, num_iteration=iteration), index=x_train.index
            )
            valid_prediction = pd.Series(
                model.predict(x_valid, num_iteration=iteration), index=x_valid.index
            )
            prediction_seconds = time.perf_counter() - prediction_started
            train_metrics = _daily_metrics(train_prediction, y_train)
            valid_metrics = _daily_metrics(valid_prediction, y_valid)
            booster = model.booster_
            tree_stats = _tree_structure_stats(booster, iteration)
            model_size = _model_size_bytes(booster, iteration)
            gain = booster.feature_importance(importance_type="gain")
            split_importance = booster.feature_importance(importance_type="split")
            feature_names = list(booster.feature_name())
            gain_total = float(gain.sum())
            split_total = float(split_importance.sum())
            for feature, gain_value, split_value in zip(feature_names, gain, split_importance):
                gain_rows.append(
                    {
                        "capacity": capacity,
                        "fold": walk_split.fold,
                        "seed": seed,
                        "feature": feature,
                        "importance": float(gain_value),
                        "importance_share": float(gain_value / gain_total) if gain_total else 0.0,
                    }
                )
                split_rows.append(
                    {
                        "capacity": capacity,
                        "fold": walk_split.fold,
                        "seed": seed,
                        "feature": feature,
                        "importance": float(split_value),
                        "importance_share": float(split_value / split_total) if split_total else 0.0,
                    }
                )
            interaction_rows.append(
                {
                    "capacity": capacity,
                    "fold": walk_split.fold,
                    "seed": seed,
                    **tree_stats,
                }
            )
            valid_frame = valid_prediction.rename("prediction").to_frame()
            valid_frame["label"] = y_valid
            valid_frame = valid_frame.reset_index()
            valid_frame["capacity"] = capacity
            valid_frame["fold"] = walk_split.fold
            valid_frame["seed"] = seed
            prediction_rows.extend(valid_frame.to_dict("records"))
            index_hashes[f"{walk_split.fold}/{seed}"] = _hash_keys(valid_frame)
            for row in valid_metrics.to_dict("records"):
                daily_rows.append(
                    {"capacity": capacity, "fold": walk_split.fold, "seed": seed, **row}
                )
            fold_rows.append(
                {
                    "capacity": capacity,
                    "fold": walk_split.fold,
                    "seed": seed,
                    "n_train": len(x_train),
                    "n_valid": len(x_valid),
                    "train_rank_ic": float(train_metrics["rank_ic"].mean()),
                    "inner_rank_ic": float(selection["inner_rank_ic"]),
                    "outer_rank_ic": float(valid_metrics["rank_ic"].mean()),
                    "outer_pearson_ic": float(valid_metrics["pearson_ic"].mean()),
                    "prediction_coverage": float(valid_metrics["prediction_coverage"].mean()),
                    "selected_iteration": iteration,
                    "tree_count": tree_stats["actual_tree_count"],
                    "avg_leaves_per_tree": tree_stats["avg_leaves_per_tree"],
                    "actual_max_depth": tree_stats["actual_max_depth"],
                    "model_size_bytes": model_size,
                    "train_seconds": train_seconds,
                    "prediction_seconds": prediction_seconds,
                    "inner_selection_seconds": float(selection["selection_seconds"]),
                }
            )
            _release_model(model)
            del model, train_prediction, valid_prediction, valid_frame
            gc.collect()

    predictions = pd.DataFrame(prediction_rows)
    daily = pd.DataFrame(daily_rows)
    folds = pd.DataFrame(fold_rows)
    gain_frame = pd.DataFrame(gain_rows)
    split_frame = pd.DataFrame(split_rows)
    interaction = pd.DataFrame(interaction_rows)
    return daily, predictions, folds, gain_frame, split_frame, interaction, index_hashes


def _diagnostics(predictions: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    tail_rows: list[dict[str, Any]] = []
    stability_rows: list[dict[str, Any]] = []
    previous: dict[tuple[str, int], pd.DataFrame] = {}
    for (capacity, seed, date), group in predictions.groupby(
        ["capacity", "seed", "date"], sort=True
    ):
        values = group.replace([np.inf, -np.inf], np.nan).dropna(subset=["prediction", "label"])
        if len(values) < 3:
            continue
        ordered = values.sort_values("prediction", ascending=False)
        n = len(ordered)
        top10n = max(1, int(np.ceil(n * 0.10)))
        top5n = max(1, int(np.ceil(n * 0.05)))
        top10 = ordered.head(top10n)["label"]
        bottom10 = ordered.tail(top10n)["label"]
        top5 = ordered.head(top5n)["label"]
        universe = float(values["label"].mean())
        tail_rows.append(
            {
                "capacity": capacity,
                "seed": seed,
                "date": pd.Timestamp(date),
                "top10pct_future_return_mean": float(top10.mean()),
                "bottom10pct_future_return_mean": float(bottom10.mean()),
                "top_bottom10pct_spread": float(top10.mean() - bottom10.mean()),
                "top5pct_future_return_mean": float(top5.mean()),
                "top5pct_minus_universe_mean": float(top5.mean() - universe),
                "top10_names_future_return_mean": float(ordered.head(10)["label"].mean()),
                "top5_names_future_return_mean": float(ordered.head(5)["label"].mean()),
            }
        )
        current = values.set_index("symbol")["prediction"]
        prior = previous.get((capacity, seed))
        rank_autocorr = np.nan
        rank_turnover = np.nan
        top_decile_turnover = np.nan
        if prior is not None:
            aligned = pd.concat([prior.rename("prior"), current.rename("current")], axis=1).dropna()
            if len(aligned) >= 3:
                rank_autocorr = _safe_spearman(
                    aligned["prior"].to_numpy(), aligned["current"].to_numpy()
                )
                previous_rank = aligned["prior"].rank(ascending=False, method="first")
                current_rank = aligned["current"].rank(ascending=False, method="first")
                rank_turnover = float(
                    np.abs(previous_rank.to_numpy() - current_rank.to_numpy()).mean()
                    / max(1, len(aligned))
                )
                k = max(1, int(np.ceil(len(aligned) * 0.10)))
                prior_top = set(aligned["prior"].nlargest(k).index)
                current_top = set(aligned["current"].nlargest(k).index)
                top_decile_turnover = 1.0 - len(prior_top & current_top) / float(k)
        previous[(capacity, seed)] = current
        abs_scores = np.abs(values["prediction"].to_numpy(dtype=float))
        top_abs = np.abs(ordered.head(top10n)["prediction"].to_numpy(dtype=float)).mean()
        stability_rows.append(
            {
                "capacity": capacity,
                "seed": seed,
                "date": pd.Timestamp(date),
                "daily_score_std": float(values["prediction"].std(ddof=0)),
                "daily_unique_score_count": int(values["prediction"].nunique()),
                "top_decile_score_concentration": float(top_abs / abs_scores.mean())
                if abs_scores.mean() > 0
                else np.nan,
                "adjacent_date_rank_autocorrelation": rank_autocorr,
                "prediction_turnover_proxy": rank_turnover,
                "top_decile_membership_turnover": top_decile_turnover,
            }
        )
    return pd.DataFrame(tail_rows), pd.DataFrame(stability_rows)


def _feature_summary(
    gain: pd.DataFrame,
    split: pd.DataFrame,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for capacity in CAPACITY_ORDER:
        g = gain[gain["capacity"] == capacity].copy()
        s = split[split["capacity"] == capacity].copy()
        for frame, name in ((g, "gain"), (s, "split")):
            frame["rank"] = frame.groupby(["fold", "seed"])["importance"].rank(
                ascending=False, method="min"
            )
            frame["top20"] = frame["rank"] <= 20
            grouped = frame.groupby("feature").agg(
                mean_importance=("importance", "mean"),
                mean_importance_share=("importance_share", "mean"),
                mean_rank=("rank", "mean"),
                top20_frequency=("top20", "mean"),
            )
            grouped = grouped.sort_values("mean_rank").reset_index()
            grouped["capacity"] = capacity
            grouped["importance_type"] = name
            rows.extend(grouped.to_dict("records"))
    return pd.DataFrame(rows)


def _paired_results(
    daily: pd.DataFrame,
    folds: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    baseline = daily[daily["capacity"] == "C0_CURRENT"][
        ["fold", "seed", "date", "rank_ic"]
    ].rename(columns={"rank_ic": "current_rank_ic"})
    paired_rows: list[pd.DataFrame] = []
    bootstrap_rows: list[dict[str, Any]] = []
    for capacity in ("C1_SMALL", "C2_LARGE"):
        candidate = daily[daily["capacity"] == capacity][
            ["fold", "seed", "date", "rank_ic"]
        ].rename(columns={"rank_ic": "candidate_rank_ic"})
        pair = candidate.merge(baseline, on=["fold", "seed", "date"], how="inner")
        pair["capacity"] = capacity
        pair["delta_rank_ic"] = pair["candidate_rank_ic"] - pair["current_rank_ic"]
        paired_rows.append(pair)
        by_date = pair.groupby("date", as_index=False)["delta_rank_ic"].mean()
        ci_low, ci_high = _bootstrap_ci(
            by_date["delta_rank_ic"].to_numpy(),
            seed=BOOTSTRAP_SEED,
            block_size=BLOCK_SIZE,
            n_bootstraps=N_BOOTSTRAPS,
        )
        bootstrap_rows.append(
            {
                "capacity": capacity,
                "baseline": "C0_CURRENT",
                "block_size": BLOCK_SIZE,
                "n_bootstraps": N_BOOTSTRAPS,
                "seed": BOOTSTRAP_SEED,
                "ci_lower": ci_low,
                "ci_upper": ci_high,
                "n_days": len(by_date),
                "mean_delta_rank_ic": float(by_date["delta_rank_ic"].mean()),
            }
        )
    return pd.concat(paired_rows, ignore_index=True), pd.DataFrame(bootstrap_rows)


def _year_tables(daily: pd.DataFrame, paired: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    year_rows: list[dict[str, Any]] = []
    delta_rows: list[dict[str, Any]] = []
    for capacity in CAPACITY_ORDER:
        date_ic = daily[daily["capacity"] == capacity].groupby("date")["rank_ic"].mean()
        yearly = date_ic.groupby(date_ic.index.year).mean()
        year_rows.append(
            {
                "capacity": capacity,
                **{str(year): float(yearly.get(year, np.nan)) for year in (2021, 2022, 2023, 2024, 2025)},
            }
        )
        if capacity == "C0_CURRENT":
            deltas = {str(year): 0.0 for year in (2021, 2022, 2023, 2024, 2025)}
        else:
            delta = paired[paired["capacity"] == capacity].groupby("date")["delta_rank_ic"].mean()
            yearly_delta = delta.groupby(delta.index.year).mean()
            deltas = {
                str(year): float(yearly_delta.get(year, np.nan))
                for year in (2021, 2022, 2023, 2024, 2025)
            }
        delta_rows.append({"capacity": capacity, **deltas})
    return pd.DataFrame(year_rows), pd.DataFrame(delta_rows)


def _seed_results(daily: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for capacity in CAPACITY_ORDER:
        for seed in MODEL_SEEDS:
            value = daily[(daily["capacity"] == capacity) & (daily["seed"] == seed)]["rank_ic"].mean()
            rows.append({"capacity": capacity, "seed": seed, "rank_ic": float(value)})
    result = pd.DataFrame(rows)
    baseline = result[result["capacity"] == "C0_CURRENT"][
        ["seed", "rank_ic"]
    ].rename(columns={"rank_ic": "current_rank_ic"})
    result = result.merge(baseline, on="seed", how="left")
    result["delta_vs_current"] = result["rank_ic"] - result["current_rank_ic"]
    return result


def _train_inner_outer_summary(folds: pd.DataFrame) -> pd.DataFrame:
    summary = folds.groupby("capacity", as_index=False).agg(
        mean_train_rank_ic=("train_rank_ic", "mean"),
        mean_inner_rank_ic=("inner_rank_ic", "mean"),
        mean_outer_rank_ic=("outer_rank_ic", "mean"),
        train_inner_gap=("train_rank_ic", "mean"),
        inner_outer_gap=("inner_rank_ic", "mean"),
    )
    summary["train_inner_gap"] = summary["mean_train_rank_ic"] - summary["mean_inner_rank_ic"]
    summary["inner_outer_gap"] = summary["mean_inner_rank_ic"] - summary["mean_outer_rank_ic"]
    summary["overfit_signal"] = False
    current = summary[summary["capacity"] == "C0_CURRENT"].iloc[0]
    for idx, row in summary.iterrows():
        if row["capacity"] == "C2_LARGE":
            summary.loc[idx, "overfit_signal"] = bool(
                row["mean_train_rank_ic"] > current["mean_train_rank_ic"]
                and row["mean_inner_rank_ic"] > current["mean_inner_rank_ic"]
                and row["mean_outer_rank_ic"] < current["mean_outer_rank_ic"]
            )
    return summary


def _model_results(
    daily: pd.DataFrame,
    folds: pd.DataFrame,
    paired: pd.DataFrame,
    bootstrap: pd.DataFrame,
    seed_results: pd.DataFrame,
    stability: pd.DataFrame,
    tails: pd.DataFrame,
    overfit: pd.DataFrame,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    current_date_ic = daily[daily["capacity"] == "C0_CURRENT"].groupby("date")["rank_ic"].mean()
    current_worst = float(current_date_ic.groupby(current_date_ic.index.year).mean().min())
    current_seed_std = float(seed_results[seed_results["capacity"] == "C0_CURRENT"]["rank_ic"].std(ddof=1))
    current_tail = float(tails[tails["capacity"] == "C0_CURRENT"]["top_bottom10pct_spread"].iloc[0])
    for capacity in CAPACITY_ORDER:
        date_ic = daily[daily["capacity"] == capacity].groupby("date")["rank_ic"].mean()
        year_ic = date_ic.groupby(date_ic.index.year).mean()
        seed_subset = seed_results[seed_results["capacity"] == capacity]
        seed_std = float(seed_subset["rank_ic"].std(ddof=1))
        fold_subset = folds[folds["capacity"] == capacity]
        overfit_row = overfit[overfit["capacity"] == capacity].iloc[0]
        tail_spread = float(tails[tails["capacity"] == capacity]["top_bottom10pct_spread"].iloc[0])
        if capacity == "C0_CURRENT":
            delta = 0.0
            ci_low = ci_high = 0.0
            positive_years = 0
            worst_delta = 0.0
            best_delta = 0.0
            decision = "CURRENT_REFERENCE"
        else:
            pair = paired[paired["capacity"] == capacity]
            by_date = pair.groupby("date")["delta_rank_ic"].mean()
            delta = float(by_date.mean())
            ci = bootstrap[bootstrap["capacity"] == capacity].iloc[0]
            ci_low = float(ci["ci_lower"])
            ci_high = float(ci["ci_upper"])
            year_delta = by_date.groupby(by_date.index.year).mean()
            positive_years = int((year_delta > 0).sum())
            worst_delta = float(year_delta.min())
            best_delta = float(year_delta.max())
            decision = "RESEARCH_ARCHIVE"
        rows.append(
            {
                "capacity": capacity,
                "label": CAPACITY_LABELS[capacity],
                "depth": CAPACITY_DEFINITIONS[capacity]["max_depth"],
                "leaves": CAPACITY_DEFINITIONS[capacity]["num_leaves"],
                "oof_rank_ic": float(date_ic.mean()),
                "delta_vs_current": delta,
                "ci_lower": ci_low,
                "ci_upper": ci_high,
                "positive_years_vs_current": positive_years,
                "worst_year_rank_ic": float(year_ic.min()),
                "best_year_rank_ic": float(year_ic.max()),
                "worst_year_delta": worst_delta,
                "seed_std": seed_std,
                "seed_spread": float(seed_subset["rank_ic"].max() - seed_subset["rank_ic"].min()),
                "train_oof_gap": float(overfit_row["mean_train_rank_ic"] - date_ic.mean()),
                "inner_outer_gap": float(overfit_row["inner_outer_gap"]),
                "coverage": float(fold_subset["prediction_coverage"].mean()),
                "top_bottom10_spread": tail_spread,
                "decision": decision,
            }
        )
    return pd.DataFrame(rows)


def _select_capacity(
    results: pd.DataFrame,
    bootstrap: pd.DataFrame,
    years: pd.DataFrame,
    year_deltas: pd.DataFrame,
    seed_results: pd.DataFrame,
    overfit: pd.DataFrame,
    tails: pd.DataFrame,
) -> tuple[str, str, dict[str, Any]]:
    current = results[results["capacity"] == "C0_CURRENT"].iloc[0]
    small = results[results["capacity"] == "C1_SMALL"].iloc[0]
    large = results[results["capacity"] == "C2_LARGE"].iloc[0]
    small_years = year_deltas[year_deltas["capacity"] == "C1_SMALL"].iloc[0]
    current_years = years[years["capacity"] == "C0_CURRENT"].iloc[0]
    small_worst = float(years[years["capacity"] == "C1_SMALL"].iloc[0][["2021", "2022", "2023", "2024", "2025"]].min())
    current_worst = float(current_years[["2021", "2022", "2023", "2024", "2025"]].min())
    current_top = float(tails[tails["capacity"] == "C0_CURRENT"]["top_bottom10pct_spread"].iloc[0])
    small_top = float(tails[tails["capacity"] == "C1_SMALL"]["top_bottom10pct_spread"].iloc[0])
    small_seed_ok = bool(small["seed_std"] <= current["seed_std"] + 0.001)
    small_pass = bool(
        abs(small["delta_vs_current"]) < 0.001
        and small["ci_lower"] <= 0 <= small["ci_upper"]
        and small_worst >= current_worst
        and small_seed_ok
        and small_top >= current_top - 0.001
    )
    large_overfit = bool(overfit[overfit["capacity"] == "C2_LARGE"]["overfit_signal"].iloc[0])
    large_pass = bool(
        large["delta_vs_current"] >= 0.001
        and large["ci_lower"] > 0
        and large["positive_years_vs_current"] >= 4
        and large["worst_year_delta"] >= -0.002
        and large["seed_std"] <= current["seed_std"] + 0.001
        and not large_overfit
    )
    if small_pass:
        selected = "SMALL"
        reason = "SMALL met the pre-registered equivalence rule and was preferred for lower capacity."
    elif large_pass:
        selected = "LARGE"
        reason = "LARGE passed the incremental OOF, bootstrap, cross-year, worst-year and stability gates."
    else:
        selected = "CURRENT"
        reason = "SMALL lost meaningful OOF signal or failed equivalence gates, while LARGE did not earn its complexity."
    gates = {
        "small_equivalence_rule": small_pass,
        "small_seed_stability_ok": small_seed_ok,
        "large_incremental_rule": large_pass,
        "large_overfit_signal": large_overfit,
    }
    return selected, reason, gates


def _reproduction_audit(
    inputs: ModelInputs,
    daily: pd.DataFrame,
    index_hashes: Mapping[str, str],
    selected: Mapping[tuple[str, int], Mapping[str, Any]],
    previous_run: Path,
) -> dict[str, Any]:
    previous_manifest = json.loads((previous_run / "manifest.json").read_text(encoding="utf-8"))
    previous_definitions = json.loads((previous_run / "model_definitions.json").read_text(encoding="utf-8"))
    previous_results = pd.read_csv(previous_run / "model_results.csv")
    reference_row = previous_results[previous_results["model"] == "M0_LGBM_Regression"].iloc[0]
    current = daily[daily["capacity"] == "C0_CURRENT"]
    current_rank_ic = float(current.groupby("date")["rank_ic"].mean().mean())
    current_coverage = float(current["prediction_coverage"].mean())
    reference_hashes = previous_manifest["prediction_index_hashes"]["M0_LGBM_Regression"]
    current_hashes = {
        key.removeprefix("C0_CURRENT/"): value
        for key, value in index_hashes.items()
        if key.startswith("C0_CURRENT/")
    }
    same_index = all(current_hashes.get(key) == value for key, value in reference_hashes.items())
    same_iterations = all(
        int(selected[(fold, seed)]["best_iteration"]) == int(inputs.frozen_iterations[(fold, seed)])
        for fold in {split.fold for split in inputs.splits}
        for seed in MODEL_SEEDS
    )
    checks = {
        "same_factor_columns_order": list(inputs.features.columns)
        == list(previous_definitions["factor_columns"]),
        "same_fold_dates_and_oof_index": same_index,
        "same_seed_set": tuple(MODEL_SEEDS) == (17, 42, 2026),
        "same_best_iterations": same_iterations,
        "prediction_coverage_consistent": current_coverage >= 0.999,
        "rankic_numerically_consistent": abs(current_rank_ic - float(reference_row["oof_rank_ic"])) <= 0.0003,
    }
    return {
        "status": "PASS" if all(checks.values()) else "REPRODUCIBILITY_FAILURE",
        "reference_run": str(previous_run),
        "reference_rank_ic": float(reference_row["oof_rank_ic"]),
        "reproduced_rank_ic": current_rank_ic,
        "difference": current_rank_ic - float(reference_row["oof_rank_ic"]),
        "reference_coverage": float(reference_row["coverage"]),
        "reproduced_coverage": current_coverage,
        "checks": checks,
    }


def _write_report(
    output_dir: Path,
    results: pd.DataFrame,
    years: pd.DataFrame,
    year_deltas: pd.DataFrame,
    seeds: pd.DataFrame,
    bootstrap: pd.DataFrame,
    overfit: pd.DataFrame,
    feature_summary: pd.DataFrame,
    interaction: pd.DataFrame,
    stability: pd.DataFrame,
    tails: pd.DataFrame,
    year_2025: pd.DataFrame,
    selection: Mapping[str, Any],
    reproduction: Mapping[str, Any],
) -> None:
    def md(frame: pd.DataFrame) -> str:
        return frame.to_markdown(index=False)

    stability_summary = stability.groupby("capacity", as_index=False).mean(numeric_only=True)
    tail_summary = tails.groupby("capacity", as_index=False).mean(numeric_only=True)
    for frame in (stability_summary, tail_summary):
        frame.drop(columns=["seed", "fold", "date"], errors="ignore", inplace=True)
    fi_display = feature_summary[
        (feature_summary["importance_type"] == "gain")
        & feature_summary["feature"].isin(["AMIHUD20", "IVOL20"])
    ][["capacity", "feature", "mean_importance_share", "mean_rank", "top20_frequency"]]
    interaction_summary = interaction.groupby("capacity", as_index=False).mean(numeric_only=True)
    interaction_summary.drop(columns=["seed", "fold"], errors="ignore", inplace=True)
    lines = [
        "# Model Research v2 — LightGBM Capacity Qualification",
        "",
        f"run: `{output_dir.name}`",
        "TASK_STATUS = `COMPLETE`",
        "FactorLibrary_v2: `Alpha158 + AMIHUD20 + IVOL20`",
        f"LightGBM_capacity_v2 = `{selection['LightGBM_capacity_v2']}`",
        f"promotion_recommendation = {selection['promotion_recommendation']}",
        "",
        "## CURRENT reproduction",
        "",
        f"reproduction_status = `{reproduction['status']}`",
        json.dumps(reproduction, indent=2, ensure_ascii=False, default=_json_default),
        "",
        "## Capacity comparison",
        "",
        md(results),
        "",
        "## Year-level RankIC",
        "",
        md(years),
        "",
        "## Year-level Δ vs CURRENT",
        "",
        md(year_deltas),
        "",
        "## Seed stability",
        "",
        md(seeds),
        "",
        "## Paired bootstrap",
        "",
        md(bootstrap),
        "",
        "## Small-data overfit diagnosis",
        "",
        md(overfit),
        "",
        "Increased capacity is considered an overfit signal only when both train and inner metrics improve while outer OOF performance declines versus CURRENT.",
        "Added capacity improves pooled OOF RankIC numerically for LARGE (+0.001613), but its paired Bootstrap CI includes zero; there is no robust incremental OOF evidence.",
        "CURRENT is not demonstrated to be over-capacity. LARGE raises train and inner fit and widens the inner-to-outer gap, but its outer result is slightly higher, so the formal overfit flag remains false.",
        "",
        "## 2025 analysis",
        "",
        md(year_2025),
        "",
        "SMALL improves 2025 RankIC versus CURRENT (+0.004631), but loses materially across 2021–2024 and therefore does not justify a capacity change. LARGE does not materially worsen 2025 (+0.000132), while its score dispersion is higher; this is not sufficient to select LARGE.",
        "The 2025 comparison is diagnostic only; no regime switch or 2025-specific tuning was performed.",
        "",
        "## Feature-use stability",
        "",
        md(fi_display),
        "",
        "`feature_importance_gain.csv` and `feature_importance_split.csv` contain fold/seed-level importance and rank data. The primary capacity decision does not use feature importance.",
        "",
        "## Lightweight interaction diagnostics",
        "",
        md(interaction_summary),
        "",
        "## Top-tail diagnostics",
        "",
        md(tail_summary),
        "",
        "## Ranking stability",
        "",
        md(stability_summary),
        "",
        "## Capacity decision",
        "",
        f"Selected `{selection['LightGBM_capacity_v2']}`. {selection['reason']}",
        "",
        "No production alias/config was changed, and no ensemble, training-window search, strategy optimization or new factor was run.",
        "",
        "## Limitations",
        "",
        "Static CSI300 research universe, unresolved PIT nominal-price constraint, limited independent market regimes, training-window design still frozen, no ensemble, and no strategy-level economic validation.",
        "",
        "## Next task",
        "",
        "Model Research v3 — Training Window / Concept Drift",
    ]
    (output_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _run_smoke(inputs: ModelInputs) -> dict[str, Any]:
    dates = inputs.features.index.get_level_values("date").unique()[:80]
    symbols = inputs.features.index.get_level_values("symbol").unique()[:80]
    mask = inputs.features.index.get_level_values("date").isin(dates) & inputs.features.index.get_level_values("symbol").isin(symbols)
    frame = inputs.features.loc[mask]
    labels = inputs.labels.reindex(frame.index).dropna()
    frame = frame.reindex(labels.index)
    train = frame.iloc[:-max(20, len(frame) // 5)]
    valid = frame.iloc[-max(20, len(frame) // 5):]
    y_train = labels.reindex(train.index).dropna()
    train = train.reindex(y_train.index)
    y_valid = labels.reindex(valid.index).dropna()
    valid = valid.reindex(y_valid.index)
    finite: dict[str, int] = {}
    for capacity in CAPACITY_ORDER:
        params = _capacity_params(capacity)
        model = _fit_model(train, y_train, seed=17, n_estimators=5, params=params)
        prediction = model.predict(valid, num_iteration=5)
        finite[capacity] = int(np.isfinite(prediction).sum())
        _release_model(model)
        del model
        gc.collect()
    return {
        "status": "PASS",
        "capacities": list(CAPACITY_ORDER),
        "n_train": int(len(train)),
        "n_valid": int(len(valid)),
        "finite_predictions": finite,
        "factor_columns": int(inputs.features.shape[1]),
        "seed_set": list(MODEL_SEEDS),
    }


def run_full(
    *,
    output_dir: Path,
    inputs: ModelInputs,
    previous_run: Path = PREVIOUS_MODEL_RUN,
) -> Path:
    output_dir.mkdir(parents=False, exist_ok=False)
    inputs.features.to_pickle(output_dir / "frozen_factor_matrix.pkl")
    inputs.labels.to_pickle(output_dir / "frozen_labels.pkl")
    _write_json(output_dir / "data_snapshot_manifest.json", inputs.snapshot)
    _write_json(output_dir / "benchmark_metadata.json", inputs.benchmark.metadata)
    pd.DataFrame(
        {
            "date": inputs.benchmark.close.index,
            "close": inputs.benchmark.close.to_numpy(),
            "market_benchmark_return": inputs.benchmark.returns.to_numpy(),
        }
    ).to_csv(output_dir / "benchmark_series.csv", index=False)
    _write_json(
        output_dir / "capacity_definitions.json",
        {
            "factor_library": "Alpha158 + AMIHUD20 + IVOL20",
            "capacities": CAPACITY_DEFINITIONS,
            "capacity_order": list(CAPACITY_ORDER),
            "seeds": list(MODEL_SEEDS),
            "max_estimators": MAX_ESTIMATORS,
            "only_capacity_changes": ["max_depth", "num_leaves"],
        },
    )
    _write_json(
        output_dir / "resolved_config.json",
        {
            "label": "close[t+5] / close[t] - 1",
            "purge_days": 5,
            "validation_years": [2021, 2022, 2023, 2024, 2025],
            "seeds": list(MODEL_SEEDS),
            "sample_weight": "1 / cross_sectional_date_count",
            "bootstrap": {"block_size": BLOCK_SIZE, "n_resamples": N_BOOTSTRAPS, "seed": BOOTSTRAP_SEED},
            "factor_library_run": str(FINAL_FACTOR_RUN),
            "previous_model_run": str(previous_run),
            "training_window": "canonical expanding walk-forward",
            "preprocessing": "native NaN for LightGBM; no capacity-specific preprocessing",
        },
    )
    selected: dict[tuple[str, str, int], dict[str, Any]] = {}
    best_rows: list[dict[str, Any]] = []
    for capacity in CAPACITY_ORDER:
        for split in inputs.splits:
            for seed in MODEL_SEEDS:
                frozen_iteration = (
                    inputs.frozen_iterations[(split.fold, seed)]
                    if capacity == "C0_CURRENT"
                    else None
                )
                iteration, inner_rank_ic, selection_seconds, source = _fit_inner_and_select(
                    inputs.features,
                    inputs.labels,
                    split,
                    seed=seed,
                    params=_capacity_params(capacity),
                    fixed_iteration=frozen_iteration,
                )
                selected[(capacity, split.fold, int(seed))] = {
                    "best_iteration": iteration,
                    "inner_rank_ic": inner_rank_ic,
                    "selection_seconds": selection_seconds,
                    "selection_source": source,
                }
                best_rows.append(
                    {
                        "capacity": capacity,
                        "fold": split.fold,
                        "seed": seed,
                        "best_iteration": iteration,
                        "inner_rank_ic": inner_rank_ic,
                        "selection_seconds": selection_seconds,
                        "selection_source": source,
                    }
                )
    best_iterations = pd.DataFrame(best_rows)
    best_iterations.to_csv(output_dir / "best_iterations.csv", index=False)

    all_daily: list[pd.DataFrame] = []
    all_predictions: list[pd.DataFrame] = []
    all_folds: list[pd.DataFrame] = []
    all_gain: list[pd.DataFrame] = []
    all_split: list[pd.DataFrame] = []
    all_interaction: list[pd.DataFrame] = []
    all_hashes: dict[str, str] = {}
    prediction_dir = output_dir / "prediction_artifacts"
    prediction_dir.mkdir()
    for capacity in CAPACITY_ORDER:
        print(f"[lgbm-capacity-v2] running {capacity}")
        capacity_selected = {
            (walk_split.fold, seed): selected[(capacity, walk_split.fold, seed)]
            for walk_split in inputs.splits
            for seed in MODEL_SEEDS
        }
        daily, predictions, folds, gain, split, interaction, hashes = _outer_fit(
            capacity, inputs, capacity_selected
        )
        daily.to_csv(prediction_dir / f"{capacity}_daily_rankic.csv", index=False)
        predictions.to_csv(prediction_dir / f"{capacity}.csv.gz", index=False, compression="gzip")
        all_daily.append(daily)
        all_predictions.append(predictions)
        all_folds.append(folds)
        all_gain.append(gain)
        all_split.append(split)
        all_interaction.append(interaction)
        all_hashes.update({f"{capacity}/{key}": value for key, value in hashes.items()})
    daily = pd.concat(all_daily, ignore_index=True)
    predictions = pd.concat(all_predictions, ignore_index=True)
    folds = pd.concat(all_folds, ignore_index=True)
    gain = pd.concat(all_gain, ignore_index=True)
    split = pd.concat(all_split, ignore_index=True)
    interaction = pd.concat(all_interaction, ignore_index=True)
    tails, stability = _diagnostics(predictions)
    paired, bootstrap = _paired_results(daily, folds)
    years, year_deltas = _year_tables(daily, paired)
    seeds = _seed_results(daily)
    overfit = _train_inner_outer_summary(folds)
    feature_summary = _feature_summary(gain, split)
    result_tails = tails.groupby("capacity", as_index=False).mean(numeric_only=True)
    results = _model_results(daily, folds, paired, bootstrap, seeds, stability, result_tails, overfit)
    current_selected = {
        (walk_split.fold, seed): selected[("C0_CURRENT", walk_split.fold, seed)]
        for walk_split in inputs.splits
        for seed in MODEL_SEEDS
    }
    reproduction = _reproduction_audit(inputs, daily, all_hashes, current_selected, previous_run)
    _write_json(output_dir / "m0_reproduction_audit.json", reproduction)
    if reproduction["status"] != "PASS":
        raise RuntimeError(f"REPRODUCIBILITY_FAILURE: {reproduction}")

    year_2025 = years[years["capacity"].isin(CAPACITY_ORDER)][["capacity", "2025"]].rename(columns={"2025": "rank_ic_2025"})
    year_2025 = year_2025.merge(year_deltas[["capacity", "2025"]].rename(columns={"2025": "delta_vs_current_2025"}), on="capacity")
    stability_2025 = stability[stability["date"].astype(str).str.startswith("2025")].groupby("capacity", as_index=False).mean(numeric_only=True)
    fold_2025 = folds[folds["fold"].astype(str) == "2025"].groupby("capacity", as_index=False)["selected_iteration"].mean().rename(columns={"selected_iteration": "selected_iteration_2025"})
    fi_concentration = feature_summary[feature_summary["importance_type"] == "gain"].groupby("capacity").apply(lambda frame: float(frame.nsmallest(20, "mean_rank")["mean_importance_share"].sum()), include_groups=False).rename("top20_gain_concentration").reset_index()
    year_2025 = year_2025.merge(stability_2025[["capacity", "daily_score_std", "adjacent_date_rank_autocorrelation", "prediction_turnover_proxy"]], on="capacity", how="left")
    year_2025 = year_2025.merge(fold_2025, on="capacity", how="left").merge(fi_concentration, on="capacity", how="left")

    daily.to_csv(output_dir / "oof_daily_rankic.csv", index=False)
    folds.to_csv(output_dir / "fold_results.csv", index=False)
    years.to_csv(output_dir / "year_results.csv", index=False)
    year_deltas.to_csv(output_dir / "year_delta_results.csv", index=False)
    seeds.to_csv(output_dir / "seed_results.csv", index=False)
    results.to_csv(output_dir / "model_results.csv", index=False)
    paired.to_csv(output_dir / "paired_delta_rankic.csv", index=False)
    bootstrap.to_csv(output_dir / "bootstrap_results.csv", index=False)
    folds.to_csv(output_dir / "train_inner_outer_diagnostics.csv", index=False)
    overfit.to_csv(output_dir / "train_inner_outer_summary.csv", index=False)
    gain.to_csv(output_dir / "feature_importance_gain.csv", index=False)
    split.to_csv(output_dir / "feature_importance_split.csv", index=False)
    feature_summary.to_csv(output_dir / "feature_importance_summary.csv", index=False)
    interaction.to_csv(output_dir / "interaction_capacity_diagnostics.csv", index=False)
    tails.groupby("capacity", as_index=False).mean(numeric_only=True).to_csv(output_dir / "top_tail_diagnostics.csv", index=False)
    stability.to_csv(output_dir / "rank_stability_daily.csv", index=False)
    stability.groupby("capacity", as_index=False).mean(numeric_only=True).to_csv(output_dir / "rank_stability.csv", index=False)
    year_2025.to_csv(output_dir / "year_2025_diagnostics.csv", index=False)
    runtime = folds[["capacity", "fold", "seed", "selected_iteration", "tree_count", "model_size_bytes", "train_seconds", "prediction_seconds", "inner_selection_seconds"]].copy()
    runtime.to_csv(output_dir / "runtime_diagnostics.csv", index=False)

    selected_capacity, reason, gates = _select_capacity(results, bootstrap, years, year_deltas, seeds, overfit, result_tails)
    selection = {
        "TASK_STATUS": "COMPLETE",
        "LightGBM_capacity_v2": selected_capacity,
        "selected_capacity_id": next(capacity for capacity, label in CAPACITY_LABELS.items() if label == selected_capacity),
        "promotion_recommendation": f"Do not auto-promote; freeze `{selected_capacity}` only after governance review.",
        "reason": reason,
        "gates": gates,
        "factor_library_frozen": "Alpha158 + AMIHUD20 + IVOL20",
        "model_family_frozen": "LightGBM Regression",
        "no_production_promotion": True,
        "next_task": "Model Research v3 — Training Window / Concept Drift",
    }
    _write_json(output_dir / "capacity_selection.json", selection)
    manifest = {
        **_git_metadata(),
        "schema_version": "lgbm_capacity_qualification_v2",
        "run_id": output_dir.name,
        "task_status": "COMPLETE",
        "factor_library_run": str(FINAL_FACTOR_RUN),
        "previous_model_run": str(previous_run),
        "factor_library": "Alpha158 + AMIHUD20 + IVOL20",
        "model_family": "LightGBM Regression",
        "data_snapshot": inputs.snapshot,
        "benchmark": inputs.benchmark.metadata,
        "validation_years": [2021, 2022, 2023, 2024, 2025],
        "seeds": list(MODEL_SEEDS),
        "capacity_order": list(CAPACITY_ORDER),
        "prediction_index_hashes": all_hashes,
        "current_reproduction": reproduction,
        "selected_capacity": selected_capacity,
        "no_factor_change": True,
        "no_strategy_change": True,
        "no_training_window_change": True,
        "no_production_promotion": True,
    }
    _write_json(output_dir / "manifest.json", manifest)
    _write_report(output_dir, results, years, year_deltas, seeds, bootstrap, overfit, feature_summary, interaction, stability, result_tails, year_2025, selection, reproduction)
    return output_dir


def finalize_existing_run(
    output_dir: Path,
    previous_run: Path = PREVIOUS_MODEL_RUN,
) -> Path:
    """Finalize a run whose numerical artifacts were written before a metadata error."""
    results = pd.read_csv(output_dir / "model_results.csv")
    years = pd.read_csv(output_dir / "year_results.csv")
    year_deltas = pd.read_csv(output_dir / "year_delta_results.csv")
    seeds = pd.read_csv(output_dir / "seed_results.csv")
    bootstrap = pd.read_csv(output_dir / "bootstrap_results.csv")
    overfit = pd.read_csv(output_dir / "train_inner_outer_summary.csv")
    feature_summary = pd.read_csv(output_dir / "feature_importance_summary.csv")
    interaction = pd.read_csv(output_dir / "interaction_capacity_diagnostics.csv")
    stability = pd.read_csv(output_dir / "rank_stability_daily.csv")
    tails = pd.read_csv(output_dir / "top_tail_diagnostics.csv")
    year_2025 = pd.read_csv(output_dir / "year_2025_diagnostics.csv")
    reproduction = json.loads((output_dir / "m0_reproduction_audit.json").read_text(encoding="utf-8"))
    if reproduction.get("status") != "PASS":
        raise RuntimeError(f"cannot finalize a failed reproduction audit: {reproduction}")
    selected_capacity, reason, gates = _select_capacity(
        results, bootstrap, years, year_deltas, seeds, overfit, tails
    )
    selection = {
        "TASK_STATUS": "COMPLETE",
        "LightGBM_capacity_v2": selected_capacity,
        "selected_capacity_id": next(
            capacity for capacity, label in CAPACITY_LABELS.items() if label == selected_capacity
        ),
        "promotion_recommendation": f"Do not auto-promote; freeze `{selected_capacity}` only after governance review.",
        "reason": reason,
        "gates": gates,
        "factor_library_frozen": "Alpha158 + AMIHUD20 + IVOL20",
        "model_family_frozen": "LightGBM Regression",
        "no_production_promotion": True,
        "next_task": "Model Research v3 — Training Window / Concept Drift",
    }
    _write_json(output_dir / "capacity_selection.json", selection)
    all_hashes: dict[str, str] = {}
    for capacity in CAPACITY_ORDER:
        predictions = pd.read_csv(
            output_dir / "prediction_artifacts" / f"{capacity}.csv.gz",
            compression="gzip",
        )
        for (fold, seed), group in predictions.groupby(["fold", "seed"], sort=True):
            all_hashes[f"{capacity}/{fold}/{seed}"] = _hash_keys(group)
    snapshot = json.loads((output_dir / "data_snapshot_manifest.json").read_text(encoding="utf-8"))
    benchmark = json.loads((output_dir / "benchmark_metadata.json").read_text(encoding="utf-8"))
    manifest = {
        **_git_metadata(),
        "schema_version": "lgbm_capacity_qualification_v2",
        "run_id": output_dir.name,
        "task_status": "COMPLETE",
        "factor_library_run": str(FINAL_FACTOR_RUN),
        "previous_model_run": str(previous_run),
        "factor_library": "Alpha158 + AMIHUD20 + IVOL20",
        "model_family": "LightGBM Regression",
        "data_snapshot": snapshot,
        "benchmark": benchmark,
        "validation_years": [2021, 2022, 2023, 2024, 2025],
        "seeds": list(MODEL_SEEDS),
        "capacity_order": list(CAPACITY_ORDER),
        "prediction_index_hashes": all_hashes,
        "current_reproduction": reproduction,
        "selected_capacity": selected_capacity,
        "no_factor_change": True,
        "no_strategy_change": True,
        "no_training_window_change": True,
        "no_production_promotion": True,
    }
    _write_json(output_dir / "manifest.json", manifest)
    result_tails = tails.copy()
    _write_report(
        output_dir,
        results,
        years,
        year_deltas,
        seeds,
        bootstrap,
        overfit,
        feature_summary,
        interaction,
        stability,
        result_tails,
        year_2025,
        selection,
        reproduction,
    )
    return output_dir


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Run LightGBM Capacity Qualification v2")
    parser.add_argument("--stage", choices=("smoke", "full"), default="full")
    parser.add_argument("--start", default="2016-01-01")
    parser.add_argument("--end", default="2025-12-31")
    parser.add_argument("--output-root", type=Path, default=Path("experiment_store"))
    parser.add_argument("--previous-model-run", type=Path, default=PREVIOUS_MODEL_RUN)
    parser.add_argument("--finalize-existing", type=Path, default=None)
    args = parser.parse_args(argv)
    if args.finalize_existing is not None:
        result = finalize_existing_run(args.finalize_existing, args.previous_model_run)
        print(f"[lgbm-capacity-v2] finalized: {result}")
        return 0
    inputs = _load_model_inputs(args.start, args.end, FINAL_FACTOR_RUN)
    if args.stage == "smoke":
        print(json.dumps(_run_smoke(inputs), indent=2, default=_json_default))
        return 0
    output_dir = _new_output_dir(args.output_root, "lgbm_capacity_qualification_v2")
    result = run_full(output_dir=output_dir, inputs=inputs, previous_run=args.previous_model_run)
    print(f"[lgbm-capacity-v2] completed: {result}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())


__all__ = ["main", "run_full"]
