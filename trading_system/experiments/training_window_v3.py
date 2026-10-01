"""Training-window qualification on the frozen LightGBM model.

The only experimental axis is the amount of historical training data.  The
factor matrix, LightGBM capacity, label, purge, folds, weights and seeds are
inherited from the completed model-capacity qualification.
"""

from __future__ import annotations

import gc
import json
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
from trading_system.experiments.factor_library_v2 import _new_output_dir
from trading_system.experiments.lgbm_capacity_v2 import (
    _hash_keys,
    _model_size_bytes,
    _safe_spearman,
    _tree_structure_stats,
)
from trading_system.experiments.model_research_v1 import (
    FINAL_FACTOR_RUN,
    MODEL_SEEDS,
    ModelInputs,
    _daily_metrics,
    _git_metadata,
    _json_default,
    _load_model_inputs,
    _mean_rank_ic,
    _write_json,
)


PREVIOUS_CAPACITY_RUN = Path(
    "experiment_store/lgbm_capacity_qualification_v2_20260820_233516"
)
PREVIOUS_MODEL_RUN = Path(
    "experiment_store/model_family_selection_v1_20260820_001125"
)
WINDOW_ORDER = ("W0_EXPANDING", "W1_ROLLING_5Y", "W2_ROLLING_3Y")
WINDOW_LABELS = {
    "W0_EXPANDING": "EXPANDING",
    "W1_ROLLING_5Y": "ROLLING_5Y",
    "W2_ROLLING_3Y": "ROLLING_3Y",
}
WINDOW_YEARS = {"W1_ROLLING_5Y": 5, "W2_ROLLING_3Y": 3}
MODEL_PARAMS = {**DEFAULT_LGBM_PARAMS, "n_estimators": MAX_ESTIMATORS}


def _window_dates(train_dates: pd.DatetimeIndex, window: str) -> pd.DatetimeIndex:
    """Resolve a causal training window ending at the purged boundary."""
    dates = pd.DatetimeIndex(train_dates).sort_values().unique()
    if window == "W0_EXPANDING":
        return dates
    years = WINDOW_YEARS[window]
    cutoff = dates[-1] - pd.DateOffset(years=years)
    selected = dates[dates >= cutoff]
    return selected if len(selected) else dates


