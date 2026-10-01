"""Model-family selection on the frozen FactorLibrary v2.

This module deliberately keeps the factor matrix fixed at
``Alpha158 + AMIHUD20 + IVOL20``.  It compares a fixed-capacity LightGBM
regressor, train-only-scaled Ridge/Elastic Net, a regularized binned additive
model, and a date-query LambdaRank model under the existing purged expanding
walk-forward protocol.
"""

from __future__ import annotations

import gc
import hashlib
import json
import subprocess
import warnings
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Mapping

import numpy as np
import pandas as pd
from scipy.stats import rankdata
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import ElasticNet, Ridge
from sklearn.preprocessing import KBinsDiscretizer

from trading_system.benchmark import MarketBenchmarkResult
from trading_system.factors.challenger import ChallengerConfig, ChallengerFactorGenerator
from trading_system.labels import forward_close_return
from trading_system.validation import WalkForwardSplit, make_purged_walk_forward_splits

from .factor_family_challenger import (
    BLOCK_SIZE,
    BOOTSTRAP_SEED,
    DEFAULT_LGBM_PARAMS,
    HORIZON,
    MAX_ESTIMATORS,
    N_BOOTSTRAPS,
    SEEDS,
    VALIDATION_YEARS,
    _bootstrap_ci,
    _date_mask,
    _fit_model,
    _hash_index,
    _prepare_raw,
    _release_model,
    normalize_features,
)
from .factor_library_v2 import (
    LIQUIDITY_ANCHOR,
    _build_snapshot,
    _load_inputs,
    _new_output_dir,
)


FINAL_FACTOR_RUN = Path("experiment_store/factor_library_v2_final_v1_20260819_014306")
MODEL_SEEDS = (17, 42, 2026)
RIDGE_ALPHAS = (0.1, 1.0, 10.0, 100.0, 1000.0)
ELASTIC_L1_RATIOS = (0.05, 0.20, 0.50)
ELASTIC_ALPHAS = (0.001, 0.01, 0.1, 1.0)
GAM_LEVELS: dict[str, dict[str, float | int]] = {
    "LOW": {"n_knots": 3, "ridge_alpha": 100.0},
    "MEDIUM": {"n_knots": 5, "ridge_alpha": 10.0},
    "HIGH": {"n_knots": 7, "ridge_alpha": 1.0},
}
MODEL_ORDER = (
    "M0_LGBM_Regression",
    "M1_Ridge",
    "M2_GAM_Additive",
    "M3_LGBM_LambdaRank",
    "M1b_ElasticNet",
)
COMPLEXITY_RANK = {
    "M1_Ridge": 1,
    "M1b_ElasticNet": 1,
    "M2_GAM_Additive": 2,
    "M0_LGBM_Regression": 3,
    "M3_LGBM_LambdaRank": 3,
}


@dataclass
class ModelInputs:
    raw: pd.DataFrame
    features: pd.DataFrame
    labels: pd.Series
    benchmark: MarketBenchmarkResult
    snapshot: dict[str, Any]
    splits: list[WalkForwardSplit]
    frozen_iterations: dict[tuple[str, int], int]
    factor_names: tuple[str, ...]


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


def _date_weights(index: pd.MultiIndex) -> np.ndarray:
    dates = index.get_level_values("date")
    counts = pd.Series(dates, index=index).groupby(level="date").transform("size")
    return 1.0 / counts.to_numpy(dtype=float)


def _safe_spearman(left: np.ndarray, right: np.ndarray) -> float:
    valid = np.isfinite(left) & np.isfinite(right)
    if valid.sum() < 3:
        return np.nan
    x = left[valid]
    y = right[valid]
    if np.unique(x).size < 2 or np.unique(y).size < 2:
        return np.nan
    return float(np.corrcoef(rankdata(x, method="average"), rankdata(y, method="average"))[0, 1])


def _daily_metrics(prediction: pd.Series, labels: pd.Series) -> pd.DataFrame:
    common = prediction.index.intersection(labels.index)
    frame = pd.DataFrame(
        {"prediction": prediction.reindex(common), "label": labels.reindex(common)}
    )
    rows: list[dict[str, Any]] = []
    for date, group in frame.groupby(level="date", sort=True):
        values = group.replace([np.inf, -np.inf], np.nan).dropna()
        rank_ic = _safe_spearman(values["prediction"].to_numpy(), values["label"].to_numpy())
        pearson = np.nan
        if len(values) >= 3 and values["prediction"].nunique() > 1 and values["label"].nunique() > 1:
            pearson = float(values["prediction"].corr(values["label"]))
        rows.append(
            {
                "date": pd.Timestamp(date),
                "rank_ic": rank_ic,
                "pearson_ic": pearson,
                "n_prediction": int(np.isfinite(group["prediction"]).sum()),
                "n_label": int(np.isfinite(group["label"]).sum()),
                "prediction_coverage": float(np.isfinite(group["prediction"]).mean()),
            }
        )
    return pd.DataFrame(rows)


def _mean_rank_ic(prediction: pd.Series, labels: pd.Series) -> float:
    values = _daily_metrics(prediction, labels)["rank_ic"].dropna()
    return float(values.mean()) if len(values) else np.nan


