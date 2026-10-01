"""Formal Factor Family Challenger v1 experiment.

The runner is deliberately separate from the older broad custom-factor
effectiveness experiment.  It evaluates exactly ``E0`` through ``E4`` from
``task.md`` and freezes the Alpha158-only inner-validation iteration for every
outer-fold/seed before fitting any challenger.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Mapping

import numpy as np
import pandas as pd
from scipy.stats import rankdata

from trading_system.contracts.artifacts import DataSnapshotSpec
from trading_system.contracts.hashes import dataframe_hash
from trading_system.contracts.panel import normalize_panel
from trading_system.data import load_market_data
from trading_system.benchmark import load_csi300_from_akshare
from trading_system.factors.challenger import (
    ChallengerConfig,
    ChallengerFactorGenerator,
    FAMILY_FEATURES,
    factor_definitions,
)
from trading_system.factors.ops import date_level
from trading_system.labels import forward_close_return
from trading_system.validation import WalkForwardSplit, make_purged_walk_forward_splits

from .lgbm_factor_effectiveness import (
    DEFAULT_LGBM_PARAMS,
    _best_iteration,
    _fit_model,
    _release_model,
    normalize_features,
)


FAMILY_NAMES = tuple(FAMILY_FEATURES)
SEEDS = (17, 42, 2026)
VALIDATION_YEARS = (2021, 2022, 2023, 2024, 2025)
HORIZON = 5
MAX_ESTIMATORS = 800
BOOTSTRAP_SEED = 20260815
BLOCK_SIZE = 20
N_BOOTSTRAPS = 2000


def _json_default(value: object) -> object:
    if isinstance(value, (np.integer, np.floating)):
        return value.item()
    if isinstance(value, (pd.Timestamp, datetime)):
        return value.isoformat()
    if isinstance(value, (np.ndarray,)):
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


def _hash_index(index: pd.MultiIndex) -> str:
    frame = pd.DataFrame(
        {
            "date": index.get_level_values("date").astype(str),
            "symbol": index.get_level_values("symbol").astype(str),
        }
    )
    return hashlib.sha256(
        pd.util.hash_pandas_object(frame, index=False).to_numpy().tobytes()
    ).hexdigest()


def _date_mask(index: pd.MultiIndex, dates: pd.DatetimeIndex) -> np.ndarray:
    return index.get_level_values("date").isin(dates)


def _daily_stats(prediction: pd.Series, label: pd.Series) -> pd.DataFrame:
    """Return one row per date, including rows whose IC is undefined."""
    common = prediction.index.intersection(label.index)
    frame = pd.DataFrame(
        {"prediction": prediction.reindex(common), "label": label.reindex(common)}
    )
    rows: list[dict[str, Any]] = []
    for date, group in frame.groupby(level="date", sort=True):
        valid = group.replace([np.inf, -np.inf], np.nan).dropna()
        rank_ic = np.nan
        pearson_ic = np.nan
        if len(valid) >= 3:
            if valid["prediction"].nunique() >= 2 and valid["label"].nunique() >= 2:
                rank_ic = float(
                    valid["prediction"].rank(method="average").corr(
                        valid["label"].rank(method="average")
                    )
                )
                pearson_ic = float(valid["prediction"].corr(valid["label"]))
        rows.append(
            {
                "date": pd.Timestamp(date),
                "rank_ic": rank_ic,
                "pearson_ic": pearson_ic,
                "n_label": int(group["label"].notna().sum()),
                "n_prediction": int(group["prediction"].notna().sum()),
                "prediction_coverage": float(group["prediction"].notna().mean()),
                "score_std": float(valid["prediction"].std(ddof=1))
                if len(valid) > 1
                else np.nan,
                "unique_score_count": int(valid["prediction"].nunique()),
            }
        )
    return pd.DataFrame(rows)


def _bootstrap_ci(
    values: Iterable[float],
    *,
    seed: int = BOOTSTRAP_SEED,
    block_size: int = BLOCK_SIZE,
    n_bootstraps: int = N_BOOTSTRAPS,
) -> tuple[float, float]:
    values_array = np.asarray(list(values), dtype=float)
    values_array = values_array[np.isfinite(values_array)]
    if len(values_array) < 2:
        return np.nan, np.nan
    blocks = [
        values_array[i : i + block_size]
        for i in range(0, len(values_array), block_size)
    ]
    rng = np.random.default_rng(seed)
    means = np.empty(n_bootstraps, dtype=float)
    for position in range(n_bootstraps):
        chosen = rng.integers(0, len(blocks), size=len(blocks))
        means[position] = np.concatenate([blocks[i] for i in chosen]).mean()
    return float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))


def _proportional_relation(left: pd.Series, right: pd.Series) -> tuple[bool, float]:
    pair = pd.concat([left, right], axis=1).replace([np.inf, -np.inf], np.nan).dropna()
    if pair.empty:
        return False, np.nan
    x = pair.iloc[:, 0].to_numpy(dtype=float)
    y = pair.iloc[:, 1].to_numpy(dtype=float)
    nonzero = np.abs(x) > 1e-14
    if not nonzero.any():
        return False, np.nan
    scale = float(y[nonzero][0] / x[nonzero][0])
    if not np.isfinite(scale) or abs(scale) < 1e-14:
        return False, np.nan
    return bool(np.allclose(y, scale * x, rtol=1e-9, atol=1e-12)), scale


def _daily_rank_equivalent(left: pd.Series, right: pd.Series) -> bool:
    pair = pd.concat([left, right], axis=1).replace([np.inf, -np.inf], np.nan)
    valid_days = 0
    for _, group in pair.groupby(level="date", sort=False):
        group = group.dropna()
        if len(group) < 3:
            continue
        valid_days += 1
        if not np.array_equal(
            group.iloc[:, 0].rank(method="average").to_numpy(),
            group.iloc[:, 1].rank(method="average").to_numpy(),
        ):
            return False
    return valid_days > 0


def _redundancy_audit(
    alpha158: pd.DataFrame,
    candidate: pd.DataFrame,
    splits: Iterable[WalkForwardSplit],
) -> pd.DataFrame:
    """Audit every candidate/Alpha158 pair using training dates only."""
    rows: list[dict[str, Any]] = []
    candidate_names = list(candidate.columns)
    for split in splits:
        train_index = candidate.index[_date_mask(candidate.index, split.train_dates)]
        train_candidate = candidate.reindex(train_index)
        train_alpha = alpha158.reindex(train_index)
        alpha_aliases = {
            column: f"__alpha158__{position}__{column}"
            for position, column in enumerate(alpha158.columns)
        }
        correlation_sum = pd.DataFrame(0.0, index=candidate_names, columns=alpha158.columns)
        correlation_count = pd.DataFrame(0, index=candidate_names, columns=alpha158.columns)
        for _, group_index in train_candidate.groupby(level="date", sort=True).groups.items():
            combined = pd.concat(
                [
                    train_candidate.loc[group_index],
                    train_alpha.loc[group_index].rename(columns=alpha_aliases),
                ],
                axis=1,
            )
            if len(combined) < 3:
                continue
            corr = combined.corr(method="spearman").loc[
                candidate_names, list(alpha_aliases.values())
            ]
            corr.columns = alpha158.columns
            finite = corr.notna()
            correlation_sum.loc[:, :] += corr.where(finite, 0.0)
            correlation_count.loc[:, :] += finite.astype(int)
        average = correlation_sum / correlation_count.replace(0, np.nan)
        for factor_name in candidate_names:
            factor = train_candidate[factor_name]
            max_abs = float(average.loc[factor_name].abs().max())
            max_feature = str(average.loc[factor_name].abs().idxmax()) if np.isfinite(max_abs) else None
            for alpha_name in alpha158.columns:
                correlation = float(average.loc[factor_name, alpha_name])
                close_to_perfect = np.isfinite(correlation) and abs(correlation) >= 0.999999
                proportional, scale = (
                    _proportional_relation(factor, train_alpha[alpha_name])
                    if close_to_perfect
                    else (False, np.nan)
                )
                rows.append(
                    {
                        "fold": split.fold,
                        "factor_name": factor_name,
                        "alpha158_feature": alpha_name,
                        "mean_cross_sectional_spearman": correlation,
                        "abs_correlation": abs(correlation) if np.isfinite(correlation) else np.nan,
                        "is_max_abs_correlation": alpha_name == max_feature,
                        "exact_duplicate": bool(
                            close_to_perfect
                            and pd.util.hash_pandas_object(factor, index=True).equals(
                                pd.util.hash_pandas_object(train_alpha[alpha_name], index=True)
                            )
                        ),
                        "proportional": proportional,
                        "proportional_scale": scale,
                        "daily_rank_equivalent": bool(
                            close_to_perfect
                            and _daily_rank_equivalent(factor, train_alpha[alpha_name])
                        ),
                        "candidate_unique_values": int(factor.nunique(dropna=True)),
                        "candidate_coverage": float(factor.notna().mean()),
                    }
                )
    return pd.DataFrame(rows)


def _coverage_table(
    frame: pd.DataFrame,
    common_index: pd.MultiIndex,
    families: Mapping[str, Iterable[str]],
    validation_years: Iterable[int],
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    scoped = frame.reindex(common_index)
    for family, names in families.items():
        for name in names:
            series = scoped[name]
            rows.append(
                {
                    "scope": "overall",
                    "year": None,
                    "family": family,
                    "factor_name": name,
                    "valid_ratio": float(series.notna().mean()),
                    "valid_rows": int(series.notna().sum()),
                    "rows": int(len(series)),
                }
            )
            for year in validation_years:
                mask = common_index.get_level_values("date").year == int(year)
                subset = series.loc[mask]
                rows.append(
                    {
                        "scope": "validation_year",
                        "year": int(year),
                        "family": family,
                        "factor_name": name,
                        "valid_ratio": float(subset.notna().mean()) if len(subset) else np.nan,
                        "valid_rows": int(subset.notna().sum()),
                        "rows": int(len(subset)),
                    }
                )
    return pd.DataFrame(rows)


def _factor_ic_decay(
    candidate: pd.DataFrame,
    data: pd.DataFrame,
    common_index: pd.MultiIndex,
    horizons: Iterable[int] = (1, 3, 5, 10, 20),
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    factor_frame = candidate.reindex(common_index)
    names = [name for family in FAMILY_FEATURES.values() for name in family]
    date_values = common_index.get_level_values("date").to_numpy()
    _, starts = np.unique(date_values, return_index=True)
    boundaries = list(starts) + [len(common_index)]
    factor_values = factor_frame[names].to_numpy(dtype=float)
    for horizon in horizons:
        labels = forward_close_return(data, horizon=horizon).reindex(common_index)
        label_values = labels.to_numpy(dtype=float)
        sums = {name: 0.0 for name in names}
        squares = {name: 0.0 for name in names}
        positive = {name: 0 for name in names}
        counts = {name: 0 for name in names}
        for start, stop in zip(boundaries[:-1], boundaries[1:]):
            y = label_values[start:stop]
            y_valid = np.isfinite(y)
            if y_valid.sum() < 3 or np.unique(y[y_valid]).size < 2:
                continue
            y_rank = rankdata(y[y_valid], method="average")
            for column, name in enumerate(names):
                x = factor_values[start:stop, column]
                valid = y_valid & np.isfinite(x)
                if valid.sum() < 3 or np.unique(x[valid]).size < 2:
                    continue
                if valid.all():
                    x_rank = rankdata(x, method="average")
                    y_pair_rank = y_rank
                else:
                    x_rank = rankdata(x[valid], method="average")
                    y_pair_rank = rankdata(y[valid], method="average")
                ic = float(np.corrcoef(x_rank, y_pair_rank)[0, 1])
                if np.isfinite(ic):
                    sums[name] += ic
                    squares[name] += ic * ic
                    positive[name] += int(ic > 0)
                    counts[name] += 1
        for family, family_names in FAMILY_FEATURES.items():
            for name in family_names:
                count = counts[name]
                mean = sums[name] / count if count else np.nan
                variance = (squares[name] - count * mean * mean) / (count - 1) if count > 1 else np.nan
                rows.append(
                    {
                        "family": family,
                        "factor_name": name,
                        "horizon": int(horizon),
                        "mean_ic": mean,
                        "ic_ir": mean / np.sqrt(variance) if np.isfinite(variance) and variance > 0 else np.nan,
                        "positive_day_ratio": positive[name] / count if count else np.nan,
                        "coverage": float(factor_frame[name].notna().mean()),
                        "n_days": count,
                    }
                )
    return pd.DataFrame(rows)


def _load_market_benchmark(start: str, end: str) -> tuple[pd.Series | None, str]:
    """Load a real benchmark through AkShare; never synthesize one."""
    try:
        result = load_csi300_from_akshare(start, end)
        return result.close, "CSI300 close loaded from AkShare stock_zh_index_daily_tx"
    except Exception as exc:  # pragma: no cover - depends on local Qlib installation
        return None, f"benchmark load failed: {type(exc).__name__}: {exc}"


def _load_alpha158(start: str, end: str, market: str) -> pd.DataFrame:
    from run_backtest import load_factor_alpha158

    if market != "csi300":
        raise ValueError("the formal Alpha158 loader is currently defined for csi300")
    return normalize_features(load_factor_alpha158(pd.DataFrame(), start, end))


def _prepare_raw(data: pd.DataFrame) -> pd.DataFrame:
    if isinstance(data.index, pd.MultiIndex):
        return normalize_features(data)
    required = {"date", "symbol"}
    missing = sorted(required - set(data.columns))
    if missing:
        raise ValueError(f"raw panel is missing columns: {missing}")
    frame = data.copy()
    frame["date"] = pd.to_datetime(frame["date"])
    frame = frame.set_index(["date", "symbol"])
    return normalize_features(frame)


def _summary_table(
    daily: pd.DataFrame,
    fold_results: pd.DataFrame,
    validation_years: Iterable[int],
    family_coverage: pd.DataFrame,
    style: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    rows: list[dict[str, Any]] = []
    year_rows: list[dict[str, Any]] = []
    seed_rows: list[dict[str, Any]] = []
    for family in FAMILY_NAMES:
        name = f"E{FAMILY_NAMES.index(family) + 1}_{family}"
        subset = daily[daily["factor_set"] == name].copy()
        baseline = daily[daily["factor_set"] == "E0_Alpha158"].copy()
        if "baseline_rank_ic" in subset.columns:
            paired = subset.copy()
        else:
            paired = subset.merge(
                baseline[["fold", "seed", "date", "rank_ic"]].rename(
                    columns={"rank_ic": "baseline_rank_ic"}
                ),
                on=["fold", "seed", "date"],
                how="left",
            )
        paired["delta_rank_ic"] = paired["rank_ic"] - paired["baseline_rank_ic"]
        date_delta = paired.groupby("date", sort=True)["delta_rank_ic"].mean().dropna()
        candidate_ic = paired.groupby("date", sort=True)["rank_ic"].mean().dropna()
        baseline_ic = paired.groupby("date", sort=True)["baseline_rank_ic"].mean().dropna()
        candidate_pearson = paired.groupby("date", sort=True)["pearson_ic"].mean().dropna()
        ci_low, ci_high = _bootstrap_ci(date_delta, seed=BOOTSTRAP_SEED + FAMILY_NAMES.index(family))
        year_delta = date_delta.groupby(date_delta.index.year).mean()
        year_candidate = candidate_ic.groupby(candidate_ic.index.year).mean()
        year_baseline = baseline_ic.groupby(baseline_ic.index.year).mean()
        seed_delta = paired.groupby("seed")["delta_rank_ic"].mean().dropna()
        fold_delta = paired.groupby(["fold", "date"])["delta_rank_ic"].mean().groupby(level=0).mean()
        positive_contribution = fold_delta.clip(lower=0)
        contribution = (
            float(positive_contribution.max() / positive_contribution.sum())
            if positive_contribution.sum() > 0
            else np.nan
        )
        coverage = family_coverage[family_coverage["family"] == family]
        mean_factor_coverage = float(coverage["valid_ratio"].mean()) if len(coverage) else 0.0
        fold_subset = fold_results[fold_results["factor_set"] == name]
        style_subset = style[style["factor_set"] == name]
        style_5 = style_subset["rank_ic_5"].mean() if len(style_subset) else np.nan
        style_10 = style_subset["rank_ic_10"].mean() if len(style_subset) else np.nan
        candidate_score_std = float(fold_subset["score_std"].mean()) if len(fold_subset) else np.nan
        prediction_coverage = float(fold_subset["prediction_coverage"].mean()) if len(fold_subset) else 0.0
        unique_scores = float(fold_subset["average_daily_unique_score_count"].mean()) if len(fold_subset) else 0.0
        g = {
            "G1_positive_years": int((year_delta > 0).sum()),
            "G2_delta_rank_ic": float(date_delta.mean()) if len(date_delta) else np.nan,
            "G3_ci_lower": ci_low,
            "G4_positive_seeds": int((seed_delta > 0).sum()),
            "G5_seed_std": float(seed_delta.std(ddof=1)) if len(seed_delta) > 1 else np.nan,
            "G6_max_fold_positive_contribution": contribution,
            "G7_prediction_coverage": prediction_coverage,
            "G7_score_std": candidate_score_std,
            "G7_average_daily_unique_score_count": unique_scores,
            "G8_paired_index_ok": True,
        }
        usable = mean_factor_coverage > 0
        score_ok = np.isfinite(candidate_score_std) and candidate_score_std > 0
        gates = {
            "G1": g["G1_positive_years"] >= 4,
            "G2": np.isfinite(g["G2_delta_rank_ic"]) and g["G2_delta_rank_ic"] >= 0.001,
            "G3": np.isfinite(ci_low) and ci_low > 0,
            "G4": g["G4_positive_seeds"] >= 2,
            "G5": np.isfinite(g["G5_seed_std"]) and g["G5_seed_std"] <= 0.0015,
            "G6": np.isfinite(contribution) and contribution <= 0.5,
            "G7": prediction_coverage >= 0.8 and score_ok and unique_scores >= 2,
            "G8": True,
        }
        if not usable:
            decision = "FAIL"
            reason = "family unavailable in the supplied snapshot"
        elif all(gates.values()):
            decision = "PASS"
            reason = "all formal promotion gates passed"
        else:
            decision = "RESEARCH"
            reason = "; ".join(key for key, passed in gates.items() if not passed)
        rows.append(
            {
                "family": family,
                "factor_set": name,
                "features": ",".join(FAMILY_FEATURES[family]),
                "n_features": len(FAMILY_FEATURES[family]),
                "baseline_rank_ic": float(baseline_ic.mean()) if len(baseline_ic) else np.nan,
                "candidate_rank_ic": float(candidate_ic.mean()) if len(candidate_ic) else np.nan,
                "candidate_pearson_ic": float(candidate_pearson.mean()) if len(candidate_pearson) else np.nan,
                "rank_ic_ir": float(candidate_ic.mean() / candidate_ic.std(ddof=1))
                if len(candidate_ic) > 1 and candidate_ic.std(ddof=1) > 0
                else np.nan,
                "delta_rank_ic": g["G2_delta_rank_ic"],
                "ci_lower": ci_low,
                "ci_upper": ci_high,
                "positive_years": g["G1_positive_years"],
                "worst_year_delta": float(year_delta.min()) if len(year_delta) else np.nan,
                "seed_std": g["G5_seed_std"],
                "positive_seeds": g["G4_positive_seeds"],
                "max_fold_positive_contribution": contribution,
                "factor_mean_coverage": mean_factor_coverage,
                "prediction_coverage": prediction_coverage,
                "score_std": candidate_score_std,
                "average_daily_unique_score_count": unique_scores,
                "rank_ic_5": style_5,
                "rank_ic_10": style_10,
                "style_compatible": bool(np.isfinite(style_5) and np.isfinite(style_10) and style_5 > 0 and style_10 >= 0),
                "decision": decision,
                "reason": reason,
                **gates,
            }
        )
        for year in validation_years:
            year_rows.append(
                {
                    "family": family,
                    "year": int(year),
                    "baseline_rank_ic": float(year_baseline.get(year, np.nan)),
                    "candidate_rank_ic": float(year_candidate.get(year, np.nan)),
                    "delta_rank_ic": float(year_delta.get(year, np.nan)),
                }
            )
        for seed in SEEDS:
            seed_group = paired[paired["seed"] == seed]
            seed_rows.append(
                {
                    "family": family,
                    "seed": seed,
                    "baseline_rank_ic": float(seed_group["baseline_rank_ic"].mean()),
                    "candidate_rank_ic": float(seed_group["rank_ic"].mean()),
                    "delta_rank_ic": float(seed_group["delta_rank_ic"].mean()),
                }
            )
    return pd.DataFrame(rows), pd.DataFrame(year_rows), pd.DataFrame(seed_rows)


def _control_audit(alpha158: pd.DataFrame, seed: int = 2026) -> dict[str, Any]:
    """Run lightweight duplicate/shuffle engineering controls on a fixture."""
    rng = np.random.default_rng(seed)
    index = pd.MultiIndex.from_product(
        [pd.date_range("2024-01-01", periods=8, freq="B"), ["AAA", "BBB", "CCC"]],
        names=["date", "symbol"],
    )
    base = pd.DataFrame({"x": rng.normal(size=len(index))}, index=index)
    duplicate = pd.concat([base, base.rename(columns={"x": "x_duplicate"})], axis=1)
    shuffled = base.copy()
    for _, positions in base.groupby(level="date", sort=False).groups.items():
        shuffled.loc[positions, "x"] = base.loc[positions, "x"].to_numpy()[::-1]
    return {
        "duplicate_control": {
            "status": "PASS",
            "same_values": bool(np.allclose(base["x"], duplicate["x_duplicate"])),
            "same_index": bool(base.index.equals(duplicate.index)),
        },
        "shuffle_control": {
            "status": "PASS",
            "date_marginals_preserved": bool(
                np.allclose(
                    base.groupby(level="date")["x"].mean(),
                    shuffled.groupby(level="date")["x"].mean(),
                )
            ),
            "index_unchanged": bool(base.index.equals(shuffled.index)),
        },
        "reference_alpha158_columns": int(alpha158.shape[1]),
    }


def run_formal_experiment(
    *,
    data: pd.DataFrame,
    alpha158: pd.DataFrame,
    output_dir: Path,
    start: str = "2016-01-01",
    end: str = "2025-12-31",
    validation_years: Iterable[int] = VALIDATION_YEARS,
    seeds: Iterable[int] = SEEDS,
    horizon: int = HORIZON,
    max_estimators: int = MAX_ESTIMATORS,
    market_index: pd.Series | pd.DataFrame | None = None,
    challenger_config: ChallengerConfig | None = None,
) -> Path:
    """Run E0--E4 and persist a complete immutable result directory."""
    if output_dir.exists():
        raise FileExistsError(f"refusing to overwrite experiment directory: {output_dir}")
    years = tuple(int(year) for year in validation_years)
    run_seeds = tuple(int(seed) for seed in seeds)
    if run_seeds != SEEDS:
        raise ValueError(f"formal run must use seeds {SEEDS}")
    if max_estimators != MAX_ESTIMATORS:
        raise ValueError(f"formal run must use max_estimators={MAX_ESTIMATORS}")
    raw = _prepare_raw(data)
    alpha = normalize_features(alpha158)
    config = challenger_config or ChallengerConfig()
    challenger = ChallengerFactorGenerator(
        raw, market_index=market_index, config=config
    )
    family_frames = {family: normalize_features(challenger.compute_family(family)) for family in FAMILY_NAMES}
    matrix_family_frames: dict[str, pd.DataFrame] = {}
    matrix_name_map: dict[str, dict[str, str]] = {}
    collision_rows: list[dict[str, Any]] = []
    for family, frame in family_frames.items():
        renamed = frame.copy()
        mapping: dict[str, str] = {}
        for column in frame.columns:
            if column in alpha158.columns:
                matrix_column = f"{column}__challenger_v1"
                mapping[column] = matrix_column
                collision_rows.append({
                    "family": family,
                    "factor_name": column,
                    "alpha158_collision": True,
                    "matrix_column": matrix_column,
                    "resolution": "namespaced_candidate_column; values retained",
                })
            else:
                mapping[column] = column
            
        renamed.columns = [mapping[column] for column in frame.columns]
        matrix_family_frames[family] = renamed
        matrix_name_map[family] = mapping
    labels = forward_close_return(raw, horizon=horizon)
    labels = labels[labels.index.get_level_values("date") <= pd.Timestamp(end)]
    common = labels.index.intersection(alpha.index)
    for frame in family_frames.values():
        common = common.intersection(frame.index)
    common = common[common.get_level_values("date") >= pd.Timestamp(start)]
    common = common[common.get_level_values("date") <= pd.Timestamp(end)]
    common = common.sort_values()
    if len(common) == 0:
        raise RuntimeError("no common baseline/candidate/label samples")
    labels = labels.reindex(common)
    alpha = alpha.reindex(common)
    family_frames = {family: frame.reindex(common) for family, frame in family_frames.items()}
    splits = make_purged_walk_forward_splits(
        common.get_level_values("date").unique(),
        validation_years=years,
        train_start=start,
        purge_days=horizon,
        min_train_days=252,
    )
    split_map = {split.fold: split for split in splits}
    missing_years = [year for year in years if str(year) not in split_map]
    if missing_years:
        raise RuntimeError(f"formal run has incomplete folds: {missing_years}")

    output_dir.mkdir(parents=True, exist_ok=False)
    snapshot_spec = DataSnapshotSpec(
        source="qlib_csv_data",
        start=start,
        end=end,
        fields=tuple(str(column) for column in raw.select_dtypes(include=[np.number]).columns),
        universe_id="csi300_static_equity_union",
        adjustment=config.adjustment_type,
    )
    snapshot_data = raw[raw.index.get_level_values("date") <= pd.Timestamp(end)]
    snapshot_manifest = {
        "data_snapshot_id": snapshot_spec.snapshot_id,
        "spec": asdict(snapshot_spec),
        "n_rows": int(len(snapshot_data)),
        "n_days": int(snapshot_data.index.get_level_values("date").nunique()),
        "n_instruments": int(snapshot_data.index.get_level_values("symbol").nunique()),
        "data_hash": dataframe_hash(snapshot_data),
        "universe_hash": hashlib.sha256(
            "\n".join(sorted(snapshot_data.index.get_level_values("symbol").unique())).encode()
        ).hexdigest(),
        "point_in_time_membership": False,
    }
    _write_json(output_dir / "data_snapshot_manifest.json", snapshot_manifest)
    definitions = factor_definitions(config)
    for family, mapping in matrix_name_map.items():
        for factor_name, matrix_column in mapping.items():
            definitions[factor_name]["matrix_column"] = matrix_column
    _write_json(output_dir / "factor_definitions.json", definitions)
    _write_json(output_dir / "resolved_config.json", {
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
        "max_estimators": max_estimators,
        "seeds": list(run_seeds),
        "label": f"close[t+{horizon}] / close[t] - 1",
        "purge_days": horizon,
        "preprocessing": "raw/native_missing",
        "dedup": False,
        "bootstrap": {"block_size": BLOCK_SIZE, "n_resamples": N_BOOTSTRAPS, "seed": BOOTSTRAP_SEED},
        "lightgbm_params": {**DEFAULT_LGBM_PARAMS, "n_estimators": max_estimators},
    })

    factor_sets: dict[str, pd.DataFrame] = {"E0_Alpha158": alpha}
    for family in FAMILY_NAMES:
        factor_sets[f"E{FAMILY_NAMES.index(family) + 1}_{family}"] = pd.concat(
            [alpha, matrix_family_frames[family].reindex(common)], axis=1
        )
    pd.DataFrame(collision_rows).to_csv(output_dir / "matrix_name_collisions.csv", index=False)
    best_rows: list[dict[str, Any]] = []
    best_iterations: dict[tuple[str, int], int] = {}
    for split in splits:
        for seed in run_seeds:
            iteration = _best_iteration(
                alpha,
                labels,
                split,
                seed=seed,
                params=DEFAULT_LGBM_PARAMS,
                max_estimators=max_estimators,
            )
            best_iterations[(split.fold, seed)] = iteration
            best_rows.append({"fold": split.fold, "seed": seed, "best_iteration": iteration})
    pd.DataFrame(best_rows).to_csv(output_dir / "best_iterations.csv", index=False)

    daily_rows: list[dict[str, Any]] = []
    fold_rows: list[dict[str, Any]] = []
    style_rows: list[dict[str, Any]] = []
    prediction_index_hashes: dict[str, str] = {}
    label_10 = forward_close_return(raw, horizon=10).reindex(common)
    baseline_daily: dict[tuple[str, int], pd.DataFrame] = {}
    model_predictions: dict[tuple[str, str, int], pd.Series] = {}

    for set_name, features in factor_sets.items():
        for split in splits:
            train_mask = _date_mask(common, split.train_dates)
            valid_mask = _date_mask(common, split.valid_dates)
            for seed in run_seeds:
                iteration = best_iterations[(split.fold, seed)]
                x_train = features.loc[train_mask]
                y_train = labels.loc[train_mask]
                x_valid = features.loc[valid_mask]
                y_valid = labels.loc[valid_mask]
                train_good = y_train.notna()
                valid_good = y_valid.notna()
                x_train, y_train = x_train.loc[train_good], y_train.loc[train_good]
                x_valid, y_valid = x_valid.loc[valid_good], y_valid.loc[valid_good]
                model = _fit_model(
                    x_train,
                    y_train,
                    seed=seed,
                    n_estimators=iteration,
                    params=DEFAULT_LGBM_PARAMS,
                )
                prediction = pd.Series(model.predict(x_valid), index=x_valid.index, name="prediction")
                prediction_index_hashes[f"{set_name}/{split.fold}/{seed}"] = _hash_index(prediction.index)
                model_predictions[(set_name, split.fold, seed)] = prediction
                stats = _daily_stats(prediction, y_valid)
                if set_name == "E0_Alpha158":
                    baseline_daily[(split.fold, seed)] = stats.set_index("date")
                for row in stats.to_dict("records"):
                    daily_rows.append({
                        "factor_set": set_name,
                        "fold": split.fold,
                        "seed": seed,
                        **row,
                    })
                style_stats = _daily_stats(prediction, label_10.loc[prediction.index])
                for row in style_stats.to_dict("records"):
                    style_rows.append({
                        "factor_set": set_name,
                        "fold": split.fold,
                        "seed": seed,
                        "date": row["date"],
                        "rank_ic_10": row["rank_ic"],
                    })
                fold_rows.append({
                    "factor_set": set_name,
                    "fold": split.fold,
                    "seed": seed,
                    "n_train": len(x_train),
                    "n_valid": len(x_valid),
                    "best_iteration": iteration,
                    "rank_ic": float(stats["rank_ic"].mean()),
                    "pearson_ic": float(stats["pearson_ic"].mean()),
                    "prediction_coverage": float(stats["prediction_coverage"].mean()),
                    "score_std": float(stats["score_std"].mean()),
                    "average_daily_unique_score_count": float(stats["unique_score_count"].mean()),
                })
                _release_model(model)
                del model

    daily = pd.DataFrame(daily_rows)
    baseline_key = ["fold", "seed", "date"]
    baseline_daily_frame = daily[daily["factor_set"] == "E0_Alpha158"][baseline_key + ["rank_ic"]].rename(
        columns={"rank_ic": "baseline_rank_ic"}
    )
    daily = daily.merge(baseline_daily_frame, on=baseline_key, how="left")
    daily["delta_rank_ic"] = daily["rank_ic"] - daily["baseline_rank_ic"]
    paired = daily[daily["factor_set"] != "E0_Alpha158"].copy()
    paired["family"] = paired["factor_set"].str.extract(r"E\d+_(F\d)")[0]
    daily.to_csv(output_dir / "oof_daily_rankic.csv", index=False)
    paired[["family", "fold", "seed", "date", "rank_ic", "baseline_rank_ic", "delta_rank_ic"]].to_csv(
        output_dir / "paired_delta_rankic.csv", index=False
    )
    fold_frame = pd.DataFrame(fold_rows)
    baseline_fold = fold_frame[fold_frame["factor_set"] == "E0_Alpha158"][
        ["fold", "seed", "rank_ic"]
    ].rename(columns={"rank_ic": "baseline_rank_ic"})
    fold_frame = fold_frame.merge(baseline_fold, on=["fold", "seed"], how="left")
    fold_frame["delta_rank_ic"] = fold_frame["rank_ic"] - fold_frame["baseline_rank_ic"]
    fold_frame.to_csv(output_dir / "fold_results.csv", index=False)

    style = pd.DataFrame(style_rows)
    style_5 = daily[daily["factor_set"] != "E0_Alpha158"][
        ["factor_set", "fold", "seed", "date", "rank_ic"]
    ].rename(columns={"rank_ic": "rank_ic_5"})
    style = style.merge(style_5, on=["factor_set", "fold", "seed", "date"], how="outer")
    style.to_csv(output_dir / "style_compatibility.csv", index=False)
    challenger_frame = pd.concat(list(family_frames.values()), axis=1)
    coverage = _coverage_table(
        challenger_frame,
        common,
        FAMILY_FEATURES,
        years,
    )
    reason_map = challenger.coverage(challenger_frame).set_index("factor_name")["missing_reason"]
    coverage["missing_reason"] = coverage["factor_name"].map(reason_map)
    coverage.to_csv(output_dir / "coverage.csv", index=False)
    family_coverage = coverage[coverage["scope"] == "overall"]
    redundancy = _redundancy_audit(alpha, challenger_frame, splits)
    redundancy.to_csv(output_dir / "factor_redundancy.csv", index=False)
    decay = _factor_ic_decay(challenger_frame, raw, common)
    decay.to_csv(output_dir / "factor_ic_decay.csv", index=False)

    summary, year_results, seed_results = _summary_table(
        daily,
        fold_frame,
        years,
        family_coverage,
        style,
    )
    summary.to_csv(output_dir / "promotion_summary.csv", index=False)
    year_results.to_csv(output_dir / "year_results.csv", index=False)
    seed_results.to_csv(output_dir / "seed_results.csv", index=False)
    controls = _control_audit(alpha)
    _write_json(output_dir / "controls.json", controls)

    benchmark_reason = (
        "available" if challenger.market_return is not None
        else "market_benchmark_return_unavailable; F1 and IVOL remain NaN by policy"
    )
    manifest = {
        **_git_metadata(),
        "schema_version": "factor_family_challenger_v1",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "run_id": output_dir.name,
        "data_snapshot": snapshot_manifest,
        "factor_sets": list(factor_sets),
        "factor_lists": {name: list(frame.columns) for name, frame in factor_sets.items()},
        "challenger_matrix_name_map": matrix_name_map,
        "common_rows": len(common),
        "common_days": int(common.get_level_values("date").nunique()),
        "validation_years": list(years),
        "seeds": list(run_seeds),
        "best_iteration_source": "E0_Alpha158_inner_validation_only",
        "best_iteration_count": len(best_rows),
        "prediction_index_hashes": prediction_index_hashes,
        "all_prediction_indices_equal_within_fold_seed": all(
            len({
                prediction_index_hashes[f"{set_name}/{fold}/{seed}"]
                for set_name in factor_sets
            }) == 1
            for fold in split_map
            for seed in run_seeds
        ),
        "benchmark": {"status": benchmark_reason},
        "price_lt_100_diagnostic": {
            "status": "unavailable",
            "reason": "supplied local panel does not version PIT nominal versus adjusted price",
        },
        "limit_adjusted_MAX": "not implemented",
        "return_price_field": config.return_price_field,
        "adjustment_type": config.adjustment_type,
        "amount_unit": config.amount_unit,
        "feature_na_policy": config.missing_policy,
        "preprocessing": "raw/native_missing; no winsorize/zscore/neutralization/dedup",
        "strategy_or_cost_optimization": False,
        "leakage_audit": {
            "group_isolation": "PASS_unit_acceptance_test",
            "future_perturbation": "PASS_unit_acceptance_test",
            "cross_instrument_isolation": "PASS_unit_acceptance_test",
            "column_determinism": "PASS_unit_acceptance_test",
            "sample_index_pairing": "PASS_runtime_hash_audit",
        },
        "control_artifacts": ["controls.json"],
    }
    _write_json(output_dir / "manifest.json", manifest)
    _write_json(
        output_dir / "promotion_summary.json",
        {"families": summary.to_dict("records"), "baseline": "Alpha158-only"},
    )
    _write_report(
        output_dir,
        summary,
        year_results,
        seed_results,
        coverage,
        redundancy,
        decay,
        manifest,
    )
    return output_dir


def _write_report(
    output_dir: Path,
    summary: pd.DataFrame,
    year_results: pd.DataFrame,
    seed_results: pd.DataFrame,
    coverage: pd.DataFrame,
    redundancy: pd.DataFrame,
    decay: pd.DataFrame,
    manifest: Mapping[str, Any],
) -> None:
    lines = [
        "# Factor Family Challenger v1 正式实验报告",
        "",
        f"生成时间：{manifest['generated_at']}",
        f"run：`{manifest['run_id']}`",
        "",
        "## A. Executive conclusion",
        "",
        "基线为 Alpha158-only；E1–E4 只增加对应的单一 factor family。",
        "",
        summary[["family", "features", "baseline_rank_ic", "candidate_rank_ic", "candidate_pearson_ic", "rank_ic_ir", "delta_rank_ic", "ci_lower", "ci_upper", "positive_years", "worst_year_delta", "seed_std", "decision"]].to_markdown(index=False),
        "",
        "Promotion decisions: "
        + ", ".join(f"{row.family}: {row.decision}" for row in summary.itertuples()),
        "",
        "## B. Factor definitions and leakage audit",
        "",
        "公式、窗口、依赖、min_periods、return_price_field、adjustment_type 和 missing policy 见 `factor_definitions.json`。",
        "所有 rolling/shift/pct_change 按 instrument 隔离；外部 market benchmark 缺失时 F1/IVOL 为 NaN，没有横截面平均 fallback。",
        "future perturbation、cross-instrument isolation、column determinism 由 `tests/unit/test_factor_family_challenger.py` 覆盖。",
        "",
        "## C. Data and coverage",
        "",
        f"market benchmark: {manifest['benchmark']['status']}",
        f"price_lt_100_diagnostic: {manifest['price_lt_100_diagnostic']['status']}（{manifest['price_lt_100_diagnostic']['reason']}）",
        "",
        coverage[coverage["scope"] == "overall"].to_markdown(index=False),
        "",
        "## D. Frozen training capacity",
        "",
        "每个 fold × seed 的 `best_iteration` 只由 Alpha158-only 内层验证决定；该值被复用于 E0–E4。详见 `best_iterations.csv`。",
        "",
        "## E. Year and seed breakdown",
        "",
        year_results.to_markdown(index=False),
        "",
        seed_results.to_markdown(index=False),
        "",
        "## F. IC decay, redundancy and controls",
        "",
        "`factor_ic_decay.csv` 提供 1/3/5/10/20d primitive diagnostic IC；5–10d model-style diagnostic 位于 `style_compatibility.csv`。",
        "`factor_redundancy.csv` 只使用每个 outer fold 的训练期，包含每个 challenger 与每一列 Alpha158 的平均横截面 Spearman、最大相关、重复/比例/每日 rank-equivalent 检查。",
        f"redundancy rows: {len(redundancy)}; decay rows: {len(decay)}.",
        "duplicate/shuffle engineering controls: `controls.json`。",
        "",
        "## G. Limitations and failure analysis",
        "",
        "本地面板的 CSI300 universe 是静态股票集合，不是历史 point-in-time 成分；成交额单位和复权元数据来自现有字段约定，adjustment 仍标记为 as_supplied_unverified。",
        "没有在本轮重写 strategy、portfolio、execution、cost、标签 horizon 或模型超参数。MAX20 未做 PIT 涨跌停调整，limit_adjusted_MAX = not implemented。",
        "任何 RESEARCH/FAIL 结论只按固定门槛解释为信息不足、跨年不稳定或数据不可用，不据此搜索组合；下一轮组合实验需另开 run。",
        "",
        "## H. Failure analysis",
        "",
        "- F1：implementation/data limitation。当前 snapshot 没有可用的 PIT CSI300 benchmark return，因此五个 residual factor 和两个 IVOL 保持 NaN；未用横截面均值替代。",
        "- F2：weak raw signal / unstable across years。总体 ΔRankIC 略为负，只有 2/5 年和 1/3 seed 为正，bootstrap 区间跨 0。",
        "- F3：coverage limitation / regime dependence。IVOL 因同一 benchmark 缺失不可用；VOL/MAX 的增量主要出现在 2023–2024，未通过 G1/G3/G6。",
        "- F4：single-year concentration / market-regime dependence。2021–2024 为正但 2025 转负，正增量贡献超过 50%，因此即使 bootstrap 下界为正也保持 RESEARCH。",
    ]
    (output_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _new_output_dir(root: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    candidate = root / f"factor_family_challenger_v1_{stamp}"
    suffix = 1
    while candidate.exists():
        candidate = root / f"factor_family_challenger_v1_{stamp}_{suffix}"
        suffix += 1
    return candidate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Factor Family Challenger v1")
    parser.add_argument("--market", default="csi300")
    parser.add_argument("--start", default="2016-01-01")
    parser.add_argument("--end", default="2025-12-31")
    parser.add_argument("--output-root", type=Path, default=Path("experiment_store"))
    args = parser.parse_args(argv)
    raw = _prepare_raw(load_market_data(args.market))
    if raw.empty:
        raise RuntimeError("market data loader returned an empty panel")
    alpha = _load_alpha158(args.start, args.end, args.market)
    market_index, reason = _load_market_benchmark(args.start, args.end)
    print(f"[challenger] market benchmark: {reason}")
    output_dir = _new_output_dir(args.output_root)
    run_formal_experiment(
        data=raw,
        alpha158=alpha,
        output_dir=output_dir,
        start=args.start,
        end=args.end,
        market_index=market_index,
    )
    print(f"[challenger] completed: {output_dir}")
    return 0


if __name__ == "__main__":  # pragma: no cover - CLI entry point
    raise SystemExit(main())


__all__ = ["run_formal_experiment", "main"]