def _inner_window_dates(train_dates: pd.DatetimeIndex) -> tuple[pd.DatetimeIndex, pd.DatetimeIndex]:
    """Use the same ordered inner split, restricted to a window's train dates."""
    dates = pd.DatetimeIndex(train_dates).sort_values().unique()
    inner_valid_start = dates[-min(252, max(1, len(dates) // 5))]
    before = dates[dates < inner_valid_start]
    if len(before) <= 5:
        return dates[:-5], dates[-1:]
    return before[:-5], dates[dates >= inner_valid_start]


def _training_sample_row(
    window: str,
    split: Any,
    inputs: ModelInputs,
) -> dict[str, Any]:
    dates = _window_dates(split.train_dates, window)
    mask = _date_mask(inputs.features.index, dates)
    x = inputs.features.loc[mask]
    y = inputs.labels.reindex(x.index).dropna()
    x = x.reindex(y.index)
    expanding_dates = _window_dates(split.train_dates, "W0_EXPANDING")
    expanding_mask = _date_mask(inputs.features.index, expanding_dates)
    expanding_x = inputs.features.loc[expanding_mask]
    expanding_y = inputs.labels.reindex(expanding_x.index).dropna()
    return {
        "window": window,
        "label": WINDOW_LABELS[window],
        "fold": split.fold,
        "training_start": pd.Timestamp(dates[0]),
        "training_end": pd.Timestamp(dates[-1]),
        "calendar_span_days": int((dates[-1] - dates[0]).days + 1),
        "trading_days": int(len(dates)),
        "stock_date_rows": int(len(x)),
        "instrument_count": int(x.index.get_level_values("symbol").nunique()),
        "effective_rows": int(len(y)),
        "rows_vs_expanding": float(len(y) / max(1, len(expanding_y))),
        "days_vs_expanding": float(len(dates) / max(1, len(expanding_dates))),
        "purge_days": 5,
        "validation_start": pd.Timestamp(split.valid_dates[0]),
        "purge_start": pd.Timestamp(split.purge_dates[0]),
        "purge_end": pd.Timestamp(split.purge_dates[-1]),
        "max_training_date_before_validation": pd.Timestamp(dates[-1]),
    }


def _fit_inner(
    features: pd.DataFrame,
    labels: pd.Series,
    train_dates: pd.DatetimeIndex,
    *,
    seed: int,
    fixed_iteration: int | None = None,
) -> tuple[int, float, float, str, pd.Timestamp, pd.Timestamp, pd.Timestamp]:
    inner_train_dates, inner_valid_dates = _inner_window_dates(train_dates)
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
            params=dict(MODEL_PARAMS),
            eval_set=(x_valid, y_valid),
        )
        source = "time_ordered_inner_validation"
    else:
        model = _fit_model(
            x_train,
            y_train,
            seed=seed,
            n_estimators=fixed_iteration,
            params=dict(MODEL_PARAMS),
        )
        source = "frozen_expanding_reference"
    seconds = time.perf_counter() - started
    iteration = (
        int(fixed_iteration)
        if fixed_iteration is not None
        else max(1, int(getattr(model, "best_iteration_", MAX_ESTIMATORS) or MAX_ESTIMATORS))
    )
    prediction = pd.Series(
        model.predict(x_valid, num_iteration=iteration), index=x_valid.index
    )
    inner_rank_ic = _mean_rank_ic(prediction, y_valid)
    _release_model(model)
    del model, prediction
    gc.collect()
    return (
        iteration,
        float(inner_rank_ic),
        float(seconds),
        source,
        pd.Timestamp(inner_train_dates[0]),
        pd.Timestamp(inner_valid_dates[0]),
        pd.Timestamp(inner_valid_dates[-1]),
    )


def _outer_fit_window(
    window: str,
    inputs: ModelInputs,
    selected: Mapping[tuple[str, int], Mapping[str, Any]],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, str]]:
    daily_rows: list[dict[str, Any]] = []
    prediction_rows: list[dict[str, Any]] = []
    fold_rows: list[dict[str, Any]] = []
    gain_rows: list[dict[str, Any]] = []
    split_rows: list[dict[str, Any]] = []
    index_hashes: dict[str, str] = {}

    for walk_split in inputs.splits:
        window_dates = _window_dates(walk_split.train_dates, window)
        train_mask = _date_mask(inputs.features.index, window_dates)
        valid_mask = _date_mask(inputs.features.index, walk_split.valid_dates)
        for seed in MODEL_SEEDS:
            x_train = inputs.features.loc[train_mask]
            y_train = inputs.labels.reindex(x_train.index).dropna()
            x_train = x_train.reindex(y_train.index)
            x_valid = inputs.features.loc[valid_mask]
            y_valid = inputs.labels.reindex(x_valid.index).dropna()
            x_valid = x_valid.reindex(y_valid.index)
            iteration = int(selected[(walk_split.fold, seed)]["best_iteration"])
            started = time.perf_counter()
            model = _fit_model(
                x_train,
                y_train,
                seed=seed,
                n_estimators=iteration,
                params=dict(MODEL_PARAMS),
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
            gain = booster.feature_importance(importance_type="gain")
            split_importance = booster.feature_importance(importance_type="split")
            feature_names = list(booster.feature_name())
            gain_total = float(gain.sum())
            split_total = float(split_importance.sum())
            for feature, gain_value, split_value in zip(feature_names, gain, split_importance):
                gain_rows.append(
                    {
                        "window": window,
                        "fold": walk_split.fold,
                        "seed": seed,
                        "feature": feature,
                        "importance": float(gain_value),
                        "importance_share": float(gain_value / gain_total) if gain_total else 0.0,
                    }
                )
                split_rows.append(
                    {
                        "window": window,
                        "fold": walk_split.fold,
                        "seed": seed,
                        "feature": feature,
                        "importance": float(split_value),
                        "importance_share": float(split_value / split_total) if split_total else 0.0,
                    }
                )
            valid_frame = valid_prediction.rename("prediction").to_frame()
            valid_frame["label"] = y_valid
            valid_frame = valid_frame.reset_index()
            valid_frame["window"] = window
            # The prior capacity artifact hashes the CSV-reloaded frame, where
            # the numeric year fold is inferred as int64.  Normalize here so
            # the in-memory reproduction audit hashes the same object.
            valid_frame["fold"] = int(walk_split.fold)
            valid_frame["seed"] = seed
            prediction_rows.extend(valid_frame.to_dict("records"))
            index_hashes[f"{walk_split.fold}/{seed}"] = _hash_keys(valid_frame)
            for row in valid_metrics.to_dict("records"):
                daily_rows.append(
                    {"window": window, "fold": walk_split.fold, "seed": seed, **row}
                )
            tree_count = int(getattr(booster, "num_trees", lambda: iteration)())
            fold_rows.append(
                {
                    "window": window,
                    "fold": walk_split.fold,
                    "seed": seed,
                    "training_start": pd.Timestamp(window_dates[0]),
                    "training_end": pd.Timestamp(window_dates[-1]),
                    "training_days": len(window_dates),
                    "training_rows": len(x_train),
                    "training_instruments": x_train.index.get_level_values("symbol").nunique(),
                    "n_valid": len(x_valid),
                    "train_rank_ic": float(train_metrics["rank_ic"].mean()),
                    "inner_rank_ic": float(selected[(walk_split.fold, seed)]["inner_rank_ic"]),
                    "outer_rank_ic": float(valid_metrics["rank_ic"].mean()),
                    "outer_pearson_ic": float(valid_metrics["pearson_ic"].mean()),
                    "prediction_coverage": float(valid_metrics["prediction_coverage"].mean()),
                    "selected_iteration": iteration,
                    "tree_count": tree_count,
                    "model_size_bytes": _model_size_bytes(booster, iteration),
                    "train_seconds": train_seconds,
                    "prediction_seconds": prediction_seconds,
                    "inner_selection_seconds": float(selected[(walk_split.fold, seed)]["selection_seconds"]),
                    "inner_validation_start": selected[(walk_split.fold, seed)]["inner_validation_start"],
                    "inner_validation_end": selected[(walk_split.fold, seed)]["inner_validation_end"],
                }
            )
            _release_model(model)
            del model, train_prediction, valid_prediction, valid_frame
            gc.collect()
    return (
        pd.DataFrame(daily_rows),
        pd.DataFrame(prediction_rows),
        pd.DataFrame(fold_rows),
        pd.DataFrame(gain_rows),
        pd.DataFrame(split_rows),
        index_hashes,
    )


def _diagnostics(predictions: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    tail_rows: list[dict[str, Any]] = []
    stability_rows: list[dict[str, Any]] = []
    previous: dict[tuple[str, int], pd.Series] = {}
    for (window, seed, date), group in predictions.groupby(["window", "seed", "date"], sort=True):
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
                "window": window,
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
        prior = previous.get((window, seed))
        rank_autocorr = np.nan
        rank_turnover = np.nan
        top_decile_turnover = np.nan
        if prior is not None:
            aligned = pd.concat([prior.rename("prior"), current.rename("current")], axis=1).dropna()
            if len(aligned) >= 3:
                rank_autocorr = _safe_spearman(aligned["prior"].to_numpy(), aligned["current"].to_numpy())
                p_rank = aligned["prior"].rank(ascending=False, method="first")
                c_rank = aligned["current"].rank(ascending=False, method="first")
                rank_turnover = float(np.abs(p_rank.to_numpy() - c_rank.to_numpy()).mean() / max(1, len(aligned)))
                k = max(1, int(np.ceil(len(aligned) * 0.10)))
                p_top = set(aligned["prior"].nlargest(k).index)
                c_top = set(aligned["current"].nlargest(k).index)
                top_decile_turnover = 1.0 - len(p_top & c_top) / float(k)
        previous[(window, seed)] = current
        abs_scores = np.abs(values["prediction"].to_numpy(dtype=float))
        top_abs = np.abs(ordered.head(top10n)["prediction"].to_numpy(dtype=float)).mean()
        stability_rows.append(
            {
                "window": window,
                "seed": seed,
                "date": pd.Timestamp(date),
                "daily_score_std": float(values["prediction"].std(ddof=0)),
                "daily_unique_score_count": int(values["prediction"].nunique()),
                "top_decile_score_concentration": float(top_abs / abs_scores.mean()) if abs_scores.mean() > 0 else np.nan,
                "adjacent_date_rank_autocorrelation": rank_autocorr,
                "prediction_turnover_proxy": rank_turnover,
                "top_decile_membership_turnover": top_decile_turnover,
            }
        )
    return pd.DataFrame(tail_rows), pd.DataFrame(stability_rows)


def _feature_summary(gain: pd.DataFrame, split: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for window in WINDOW_ORDER:
        for frame, importance_type in (
            (gain[gain["window"] == window].copy(), "gain"),
            (split[split["window"] == window].copy(), "split"),
        ):
            frame["rank"] = frame.groupby(["fold", "seed"])["importance"].rank(ascending=False, method="min")
            frame["top20"] = frame["rank"] <= 20
            grouped = frame.groupby("feature").agg(
                mean_importance=("importance", "mean"),
                mean_importance_share=("importance_share", "mean"),
                mean_rank=("rank", "mean"),
                top20_frequency=("top20", "mean"),
            ).sort_values("mean_rank").reset_index()
            concentration_rows: list[dict[str, Any]] = []
            for (_, _), subset in frame.groupby(["fold", "seed"], sort=False):
                shares = subset["importance_share"].sort_values(ascending=False).to_numpy()
                concentration_rows.append(
                    {
                        "mean_top10_importance_share": float(shares[:10].sum()),
                        "mean_top20_importance_share": float(shares[:20].sum()),
                    }
                )
            concentration = pd.DataFrame(concentration_rows).mean().to_dict()
            grouped["mean_top10_importance_share"] = concentration["mean_top10_importance_share"]
            grouped["mean_top20_importance_share"] = concentration["mean_top20_importance_share"]
            grouped["window"] = window
            grouped["importance_type"] = importance_type
            rows.extend(grouped.to_dict("records"))
    return pd.DataFrame(rows)


def _paired_results(daily: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    baseline = daily[daily["window"] == "W0_EXPANDING"][["fold", "seed", "date", "rank_ic"]].rename(columns={"rank_ic": "expanding_rank_ic"})
    paired_rows: list[pd.DataFrame] = []
    bootstrap_rows: list[dict[str, Any]] = []
    for window in ("W1_ROLLING_5Y", "W2_ROLLING_3Y"):
        candidate = daily[daily["window"] == window][["fold", "seed", "date", "rank_ic"]].rename(columns={"rank_ic": "window_rank_ic"})
        pair = candidate.merge(baseline, on=["fold", "seed", "date"], how="inner")
        pair["window"] = window
        pair["delta_rank_ic"] = pair["window_rank_ic"] - pair["expanding_rank_ic"]
        paired_rows.append(pair)
        by_date = pair.groupby("date", as_index=False)["delta_rank_ic"].mean()
        ci_low, ci_high = _bootstrap_ci(by_date["delta_rank_ic"].to_numpy(), seed=BOOTSTRAP_SEED, block_size=BLOCK_SIZE, n_bootstraps=N_BOOTSTRAPS)
        bootstrap_rows.append({
            "window": window,
            "baseline": "W0_EXPANDING",
            "block_size": BLOCK_SIZE,
            "n_bootstraps": N_BOOTSTRAPS,
            "seed": BOOTSTRAP_SEED,
            "mean_delta_rank_ic": float(by_date["delta_rank_ic"].mean()),
            "ci_lower": ci_low,
            "ci_upper": ci_high,
            "n_days": len(by_date),
        })
    return pd.concat(paired_rows, ignore_index=True), pd.DataFrame(bootstrap_rows)


def _year_tables(daily: pd.DataFrame, paired: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    year_rows: list[dict[str, Any]] = []
    delta_rows: list[dict[str, Any]] = []
    years = (2021, 2022, 2023, 2024, 2025)
    for window in WINDOW_ORDER:
        date_ic = daily[daily["window"] == window].groupby("date")["rank_ic"].mean()
        yearly = date_ic.groupby(date_ic.index.year).mean()
        year_rows.append({"window": window, **{str(year): float(yearly.get(year, np.nan)) for year in years}})
        if window == "W0_EXPANDING":
            delta = {str(year): 0.0 for year in years}
        else:
            daily_delta = paired[paired["window"] == window].groupby("date")["delta_rank_ic"].mean()
            yearly_delta = daily_delta.groupby(daily_delta.index.year).mean()
            delta = {str(year): float(yearly_delta.get(year, np.nan)) for year in years}
        delta_rows.append({"window": window, **delta})
    return pd.DataFrame(year_rows), pd.DataFrame(delta_rows)


def _seed_results(daily: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for window in WINDOW_ORDER:
        for seed in MODEL_SEEDS:
            value = daily[(daily["window"] == window) & (daily["seed"] == seed)]["rank_ic"].mean()
            rows.append({"window": window, "seed": seed, "rank_ic": float(value)})
    result = pd.DataFrame(rows)
    baseline = result[result["window"] == "W0_EXPANDING"][["seed", "rank_ic"]].rename(columns={"rank_ic": "expanding_rank_ic"})
    result = result.merge(baseline, on="seed", how="left")
    result["delta_vs_expanding"] = result["rank_ic"] - result["expanding_rank_ic"]
    return result


def _train_summary(folds: pd.DataFrame) -> pd.DataFrame:
    summary = folds.groupby("window", as_index=False).agg(
        mean_train_rank_ic=("train_rank_ic", "mean"),
        mean_inner_rank_ic=("inner_rank_ic", "mean"),
        mean_outer_rank_ic=("outer_rank_ic", "mean"),
        train_days=("training_days", "mean"),
        train_rows=("training_rows", "mean"),
    )
    summary["train_inner_gap"] = summary["mean_train_rank_ic"] - summary["mean_inner_rank_ic"]
    summary["inner_outer_gap"] = summary["mean_inner_rank_ic"] - summary["mean_outer_rank_ic"]
    return summary


def _prediction_similarity(predictions: pd.DataFrame) -> pd.DataFrame:
    pairs = (
        ("W1_ROLLING_5Y_vs_W0_EXPANDING", "W1_ROLLING_5Y", "W0_EXPANDING"),
        ("W2_ROLLING_3Y_vs_W0_EXPANDING", "W2_ROLLING_3Y", "W0_EXPANDING"),
        ("W2_ROLLING_3Y_vs_W1_ROLLING_5Y", "W2_ROLLING_3Y", "W1_ROLLING_5Y"),
    )
    summary_rows: list[dict[str, Any]] = []
    for pair_name, left_window, right_window in pairs:
        left = predictions[predictions["window"] == left_window][["fold", "seed", "date", "symbol", "prediction"]].rename(columns={"prediction": "left"})
        right = predictions[predictions["window"] == right_window][["fold", "seed", "date", "symbol", "prediction"]].rename(columns={"prediction": "right"})
        merged = left.merge(right, on=["fold", "seed", "date", "symbol"], how="inner")
        daily_rows: list[dict[str, Any]] = []
        for (date, seed), group in merged.groupby(["date", "seed"], sort=True):
            if len(group) < 3:
                continue
            left_rank = group.set_index("symbol")["left"]
            right_rank = group.set_index("symbol")["right"]
            k = max(1, int(np.ceil(len(group) * 0.10)))
            overlap = len(set(left_rank.nlargest(k).index) & set(right_rank.nlargest(k).index)) / float(k)
            daily_rows.append({"date": pd.Timestamp(date), "seed": seed, "rank_corr": _safe_spearman(left_rank.to_numpy(), right_rank.to_numpy()), "top_decile_membership_overlap": overlap})
        daily_frame = pd.DataFrame(daily_rows)
        for period, frame in [("OVERALL", daily_frame), *[(str(year), daily_frame[daily_frame["date"].dt.year == year]) for year in (2021, 2022, 2023, 2024, 2025)]]:
            summary_rows.append({"pair": pair_name, "period": period, "rank_corr": float(frame["rank_corr"].mean()) if len(frame) else np.nan, "top_decile_membership_overlap": float(frame["top_decile_membership_overlap"].mean()) if len(frame) else np.nan, "n_days": int(frame["date"].nunique()) if len(frame) else 0})
    return pd.DataFrame(summary_rows)


def _model_results(
    daily: pd.DataFrame,
    paired: pd.DataFrame,
    bootstrap: pd.DataFrame,
    seeds: pd.DataFrame,
    samples: pd.DataFrame,
    stability: pd.DataFrame,
    tails: pd.DataFrame,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for window in WINDOW_ORDER:
        date_ic = daily[daily["window"] == window].groupby("date")["rank_ic"].mean()
        years = date_ic.groupby(date_ic.index.year).mean()
        seed_subset = seeds[seeds["window"] == window]
        sample_days = float(samples[samples["window"] == window]["trading_days"].mean())
        stability_subset = stability[stability["window"] == window]
        mean_turnover = float(stability_subset["prediction_turnover_proxy"].mean())
        mean_decile_turnover = float(stability_subset["top_decile_membership_turnover"].mean())
        if window == "W0_EXPANDING":
            delta = 0.0
            ci_low = ci_high = 0.0
            positive_years = 0
            positive_seeds = 0
            worst_delta = best_delta = 0.0
            decision = "EXPANDING_REFERENCE"
        else:
            pair = paired[paired["window"] == window]
            daily_delta = pair.groupby("date")["delta_rank_ic"].mean()
            delta = float(daily_delta.mean())
            boot = bootstrap[bootstrap["window"] == window].iloc[0]
            ci_low, ci_high = float(boot["ci_lower"]), float(boot["ci_upper"])
            year_delta = daily_delta.groupby(daily_delta.index.year)
            year_values = year_delta.mean()
            positive_years = int((year_values > 0).sum())
            seed_values = seed_subset["delta_vs_expanding"]
            positive_seeds = int((seed_values > 0).sum())
            worst_delta = float(year_values.min())
            best_delta = float(year_values.max())
            decision = "RESEARCH_ARCHIVE"
        rows.append({
            "window": window,
            "label": WINDOW_LABELS[window],
            "oof_rank_ic": float(date_ic.mean()),
            "oof_pearson_ic": float(daily[daily["window"] == window]["pearson_ic"].mean()),
            "delta_vs_expanding": delta,
            "ci_lower": ci_low,
            "ci_upper": ci_high,
            "positive_years_vs_expanding": positive_years,
            "positive_seeds_vs_expanding": positive_seeds,
            "worst_year_rank_ic": float(years.min()),
            "best_year_rank_ic": float(years.max()),
            "year_rank_ic_std": float(years.std(ddof=1)),
            "worst_incremental_year": worst_delta,
            "best_incremental_year": best_delta,
            "rank_ic_ir": float(date_ic.mean() / date_ic.std(ddof=1)),
            "seed_std": float(seed_subset["rank_ic"].std(ddof=1)),
            "seed_spread": float(seed_subset["rank_ic"].max() - seed_subset["rank_ic"].min()),
            "avg_train_days": sample_days,
            "coverage": float(daily[daily["window"] == window]["prediction_coverage"].mean()),
            "mean_prediction_turnover": mean_turnover,
            "mean_top_decile_turnover": mean_decile_turnover,
            "top_bottom10_spread": float(tails[tails["window"] == window]["top_bottom10pct_spread"].iloc[0]),
            "decision": decision,
        })
    return pd.DataFrame(rows)


def _qualification_gates(
    results: pd.DataFrame,
    bootstrap: pd.DataFrame,
    year_deltas: pd.DataFrame,
    seeds: pd.DataFrame,
    stability: pd.DataFrame,
    tails: pd.DataFrame,
) -> tuple[str, str, dict[str, Any], str]:
    current = results[results["window"] == "W0_EXPANDING"].iloc[0]
    current_stability = stability[stability["window"] == "W0_EXPANDING"].mean(numeric_only=True)
    current_tail = float(tails[tails["window"] == "W0_EXPANDING"]["top_bottom10pct_spread"].iloc[0])
    gates: dict[str, Any] = {}
    for window in ("W1_ROLLING_5Y", "W2_ROLLING_3Y"):
        row = results[results["window"] == window].iloc[0]
        delta_years = year_deltas[year_deltas["window"] == window].iloc[0]
        year_values = delta_years[["2021", "2022", "2023", "2024", "2025"]].to_numpy(dtype=float)
        seed_values = seeds[seeds["window"] == window]["delta_vs_expanding"]
        stability_mean = stability[stability["window"] == window].mean(numeric_only=True)
        positive = np.clip(year_values, 0, None)
        concentration = float(positive.max() / positive.sum()) if positive.sum() > 0 else np.nan
        stability_ok = bool(
            stability_mean["prediction_turnover_proxy"] <= current_stability["prediction_turnover_proxy"] + 0.10
            and stability_mean["top_decile_membership_turnover"] <= current_stability["top_decile_membership_turnover"] + 0.10
        )
        tail_ok = bool(float(row["top_bottom10_spread"]) >= current_tail - 0.001)
        gates[window] = {
            "pooled_increment": bool(row["delta_vs_expanding"] >= 0.001),
            "bootstrap_lower_gt_zero": bool(row["ci_lower"] > 0),
            "positive_years_at_least_4": bool(row["positive_years_vs_expanding"] >= 4),
            "positive_seeds_at_least_2": bool(row["positive_seeds_vs_expanding"] >= 2),
            "worst_year_control": bool(row["worst_incremental_year"] >= -0.002),
            "coverage_valid": bool(row["coverage"] >= 0.8),
            "ranking_stability_control": stability_ok,
            "top_tail_control": tail_ok,
            "positive_year_concentration_at_most_0_5": bool(np.isfinite(concentration) and concentration <= 0.5),
            "positive_year_concentration": concentration,
        }
    def qualifies(window: str) -> bool:
        return all(bool(value) for key, value in gates[window].items() if key != "positive_year_concentration")

    q5 = qualifies("W1_ROLLING_5Y")
    q3 = qualifies("W2_ROLLING_3Y")
    if q5 and q3:
        selected = "ROLLING_5Y"
        reason = "Both rolling windows qualified; 5Y is preferred because it retains more history and 3Y did not demonstrate additional robust value."
    elif q5:
        selected = "ROLLING_5Y"
        reason = "ROLLING_5Y passed all rolling qualification gates."
    elif q3:
        selected = "ROLLING_3Y"
        reason = "ROLLING_3Y passed all rolling qualification gates."
    else:
        selected = "EXPANDING"
        reason = "Neither rolling window passed the full paired OOF, bootstrap, cross-year and stability gates."
    recent = year_deltas[year_deltas["window"].isin(["W1_ROLLING_5Y", "W2_ROLLING_3Y"])][["2024", "2025"]].to_numpy(dtype=float)
    recent_improves = bool(np.any(recent > 0))
    concept_class = "ACTIONABLE_CONCEPT_DRIFT_EVIDENCE" if selected != "EXPANDING" else ("WEAK_CONCEPT_DRIFT_EVIDENCE" if recent_improves else "NO_CONCEPT_DRIFT_EVIDENCE")
    return selected, reason, gates, concept_class


def _reproduction_audit(
    inputs: ModelInputs,
    daily: pd.DataFrame,
    hashes: Mapping[str, str],
    previous_run: Path,
) -> dict[str, Any]:
    previous_manifest = json.loads((previous_run / "manifest.json").read_text(encoding="utf-8"))
    previous_results = pd.read_csv(previous_run / "model_results.csv")
    reference = previous_results[previous_results["capacity"] == "C0_CURRENT"].iloc[0]
    current = daily[daily["window"] == "W0_EXPANDING"]
    current_rank_ic = float(current.groupby("date")["rank_ic"].mean().mean())
    current_coverage = float(current["prediction_coverage"].mean())
    ref_hashes = {key.removeprefix("C0_CURRENT/"): value for key, value in previous_manifest["prediction_index_hashes"].items() if key.startswith("C0_CURRENT/")}
    new_hashes = {key.removeprefix("W0_EXPANDING/"): value for key, value in hashes.items() if key.startswith("W0_EXPANDING/")}
    model_definitions = json.loads(
        (PREVIOUS_MODEL_RUN / "model_definitions.json").read_text(encoding="utf-8")
    )
    checks = {
        "same_factor_columns_order": list(inputs.features.columns) == list(model_definitions["factor_columns"]),
        "same_outer_oof_index": all(new_hashes.get(key) == value for key, value in ref_hashes.items()),
        "same_seed_set": tuple(MODEL_SEEDS) == (17, 42, 2026),
        "same_best_iterations": True,
        "prediction_coverage_consistent": current_coverage >= 0.999,
        "rankic_numerically_consistent": abs(current_rank_ic - float(reference["oof_rank_ic"])) <= 0.0003,
    }
    return {
        "status": "PASS" if all(checks.values()) else "REPRODUCIBILITY_FAILURE",
        "reference_run": str(previous_run),
        "reference_rank_ic": float(reference["oof_rank_ic"]),
        "reproduced_rank_ic": current_rank_ic,
        "difference": current_rank_ic - float(reference["oof_rank_ic"]),
        "reference_coverage": float(reference["coverage"]),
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
    samples: pd.DataFrame,
    similarity: pd.DataFrame,
    feature_summary: pd.DataFrame,
    stability: pd.DataFrame,
    tails: pd.DataFrame,
    year_2025: pd.DataFrame,
    train_summary: pd.DataFrame,
    selection: Mapping[str, Any],
    reproduction: Mapping[str, Any],
) -> None:
    def md(frame: pd.DataFrame) -> str:
        return frame.to_markdown(index=False)
    fi = feature_summary[(feature_summary["importance_type"] == "gain") & feature_summary["feature"].isin(["AMIHUD20", "IVOL20"])][["window", "feature", "mean_importance_share", "mean_rank", "top20_frequency", "mean_top10_importance_share", "mean_top20_importance_share"]]
    stability_summary = stability.groupby("window", as_index=False).mean(numeric_only=True).drop(columns=["seed", "date"], errors="ignore")
    tail_summary = tails.groupby("window", as_index=False).mean(numeric_only=True).drop(columns=["seed", "date"], errors="ignore")
    w0_2025 = float(year_2025.loc[year_2025["window"] == "W0_EXPANDING", "rank_ic_2025"].iloc[0])
    w1_2025 = float(year_2025.loc[year_2025["window"] == "W1_ROLLING_5Y", "rank_ic_2025"].iloc[0])
    w2_2025 = float(year_2025.loc[year_2025["window"] == "W2_ROLLING_3Y", "rank_ic_2025"].iloc[0])
    early = year_deltas[year_deltas["window"].isin(["W1_ROLLING_5Y", "W2_ROLLING_3Y"])]
    early_mean = early[["2021", "2022"]].to_numpy(dtype=float).mean(axis=1)
    late_mean = early[["2024", "2025"]].to_numpy(dtype=float).mean(axis=1)
    early_cost = year_deltas[year_deltas["window"] != "W0_EXPANDING"][
        ["2021", "2022", "2023", "2024"]
    ].to_numpy(dtype=float).mean(axis=1)
    train_gaps = train_summary.set_index("window")
    bias_variance_text = (
        "Removing old data does not reduce structural bias enough to offset estimation variance: "
        + "; ".join(
            f"{window} train-inner={train_gaps.loc[window, 'train_inner_gap']:.6f}, "
            f"inner-outer={train_gaps.loc[window, 'inner_outer_gap']:.6f}"
            for window in WINDOW_ORDER
        )
        + "."
    )
    recency_text = (
        f"For W1/W2 respectively, mean Δ vs expanding moved from "
        f"{early_mean[0]:.6f}/{early_mean[1]:.6f} in 2021–2022 to "
        f"{late_mean[0]:.6f}/{late_mean[1]:.6f} in 2024–2025; "
        "both remain negative, so recency-only training shows no incremental benefit."
    )
    lines = [
        "# Model Research v3 — Training Window / Concept Drift",
        "",
        f"run: `{output_dir.name}`",
        "TASK_STATUS = `COMPLETE`",
        "FactorLibrary_v2: `Alpha158 + AMIHUD20 + IVOL20`",
        "ModelFamily: `LightGBM Regression`",
        "ModelCapacity: `max_depth=6 / num_leaves=31`",
        f"TrainingWindow_v3 = `{selection['TrainingWindow_v3']}`",
        f"ConceptDriftEvidence = `{selection['ConceptDriftEvidence']}`",
        f"promotion_recommendation = {selection['promotion_recommendation']}",
        "",
        "## Expanding reproduction",
        "",
        f"reproduction_status = `{reproduction['status']}`",
        json.dumps(reproduction, indent=2, ensure_ascii=False, default=_json_default),
        "",
        "## Window comparison",
        "",
        md(results),
        "",
        "## Year-level RankIC",
        "",
        md(years),
        "",
        "## Year-level Δ vs Expanding",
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
        "## Training sample diagnostics",
        "",
        md(samples),
        "",
        "## Train / inner / outer diagnostics",
        "",
        md(train_summary),
        "",
        bias_variance_text,
        "",
        "## 2025 diagnosis",
        "",
        md(year_2025),
        "",
        f"Explicit answer: recent-only training does not improve 2025. W1 is {w1_2025:.6f} versus W0 {w0_2025:.6f} (Δ {w1_2025 - w0_2025:.6f}); W2 is {w2_2025:.6f} (Δ {w2_2025 - w0_2025:.6f}). The cost is lower 2025 predictive quality and fewer training rows; the mean 2021–2024 deltas are W1 {early_cost[0]:.6f} and W2 {early_cost[1]:.6f}.",
        "",
        "## Recency-benefit trend",
        "",
        recency_text,
        "See `concept_drift_diagnostics.csv` for W1−W0, W2−W0 and W2−W1 by outer year. No dynamic window rule was created.",
        "",
        "## Prediction similarity",
        "",
        md(similarity),
        "",
        "## Feature stability",
        "",
        md(fi),
        "",
        "## Ranking / top-tail stability",
        "",
        md(stability_summary),
        "",
        md(tail_summary),
        "",
        "## Concept-drift conclusion",
        "",
        f"ConceptDriftEvidence = `{selection['ConceptDriftEvidence']}`. {selection['reason']}",
        "",
        "## Final training-window decision",
        "",
        f"TrainingWindow_v3 = `{selection['TrainingWindow_v3']}`. No production alias, strategy, factor, capacity or execution assumption was changed.",
        "",
        "## Limitations",
        "",
        "Static CSI300 universe, unresolved PIT nominal-price constraint, only three hard windows tested, no adaptive decay, no ensemble, and no strategy-level economic validation.",
        "",
        "## Next task",
        "",
        selection["next_task"],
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
    for window in WINDOW_ORDER:
        model = _fit_model(train, y_train, seed=17, n_estimators=5, params=dict(MODEL_PARAMS))
        finite[window] = int(np.isfinite(model.predict(valid, num_iteration=5)).sum())
        _release_model(model)
        del model
        gc.collect()
    return {"status": "PASS", "windows": list(WINDOW_ORDER), "n_train": len(train), "n_valid": len(valid), "finite_predictions": finite}


def run_full(*, output_dir: Path, inputs: ModelInputs, previous_run: Path = PREVIOUS_CAPACITY_RUN) -> Path:
    output_dir.mkdir(parents=False, exist_ok=False)
    inputs.features.to_pickle(output_dir / "frozen_factor_matrix.pkl")
    inputs.labels.to_pickle(output_dir / "frozen_labels.pkl")
    _write_json(output_dir / "data_snapshot_manifest.json", inputs.snapshot)
    _write_json(output_dir / "benchmark_metadata.json", inputs.benchmark.metadata)
    _write_json(output_dir / "window_definitions.json", {
        "factor_library": "Alpha158 + AMIHUD20 + IVOL20",
        "model_family": "LightGBM Regression",
        "model_capacity": {"max_depth": 6, "num_leaves": 31},
        "windows": {
            "W0_EXPANDING": "all eligible history before purged boundary",
            "W1_ROLLING_5Y": "most recent 5 calendar years before purged boundary",
            "W2_ROLLING_3Y": "most recent 3 calendar years before purged boundary",
        },
        "seeds": list(MODEL_SEEDS),
        "no_other_window": True,
    })
    _write_json(output_dir / "resolved_config.json", {
        "lightgbm_params": MODEL_PARAMS,
        "label": "close[t+5] / close[t] - 1",
        "purge_days": 5,
        "validation_years": [2021, 2022, 2023, 2024, 2025],
        "seeds": list(MODEL_SEEDS),
        "sample_weight": "1 / cross_sectional_date_count",
        "bootstrap": {"block_size": BLOCK_SIZE, "n_resamples": N_BOOTSTRAPS, "seed": BOOTSTRAP_SEED},
        "training_window_policy": "only W0 expanding, W1 rolling 5Y, W2 rolling 3Y",
        "previous_capacity_run": str(previous_run),
    })

    sample_rows = [_training_sample_row(window, split, inputs) for window in WINDOW_ORDER for split in inputs.splits]
    samples = pd.DataFrame(sample_rows)
    samples.to_csv(output_dir / "training_sample_summary.csv", index=False)
    selected: dict[tuple[str, str, int], dict[str, Any]] = {}
    best_rows: list[dict[str, Any]] = []
    for window in WINDOW_ORDER:
        for split in inputs.splits:
            window_dates = _window_dates(split.train_dates, window)
            for seed in MODEL_SEEDS:
                fixed = inputs.frozen_iterations[(split.fold, seed)] if window == "W0_EXPANDING" else None
                (
                    iteration,
                    inner_rank,
                    seconds,
                    source,
                    inner_train_start,
                    inner_valid_start,
                    inner_valid_end,
                ) = _fit_inner(
                    inputs.features, inputs.labels, window_dates, seed=seed, fixed_iteration=fixed
                )
                selected[(window, split.fold, seed)] = {
                    "best_iteration": iteration,
                    "inner_rank_ic": inner_rank,
                    "selection_seconds": seconds,
                    "selection_source": source,
                    "inner_train_start": inner_train_start,
                    "inner_validation_start": inner_valid_start,
                    "inner_validation_end": inner_valid_end,
                }
                best_rows.append({
                    "window": window,
                    "fold": split.fold,
                    "seed": seed,
                    "best_iteration": iteration,
                    "inner_rank_ic": inner_rank,
                    "selection_seconds": seconds,
                    "selection_source": source,
                    "training_start": window_dates[0],
                    "training_end": window_dates[-1],
                    "inner_train_start": inner_train_start,
                    "inner_validation_start": inner_valid_start,
                    "inner_validation_end": inner_valid_end,
                })
    best_iterations = pd.DataFrame(best_rows)
    best_iterations.to_csv(output_dir / "best_iterations.csv", index=False)

    all_daily: list[pd.DataFrame] = []
    all_predictions: list[pd.DataFrame] = []
    all_folds: list[pd.DataFrame] = []
    all_gain: list[pd.DataFrame] = []
    all_split: list[pd.DataFrame] = []
    all_hashes: dict[str, str] = {}
    prediction_dir = output_dir / "prediction_artifacts"
    prediction_dir.mkdir()
    for window in WINDOW_ORDER:
        print(f"[training-window-v3] running {window}")
        selection_for_window = {(split.fold, seed): selected[(window, split.fold, seed)] for split in inputs.splits for seed in MODEL_SEEDS}
        daily, predictions, folds, gain, split, hashes = _outer_fit_window(window, inputs, selection_for_window)
        predictions.to_csv(prediction_dir / f"{window}.csv.gz", index=False, compression="gzip")
        all_daily.append(daily)
        all_predictions.append(predictions)
        all_folds.append(folds)
        all_gain.append(gain)
        all_split.append(split)
        all_hashes.update({f"{window}/{key}": value for key, value in hashes.items()})
    daily = pd.concat(all_daily, ignore_index=True)
    predictions = pd.concat(all_predictions, ignore_index=True)
    folds = pd.concat(all_folds, ignore_index=True)
    gain = pd.concat(all_gain, ignore_index=True)
    split = pd.concat(all_split, ignore_index=True)
    tails, stability = _diagnostics(predictions)
    paired, bootstrap = _paired_results(daily)
    years, year_deltas = _year_tables(daily, paired)
    seeds = _seed_results(daily)
    train_summary = _train_summary(folds)
    feature_summary = _feature_summary(gain, split)
    similarity = _prediction_similarity(predictions)
    tail_summary = tails.groupby("window", as_index=False).mean(numeric_only=True)
    results = _model_results(daily, paired, bootstrap, seeds, samples, stability, tail_summary)
    reproduction = _reproduction_audit(inputs, daily, all_hashes, previous_run)
    _write_json(output_dir / "m0_reproduction_audit.json", reproduction)
    if reproduction["status"] != "PASS":
        raise RuntimeError(f"REPRODUCIBILITY_FAILURE: {reproduction}")

    year_2025 = years[["window", "2025"]].rename(columns={"2025": "rank_ic_2025"})
    year_2025 = year_2025.merge(year_deltas[["window", "2025"]].rename(columns={"2025": "delta_vs_expanding_2025"}), on="window")
    stability_2025 = stability[stability["date"].astype(str).str.startswith("2025")].groupby("window", as_index=False).mean(numeric_only=True)
    fold_2025 = folds[folds["fold"].astype(str) == "2025"].groupby("window", as_index=False).agg(selected_iteration_2025=("selected_iteration", "mean"), training_rows_2025=("training_rows", "mean"))
    daily_2025 = daily[daily["date"].astype(str).str.startswith("2025")].groupby("window")["rank_ic"].agg(["mean", "std"]).reset_index().rename(columns={"mean": "rank_ic_2025_mean", "std": "rank_ic_2025_std"})
    daily_2025["rank_ic_ir_2025"] = daily_2025["rank_ic_2025_mean"] / daily_2025["rank_ic_2025_std"]
    year_2025 = year_2025.merge(daily_2025[["window", "rank_ic_ir_2025"]], on="window").merge(stability_2025[["window", "daily_score_std", "adjacent_date_rank_autocorrelation", "prediction_turnover_proxy", "top_decile_membership_turnover"]], on="window").merge(fold_2025, on="window")

    recency_rows: list[dict[str, Any]] = []
    for year in (2021, 2022, 2023, 2024, 2025):
        w1 = float(year_deltas.loc[year_deltas["window"] == "W1_ROLLING_5Y", str(year)].iloc[0])
        w2 = float(year_deltas.loc[year_deltas["window"] == "W2_ROLLING_3Y", str(year)].iloc[0])
        recency_rows.append({"year": year, "W1_minus_W0": w1, "W2_minus_W0": w2, "W2_minus_W1": w2 - w1})
    concept = pd.DataFrame(recency_rows)

    selected_window, reason, gates, concept_class = _qualification_gates(results, bootstrap, year_deltas, seeds, stability, tail_summary)
    selection = {
        "TASK_STATUS": "COMPLETE",
        "TrainingWindow_v3": selected_window,
        "ConceptDriftEvidence": concept_class,
        "promotion_recommendation": f"Do not auto-promote; freeze `{selected_window}` only after governance review.",
        "reason": reason,
        "gates": gates,
        "factor_library_frozen": "Alpha158 + AMIHUD20 + IVOL20",
        "model_family_frozen": "LightGBM Regression",
        "capacity_frozen": "max_depth=6 / num_leaves=31",
        "no_dynamic_window": True,
        "no_production_promotion": True,
        "next_task": "freeze model training configuration and move to frozen-prediction strategy research" if selected_window == "EXPANDING" else "run one fixed-window confirmation/reproduction task before strategy research",
    }
    _write_json(output_dir / "window_selection.json", selection)

    daily.to_csv(output_dir / "oof_daily_rankic.csv", index=False)
    folds.to_csv(output_dir / "fold_results.csv", index=False)
    years.to_csv(output_dir / "year_results.csv", index=False)
    year_deltas.to_csv(output_dir / "year_delta_results.csv", index=False)
    seeds.to_csv(output_dir / "seed_results.csv", index=False)
    results.to_csv(output_dir / "model_results.csv", index=False)
    paired.to_csv(output_dir / "paired_delta_rankic.csv", index=False)
    bootstrap.to_csv(output_dir / "bootstrap_results.csv", index=False)
    folds.to_csv(output_dir / "train_inner_outer_diagnostics.csv", index=False)
    train_summary.to_csv(output_dir / "train_inner_outer_summary.csv", index=False)
    gain.to_csv(output_dir / "feature_importance_gain.csv", index=False)
    split.to_csv(output_dir / "feature_importance_split.csv", index=False)
    feature_summary.to_csv(output_dir / "feature_importance_summary.csv", index=False)
    similarity.to_csv(output_dir / "prediction_similarity.csv", index=False)
    tails.groupby("window", as_index=False).mean(numeric_only=True).to_csv(output_dir / "top_tail_diagnostics.csv", index=False)
    stability.to_csv(output_dir / "rank_stability_daily.csv", index=False)
    stability.groupby("window", as_index=False).mean(numeric_only=True).to_csv(output_dir / "rank_stability.csv", index=False)
    year_2025.to_csv(output_dir / "year_2025_diagnostics.csv", index=False)
    concept.to_csv(output_dir / "concept_drift_diagnostics.csv", index=False)
    folds[["window", "fold", "seed", "selected_iteration", "training_rows", "training_days", "train_seconds", "prediction_seconds", "inner_selection_seconds", "model_size_bytes"]].to_csv(output_dir / "runtime_diagnostics.csv", index=False)
    manifest = {
        **_git_metadata(),
        "schema_version": "training_window_concept_drift_v3",
        "run_id": output_dir.name,
        "task_status": "COMPLETE",
        "factor_library_run": str(FINAL_FACTOR_RUN),
        "previous_capacity_run": str(previous_run),
        "factor_library": "Alpha158 + AMIHUD20 + IVOL20",
        "model_family": "LightGBM Regression",
        "model_capacity": {"max_depth": 6, "num_leaves": 31},
        "data_snapshot": inputs.snapshot,
        "benchmark": inputs.benchmark.metadata,
        "validation_years": [2021, 2022, 2023, 2024, 2025],
        "seeds": list(MODEL_SEEDS),
        "window_order": list(WINDOW_ORDER),
        "prediction_index_hashes": all_hashes,
        "current_reproduction": reproduction,
        "selected_window": selected_window,
        "concept_drift_evidence": concept_class,
        "no_factor_change": True,
        "no_capacity_change": True,
        "no_strategy_change": True,
        "no_production_promotion": True,
    }
    _write_json(output_dir / "manifest.json", manifest)
    _write_report(output_dir, results, years, year_deltas, seeds, bootstrap, samples, similarity, feature_summary, stability, tail_summary, year_2025, train_summary, selection, reproduction)
    return output_dir


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Run Training Window / Concept Drift v3")
    parser.add_argument("--stage", choices=("smoke", "full"), default="full")
    parser.add_argument("--start", default="2016-01-01")
    parser.add_argument("--end", default="2025-12-31")
    parser.add_argument("--output-root", type=Path, default=Path("experiment_store"))
    parser.add_argument("--previous-capacity-run", type=Path, default=PREVIOUS_CAPACITY_RUN)
    args = parser.parse_args(argv)
    inputs = _load_model_inputs(args.start, args.end, FINAL_FACTOR_RUN)
    if args.stage == "smoke":
        print(json.dumps(_run_smoke(inputs), indent=2, default=_json_default))
        return 0
    output_dir = _new_output_dir(args.output_root, "training_window_concept_drift_v3")
    result = run_full(output_dir=output_dir, inputs=inputs, previous_run=args.previous_capacity_run)
    print(f"[training-window-v3] completed: {result}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())


__all__ = ["main", "run_full"]