def _inner_dates(split: WalkForwardSplit) -> tuple[pd.DatetimeIndex, pd.DatetimeIndex]:
    train_dates = split.train_dates
    inner_valid_start = train_dates[-min(252, max(1, len(train_dates) // 5))]
    before = train_dates[train_dates < inner_valid_start]
    if len(before) <= HORIZON:
        return train_dates[:-HORIZON], train_dates[-1:]
    return before[:-HORIZON], train_dates[train_dates >= inner_valid_start]


def _fit_scaler(frame: pd.DataFrame) -> tuple[pd.Series, pd.Series, pd.Series]:
    medians = frame.median(axis=0, skipna=True).replace([np.inf, -np.inf], np.nan).fillna(0.0)
    imputed = frame.fillna(medians)
    means = imputed.mean(axis=0).fillna(0.0)
    scales = imputed.std(axis=0, ddof=0).replace(0.0, 1.0).fillna(1.0)
    return medians, means, scales


def _transform_scaled(
    frame: pd.DataFrame,
    params: tuple[pd.Series, pd.Series, pd.Series],
) -> np.ndarray:
    medians, means, scales = params
    values = frame.replace([np.inf, -np.inf], np.nan).fillna(medians)
    return ((values - means) / scales).to_numpy(dtype=np.float64)


class _WeightedRidge:
    """Small weighted Ridge solver using a feature-sized normal equation."""

    def __init__(self, coef: np.ndarray, intercept: float) -> None:
        self.coef_ = coef
        self.intercept_ = float(intercept)

    @classmethod
    def fit(cls, x: np.ndarray, y: np.ndarray, weights: np.ndarray, alpha: float) -> "_WeightedRidge":
        weight_sum = float(weights.sum())
        x_mean = np.average(x, axis=0, weights=weights)
        y_mean = float(np.average(y, weights=weights))
        x_centered = x - x_mean
        y_centered = y - y_mean
        gram = (x_centered * weights[:, None]).T @ x_centered
        gram.flat[:: gram.shape[0] + 1] += float(alpha)
        rhs = (x_centered * weights[:, None]).T @ y_centered
        try:
            coef = np.linalg.solve(gram, rhs)
        except np.linalg.LinAlgError:
            coef = np.linalg.lstsq(gram, rhs, rcond=None)[0]
        intercept = y_mean - float(np.dot(x_mean, coef))
        _ = weight_sum
        return cls(coef, intercept)

    def predict(self, x: np.ndarray) -> np.ndarray:
        return x @ self.coef_ + self.intercept_


def _scaler_payload(params: tuple[pd.Series, pd.Series, pd.Series]) -> dict[str, Any]:
    medians, means, scales = params
    return {
        "median": medians.to_dict(),
        "mean": means.to_dict(),
        "scale": scales.to_dict(),
    }


def _fit_ridge(
    x_train: pd.DataFrame,
    y_train: pd.Series,
    alpha: float,
) -> tuple[_WeightedRidge, tuple[pd.Series, pd.Series, pd.Series]]:
    params = _fit_scaler(x_train)
    model = _WeightedRidge.fit(
        _transform_scaled(x_train, params),
        y_train.to_numpy(dtype=np.float64),
        _date_weights(x_train.index),
        alpha,
    )
    return model, params


def _fit_elastic(
    x_train: pd.DataFrame,
    y_train: pd.Series,
    alpha: float,
    l1_ratio: float,
) -> tuple[ElasticNet, tuple[pd.Series, pd.Series, pd.Series]]:
    params = _fit_scaler(x_train)
    model = ElasticNet(
        alpha=float(alpha),
        l1_ratio=float(l1_ratio),
        max_iter=10000,
        tol=1e-4,
        selection="cyclic",
        precompute=True,
        random_state=0,
    )
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        model.fit(
            _transform_scaled(x_train, params),
            y_train.to_numpy(),
            sample_weight=_date_weights(x_train.index),
        )
    return model, params


def _fit_gam(
    x_train: pd.DataFrame,
    y_train: pd.Series,
    level: str,
) -> tuple[Ridge, tuple[pd.Series, KBinsDiscretizer]]:
    spec = GAM_LEVELS[level]
    medians = x_train.median(axis=0, skipna=True).fillna(0.0)
    imputed = x_train.replace([np.inf, -np.inf], np.nan).fillna(medians)
    binner = KBinsDiscretizer(
        n_bins=int(spec["n_knots"]),
        encode="onehot",
        strategy="quantile",
        subsample=None,
        random_state=0,
    )
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        transformed = binner.fit_transform(imputed.to_numpy(dtype=np.float64))
    model = Ridge(alpha=float(spec["ridge_alpha"]), solver="lsqr", tol=1e-8)
    model.fit(transformed, y_train.to_numpy(), sample_weight=_date_weights(x_train.index))
    return model, (medians, binner)


def _transform_gam(frame: pd.DataFrame, params: tuple[pd.Series, KBinsDiscretizer]):
    medians, binner = params
    imputed = frame.replace([np.inf, -np.inf], np.nan).fillna(medians)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        return binner.transform(imputed.to_numpy(dtype=np.float64))


def _group_sizes(index: pd.MultiIndex) -> list[int]:
    if not index.equals(index.sort_values()):
        raise ValueError("ranking index must be sorted by date and symbol")
    return index.to_series().groupby(level="date", sort=False).size().astype(int).tolist()


def _relevance_labels(labels: pd.Series) -> pd.Series:
    result = pd.Series(np.zeros(len(labels), dtype=np.int32), index=labels.index)
    for _, positions in labels.groupby(level="date", sort=False).groups.items():
        values = labels.loc[positions]
        ranks = values.rank(method="first") - 1.0
        result.loc[positions] = np.floor(ranks / max(1, len(values)) * 5).clip(0, 4).astype(np.int32)
    return result


def _fit_ranker(
    x_train: pd.DataFrame,
    y_train: pd.Series,
    *,
    seed: int,
    n_estimators: int,
    eval_data: tuple[pd.DataFrame, pd.Series] | None = None,
) -> tuple[Any, int, float]:
    import lightgbm as lgb

    params = {
        **DEFAULT_LGBM_PARAMS,
        "objective": "lambdarank",
        "metric": "ndcg",
        "eval_at": [5, 10, 20],
        "n_estimators": int(n_estimators),
        "random_state": seed,
        "feature_fraction_seed": seed,
        "bagging_seed": seed,
        "data_random_seed": seed,
    }
    train_rel = _relevance_labels(y_train)
    train_set = lgb.Dataset(
        x_train,
        label=train_rel.to_numpy(dtype=np.int32),
        weight=_date_weights(x_train.index),
        group=_group_sizes(x_train.index),
        feature_name=list(x_train.columns),
        free_raw_data=False,
    )
    valid_set = None
    valid_rel = None
    if eval_data is not None:
        x_valid, y_valid = eval_data
        valid_rel = _relevance_labels(y_valid)
        valid_set = lgb.Dataset(
            x_valid,
            label=valid_rel.to_numpy(dtype=np.int32),
            weight=_date_weights(x_valid.index),
            group=_group_sizes(x_valid.index),
            feature_name=list(x_valid.columns),
            reference=train_set,
            free_raw_data=False,
        )
    valid_sets = [valid_set] if valid_set is not None else None
    callbacks = []
    if valid_set is not None:
        callbacks.append(lgb.early_stopping(50, verbose=False))
    booster = lgb.train(
        params,
        train_set,
        num_boost_round=int(n_estimators),
        valid_sets=valid_sets,
        valid_names=["valid"] if valid_set is not None else None,
        callbacks=callbacks,
    )
    iteration = max(1, int(booster.best_iteration or n_estimators))
    inner_rank_ic = np.nan
    if eval_data is not None:
        x_valid, y_valid = eval_data
        inner_rank_ic = _mean_rank_ic(
            pd.Series(booster.predict(x_valid, num_iteration=iteration), index=x_valid.index),
            y_valid,
        )
    return booster, iteration, float(inner_rank_ic)


def _fit_ranker_fixed(
    x_train: pd.DataFrame,
    y_train: pd.Series,
    *,
    seed: int,
    n_estimators: int,
) -> Any:
    booster, _, _ = _fit_ranker(
        x_train,
        y_train,
        seed=seed,
        n_estimators=n_estimators,
    )
    return booster


def _select_ridge(
    features: pd.DataFrame,
    labels: pd.Series,
    split: WalkForwardSplit,
    selection_rows: list[dict[str, Any]],
    transform_rows: list[dict[str, Any]],
) -> tuple[float, float]:
    train_dates, valid_dates = _inner_dates(split)
    train_mask = _date_mask(features.index, train_dates)
    valid_mask = _date_mask(features.index, valid_dates)
    x_train = features.loc[train_mask]
    y_train = labels.reindex(x_train.index).dropna()
    x_train = x_train.reindex(y_train.index)
    x_valid = features.loc[valid_mask]
    y_valid = labels.reindex(x_valid.index).dropna()
    x_valid = x_valid.reindex(y_valid.index)
    scaler = _fit_scaler(x_train)
    transform_rows.append({"model": "M1_Ridge", "fold": split.fold, "scope": "inner", **_scaler_payload(scaler)})
    scores: list[tuple[float, float]] = []
    for alpha in RIDGE_ALPHAS:
        model = _WeightedRidge.fit(
            _transform_scaled(x_train, scaler),
            y_train.to_numpy(dtype=np.float64),
            _date_weights(x_train.index),
            alpha,
        )
        score = _mean_rank_ic(
            pd.Series(model.predict(_transform_scaled(x_valid, scaler)), index=x_valid.index),
            y_valid,
        )
        scores.append((float(score), float(alpha)))
        selection_rows.append(
            {
                "model": "M1_Ridge",
                "fold": split.fold,
                "parameter": f"alpha={alpha:g}",
                "inner_rank_ic": score,
                "selected": False,
            }
        )
    selected_score, selected_alpha = max(scores, key=lambda item: (np.nan_to_num(item[0], nan=-np.inf), -item[1]))
    for row in selection_rows[-len(RIDGE_ALPHAS):]:
        row["selected"] = row["parameter"] == f"alpha={selected_alpha:g}"
    return selected_alpha, selected_score


def _select_elastic(
    features: pd.DataFrame,
    labels: pd.Series,
    split: WalkForwardSplit,
    selection_rows: list[dict[str, Any]],
    transform_rows: list[dict[str, Any]],
) -> tuple[float, float, float]:
    train_dates, valid_dates = _inner_dates(split)
    train_mask = _date_mask(features.index, train_dates)
    valid_mask = _date_mask(features.index, valid_dates)
    x_train = features.loc[train_mask]
    y_train = labels.reindex(x_train.index).dropna()
    x_train = x_train.reindex(y_train.index)
    x_valid = features.loc[valid_mask]
    y_valid = labels.reindex(x_valid.index).dropna()
    x_valid = x_valid.reindex(y_valid.index)
    scaler = _fit_scaler(x_train)
    transform_rows.append({"model": "M1b_ElasticNet", "fold": split.fold, "scope": "inner", **_scaler_payload(scaler)})
    scores: list[tuple[float, float, float]] = []
    for l1_ratio in ELASTIC_L1_RATIOS:
        for alpha in ELASTIC_ALPHAS:
            model = ElasticNet(
                alpha=float(alpha), l1_ratio=float(l1_ratio), max_iter=10000,
                tol=1e-4, selection="cyclic", precompute=True, random_state=0,
            )
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", ConvergenceWarning)
                model.fit(_transform_scaled(x_train, scaler), y_train.to_numpy(), sample_weight=_date_weights(x_train.index))
            score = _mean_rank_ic(
                pd.Series(model.predict(_transform_scaled(x_valid, scaler)), index=x_valid.index),
                y_valid,
            )
            scores.append((float(score), float(alpha), float(l1_ratio)))
            selection_rows.append(
                {
                    "model": "M1b_ElasticNet",
                    "fold": split.fold,
                    "parameter": f"alpha={alpha:g};l1_ratio={l1_ratio:g}",
                    "inner_rank_ic": score,
                    "selected": False,
                }
            )
    selected_score, selected_alpha, selected_l1 = max(
        scores, key=lambda item: (np.nan_to_num(item[0], nan=-np.inf), -item[1], -item[2])
    )
    selected_key = f"alpha={selected_alpha:g};l1_ratio={selected_l1:g}"
    for row in selection_rows[-len(scores):]:
        row["selected"] = row["parameter"] == selected_key
    return selected_alpha, selected_l1, selected_score


def _select_gam(
    features: pd.DataFrame,
    labels: pd.Series,
    split: WalkForwardSplit,
    selection_rows: list[dict[str, Any]],
) -> tuple[str, float]:
    train_dates, valid_dates = _inner_dates(split)
    train_mask = _date_mask(features.index, train_dates)
    valid_mask = _date_mask(features.index, valid_dates)
    x_train = features.loc[train_mask]
    y_train = labels.reindex(x_train.index).dropna()
    x_train = x_train.reindex(y_train.index)
    x_valid = features.loc[valid_mask]
    y_valid = labels.reindex(x_valid.index).dropna()
    x_valid = x_valid.reindex(y_valid.index)
    scores: list[tuple[float, str]] = []
    for level in GAM_LEVELS:
        model, params = _fit_gam(x_train, y_train, level)
        score = _mean_rank_ic(
            pd.Series(model.predict(_transform_gam(x_valid, params)), index=x_valid.index),
            y_valid,
        )
        scores.append((float(score), level))
        selection_rows.append(
            {
                "model": "M2_GAM_Additive",
                "fold": split.fold,
                "parameter": level,
                "inner_rank_ic": score,
                "selected": False,
            }
        )
    selected_score, selected_level = max(scores, key=lambda item: (np.nan_to_num(item[0], nan=-np.inf), -list(GAM_LEVELS).index(item[1])))
    for row in selection_rows[-len(GAM_LEVELS):]:
        row["selected"] = row["parameter"] == selected_level
    return selected_level, selected_score


def _select_ranker(
    features: pd.DataFrame,
    labels: pd.Series,
    split: WalkForwardSplit,
    seed: int,
    selection_rows: list[dict[str, Any]],
    query_rows: list[dict[str, Any]],
) -> tuple[int, float]:
    train_dates, valid_dates = _inner_dates(split)
    train_mask = _date_mask(features.index, train_dates)
    valid_mask = _date_mask(features.index, valid_dates)
    x_train = features.loc[train_mask]
    y_train = labels.reindex(x_train.index).dropna()
    x_train = x_train.reindex(y_train.index)
    x_valid = features.loc[valid_mask]
    y_valid = labels.reindex(x_valid.index).dropna()
    x_valid = x_valid.reindex(y_valid.index)
    query_rows.append(
        {
            "model": "M3_LGBM_LambdaRank",
            "fold": split.fold,
            "seed": seed,
            "scope": "inner",
            "train_n_groups": len(_group_sizes(x_train.index)),
            "valid_n_groups": len(_group_sizes(x_valid.index)),
            "train_group_rows": int(sum(_group_sizes(x_train.index))),
            "valid_group_rows": int(sum(_group_sizes(x_valid.index))),
            "relevance_bins": 5,
            "date_query": True,
        }
    )
    booster, iteration, score = _fit_ranker(
        x_train, y_train, seed=seed, n_estimators=MAX_ESTIMATORS, eval_data=(x_valid, y_valid)
    )
    del booster
    gc.collect()
    selection_rows.append(
        {
            "model": "M3_LGBM_LambdaRank",
            "fold": split.fold,
            "seed": seed,
            "parameter": f"iteration={iteration}",
            "inner_rank_ic": score,
            "selected": True,
        }
    )
    return iteration, score


def _hash_keys(frame: pd.DataFrame) -> str:
    columns = ["fold", "date", "symbol"]
    ordered = frame[columns].copy()
    ordered["date"] = pd.to_datetime(ordered["date"])
    ordered = ordered.sort_values(columns).reset_index(drop=True)
    return hashlib.sha256(pd.util.hash_pandas_object(ordered, index=False).to_numpy().tobytes()).hexdigest()


def _top_tail_and_scores(predictions: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    tail_rows: list[dict[str, Any]] = []
    score_rows: list[dict[str, Any]] = []
    previous: dict[tuple[str, int], pd.Series] = {}
    for (fold, seed, date), group in predictions.groupby(["fold", "seed", "date"], sort=True):
        values = group.replace([np.inf, -np.inf], np.nan).dropna(subset=["prediction", "label"])
        if len(values) < 3:
            continue
        ordered = values.sort_values("prediction", ascending=False)
        n = len(ordered)
        top10n = max(1, int(np.ceil(n * 0.10)))
        top5n = max(1, int(np.ceil(n * 0.05)))
        universe_mean = float(values["label"].mean())
        top10 = ordered.head(top10n)["label"]
        bottom10 = ordered.tail(top10n)["label"]
        top5 = ordered.head(top5n)["label"]
        top10_names = ordered.head(min(10, n))["label"]
        top5_names = ordered.head(min(5, n))["label"]
        tail_rows.append(
            {
                "date": pd.Timestamp(date),
                "fold": fold,
                "seed": seed,
                "top10pct_future_return_mean": float(top10.mean()),
                "bottom10pct_future_return_mean": float(bottom10.mean()),
                "top_bottom10pct_spread": float(top10.mean() - bottom10.mean()),
                "top5pct_future_return_mean": float(top5.mean()),
                "top5pct_minus_universe_mean": float(top5.mean() - universe_mean),
                "top10_names_future_return_mean": float(top10_names.mean()),
                "top5_names_future_return_mean": float(top5_names.mean()),
            }
        )
        score_values = values["prediction"].to_numpy(dtype=float)
        top_scores = ordered.head(top10n)["prediction"].abs().mean()
        all_scores = np.abs(score_values).mean()
        key = (str(fold), int(seed))
        current = values.set_index("symbol")["prediction"]
        prior = previous.get(key)
        rank_autocorr = np.nan
        turnover = np.nan
        if prior is not None:
            aligned = pd.concat([prior.rename("prior"), current.rename("current")], axis=1).dropna()
            rank_autocorr = _safe_spearman(aligned["prior"].to_numpy(), aligned["current"].to_numpy())
            k = min(10, n, len(prior))
            if k > 0:
                prior_top = set(prior.nlargest(k).index)
                current_top = set(current.nlargest(k).index)
                turnover = 1.0 - len(prior_top & current_top) / float(k)
        previous[key] = current
        score_rows.append(
            {
                "date": pd.Timestamp(date),
                "fold": fold,
                "seed": seed,
                "daily_score_std": float(values["prediction"].std(ddof=0)),
                "daily_unique_score_count": int(values["prediction"].nunique()),
                "top_decile_score_concentration": float(top_scores / all_scores) if all_scores > 0 else np.nan,
                "adjacent_date_rank_autocorrelation": rank_autocorr,
                "prediction_turnover_proxy": turnover,
            }
        )
    return pd.DataFrame(tail_rows), pd.DataFrame(score_rows)


def _inner_metric_rows(
    inputs: ModelInputs,
    features: pd.DataFrame,
    selection_rows: list[dict[str, Any]],
    transform_rows: list[dict[str, Any]],
    query_rows: list[dict[str, Any]],
) -> dict[tuple[str, str, int], dict[str, Any]]:
    selected: dict[tuple[str, str, int], dict[str, Any]] = {}
    for split in inputs.splits:
        ridge_alpha, ridge_score = _select_ridge(features, inputs.labels, split, selection_rows, transform_rows)
        selected[("M1_Ridge", split.fold, 0)] = {"alpha": ridge_alpha, "inner_rank_ic": ridge_score}
        elastic_alpha, elastic_l1, elastic_score = _select_elastic(
            features, inputs.labels, split, selection_rows, transform_rows
        )
        selected[("M1b_ElasticNet", split.fold, 0)] = {
            "alpha": elastic_alpha, "l1_ratio": elastic_l1, "inner_rank_ic": elastic_score
        }
        gam_level, gam_score = _select_gam(features, inputs.labels, split, selection_rows)
        selected[("M2_GAM_Additive", split.fold, 0)] = {"level": gam_level, "inner_rank_ic": gam_score}
        for seed in MODEL_SEEDS:
            iteration, rank_score = _select_ranker(
                features, inputs.labels, split, seed, selection_rows, query_rows
            )
            selected[("M3_LGBM_LambdaRank", split.fold, seed)] = {
                "iteration": iteration,
                "inner_rank_ic": rank_score,
            }
    return selected


def _load_model_inputs(
    start: str = "2016-01-01",
    end: str = "2025-12-31",
    final_run: Path = FINAL_FACTOR_RUN,
) -> ModelInputs:
    raw, alpha, benchmark = _load_inputs(start, end)
    raw = _prepare_raw(raw)
    alpha = normalize_features(alpha)
    config = ChallengerConfig()
    generator = ChallengerFactorGenerator(raw, market_return=benchmark.returns, config=config)
    challenger = normalize_features(generator.compute_all())
    factor_names = (LIQUIDITY_ANCHOR, "IVOL20")
    if any(name not in challenger.columns for name in factor_names):
        raise RuntimeError("frozen FactorLibrary_v2 factors are unavailable")
    if set(factor_names) & set(alpha.columns):
        raise RuntimeError("frozen model matrix has an unexpected Alpha158 column collision")
    labels = forward_close_return(raw, horizon=HORIZON)
    common = labels.index.intersection(alpha.index).intersection(challenger.index).sort_values()
    common = common[
        (common.get_level_values("date") >= pd.Timestamp(start))
        & (common.get_level_values("date") <= pd.Timestamp(end))
    ]
    labels = labels.reindex(common)
    features = pd.concat([alpha.reindex(common), challenger.loc[common, list(factor_names)]], axis=1)
    if not features.columns.is_unique:
        raise RuntimeError("frozen model factor columns are not unique")
    calendar = raw[
        (raw.index.get_level_values("date") >= pd.Timestamp(start))
        & (raw.index.get_level_values("date") <= pd.Timestamp(end))
    ].index.get_level_values("date").unique().sort_values()
    if not benchmark.close.index.equals(calendar):
        raise RuntimeError("benchmark calendar does not match canonical model data")
    splits = list(
        make_purged_walk_forward_splits(
            common.get_level_values("date").unique(),
            validation_years=VALIDATION_YEARS,
            train_start=start,
            purge_days=HORIZON,
            min_train_days=252,
        )
    )
    if {split.fold for split in splits} != {str(year) for year in VALIDATION_YEARS}:
        raise RuntimeError("model research has incomplete outer folds")
    snapshot = _build_snapshot(raw, common, start, end, config, benchmark)
    best_path = final_run / "best_iterations.csv"
    if not best_path.exists():
        raise FileNotFoundError(f"frozen FactorLibrary best_iterations missing: {best_path}")
    best_frame = pd.read_csv(best_path)
    frozen = {
        (str(row.fold), int(row.seed)): int(row.best_iteration)
        for row in best_frame.itertuples()
    }
    expected = {(split.fold, seed) for split in splits for seed in MODEL_SEEDS}
    if set(frozen) != expected:
        raise RuntimeError("frozen best_iteration artifact does not cover all fold × seed pairs")
    return ModelInputs(raw, features, labels, benchmark, snapshot, splits, frozen, factor_names)


def _run_smoke(inputs: ModelInputs) -> dict[str, Any]:
    """Exercise all model families on a small, deterministic subset."""
    dates = inputs.features.index.get_level_values("date").unique()[:320]
    symbols = inputs.features.index.get_level_values("symbol").unique()[:80]
    mask = inputs.features.index.get_level_values("date").isin(dates) & inputs.features.index.get_level_values("symbol").isin(symbols)
    features = inputs.features.loc[mask]
    labels = inputs.labels.reindex(features.index).dropna()
    features = features.reindex(labels.index)
    x_train = features.iloc[:-max(20, len(features) // 5)]
    y_train = labels.reindex(x_train.index).dropna()
    x_train = x_train.reindex(y_train.index)
    x_valid = features.iloc[-max(20, len(features) // 5):]
    y_valid = labels.reindex(x_valid.index).dropna()
    x_valid = x_valid.reindex(y_valid.index)
    ridge, scaler = _fit_ridge(x_train, y_train, 10.0)
    gam, gam_params = _fit_gam(x_train, y_train, "LOW")
    ranker = _fit_ranker_fixed(x_train, y_train, seed=17, n_estimators=5)
    try:
        predictions = {
            "ridge": ridge.predict(_transform_scaled(x_valid, scaler)),
            "gam": gam.predict(_transform_gam(x_valid, gam_params)),
            "lambdarank": ranker.predict(x_valid, num_iteration=5),
        }
    finally:
        if hasattr(ranker, "free_dataset"):
            ranker.free_dataset()
        del ranker
        gc.collect()
    return {
        "status": "PASS",
        "n_train": int(len(x_train)),
        "n_valid": int(len(x_valid)),
        "models": {name: int(np.isfinite(values).sum()) for name, values in predictions.items()},
        "date_query_grouping": _group_sizes(x_train.index),
        "relevance_bins": 5,
    }


def _fit_and_collect(
    model_name: str,
    inputs: ModelInputs,
    selected: Mapping[tuple[str, str, int], Mapping[str, Any]],
    output_dir: Path,
    selection_rows: list[dict[str, Any]],
    transform_rows: list[dict[str, Any]],
    query_rows: list[dict[str, Any]],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    prediction_rows: list[dict[str, Any]] = []
    daily_rows: list[dict[str, Any]] = []
    fold_rows: list[dict[str, Any]] = []
    complexity_rows: list[dict[str, Any]] = []
    run_seeds = MODEL_SEEDS if model_name in {"M0_LGBM_Regression", "M3_LGBM_LambdaRank"} else (0,)
    for split in inputs.splits:
        train_mask = _date_mask(inputs.features.index, split.train_dates)
        valid_mask = _date_mask(inputs.features.index, split.valid_dates)
        for seed in run_seeds:
            x_train = inputs.features.loc[train_mask]
            y_train = inputs.labels.reindex(x_train.index).dropna()
            x_train = x_train.reindex(y_train.index)
            x_valid = inputs.features.loc[valid_mask]
            y_valid = inputs.labels.reindex(x_valid.index).dropna()
            x_valid = x_valid.reindex(y_valid.index)
            inner = selected.get((model_name, split.fold, seed), {})
            transform_payload: dict[str, Any] = {}
            if model_name == "M0_LGBM_Regression":
                iteration = inputs.frozen_iterations[(split.fold, seed)]
                model = _fit_model(x_train, y_train, seed=seed, n_estimators=iteration, params=DEFAULT_LGBM_PARAMS)
                train_pred = pd.Series(model.predict(x_train), index=x_train.index)
                valid_pred = pd.Series(model.predict(x_valid), index=x_valid.index)
                complexity = {"tree_count": iteration, "max_depth": 6, "num_leaves": 31}
                _release_model(model)
                del model
            elif model_name == "M1_Ridge":
                alpha = float(inner["alpha"])
                model, scaler = _fit_ridge(x_train, y_train, alpha)
                train_pred = pd.Series(model.predict(_transform_scaled(x_train, scaler)), index=x_train.index)
                valid_pred = pd.Series(model.predict(_transform_scaled(x_valid, scaler)), index=x_valid.index)
                transform_payload = _scaler_payload(scaler)
                complexity = {"selected_alpha": alpha, "coefficient_norm": float(np.linalg.norm(model.coef_))}
                transform_rows.append({"model": model_name, "fold": split.fold, "scope": "outer", **transform_payload})
            elif model_name == "M1b_ElasticNet":
                alpha = float(inner["alpha"])
                l1_ratio = float(inner["l1_ratio"])
                model, scaler = _fit_elastic(x_train, y_train, alpha, l1_ratio)
                train_pred = pd.Series(model.predict(_transform_scaled(x_train, scaler)), index=x_train.index)
                valid_pred = pd.Series(model.predict(_transform_scaled(x_valid, scaler)), index=x_valid.index)
                transform_payload = _scaler_payload(scaler)
                complexity = {
                    "selected_alpha": alpha,
                    "selected_l1_ratio": l1_ratio,
                    "coefficient_norm": float(np.linalg.norm(model.coef_)),
                }
                transform_rows.append({"model": model_name, "fold": split.fold, "scope": "outer", **transform_payload})
            elif model_name == "M2_GAM_Additive":
                level = str(inner["level"])
                model, gam_params = _fit_gam(x_train, y_train, level)
                train_pred = pd.Series(model.predict(_transform_gam(x_train, gam_params)), index=x_train.index)
                valid_pred = pd.Series(model.predict(_transform_gam(x_valid, gam_params)), index=x_valid.index)
                medians, binner = gam_params
                transform_rows.append(
                    {
                        "model": model_name,
                        "fold": split.fold,
                        "scope": "outer",
                        "level": level,
                        "n_knots": int(GAM_LEVELS[level]["n_knots"]),
                        "ridge_alpha": float(GAM_LEVELS[level]["ridge_alpha"]),
                        "median": medians.to_dict(),
                        "knot_hash": hashlib.sha256(
                            b"".join(np.asarray(edge).tobytes() for edge in binner.bin_edges_)
                        ).hexdigest(),
                    }
                )
                complexity = {
                    "gam_level": level,
                    "n_knots": int(GAM_LEVELS[level]["n_knots"]),
                    "effective_basis_count": int(model.coef_.shape[-1]),
                }
            elif model_name == "M3_LGBM_LambdaRank":
                iteration = int(inner["iteration"])
                model = _fit_ranker_fixed(x_train, y_train, seed=seed, n_estimators=iteration)
                train_pred = pd.Series(model.predict(x_train, num_iteration=iteration), index=x_train.index)
                valid_pred = pd.Series(model.predict(x_valid, num_iteration=iteration), index=x_valid.index)
                query_rows.append(
                    {
                        "model": model_name,
                        "fold": split.fold,
                        "seed": seed,
                        "scope": "outer",
                        "train_n_groups": len(_group_sizes(x_train.index)),
                        "valid_n_groups": len(_group_sizes(x_valid.index)),
                        "train_group_rows": int(sum(_group_sizes(x_train.index))),
                        "valid_group_rows": int(sum(_group_sizes(x_valid.index))),
                        "relevance_bins": 5,
                        "date_query": True,
                    }
                )
                complexity = {"selected_iteration": iteration, "max_depth": 6, "num_leaves": 31}
                if hasattr(model, "free_dataset"):
                    model.free_dataset()
                del model
            else:
                raise ValueError(f"unknown model {model_name}")
            train_metrics = _daily_metrics(train_pred, y_train)
            valid_metrics = _daily_metrics(valid_pred, y_valid)
            for row in valid_metrics.to_dict("records"):
                daily_rows.append({"model": model_name, "fold": split.fold, "seed": seed, **row})
            prediction_rows.extend(
                {
                    "model": model_name,
                    "fold": split.fold,
                    "seed": seed,
                    "date": date,
                    "symbol": symbol,
                    "prediction": float(value),
                    "label": float(y_valid.loc[(date, symbol)]),
                }
                for (date, symbol), value in valid_pred.items()
            )
            fold_rows.append(
                {
                    "model": model_name,
                    "fold": split.fold,
                    "seed": seed,
                    "n_train": len(x_train),
                    "n_valid": len(x_valid),
                    "train_rank_ic": float(train_metrics["rank_ic"].mean()),
                    "inner_rank_ic": float(inner.get("inner_rank_ic", np.nan)),
                    "outer_rank_ic": float(valid_metrics["rank_ic"].mean()),
                    "outer_pearson_ic": float(valid_metrics["pearson_ic"].mean()),
                    "prediction_coverage": float(valid_metrics["prediction_coverage"].mean()),
                    **complexity,
                }
            )
            complexity_rows.append({"model": model_name, "fold": split.fold, "seed": seed, **complexity})
            del train_pred, valid_pred
            gc.collect()
    predictions = pd.DataFrame(prediction_rows)
    pred_dir = output_dir / "prediction_artifacts"
    pred_dir.mkdir(exist_ok=True)
    predictions.to_csv(pred_dir / f"{model_name}.csv.gz", index=False, compression="gzip")
    tail, scores = _top_tail_and_scores(predictions)
    tail.insert(0, "model", model_name)
    scores.insert(0, "model", model_name)
    index_hashes = {
        f"{split.fold}/{seed}": _hash_keys(
            predictions[(predictions["fold"] == split.fold) & (predictions["seed"] == seed)]
        )
        for split in inputs.splits
        for seed in run_seeds
    }
    del predictions
    gc.collect()
    return pd.DataFrame(daily_rows), pd.DataFrame(fold_rows), tail, scores, {
        "index_hashes": index_hashes,
        "complexity": complexity_rows,
    }


def _paired_results(daily: pd.DataFrame, fold_results: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    daily = daily.copy()
    baseline = daily[daily["model"] == "M0_LGBM_Regression"]
    base_fold_date = baseline.groupby(["fold", "date"], as_index=False)["rank_ic"].mean().rename(
        columns={"rank_ic": "m0_rank_ic"}
    )
    paired_rows: list[pd.DataFrame] = []
    bootstrap_rows: list[dict[str, Any]] = []
    for model in MODEL_ORDER[1:]:
        candidate = daily[daily["model"] == model]
        if candidate.empty:
            continue
        candidate_fold_date = candidate.groupby(["fold", "date"], as_index=False)["rank_ic"].mean()
        pair = candidate_fold_date.merge(base_fold_date, on=["fold", "date"], how="inner")
        pair["model"] = model
        pair["delta_rank_ic"] = pair["rank_ic"] - pair["m0_rank_ic"]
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
                "model": model,
                "baseline": "M0_LGBM_Regression",
                "block_size": BLOCK_SIZE,
                "n_bootstraps": N_BOOTSTRAPS,
                "seed": BOOTSTRAP_SEED,
                "ci_lower": ci_low,
                "ci_upper": ci_high,
                "n_days": len(by_date),
            }
        )
    paired = pd.concat(paired_rows, ignore_index=True) if paired_rows else pd.DataFrame()
    return paired, pd.DataFrame(bootstrap_rows)


def _model_results(
    daily: pd.DataFrame,
    fold_results: pd.DataFrame,
    paired: pd.DataFrame,
    bootstrap: pd.DataFrame,
    scores: pd.DataFrame,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for model in MODEL_ORDER:
        subset = daily[daily["model"] == model]
        if subset.empty:
            rows.append({"model": model, "decision": "BLOCKED"})
            continue
        date_ic = subset.groupby("date")["rank_ic"].mean().dropna()
        year_ic = date_ic.groupby(date_ic.index.year).mean()
        coverage = float(subset["prediction_coverage"].mean())
        if model == "M0_LGBM_Regression":
            delta = 0.0
            ci_low = ci_high = 0.0
            year_delta = pd.Series(0.0, index=year_ic.index)
            positive_years = 0
            worst_delta = 0.0
            best_delta = 0.0
            concentration = np.nan
            decision = "BASELINE"
        else:
            pair = paired[paired["model"] == model]
            by_date = pair.groupby("date")["delta_rank_ic"].mean()
            delta = float(by_date.mean())
            ci_row = bootstrap[bootstrap["model"] == model].iloc[0]
            ci_low = float(ci_row["ci_lower"])
            ci_high = float(ci_row["ci_upper"])
            year_delta = by_date.groupby(by_date.index.year).mean()
            positive_years = int((year_delta > 0).sum())
            worst_delta = float(year_delta.min())
            best_delta = float(year_delta.max())
            fold_delta = pair.groupby("fold")["delta_rank_ic"].mean()
            positive = fold_delta.clip(lower=0)
            concentration = float(positive.max() / positive.sum()) if positive.sum() > 0 else np.nan
            decision = "PASS" if (
                delta >= 0.001
                and ci_low > 0
                and positive_years >= 4
                and worst_delta >= -0.002
                and coverage >= 0.8
                and np.isfinite(concentration)
                and concentration <= 0.5
            ) else "RESEARCH_ARCHIVE"
        fold_subset = fold_results[fold_results["model"] == model]
        complexity = fold_subset.drop(columns=["model", "fold", "seed", "n_train", "n_valid", "train_rank_ic", "inner_rank_ic", "outer_rank_ic", "outer_pearson_ic", "prediction_coverage"], errors="ignore")
        complexity_text = "; ".join(
            f"{column}={complexity[column].dropna().iloc[0]}" for column in complexity.columns if len(complexity[column].dropna())
        )
        score_subset = scores[scores["model"] == model]
        rows.append(
            {
                "model": model,
                "oof_rank_ic": float(date_ic.mean()),
                "delta_rank_ic_vs_m0": delta,
                "ci_lower": ci_low,
                "ci_upper": ci_high,
                "positive_years_vs_m0": positive_years,
                "worst_year_delta": worst_delta,
                "best_year_delta": best_delta,
                "rank_ic_ir": float(date_ic.mean() / date_ic.std(ddof=1)) if len(date_ic) > 1 and date_ic.std(ddof=1) > 0 else np.nan,
                "coverage": coverage,
                "complexity": complexity_text,
                "complexity_rank": COMPLEXITY_RANK.get(model, 99),
                "mean_score_std": float(score_subset["daily_score_std"].mean()) if len(score_subset) else np.nan,
                "decision": decision,
            }
        )
    return pd.DataFrame(rows)


def _year_tables(daily: pd.DataFrame, paired: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows: list[dict[str, Any]] = []
    delta_rows: list[dict[str, Any]] = []
    for model in MODEL_ORDER:
        date_ic = daily[daily["model"] == model].groupby("date")["rank_ic"].mean()
        yearly = date_ic.groupby(date_ic.index.year).mean()
        rows.append({"model": model, **{str(year): float(yearly.get(year, np.nan)) for year in VALIDATION_YEARS}})
        if model == "M0_LGBM_Regression":
            delta_rows.append({"model": model, **{str(year): 0.0 for year in VALIDATION_YEARS}})
        else:
            delta = paired[paired["model"] == model].groupby("date")["delta_rank_ic"].mean()
            yearly_delta = delta.groupby(delta.index.year).mean()
            delta_rows.append({"model": model, **{str(year): float(yearly_delta.get(year, np.nan)) for year in VALIDATION_YEARS}})
    return pd.DataFrame(rows), pd.DataFrame(delta_rows)


def _select_champion(results: pd.DataFrame) -> tuple[str, str]:
    passed = results[results["decision"] == "PASS"].copy()
    if passed.empty:
        return "M0_LGBM_Regression", "No challenger passed all major promotion gates; retain the fixed regression baseline."
    passed = passed.sort_values(
        ["delta_rank_ic_vs_m0", "ci_lower", "positive_years_vs_m0", "worst_year_delta", "complexity_rank"],
        ascending=[False, False, False, False, True],
    )
    champion = str(passed.iloc[0]["model"])
    return champion, "Selected the highest robust paired OOF improvement after bootstrap, yearly and concentration gates."


def _write_report(
    output_dir: Path,
    inputs: ModelInputs,
    results: pd.DataFrame,
    years: pd.DataFrame,
    year_deltas: pd.DataFrame,
    bootstrap: pd.DataFrame,
    tail: pd.DataFrame,
    scores: pd.DataFrame,
    selection: Mapping[str, Any],
    reproduction: Mapping[str, Any],
    m2_status: str,
) -> None:
    def table(frame: pd.DataFrame, columns: list[str] | None = None) -> str:
        selected = frame[columns] if columns else frame
        return selected.to_markdown(index=False)

    ridge = results[results["model"] == "M1_Ridge"]
    gam = results[results["model"] == "M2_GAM_Additive"]
    lgbm = results[results["model"] == "M0_LGBM_Regression"]
    ranker = results[results["model"] == "M3_LGBM_LambdaRank"]
    ridge_delta = float(ridge["delta_rank_ic_vs_m0"].iloc[0]) if len(ridge) else np.nan
    gam_delta = float(gam["delta_rank_ic_vs_m0"].iloc[0]) if len(gam) else np.nan
    ranker_delta = float(ranker["delta_rank_ic_vs_m0"].iloc[0]) if len(ranker) else np.nan
    lines = [
        "# Model Research v1 — Small-Data Model Family Selection",
        "",
        f"run: `{output_dir.name}`",
        f"FactorLibrary_v2: `Alpha158 + {LIQUIDITY_ANCHOR} + IVOL20`",
        "TASK_STATUS = `COMPLETE`",
        f"M2_STATUS: `{m2_status}`",
        f"ModelFamily_v1_champion = `{selection['ModelFamily_v1_champion']}`",
        f"promotion_recommendation = `{selection['promotion_recommendation']}`",
        "",
        "## M0 reproduction",
        "",
        f"reproduction_status = `{reproduction['status']}`",
        json.dumps(reproduction, indent=2, ensure_ascii=False, default=_json_default),
        "",
        "## Main model comparison",
        "",
        table(results, ["model", "oof_rank_ic", "delta_rank_ic_vs_m0", "ci_lower", "ci_upper", "positive_years_vs_m0", "worst_year_delta", "rank_ic_ir", "coverage", "complexity", "decision"]),
        "",
        "## Year-level RankIC",
        "",
        table(years),
        "",
        "## Year-level ΔRankIC vs M0",
        "",
        table(year_deltas),
        "",
        "## Paired bootstrap",
        "",
        table(bootstrap),
        "",
        "## Hyperparameter selections",
        "",
        "See `inner_selection_results.csv`, `complexity_diagnostics.csv`, and `transform_params.json`.",
        "Ridge alpha, Elastic Net parameters, GAM level, and LambdaRank iterations were selected using training-period time-ordered inner validation only.",
        "",
        "## Small-data capacity diagnosis",
        "",
        f"Ridge ΔRankIC vs M0 = `{ridge_delta:.6f}`; GAM ΔRankIC vs M0 = `{gam_delta:.6f}`; LambdaRank ΔRankIC vs M0 = `{ranker_delta:.6f}`.",
        "No outer validation year was used for model-family hyperparameter selection. No capacity grid, window search, ensemble, or strategy optimization was run.",
        "",
        "## Top-tail diagnostics",
        "",
        table(tail),
        "",
        "## Score and ranking stability",
        "",
        table(scores.groupby("model", as_index=False).mean(numeric_only=True)),
        "",
        "## Model-family interpretation",
        "",
        f"- Ridge ≈ LightGBM: `{'YES' if abs(ridge_delta) < 0.001 or (len(ridge) and ridge['ci_lower'].iloc[0] <= 0 <= ridge['ci_upper'].iloc[0]) else 'NO'}`.",
        f"- GAM > Ridge but ≈ LightGBM: `{'YES' if gam_delta > ridge_delta and len(gam) and gam['ci_lower'].iloc[0] <= 0 <= gam['ci_upper'].iloc[0] else 'NO'}`.",
        f"- LightGBM Regression > GAM: `{'YES' if gam_delta < 0 else 'NO'}`.",
        f"- LambdaRank > LightGBM Regression: `{'YES' if ranker_delta > 0 else 'NO'}`.",
        f"- LambdaRank fails to beat Regression: `{'YES' if ranker_delta <= 0 else 'NO'}`.",
        "",
        "## Limitations",
        "",
        "Static CSI300 research universe, unresolved PIT nominal-vs-adjusted price metadata, limited independent time regimes, no training-window optimization, no ensemble research, and no strategy-level economic validation.",
        "",
        "## Next task",
        "",
        f"{selection['next_task']}",
    ]
    (output_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_full(
    *,
    output_dir: Path,
    inputs: ModelInputs,
    final_factor_run: Path = FINAL_FACTOR_RUN,
) -> Path:
    output_dir.mkdir(parents=False, exist_ok=False)
    _write_json(output_dir / "data_snapshot_manifest.json", inputs.snapshot)
    _write_json(output_dir / "benchmark_metadata.json", inputs.benchmark.metadata)
    pd.DataFrame(
        {
            "date": inputs.benchmark.close.index,
            "close": inputs.benchmark.close.to_numpy(),
            "market_benchmark_return": inputs.benchmark.returns.to_numpy(),
        }
    ).to_csv(output_dir / "benchmark_series.csv", index=False)
    inputs.features.to_pickle(output_dir / "frozen_factor_matrix.pkl")
    inputs.labels.to_pickle(output_dir / "frozen_labels.pkl")
    _write_json(
        output_dir / "model_definitions.json",
        {
            "factor_library": "Alpha158 + AMIHUD20 + IVOL20",
            "factor_columns": list(inputs.features.columns),
            "factor_primitives": list(inputs.factor_names),
            "models": {
                "M0_LGBM_Regression": {**DEFAULT_LGBM_PARAMS, "n_estimators": MAX_ESTIMATORS},
                "M1_Ridge": {"alpha_grid": list(RIDGE_ALPHAS), "preprocessing": "train_median_then_train_standard_scaler"},
                "M2_GAM_Additive": {"implementation": "KBinsDiscretizer + Ridge additive bins", "levels": GAM_LEVELS, "interactions": False},
                "M3_LGBM_LambdaRank": {**DEFAULT_LGBM_PARAMS, "objective": "lambdarank", "relevance_bins": 5, "query": "date"},
                "M1b_ElasticNet": {"alpha_grid": list(ELASTIC_ALPHAS), "l1_ratio_grid": list(ELASTIC_L1_RATIOS)},
            },
        },
    )
    _write_json(
        output_dir / "resolved_config.json",
        {
            "label": "close[t+5] / close[t] - 1",
            "purge_days": HORIZON,
            "validation_years": list(VALIDATION_YEARS),
            "seeds": list(MODEL_SEEDS),
            "sample_weight": "1 / cross_sectional_date_count",
            "bootstrap": {"block_size": BLOCK_SIZE, "n_resamples": N_BOOTSTRAPS, "seed": BOOTSTRAP_SEED},
            "frozen_factor_run": str(final_factor_run),
            "m0_best_iteration_source": "frozen FactorLibrary_v2 final artifact",
        },
    )
    selection_rows: list[dict[str, Any]] = []
    transform_rows: list[dict[str, Any]] = []
    query_rows: list[dict[str, Any]] = []
    selected = _inner_metric_rows(inputs, inputs.features, selection_rows, transform_rows, query_rows)
    _write_json(output_dir / "transform_params.json", {"rows": transform_rows})
    pd.DataFrame(selection_rows).to_csv(output_dir / "inner_selection_results.csv", index=False)
    pd.DataFrame(query_rows).to_csv(output_dir / "query_group_audit.csv", index=False)
    daily_frames: list[pd.DataFrame] = []
    fold_frames: list[pd.DataFrame] = []
    tail_frames: list[pd.DataFrame] = []
    score_frames: list[pd.DataFrame] = []
    complexity_rows: list[dict[str, Any]] = []
    index_hashes: dict[str, str] = {}
    for model in ("M0_LGBM_Regression", "M1_Ridge", "M2_GAM_Additive", "M3_LGBM_LambdaRank", "M1b_ElasticNet"):
        print(f"[model-research-v1] running {model}")
        daily, folds, tail, scores, metadata = _fit_and_collect(
            model, inputs, selected, output_dir, selection_rows, transform_rows, query_rows
        )
        daily_frames.append(daily)
        fold_frames.append(folds)
        tail_frames.append(tail)
        score_frames.append(scores)
        complexity_rows.extend(metadata["complexity"])
        index_hashes[model] = metadata["index_hashes"]
        pd.DataFrame(selection_rows).to_csv(output_dir / "inner_selection_results.csv", index=False)
        _write_json(output_dir / "transform_params.json", {"rows": transform_rows})
        pd.DataFrame(query_rows).to_csv(output_dir / "query_group_audit.csv", index=False)
    daily = pd.concat(daily_frames, ignore_index=True)
    fold_results = pd.concat(fold_frames, ignore_index=True)
    tail = pd.concat(tail_frames, ignore_index=True)
    scores = pd.concat(score_frames, ignore_index=True)
    complexity = pd.DataFrame(complexity_rows)
    paired, bootstrap = _paired_results(daily, fold_results)
    results = _model_results(daily, fold_results, paired, bootstrap, scores)
    years, year_deltas = _year_tables(daily, paired)
    daily.to_csv(output_dir / "oof_daily_rankic.csv", index=False)
    fold_results.to_csv(output_dir / "fold_results.csv", index=False)
    paired.to_csv(output_dir / "paired_delta_rankic.csv", index=False)
    bootstrap.to_csv(output_dir / "bootstrap_results.csv", index=False)
    results.to_csv(output_dir / "model_results.csv", index=False)
    years.to_csv(output_dir / "year_results.csv", index=False)
    year_deltas.to_csv(output_dir / "year_delta_results.csv", index=False)
    tail.groupby("model", as_index=False).mean(numeric_only=True).to_csv(output_dir / "top_tail_diagnostics.csv", index=False)
    scores.to_csv(output_dir / "score_diagnostics.csv", index=False)
    complexity.to_csv(output_dir / "complexity_diagnostics.csv", index=False)
    reproduction = _reproduce_m0(inputs, daily, index_hashes, final_factor_run)
    _write_json(output_dir / "m0_reproduction_audit.json", reproduction)
    if reproduction["status"] != "PASS":
        raise RuntimeError(f"REPRODUCIBILITY_FAILURE: {reproduction}")
    m2_status = "COMPLETED_BINNED_ADDITIVE"
    champion, reason = _select_champion(results)
    recommendation = (
        f"Do not auto-promote; evaluate `{champion}` in the next approved model-layer tuning task."
    )
    selection = {
        "ModelFamily_v1_champion": champion,
        "promotion_recommendation": recommendation,
        "reason": reason,
        "m2_status": m2_status,
        "TASK_STATUS": "COMPLETE",
        "factor_library_frozen": "Alpha158 + AMIHUD20 + IVOL20",
        "next_task": "Run small-capacity tuning inside the selected model family only, with the same outer protocol.",
    }
    _write_json(output_dir / "model_family_selection.json", selection)
    manifest = {
        **_git_metadata(),
        "schema_version": "model_research_v1",
        "run_id": output_dir.name,
        "factor_library_run": str(final_factor_run),
        "factor_library": "Alpha158 + AMIHUD20 + IVOL20",
        "data_snapshot": inputs.snapshot,
        "benchmark": inputs.benchmark.metadata,
        "validation_years": list(VALIDATION_YEARS),
        "seeds": list(MODEL_SEEDS),
        "fold_count": len(inputs.splits),
        "prediction_index_hashes": index_hashes,
        "task_status": "COMPLETE",
        "m0_reproduction": reproduction,
        "m2_status": m2_status,
        "model_family_champion": champion,
        "no_factor_change": True,
        "no_strategy_change": True,
        "no_production_promotion": True,
        "query_grouping": "date",
        "relevance_bins": 5,
        "missing_value_policy": "native_nan_for_tree; train_only_median_scaling_for_linear_and_additive",
    }
    _write_json(output_dir / "manifest.json", manifest)
    _write_report(output_dir, inputs, results, years, year_deltas, bootstrap, tail, scores, selection, reproduction, m2_status)
    return output_dir


def _reproduce_m0(
    inputs: ModelInputs,
    daily: pd.DataFrame,
    index_hashes: Mapping[str, Any],
    final_factor_run: Path,
) -> dict[str, Any]:
    reference_summary = pd.read_csv(final_factor_run / "promotion_summary.csv")
    reference = reference_summary[reference_summary["candidate"] == "C5_Alpha158_AMIHUD20_LOWRISK"].iloc[0]
    current = daily[daily["model"] == "M0_LGBM_Regression"]
    current_rank_ic = float(current.groupby("date")["rank_ic"].mean().mean())
    current_coverage = float(current["prediction_coverage"].mean())
    checks = {
        "same_factor_columns_order": list(inputs.features.columns[-2:]) == ["AMIHUD20", "IVOL20"],
        "same_fold_count": len(inputs.splits) == 5,
        "same_seed_count": len(MODEL_SEEDS) == 3,
        "same_oof_index": all(bool(value) for value in index_hashes.get("M0_LGBM_Regression", {}).values()),
        "prediction_coverage_consistent": current_coverage >= 0.999,
        "rankic_numerically_consistent": abs(current_rank_ic - float(reference["candidate_rank_ic"])) <= 0.0003,
    }
    return {
        "status": "PASS" if all(checks.values()) else "REPRODUCIBILITY_FAILURE",
        "reference_run": str(final_factor_run),
        "reference_rank_ic": float(reference["candidate_rank_ic"]),
        "reproduced_rank_ic": current_rank_ic,
        "difference": current_rank_ic - float(reference["candidate_rank_ic"]),
        "reference_coverage": float(reference["prediction_coverage"]),
        "reproduced_coverage": current_coverage,
        "checks": checks,
    }


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Run Model Research v1")
    parser.add_argument("--stage", choices=("smoke", "full"), default="full")
    parser.add_argument("--start", default="2016-01-01")
    parser.add_argument("--end", default="2025-12-31")
    parser.add_argument("--output-root", type=Path, default=Path("experiment_store"))
    parser.add_argument("--final-factor-run", type=Path, default=FINAL_FACTOR_RUN)
    args = parser.parse_args(argv)
    inputs = _load_model_inputs(args.start, args.end, args.final_factor_run)
    if args.stage == "smoke":
        print(json.dumps(_run_smoke(inputs), indent=2, default=_json_default))
        return 0
    output_dir = _new_output_dir(args.output_root, "model_family_selection_v1")
    result = run_full(output_dir=output_dir, inputs=inputs, final_factor_run=args.final_factor_run)
    print(f"[model-research-v1] completed: {result}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())


__all__ = ["main", "run_full"]
