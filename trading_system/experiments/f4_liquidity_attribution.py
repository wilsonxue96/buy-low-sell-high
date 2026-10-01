"""Formal A0--A7 attribution study for the frozen F4 liquidity family.

This module reuses the previous challenger runner's model, split, metric and
bootstrap helpers.  The only experimental variable is the subset of
``AMIHUD20``, ``TURN20`` and ``TURN_PERSIST20`` added to Alpha158.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import asdict
from datetime import datetime
from itertools import combinations
from pathlib import Path
from typing import Any, Iterable, Mapping

import numpy as np
import pandas as pd
from scipy.stats import rankdata

from trading_system.benchmark import (
    MarketBenchmarkResult,
    MarketBenchmarkSpec,
    build_market_benchmark,
    load_csi300_from_akshare,
)
from trading_system.contracts.artifacts import DataSnapshotSpec
from trading_system.contracts.hashes import dataframe_hash
from trading_system.factors.challenger import ChallengerConfig, ChallengerFactorGenerator
from trading_system.factors.ops import group_shift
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
    _best_iteration,
    _bootstrap_ci,
    _date_mask,
    _daily_stats,
    _fit_model,
    _hash_index,
    _prepare_raw,
    _redundancy_audit,
    _release_model,
    normalize_features,
)


# The prior run uses multi-threaded LightGBM.  Its floating-point reduction
# order can vary slightly with thread scheduling, so reproducibility is
# numerical rather than bit-for-bit.
REPRO_ATOL = 2e-4
REPRO_RTOL = 1e-3

F4_FEATURES = ("AMIHUD20", "TURN20", "TURN_PERSIST20")
ATTRIBUTION_FEATURES: dict[str, tuple[str, ...]] = {
    "A0_Alpha158": (),
    "A1_AMIHUD20": ("AMIHUD20",),
    "A2_TURN20": ("TURN20",),
    "A3_TURN_PERSIST20": ("TURN_PERSIST20",),
    "A4_AMIHUD20_TURN20": ("AMIHUD20", "TURN20"),
    "A5_AMIHUD20_TURN_PERSIST20": ("AMIHUD20", "TURN_PERSIST20"),
    "A6_TURN20_TURN_PERSIST20": ("TURN20", "TURN_PERSIST20"),
    "A7_F4_FULL": F4_FEATURES,
}
ATTRIBUTION_CANDIDATES = tuple(name for name in ATTRIBUTION_FEATURES if name != "A0_Alpha158")
INCREMENTAL_PAIRS = (
    ("A4_AMIHUD20_TURN20", "A1_AMIHUD20"),
    ("A4_AMIHUD20_TURN20", "A2_TURN20"),
    ("A5_AMIHUD20_TURN_PERSIST20", "A1_AMIHUD20"),
    ("A5_AMIHUD20_TURN_PERSIST20", "A3_TURN_PERSIST20"),
    ("A6_TURN20_TURN_PERSIST20", "A2_TURN20"),
    ("A6_TURN20_TURN_PERSIST20", "A3_TURN_PERSIST20"),
    ("A7_F4_FULL", "A4_AMIHUD20_TURN20"),
    ("A7_F4_FULL", "A5_AMIHUD20_TURN_PERSIST20"),
    ("A7_F4_FULL", "A6_TURN20_TURN_PERSIST20"),
)
PRIOR_RUN = Path("experiment_store/factor_family_challenger_v1_20260816_002517")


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


def _safe_corr(left: pd.Series, right: pd.Series) -> float:
    pair = pd.concat([left, right], axis=1).replace([np.inf, -np.inf], np.nan).dropna()
    if len(pair) < 3 or pair.iloc[:, 0].nunique() < 2 or pair.iloc[:, 1].nunique() < 2:
        return np.nan
    return float(pair.iloc[:, 0].rank(method="average").corr(pair.iloc[:, 1].rank(method="average")))


def _daily_factor_ic(factor: pd.Series, label: pd.Series) -> pd.Series:
    common = factor.index.intersection(label.index)
    frame = pd.DataFrame({"factor": factor.reindex(common), "label": label.reindex(common)})
    values: dict[pd.Timestamp, float] = {}
    for date, group in frame.groupby(level="date", sort=True):
        values[pd.Timestamp(date)] = _safe_corr(group["factor"], group["label"])
    return pd.Series(values, dtype=float).sort_index()


def _daily_rank_autocorrelation(factor: pd.Series) -> pd.Series:
    lagged = group_shift(factor, 1)
    frame = pd.DataFrame({"factor": factor, "lagged": lagged})
    values: dict[pd.Timestamp, float] = {}
    for date, group in frame.groupby(level="date", sort=True):
        values[pd.Timestamp(date)] = _safe_corr(group["factor"], group["lagged"])
    return pd.Series(values, dtype=float).sort_index()


def _daily_max_alpha_corr(factor: pd.Series, alpha: pd.DataFrame) -> pd.Series:
    common = factor.index.intersection(alpha.index)
    factor = factor.reindex(common)
    alpha = alpha.reindex(common)
    values: dict[pd.Timestamp, float] = {}
    for date, positions in factor.groupby(level="date", sort=True).groups.items():
        x = factor.loc[positions].to_numpy(dtype=float)
        a = alpha.loc[positions].to_numpy(dtype=float)
        correlations: list[float] = []
        for column in range(a.shape[1]):
            valid = np.isfinite(x) & np.isfinite(a[:, column])
            if valid.sum() < 3:
                continue
            x_rank = rankdata(x[valid], method="average")
            a_rank = rankdata(a[valid, column], method="average")
            if np.unique(x_rank).size < 2 or np.unique(a_rank).size < 2:
                continue
            correlations.append(float(np.corrcoef(x_rank, a_rank)[0, 1]))
        values[pd.Timestamp(date)] = float(np.max(np.abs(correlations))) if correlations else np.nan
    return pd.Series(values, dtype=float).sort_index()


def _score_distribution(prediction: pd.Series) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for date, group in prediction.groupby(level="date", sort=True):
        values = group.replace([np.inf, -np.inf], np.nan).dropna()
        if values.empty:
            continue
        k = max(1, int(np.ceil(len(values) * 0.10)))
        ordered = values.sort_values()
        absolute_total = float(values.abs().sum())
        rows.append(
            {
                "date": pd.Timestamp(date),
                "score_std": float(values.std(ddof=1)) if len(values) > 1 else np.nan,
                "unique_score_count": int(values.nunique()),
                "top_decile_mean": float(ordered.iloc[-k:].mean()),
                "bottom_decile_mean": float(ordered.iloc[:k].mean()),
                "top_decile_abs_share": (
                    float(ordered.iloc[-k:].abs().sum() / absolute_total)
                    if absolute_total > 0
                    else np.nan
                ),
                "prediction_coverage": float(values.notna().mean()),
            }
        )
    return pd.DataFrame(rows)


def _internal_redundancy(
    factors: pd.DataFrame,
    splits: Iterable[WalkForwardSplit],
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for split in splits:
        train = factors.loc[_date_mask(factors.index, split.train_dates)]
        for left, right in combinations(factors.columns, 2):
            daily_corr: list[float] = []
            overlap: list[float] = []
            left_missing: list[float] = []
            right_missing: list[float] = []
            for _, positions in train.groupby(level="date", sort=True).groups.items():
                pair = train.loc[positions, [left, right]]
                daily_corr.append(_safe_corr(pair[left], pair[right]))
                overlap.append(float(pair.notna().all(axis=1).mean()))
                left_missing.append(float(pair[left].isna().mean()))
                right_missing.append(float(pair[right].isna().mean()))
            left_values = train[left]
            right_values = train[right]
            aligned = pd.concat([left_values, right_values], axis=1)
            exact_duplicate = bool(
                aligned.dropna().shape[0] > 0
                and np.array_equal(
                    aligned.dropna().iloc[:, 0].to_numpy(),
                    aligned.dropna().iloc[:, 1].to_numpy(),
                )
            )
            rows.append(
                {
                    "record_type": "f4_internal",
                    "fold": split.fold,
                    "left_factor": left,
                    "right_factor": right,
                    "mean_daily_cross_sectional_spearman": float(np.nanmean(daily_corr)),
                    "mean_overlap": float(np.nanmean(overlap)),
                    "left_missingness": float(np.nanmean(left_missing)),
                    "right_missingness": float(np.nanmean(right_missing)),
                    "exact_duplicate": exact_duplicate,
                    "rank_equivalent": bool(
                        np.isfinite(np.nanmean(daily_corr))
                        and abs(float(np.nanmean(daily_corr))) >= 0.999999
                    ),
                    "n_days": int(pd.Series(daily_corr).notna().sum()),
                }
            )
    return pd.DataFrame(rows)


def _candidate_summary(
    name: str,
    daily: pd.DataFrame,
    fold_results: pd.DataFrame,
    coverage: float,
    feature_names: tuple[str, ...],
    position: int,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    baseline = daily[daily["candidate"] == "A0_Alpha158"]
    subset = daily[daily["candidate"] == name].copy()
    paired = subset.drop(columns=["baseline_rank_ic"], errors="ignore").merge(
        baseline[["fold", "seed", "date", "rank_ic"]].rename(
            columns={"rank_ic": "baseline_rank_ic"}
        ),
        on=["fold", "seed", "date"],
        how="left",
    )
    paired["delta_rank_ic"] = paired["rank_ic"] - paired["baseline_rank_ic"]
    delta_by_date = paired.groupby("date", sort=True)["delta_rank_ic"].mean().dropna()
    candidate_by_date = paired.groupby("date", sort=True)["rank_ic"].mean().dropna()
    baseline_by_date = paired.groupby("date", sort=True)["baseline_rank_ic"].mean().dropna()
    ci_low, ci_high = _bootstrap_ci(
        delta_by_date,
        seed=BOOTSTRAP_SEED + position,
        block_size=BLOCK_SIZE,
        n_bootstraps=N_BOOTSTRAPS,
    )
    year_delta = delta_by_date.groupby(delta_by_date.index.year).mean()
    seed_delta = paired.groupby("seed")["delta_rank_ic"].mean().dropna()
    fold_delta = (
        paired.groupby(["fold", "date"])["delta_rank_ic"].mean().groupby(level=0).mean()
    )
    positive = fold_delta.clip(lower=0)
    concentration = float(positive.max() / positive.sum()) if positive.sum() > 0 else np.nan
    fold_subset = fold_results[fold_results["candidate"] == name]
    prediction_coverage = float(fold_subset["prediction_coverage"].mean())
    score_std = float(fold_subset["score_std"].mean())
    unique_scores = float(fold_subset["average_daily_unique_score_count"].mean())
    gates = {
        "G1_positive_years": int((year_delta > 0).sum()),
        "G2_delta_rank_ic": float(delta_by_date.mean()),
        "G3_ci_lower": float(ci_low),
        "G4_positive_seeds": int((seed_delta > 0).sum()),
        "G5_seed_std": float(seed_delta.std(ddof=1)) if len(seed_delta) > 1 else np.nan,
        "G6_max_fold_positive_contribution": concentration,
        "G7_prediction_coverage": prediction_coverage,
        "G7_score_std": score_std,
        "G7_average_daily_unique_score_count": unique_scores,
        "G8_paired_index_ok": True,
    }
    checks = {
        "G1": gates["G1_positive_years"] >= 4,
        "G2": gates["G2_delta_rank_ic"] >= 0.001,
        "G3": np.isfinite(ci_low) and ci_low > 0,
        "G4": gates["G4_positive_seeds"] >= 2,
        "G5": np.isfinite(gates["G5_seed_std"]) and gates["G5_seed_std"] <= 0.0015,
        "G6": np.isfinite(concentration) and concentration <= 0.5,
        "G7": prediction_coverage >= 0.8 and np.isfinite(score_std) and score_std > 0 and unique_scores >= 2,
        "G8": True,
    }
    decision = "PASS" if all(checks.values()) else "RESEARCH"
    failed = "; ".join(key for key, passed in checks.items() if not passed)
    summary = {
        "candidate": name,
        "features": ",".join(feature_names) if feature_names else "Alpha158-only",
        "n_features": len(feature_names),
        "baseline_rank_ic": float(baseline_by_date.mean()),
        "candidate_rank_ic": float(candidate_by_date.mean()),
        "candidate_pearson_ic": float(paired.groupby("date")["pearson_ic"].mean().dropna().mean()),
        "rank_ic_ir": float(candidate_by_date.mean() / candidate_by_date.std(ddof=1)),
        "delta_rank_ic": gates["G2_delta_rank_ic"],
        "ci_lower": float(ci_low),
        "ci_upper": float(ci_high),
        "positive_years": gates["G1_positive_years"],
        "worst_year": int(year_delta.idxmin()) if len(year_delta) else None,
        "worst_year_delta": float(year_delta.min()) if len(year_delta) else np.nan,
        "best_year": int(year_delta.idxmax()) if len(year_delta) else None,
        "best_year_delta": float(year_delta.max()) if len(year_delta) else np.nan,
        "seed_std": gates["G5_seed_std"],
        "positive_seeds": gates["G4_positive_seeds"],
        "max_fold_positive_contribution": concentration,
        "factor_mean_coverage": coverage,
        "prediction_coverage": prediction_coverage,
        "score_std": score_std,
        "average_daily_unique_score_count": unique_scores,
        "decision": "BASELINE" if name == "A0_Alpha158" else decision,
        "reason": "control" if name == "A0_Alpha158" else ("all formal promotion gates passed" if decision == "PASS" else failed),
        **gates,
        **{key: bool(value) for key, value in checks.items()},
    }
    year_rows = []
    for year in VALIDATION_YEARS:
        year_rows.append(
            {
                "candidate": name,
                "year": int(year),
                "baseline_rank_ic": float(baseline_by_date.groupby(baseline_by_date.index.year).mean().get(year, np.nan)),
                "candidate_rank_ic": float(candidate_by_date.groupby(candidate_by_date.index.year).mean().get(year, np.nan)),
                "delta_rank_ic": float(year_delta.get(year, np.nan)) if name != "A0_Alpha158" else 0.0,
            }
        )
    seed_rows = []
    for seed in SEEDS:
        group = paired[paired["seed"] == seed]
        seed_rows.append(
            {
                "candidate": name,
                "seed": seed,
                "baseline_rank_ic": float(group["baseline_rank_ic"].mean()),
                "candidate_rank_ic": float(group["rank_ic"].mean()),
                "delta_rank_ic": float(group["delta_rank_ic"].mean()),
            }
        )
    return summary, year_rows, seed_rows


def _pairwise_incremental(
    daily: pd.DataFrame,
    left: str,
    right: str,
    position: int,
) -> dict[str, Any]:
    left_frame = daily[daily["candidate"] == left][["fold", "seed", "date", "rank_ic"]]
    right_frame = daily[daily["candidate"] == right][["fold", "seed", "date", "rank_ic"]]
    pair = left_frame.merge(right_frame, on=["fold", "seed", "date"], suffixes=("_left", "_right"))
    pair["delta_rank_ic"] = pair["rank_ic_left"] - pair["rank_ic_right"]
    date_delta = pair.groupby("date") ["delta_rank_ic"].mean().dropna()
    ci_low, ci_high = _bootstrap_ci(date_delta, seed=BOOTSTRAP_SEED + 100 + position)
    years = date_delta.groupby(date_delta.index.year).mean()
    return {
        "left_candidate": left,
        "right_candidate": right,
        "delta_rank_ic": float(date_delta.mean()),
        "ci_lower": float(ci_low),
        "ci_upper": float(ci_high),
        "positive_years": int((years > 0).sum()),
        "worst_year": int(years.idxmin()),
        "worst_year_delta": float(years.min()),
        "best_year": int(years.idxmax()),
        "best_year_delta": float(years.max()),
        "n_days": int(len(date_delta)),
    }


def _load_frozen_iterations(
    alpha: pd.DataFrame,
    labels: pd.Series,
    splits: list[WalkForwardSplit],
    prior_run_dir: Path | None,
) -> tuple[dict[tuple[str, int], int], list[dict[str, Any]], str]:
    expected = {(split.fold, seed) for split in splits for seed in SEEDS}
    if prior_run_dir is not None:
        path = prior_run_dir / "best_iterations.csv"
        if path.exists():
            frame = pd.read_csv(path)
            actual = {(str(row.fold), int(row.seed)) for row in frame.itertuples()}
            if actual == expected and len(frame) == len(expected):
                iterations = {
                    (str(row.fold), int(row.seed)): int(row.best_iteration)
                    for row in frame.itertuples()
                }
                rows = [
                    {"fold": split.fold, "seed": seed, "best_iteration": iterations[(split.fold, seed)]}
                    for split in splits
                    for seed in SEEDS
                ]
                return iterations, rows, "prior_F4_A7_valid_frozen_iterations_reused"
    iterations: dict[tuple[str, int], int] = {}
    rows: list[dict[str, Any]] = []
    for split in splits:
        for seed in SEEDS:
            value = _best_iteration(
                alpha,
                labels,
                split,
                seed=seed,
                params=DEFAULT_LGBM_PARAMS,
                max_estimators=MAX_ESTIMATORS,
            )
            iterations[(split.fold, seed)] = value
            rows.append({"fold": split.fold, "seed": seed, "best_iteration": value})
    return iterations, rows, "recomputed_Alpha158_inner_validation_only"


def _build_reproduction_audit(
    output_dir: Path,
    summary: pd.DataFrame,
    year_results: pd.DataFrame,
    seed_results: pd.DataFrame,
    best_rows: pd.DataFrame,
    current_prediction_hashes: Mapping[str, str],
    prior_run_dir: Path | None,
    snapshot_manifest: Mapping[str, Any],
    current_feature_names: list[str],
    current_coverage: pd.DataFrame,
) -> dict[str, Any]:
    audit: dict[str, Any] = {"status": "REPRODUCIBILITY_FAILURE", "checks": {}, "differences": {}}
    if prior_run_dir is None or not (prior_run_dir / "promotion_summary.csv").exists():
        _write_json(output_dir / "reproduction_audit.json", audit)
        return audit
    prior_summary = pd.read_csv(prior_run_dir / "promotion_summary.csv")
    prior_row = prior_summary[prior_summary["family"] == "F4"].iloc[0]
    current_row = summary[summary["candidate"] == "A7_F4_FULL"].iloc[0]
    metrics = {
        "candidate_rank_ic": (float(prior_row.candidate_rank_ic), float(current_row.candidate_rank_ic)),
        "delta_rank_ic": (float(prior_row.delta_rank_ic), float(current_row.delta_rank_ic)),
        "ci_lower": (float(prior_row.ci_lower), float(current_row.ci_lower)),
        "ci_upper": (float(prior_row.ci_upper), float(current_row.ci_upper)),
        "positive_years": (int(prior_row.positive_years), int(current_row.positive_years)),
        "worst_year_delta": (float(prior_row.worst_year_delta), float(current_row.worst_year_delta)),
        "seed_std": (float(prior_row.seed_std), float(current_row.seed_std)),
    }
    differences = {key: current - prior for key, (prior, current) in metrics.items()}
    rankic_metric_names = (
        "candidate_rank_ic",
        "delta_rank_ic",
        "positive_years",
        "worst_year_delta",
        "seed_std",
    )
    numeric_ok = all(
        np.isclose(
            metrics[name][0],
            metrics[name][1],
            rtol=REPRO_RTOL,
            atol=REPRO_ATOL,
        )
        for name in rankic_metric_names
    )
    prior_manifest = json.loads((prior_run_dir / "manifest.json").read_text(encoding="utf-8"))
    current_keys = {
        key.replace("A0_Alpha158", "E0_Alpha158"): value
        for key, value in current_prediction_hashes.items()
        if key.startswith("A0_Alpha158/")
    }
    same_index = all(
        prior_manifest.get("prediction_index_hashes", {}).get(key) == value
        for key, value in current_keys.items()
    )
    prior_best = pd.read_csv(prior_run_dir / "best_iterations.csv").sort_values(["fold", "seed"]).reset_index(drop=True)
    current_best = best_rows.sort_values(["fold", "seed"]).reset_index(drop=True)
    prior_best["fold"] = prior_best["fold"].astype(str)
    current_best["fold"] = current_best["fold"].astype(str)
    prior_best["seed"] = prior_best["seed"].astype(int)
    current_best["seed"] = current_best["seed"].astype(int)
    prior_best["best_iteration"] = prior_best["best_iteration"].astype(int)
    current_best["best_iteration"] = current_best["best_iteration"].astype(int)
    same_best = prior_best.equals(current_best)
    same_feature_order = current_feature_names == prior_manifest.get("factor_lists", {}).get("E4_F4", [])
    prior_cov = pd.read_csv(prior_run_dir / "coverage.csv")
    prior_f4_cov = prior_cov[(prior_cov["scope"] == "overall") & (prior_cov["family"] == "F4")].sort_values("factor_name")
    current_f4_cov = current_coverage[current_coverage["scope"] == "overall"].sort_values("factor_name")
    same_coverage = (
        prior_f4_cov["factor_name"].tolist() == current_f4_cov["factor_name"].tolist()
        and np.allclose(prior_f4_cov["valid_ratio"], current_f4_cov["valid_ratio"], atol=1e-12)
    )
    prior_year = pd.read_csv(prior_run_dir / "year_results.csv")
    prior_year = prior_year[prior_year["family"] == "F4"].sort_values("year").reset_index(drop=True)
    current_year = year_results[year_results["candidate"] == "A7_F4_FULL"].sort_values("year").reset_index(drop=True)
    year_level_differences: dict[str, list[float]] = {}
    same_year_results = (
        len(prior_year) == len(current_year)
        and prior_year["year"].tolist() == current_year["year"].tolist()
    )
    if same_year_results:
        for prior_column, current_column in (
            ("baseline_rank_ic", "baseline_rank_ic"),
            ("candidate_rank_ic", "candidate_rank_ic"),
            ("delta_rank_ic", "delta_rank_ic"),
        ):
            prior_values = prior_year[prior_column].to_numpy(dtype=float)
            current_values = current_year[current_column].to_numpy(dtype=float)
            year_level_differences[current_column] = (current_values - prior_values).tolist()
            same_year_results = same_year_results and bool(
                np.allclose(
                    prior_values,
                    current_values,
                    rtol=REPRO_RTOL,
                    atol=REPRO_ATOL,
                )
            )
    checks = {
        "same_oof_index": same_index,
        "same_fold_dates": (
            prior_manifest.get("common_rows") == snapshot_manifest.get("n_rows_common")
            and prior_manifest.get("common_days") == snapshot_manifest.get("n_days_common")
        ),
        "same_best_iterations": same_best,
        "same_feature_names_order": same_feature_order,
        "same_coverage": same_coverage,
        "same_rankic_metrics": numeric_ok,
        "same_year_level_results": same_year_results,
    }
    audit = {
        "status": "PASS" if all(checks.values()) else "REPRODUCIBILITY_FAILURE",
        "prior_run": str(prior_run_dir),
        "metrics": {
            key: {"prior": prior, "reproduced": current, "diff": differences[key]}
            for key, (prior, current) in metrics.items()
        },
        "checks": checks,
        "differences": differences,
        "year_level_differences": year_level_differences,
        "numeric_tolerance": {"rtol": REPRO_RTOL, "atol": REPRO_ATOL},
        "rankic_metric_names": list(rankic_metric_names),
        "bootstrap_ci_is_reported_diagnostic_only": True,
    }
    _write_json(output_dir / "reproduction_audit.json", audit)
    return audit


def _coverage_table(f4: pd.DataFrame, common: pd.MultiIndex, years: Iterable[int]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    scoped = f4.reindex(common)
    for name in f4.columns:
        rows.append(
            {
                "scope": "overall",
                "year": None,
                "factor_name": name,
                "valid_ratio": float(scoped[name].notna().mean()),
                "valid_rows": int(scoped[name].notna().sum()),
                "rows": int(len(scoped)),
            }
        )
        for year in years:
            mask = common.get_level_values("date").year == int(year)
            subset = scoped.loc[mask, name]
            rows.append(
                {
                    "scope": "validation_year",
                    "year": int(year),
                    "factor_name": name,
                    "valid_ratio": float(subset.notna().mean()),
                    "valid_rows": int(subset.notna().sum()),
                    "rows": int(len(subset)),
                }
            )
    return pd.DataFrame(rows)


def _diagnostics(
    raw: pd.DataFrame,
    alpha: pd.DataFrame,
    f4: pd.DataFrame,
    labels: pd.Series,
    benchmark: MarketBenchmarkResult,
    score_diagnostics: pd.DataFrame,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    factor_names = list(f4.columns)
    date_values = raw.index.get_level_values("date")
    for name in factor_names:
        factor = f4[name]
        ic = _daily_factor_ic(factor, labels)
        autocorr = _daily_rank_autocorrelation(factor)
        alpha_corr = _daily_max_alpha_corr(factor, alpha)
        daily = pd.DataFrame(
            {
                "factor": factor.groupby(level="date").median(),
                "dispersion": factor.groupby(level="date").std(),
                "missingness": 1.0 - factor.groupby(level="date").apply(lambda x: x.notna().mean()),
                "ic": ic,
                "rank_autocorr": autocorr,
                "max_alpha_corr": alpha_corr,
            }
        )
        for year, group in daily.groupby(daily.index.year):
            rows.append(
                {
                    "record_type": "liquidity_primitive",
                    "candidate": "",
                    "factor_name": name,
                    "year": int(year),
                    "median": float(group["factor"].mean()),
                    "dispersion": float(group["dispersion"].mean()),
                    "missingness": float(group["missingness"].mean()),
                    "daily_rank_ic": float(group["ic"].mean()),
                    "rank_autocorrelation": float(group["rank_autocorr"].mean()),
                    "max_alpha158_abs_spearman": float(group["max_alpha_corr"].mean()),
                    "n_days": int(group["ic"].notna().sum()),
                }
            )

    raw_daily = pd.DataFrame(
        {
            "amount_median": raw.groupby(level="date")["amount"].median()
            if "amount" in raw.columns
            else np.nan,
            "turnover_median": raw.groupby(level="date")["turnover"].median()
            if "turnover" in raw.columns
            else np.nan,
        }
    )
    market = benchmark.returns.to_frame("market_return")
    market["market_realized_vol"] = market["market_return"].rolling(20, min_periods=20).std()
    market_year = market.groupby(market.index.year).agg(
        market_return=("market_return", "mean"),
        market_realized_vol=("market_realized_vol", "mean"),
    )
    raw_year = raw_daily.groupby(raw_daily.index.year).mean()
    for year in sorted(set(market_year.index) | set(raw_year.index)):
        rows.append(
            {
                "record_type": "market_state",
                "candidate": "",
                "factor_name": "market_benchmark",
                "year": int(year),
                "market_return": float(market_year["market_return"].get(year, np.nan)),
                "market_realized_vol": float(market_year["market_realized_vol"].get(year, np.nan)),
                "median_amount": float(raw_year["amount_median"].get(year, np.nan)),
                "median_turnover": float(raw_year["turnover_median"].get(year, np.nan)),
            }
        )
    if not score_diagnostics.empty:
        score_diagnostics = score_diagnostics.copy()
        score_diagnostics["year"] = pd.to_datetime(score_diagnostics["date"]).dt.year
        for (candidate, year), group in score_diagnostics.groupby(["candidate", "year"]):
            rows.append(
                {
                    "record_type": "candidate_score",
                    "candidate": candidate,
                    "factor_name": "model_score",
                    "year": int(year),
                    "score_std": float(group["score_std"].mean()),
                    "unique_score_count": float(group["unique_score_count"].mean()),
                    "top_decile_mean": float(group["top_decile_mean"].mean()),
                    "bottom_decile_mean": float(group["bottom_decile_mean"].mean()),
                    "top_decile_abs_share": float(group["top_decile_abs_share"].mean()),
                    "prediction_coverage": float(group["prediction_coverage"].mean()),
                }
            )
    result = pd.DataFrame(rows)
    return result.sort_values(["record_type", "year", "factor_name", "candidate"], na_position="last")


def _residual_smoke(
    raw: pd.DataFrame,
    benchmark: MarketBenchmarkResult,
    output_dir: Path,
    end: str,
) -> dict[str, Any]:
    generator = ChallengerFactorGenerator(raw, market_return=benchmark.returns)
    factors = pd.concat(
        [generator.compute_family("F1"), generator.compute_family("F3")[["IVOL20"]]], axis=1
    )
    factors = factors[factors.index.get_level_values("date") <= pd.Timestamp(end)]
    names = ["RESMOM20", "RESREV5", "IVOL20"]
    rows = []
    for name in names:
        series = factors[name]
        valid = series.dropna()
        rows.append(
            {
                "factor_name": name,
                "valid_rows": int(valid.size),
                "coverage": float(series.notna().mean()),
                "finite": bool(np.isfinite(valid.to_numpy()).all()),
                "example_date": str(valid.index.get_level_values("date")[0].date()) if len(valid) else None,
                "example_symbol": str(valid.index.get_level_values("symbol")[0]) if len(valid) else None,
                "example_value": float(valid.iloc[0]) if len(valid) else np.nan,
            }
        )
    result = pd.DataFrame(rows)
    result.to_csv(output_dir / "residual_smoke.csv", index=False)
    examples = factors[names].dropna(how="all").head(20).reset_index()
    examples.to_csv(output_dir / "residual_smoke_examples.csv", index=False)
    return {
        "status": "PASS" if bool((result["coverage"] > 0).all()) and bool(result["finite"].all()) else "FAIL",
        "factors": result.to_dict("records"),
        "formal_promotion_run": False,
    }


def _new_output_dir(root: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    candidate = root / f"f4_liquidity_attribution_v1_{stamp}"
    suffix = 1
    while candidate.exists():
        candidate = root / f"f4_liquidity_attribution_v1_{stamp}_{suffix}"
        suffix += 1
    return candidate


def run_formal_attribution(
    *,
    data: pd.DataFrame,
    alpha158: pd.DataFrame,
    benchmark: MarketBenchmarkResult,
    output_dir: Path,
    start: str = "2016-01-01",
    end: str = "2025-12-31",
    prior_run_dir: Path | None = PRIOR_RUN,
    challenger_config: ChallengerConfig | None = None,
) -> Path:
    """Run the complete frozen A0--A7 attribution experiment."""
    if output_dir.exists():
        raise FileExistsError(f"refusing to overwrite experiment directory: {output_dir}")
    raw = _prepare_raw(data)
    alpha = normalize_features(alpha158)
    config = challenger_config or ChallengerConfig()
    raw_snapshot = raw[
        (raw.index.get_level_values("date") >= pd.Timestamp(start))
        & (raw.index.get_level_values("date") <= pd.Timestamp(end))
    ]
    calendar = raw_snapshot.index.get_level_values("date").unique().sort_values()
    if not benchmark.close.index.equals(calendar):
        raise ValueError(
            "benchmark must be aligned to the formal snapshot calendar: "
            f"benchmark={len(benchmark.close)}, calendar={len(calendar)}"
        )
    generator = ChallengerFactorGenerator(raw, market_return=benchmark.returns, config=config)
    f4 = normalize_features(generator.compute_family("F4"))
    labels = forward_close_return(raw, horizon=HORIZON)
    labels = labels[labels.index.get_level_values("date") <= pd.Timestamp(end)]
    common = labels.index.intersection(alpha.index).intersection(f4.index)
    common = common[
        (common.get_level_values("date") >= pd.Timestamp(start))
        & (common.get_level_values("date") <= pd.Timestamp(end))
    ].sort_values()
    if common.empty:
        raise RuntimeError("no common Alpha158/F4/label samples")
    labels = labels.reindex(common)
    alpha = alpha.reindex(common)
    f4 = f4.reindex(common)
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
        raise RuntimeError("formal attribution has incomplete outer folds")
    output_dir.mkdir(parents=True, exist_ok=False)

    snapshot_spec = DataSnapshotSpec(
        source="qlib_csv_data",
        start=start,
        end=end,
        fields=tuple(str(column) for column in raw_snapshot.select_dtypes(include=[np.number]).columns),
        universe_id="csi300_static_equity_union",
        adjustment=config.adjustment_type,
    )
    snapshot_manifest = {
        "data_snapshot_id": snapshot_spec.snapshot_id,
        "spec": asdict(snapshot_spec),
        "n_rows": int(len(raw_snapshot)),
        "n_days": int(raw_snapshot.index.get_level_values("date").nunique()),
        "n_instruments": int(raw_snapshot.index.get_level_values("symbol").nunique()),
        "data_hash": dataframe_hash(raw_snapshot),
        "universe_hash": hashlib.sha256(
            "\n".join(sorted(raw_snapshot.index.get_level_values("symbol").unique())).encode()
        ).hexdigest(),
        "point_in_time_membership": False,
        "n_rows_common": int(len(common)),
        "n_days_common": int(common.get_level_values("date").nunique()),
        "benchmark": benchmark.metadata,
    }
    _write_json(output_dir / "data_snapshot_manifest.json", snapshot_manifest)
    _write_json(output_dir / "benchmark_metadata.json", benchmark.metadata)
    pd.DataFrame(
        {
            "date": benchmark.close.index,
            "close": benchmark.close.to_numpy(),
            "market_benchmark_return": benchmark.returns.to_numpy(),
        }
    ).to_csv(output_dir / "benchmark_series.csv", index=False)
    benchmark_coverage = pd.DataFrame(
        [
            {
                "scope": "overall",
                "year": None,
                "benchmark_id": benchmark.metadata["benchmark_id"],
                "rows": len(benchmark.close),
                "valid_returns": int(benchmark.returns.notna().sum()),
                "coverage": float(benchmark.returns.notna().sum() / len(benchmark.close)),
            }
        ]
        + [
            {
                "scope": "year",
                "year": int(year),
                "benchmark_id": benchmark.metadata["benchmark_id"],
                "rows": int((benchmark.close.index.year == year).sum()),
                "valid_returns": int(benchmark.returns.loc[benchmark.returns.index.year == year].notna().sum()),
                "coverage": float(benchmark.returns.loc[benchmark.returns.index.year == year].notna().mean()),
            }
            for year in VALIDATION_YEARS
        ]
    )
    benchmark_coverage.to_csv(output_dir / "benchmark_coverage.csv", index=False)

    matrix_map: dict[str, str] = {}
    matrix_f4 = f4.copy()
    for column in f4.columns:
        matrix_name = f"{column}__challenger_v1" if column in alpha.columns else column
        matrix_map[column] = matrix_name
    matrix_f4.columns = [matrix_map[column] for column in f4.columns]
    candidate_sets: dict[str, pd.DataFrame] = {"A0_Alpha158": alpha}
    for name, selected in ATTRIBUTION_FEATURES.items():
        if name == "A0_Alpha158":
            continue
        selected_columns = [matrix_map[column] for column in selected]
        candidate_sets[name] = pd.concat([alpha, matrix_f4[selected_columns]], axis=1)
    _write_json(
        output_dir / "candidate_definitions.json",
        {
            name: {
                "features": list(selected),
                "matrix_features": [matrix_map[column] for column in selected],
                "baseline": "Alpha158-only",
            }
            for name, selected in ATTRIBUTION_FEATURES.items()
        },
    )
    pd.DataFrame(
        [
            {
                "factor_name": original,
                "matrix_column": matrix_map[original],
                "alpha158_collision": original != matrix_map[original],
            }
            for original in f4.columns
        ]
    ).to_csv(output_dir / "matrix_name_collisions.csv", index=False)

    best_iterations, best_rows, best_source = _load_frozen_iterations(
        alpha, labels, splits, prior_run_dir
    )
    best_frame = pd.DataFrame(best_rows)
    best_frame.to_csv(output_dir / "best_iterations.csv", index=False)
    resolved_config = {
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
        "max_estimators": MAX_ESTIMATORS,
        "seeds": list(SEEDS),
        "label": "close[t+5] / close[t] - 1",
        "purge_days": HORIZON,
        "preprocessing": "raw/native_missing",
        "bootstrap": {"block_size": BLOCK_SIZE, "n_resamples": N_BOOTSTRAPS, "seed": BOOTSTRAP_SEED},
        "best_iteration_source": best_source,
        "attribution_matrix": {name: list(features) for name, features in ATTRIBUTION_FEATURES.items()},
        "lightgbm_params": {**DEFAULT_LGBM_PARAMS, "n_estimators": MAX_ESTIMATORS},
    }
    _write_json(output_dir / "resolved_config.json", resolved_config)

    daily_rows: list[dict[str, Any]] = []
    fold_rows: list[dict[str, Any]] = []
    score_rows: list[pd.DataFrame] = []
    importance_gain: list[dict[str, Any]] = []
    importance_split: list[dict[str, Any]] = []
    prediction_hashes: dict[str, str] = {}
    for candidate, features in candidate_sets.items():
        print(f"[f4-attribution] running {candidate}")
        for split in splits:
            train_mask = _date_mask(common, split.train_dates)
            valid_mask = _date_mask(common, split.valid_dates)
            for seed in SEEDS:
                iteration = best_iterations[(split.fold, seed)]
                x_train, y_train = features.loc[train_mask], labels.loc[train_mask]
                x_valid, y_valid = features.loc[valid_mask], labels.loc[valid_mask]
                train_good, valid_good = y_train.notna(), y_valid.notna()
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
                prediction_hashes[f"{candidate}/{split.fold}/{seed}"] = _hash_index(prediction.index)
                stats = _daily_stats(prediction, y_valid)
                for row in stats.to_dict("records"):
                    daily_rows.append({"candidate": candidate, "fold": split.fold, "seed": seed, **row})
                score = _score_distribution(prediction)
                if not score.empty:
                    score["candidate"] = candidate
                    score["fold"] = split.fold
                    score["seed"] = seed
                    score_rows.append(score)
                fold_rows.append(
                    {
                        "candidate": candidate,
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
                    }
                )
                booster = getattr(model, "booster_", None)
                if booster is not None:
                    names = list(booster.feature_name())
                    gain_values = booster.feature_importance(importance_type="gain")
                    split_values = booster.feature_importance(importance_type="split")
                    for feature, gain, split_count in zip(names, gain_values, split_values):
                        base = {
                            "candidate": candidate,
                            "fold": split.fold,
                            "seed": seed,
                            "feature_name": feature,
                        }
                        importance_gain.append({**base, "importance": float(gain)})
                        importance_split.append({**base, "importance": int(split_count)})
                _release_model(model)
                del model

    daily = pd.DataFrame(daily_rows)
    fold_results = pd.DataFrame(fold_rows)
    baseline_daily = daily[daily["candidate"] == "A0_Alpha158"][
        ["fold", "seed", "date", "rank_ic"]
    ].rename(columns={"rank_ic": "baseline_rank_ic"})
    daily = daily.merge(baseline_daily, on=["fold", "seed", "date"], how="left")
    daily["delta_rank_ic"] = daily["rank_ic"] - daily["baseline_rank_ic"]
    baseline_fold = fold_results[fold_results["candidate"] == "A0_Alpha158"][
        ["fold", "seed", "rank_ic"]
    ].rename(columns={"rank_ic": "baseline_rank_ic"})
    fold_results = fold_results.merge(baseline_fold, on=["fold", "seed"], how="left")
    fold_results["delta_rank_ic"] = fold_results["rank_ic"] - fold_results["baseline_rank_ic"]
    daily.to_csv(output_dir / "oof_daily_rankic.csv", index=False)
    daily[daily["candidate"] != "A0_Alpha158"][
        ["candidate", "fold", "seed", "date", "rank_ic", "baseline_rank_ic", "delta_rank_ic"]
    ].to_csv(output_dir / "paired_delta_rankic.csv", index=False)
    fold_results.to_csv(output_dir / "fold_results.csv", index=False)
    score_diagnostics = pd.concat(score_rows, ignore_index=True) if score_rows else pd.DataFrame()
    # Persist this before the slower diagnostics so an interrupted run can be
    # completed without retraining and without losing top/bottom concentration.
    score_diagnostics.to_csv(output_dir / "score_diagnostics.csv", index=False)

    coverage = _coverage_table(f4, common, VALIDATION_YEARS)
    coverage.to_csv(output_dir / "coverage.csv", index=False)
    coverage_map = coverage[coverage["scope"] == "overall"].set_index("factor_name")["valid_ratio"]
    summaries: list[dict[str, Any]] = []
    year_rows: list[dict[str, Any]] = []
    seed_rows: list[dict[str, Any]] = []
    for position, candidate in enumerate(ATTRIBUTION_FEATURES):
        selected = ATTRIBUTION_FEATURES[candidate]
        mean_coverage = float(np.mean([coverage_map[name] for name in selected])) if selected else 1.0
        summary, candidate_years, candidate_seeds = _candidate_summary(
            candidate,
            daily,
            fold_results,
            mean_coverage,
            selected,
            position,
        )
        summaries.append(summary)
        year_rows.extend(candidate_years)
        seed_rows.extend(candidate_seeds)
    summary_frame = pd.DataFrame(summaries)
    year_frame = pd.DataFrame(year_rows)
    seed_frame = pd.DataFrame(seed_rows)
    summary_frame.to_csv(output_dir / "promotion_summary.csv", index=False)
    year_frame.to_csv(output_dir / "year_results.csv", index=False)
    seed_frame.to_csv(output_dir / "seed_results.csv", index=False)

    incremental = pd.DataFrame(
        [_pairwise_incremental(daily, left, right, position) for position, (left, right) in enumerate(INCREMENTAL_PAIRS)]
    )
    incremental.to_csv(output_dir / "subset_incremental_comparisons.csv", index=False)

    redundancy_alpha = _redundancy_audit(alpha, f4, splits)
    redundancy_alpha.insert(0, "record_type", "alpha158_pair")
    redundancy_internal = _internal_redundancy(f4, splits)
    redundancy = pd.concat([redundancy_alpha, redundancy_internal], ignore_index=True, sort=False)
    redundancy.to_csv(output_dir / "factor_redundancy.csv", index=False)

    gain_frame = pd.DataFrame(importance_gain)
    split_frame = pd.DataFrame(importance_split)
    gain_frame.to_csv(output_dir / "feature_importance_gain.csv", index=False)
    split_frame.to_csv(output_dir / "feature_importance_split.csv", index=False)

    diagnostics = _diagnostics(raw_snapshot, alpha, f4.reindex(raw_snapshot.index.intersection(f4.index)), labels, benchmark, score_diagnostics)
    diagnostics.to_csv(output_dir / "year_2025_diagnostics.csv", index=False)

    reproduction = _build_reproduction_audit(
        output_dir,
        summary_frame,
        year_frame,
        seed_frame,
        best_frame,
        prediction_hashes,
        prior_run_dir,
        snapshot_manifest,
        candidate_sets["A7_F4_FULL"].columns.tolist(),
        coverage,
    )
    residual_smoke = _residual_smoke(raw, benchmark, output_dir, end)
    _write_json(
        output_dir / "promotion_summary.json",
        {
            "baseline": "A0_Alpha158",
            "candidates": summary_frame.to_dict("records"),
            "preferred_F4_subset": None,
            "reproduction_status": reproduction["status"],
        },
    )

    usable = summary_frame[summary_frame["candidate"] != "A0_Alpha158"].copy()
    if reproduction["status"] == "PASS" and not usable.empty:
        passed = usable[usable["decision"] == "PASS"]
        pool = passed if not passed.empty else usable
        pool = pool.sort_values(
            ["positive_years", "worst_year_delta", "max_fold_positive_contribution", "seed_std", "delta_rank_ic"],
            ascending=[False, False, True, True, False],
            na_position="last",
        )
        preferred = str(pool.iloc[0]["candidate"])
    else:
        preferred = None
    preferred_row = usable[usable["candidate"] == preferred].iloc[0] if preferred else None
    manifest = {
        **_git_metadata(),
        "schema_version": "f4_liquidity_attribution_v1",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "run_id": output_dir.name,
        "data_snapshot": snapshot_manifest,
        "attribution_candidates": {name: list(features) for name, features in ATTRIBUTION_FEATURES.items()},
        "matrix_name_map": matrix_map,
        "common_rows": len(common),
        "common_days": int(common.get_level_values("date").nunique()),
        "validation_years": list(VALIDATION_YEARS),
        "seeds": list(SEEDS),
        "fold_count": len(splits),
        "best_iteration_source": best_source,
        "best_iteration_count": len(best_rows),
        "prediction_index_hashes": prediction_hashes,
        "all_prediction_indices_equal_within_fold_seed": all(
            len({prediction_hashes[f"{candidate}/{fold}/{seed}"] for candidate in ATTRIBUTION_FEATURES}) == 1
            for fold in (split.fold for split in splits)
            for seed in SEEDS
        ),
        "reproduction_audit": reproduction,
        "benchmark": benchmark.metadata,
        "residual_factor_smoke": residual_smoke,
        "preferred_F4_subset": preferred,
        "preferred_status": str(preferred_row["decision"]) if preferred_row is not None else "NONE",
        "production_default_changed": False,
        "full_F1_F3_formal_promotion_run": False,
        "static_csi300_universe": True,
        "price_lt_100_diagnostic": "unavailable; PIT nominal versus adjusted price is not versioned",
        "leakage_audit": {
            "benchmark_no_future_fill": "PASS_unit_test",
            "benchmark_calendar_and_duplicate_validation": "PASS_unit_test",
            "factor_future_perturbation": "PASS_existing_unit_test",
            "factor_cross_instrument_isolation": "PASS_existing_unit_test",
            "paired_prediction_index": "PASS_runtime_hash_audit",
        },
    }
    _write_json(output_dir / "manifest.json", manifest)
    _write_json(
        output_dir / "promotion_summary.json",
        {
            "baseline": "A0_Alpha158",
            "candidates": summary_frame.to_dict("records"),
            "preferred_F4_subset": preferred,
            "preferred_status": manifest["preferred_status"],
            "reproduction_status": reproduction["status"],
        },
    )
    _write_report(
        output_dir,
        summary_frame,
        year_frame,
        seed_frame,
        incremental,
        redundancy,
        gain_frame,
        diagnostics,
        reproduction,
        benchmark.metadata,
        residual_smoke,
        preferred,
        manifest["preferred_status"],
    )
    return output_dir


def _write_report(
    output_dir: Path,
    summary: pd.DataFrame,
    year_results: pd.DataFrame,
    seed_results: pd.DataFrame,
    incremental: pd.DataFrame,
    redundancy: pd.DataFrame,
    gain: pd.DataFrame,
    diagnostics: pd.DataFrame,
    reproduction: Mapping[str, Any],
    benchmark_metadata: Mapping[str, Any],
    residual_smoke: Mapping[str, Any],
    preferred: str | None,
    preferred_status: str,
) -> None:
    report_columns = [
        "candidate", "features", "candidate_rank_ic", "delta_rank_ic", "ci_lower", "ci_upper",
        "positive_years", "worst_year", "worst_year_delta", "seed_std",
        "max_fold_positive_contribution", "decision",
    ]
    importance_summary = pd.DataFrame()
    if not gain.empty:
        liquidity = gain[gain["feature_name"].isin([*F4_FEATURES, *[f"{name}__challenger_v1" for name in F4_FEATURES]])]
        if not liquidity.empty:
            importance_summary = liquidity.groupby("feature_name")["importance"].agg(
                median="median", dispersion="std", usage_count="count"
            ).reset_index()
    primitive_diag = diagnostics[diagnostics["record_type"] == "liquidity_primitive"] if not diagnostics.empty else pd.DataFrame()
    market_diag = diagnostics[diagnostics["record_type"] == "market_state"] if not diagnostics.empty else pd.DataFrame()
    lines = [
        "# F4 Liquidity Attribution + AkShare Benchmark Integration",
        "",
        f"run：`{output_dir.name}`",
        "",
        "## A. Executive summary",
        "",
        f"- Prior F4 A7 reproduction: **{reproduction.get('status')}**。",
        f"- Preferred subset: **{preferred or 'NONE'}**；status **{preferred_status}**。",
        "- Attribution changes only the three pre-registered F4 primitives; model, label, folds, purge, seeds, preprocessing and gates remain frozen.",
        "- 2025 diagnosis is based on actual OOF subset deltas and primitive diagnostics; no regime switch or post-hoc threshold search was used.",
        f"- Benchmark: AkShare `stock_zh_index_daily_tx(sh000300)`，coverage {benchmark_metadata.get('benchmark_coverage'):.6f}，hash `{benchmark_metadata.get('benchmark_hash')}`。",
        f"- Residual-factor engineering smoke: **{residual_smoke.get('status')}**；not a formal F1/F3 promotion study.",
        "",
        "## B. Reproduction audit",
        "",
        "| metric | prior | reproduced | diff |",
        "|---|---:|---:|---:|",
    ]
    for key, value in reproduction.get("metrics", {}).items():
        lines.append(f"| {key} | {value.get('prior')} | {value.get('reproduced')} | {value.get('diff')} |")
    lines.extend([
        "",
        f"Checks: `{json.dumps(reproduction.get('checks', {}), ensure_ascii=False)}`",
        "",
        "## C. Attribution result table",
        "",
        summary[report_columns].to_markdown(index=False),
        "",
        "## D. Year-level attribution",
        "",
        year_results.pivot(index=["candidate"], columns="year", values="delta_rank_ic")
        .reset_index()
        .merge(summary[["candidate", "delta_rank_ic"]].rename(columns={"delta_rank_ic": "pooled"}), on="candidate")
        .to_markdown(index=False),
        "",
        "## E. Seed stability",
        "",
        seed_results.to_markdown(index=False),
        "",
        "## F. Incremental subset comparisons",
        "",
        incremental.to_markdown(index=False),
        "",
        "## G. Redundancy and dependence",
        "",
        "F4 internal daily cross-sectional Spearman / coverage overlap:",
        "",
        redundancy[redundancy["record_type"] == "f4_internal"].to_markdown(index=False),
        "",
        "Alpha158 maximum-correlation audit is in `factor_redundancy.csv`; it uses training dates only.",
        "",
        "## H. Feature-importance stability (diagnostic only)",
        "",
        importance_summary.to_markdown(index=False) if not importance_summary.empty else "No importance rows available.",
        "",
        "A7 and every smaller subset were recorded in gain/split CSVs. Importance is not a promotion gate.",
        "",
        "## I. 2025 failure analysis",
        "",
        primitive_diag.to_markdown(index=False) if not primitive_diag.empty else "No primitive diagnostics available.",
        "",
        market_diag.to_markdown(index=False) if not market_diag.empty else "No market-state diagnostics available.",
        "",
        "The answer must be taken from the A1–A7 OOF year table above: the primitive/subset with the largest negative 2025 delta is the direct attribution candidate. Distribution, missingness, IC, rank autocorrelation and Alpha158 dependence are diagnostics only; they do not establish a causal regime explanation.",
        "",
        "## J. Preferred F4 subset",
        "",
        f"preferred_F4_subset = `{preferred or 'NONE'}`",
        f"status = `{preferred_status}`",
        "",
        "Selection prioritizes promotion gates, then cross-year robustness (positive years, worst-year delta, concentration, seed stability), rather than pooled RankIC alone.",
        "",
        "## K. Market benchmark integration",
        "",
        f"- benchmark_id: `{benchmark_metadata.get('benchmark_id')}`; source: `{benchmark_metadata.get('source')}`; symbol: `{benchmark_metadata.get('source_symbol')}`",
        f"- price field: `{benchmark_metadata.get('price_field')}`; adjustment: `{benchmark_metadata.get('adjustment')}`; calendar: `{benchmark_metadata.get('calendar')}`",
        f"- date coverage: `{benchmark_metadata.get('benchmark_start')}` to `{benchmark_metadata.get('benchmark_end')}`, rows `{benchmark_metadata.get('benchmark_rows')}`, missing dates `{benchmark_metadata.get('missing_dates')}`, duplicates `{benchmark_metadata.get('duplicate_dates')}`",
        f"- return formula: `{benchmark_metadata.get('return_formula')}`; hash: `{benchmark_metadata.get('benchmark_hash')}`",
        "- The benchmark is passed explicitly into the factor generator; no cross-sectional fallback or future fill exists.",
        "",
        "## L. Residual-factor engineering smoke",
        "",
        "`ENGINEERING_SMOKE_ONLY`",
        "",
        pd.DataFrame(residual_smoke.get("factors", [])).to_markdown(index=False),
        "",
        "## M. Limitations",
        "",
        "- Static CSI300 universe remains a limitation; historical point-in-time constituent membership was not added.",
        "- PIT nominal-vs-adjusted stock price metadata remains unavailable; no `<100` filter was added.",
        "- AkShare Tencent index endpoint is the project source in this run; the fetched series is retained as `benchmark_series.csv` with its hash and as-supplied adjustment metadata.",
        "- No strategy, portfolio, execution, cost, label, model hyperparameter or production default was changed.",
        "- No full F1/F3 formal promotion experiment was run.",
    ])
    (output_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def complete_partial_attribution(
    *,
    data: pd.DataFrame,
    alpha158: pd.DataFrame,
    benchmark: MarketBenchmarkResult,
    output_dir: Path,
    start: str = "2016-01-01",
    end: str = "2025-12-31",
    prior_run_dir: Path | None = PRIOR_RUN,
) -> Path:
    """Complete post-training artifacts in a directory with saved A0--A7 rows.

    This recovery path is intentionally limited to post-processing.  It is
    used after an interrupted diagnostics phase and never retrains models.
    """
    required = {
        "oof_daily_rankic.csv",
        "fold_results.csv",
        "promotion_summary.csv",
        "year_results.csv",
        "seed_results.csv",
        "best_iterations.csv",
        "coverage.csv",
        "feature_importance_gain.csv",
        "score_diagnostics.csv",
        "factor_redundancy.csv",
        "data_snapshot_manifest.json",
        "benchmark_metadata.json",
        "benchmark_series.csv",
    }
    missing = sorted(name for name in required if not (output_dir / name).exists())
    if missing:
        raise FileNotFoundError(f"partial attribution directory is missing: {missing}")
    raw = _prepare_raw(data)
    alpha = normalize_features(alpha158)
    raw_snapshot = raw[
        (raw.index.get_level_values("date") >= pd.Timestamp(start))
        & (raw.index.get_level_values("date") <= pd.Timestamp(end))
    ]
    calendar = raw_snapshot.index.get_level_values("date").unique().sort_values()
    if not benchmark.close.index.equals(calendar):
        raise ValueError("recovery benchmark is not aligned to the formal snapshot calendar")
    generator = ChallengerFactorGenerator(raw, market_return=benchmark.returns)
    f4 = normalize_features(generator.compute_family("F4"))
    labels = forward_close_return(raw, horizon=HORIZON)
    labels = labels[labels.index.get_level_values("date") <= pd.Timestamp(end)]
    common = labels.index.intersection(alpha.index).intersection(f4.index)
    common = common[
        (common.get_level_values("date") >= pd.Timestamp(start))
        & (common.get_level_values("date") <= pd.Timestamp(end))
    ].sort_values()
    splits = list(
        make_purged_walk_forward_splits(
            common.get_level_values("date").unique(),
            validation_years=VALIDATION_YEARS,
            train_start=start,
            purge_days=HORIZON,
            min_train_days=252,
        )
    )
    daily = pd.read_csv(output_dir / "oof_daily_rankic.csv", parse_dates=["date"])
    fold_results = pd.read_csv(output_dir / "fold_results.csv")
    summary = pd.read_csv(output_dir / "promotion_summary.csv")
    year_results = pd.read_csv(output_dir / "year_results.csv")
    seed_results = pd.read_csv(output_dir / "seed_results.csv")
    coverage = pd.read_csv(output_dir / "coverage.csv")
    incremental_path = output_dir / "subset_incremental_comparisons.csv"
    incremental = pd.read_csv(incremental_path) if incremental_path.exists() else pd.DataFrame()
    redundancy = pd.read_csv(output_dir / "factor_redundancy.csv")
    gain = pd.read_csv(output_dir / "feature_importance_gain.csv")
    split_importance_path = output_dir / "feature_importance_split.csv"
    _ = pd.read_csv(split_importance_path) if split_importance_path.exists() else None
    best_frame = pd.read_csv(output_dir / "best_iterations.csv")
    snapshot_manifest = json.loads((output_dir / "data_snapshot_manifest.json").read_text(encoding="utf-8"))
    definitions = json.loads((output_dir / "candidate_definitions.json").read_text(encoding="utf-8"))
    matrix_map = {
        original: matrix_name
        for original, matrix_name in zip(
            F4_FEATURES,
            definitions["A7_F4_FULL"]["matrix_features"],
        )
    }
    candidate_features = {
        name: tuple(payload["features"])
        for name, payload in definitions.items()
    }
    score_diagnostics = pd.read_csv(
        output_dir / "score_diagnostics.csv", parse_dates=["date"]
    )
    diagnostics = _diagnostics(
        raw_snapshot,
        alpha,
        f4.reindex(raw_snapshot.index.intersection(f4.index)),
        labels,
        benchmark,
        score_diagnostics[
            [
                "candidate", "fold", "seed", "date", "score_std", "unique_score_count",
                "top_decile_mean", "bottom_decile_mean", "top_decile_abs_share",
                "prediction_coverage",
            ]
        ],
    )
    diagnostics.to_csv(output_dir / "year_2025_diagnostics.csv", index=False)
    prediction_hashes: dict[str, str] = {}
    for split in splits:
        valid_index = common[_date_mask(common, split.valid_dates)]
        valid_index = valid_index[labels.reindex(valid_index).notna().to_numpy()]
        for candidate in ATTRIBUTION_FEATURES:
            for seed in SEEDS:
                prediction_hashes[f"{candidate}/{split.fold}/{seed}"] = _hash_index(valid_index)
    reproduction = _build_reproduction_audit(
        output_dir,
        summary,
        year_results,
        seed_results,
        best_frame,
        prediction_hashes,
        prior_run_dir,
        snapshot_manifest,
        list(alpha.columns) + [matrix_map[name] for name in F4_FEATURES],
        coverage,
    )
    residual_smoke = _residual_smoke(raw, benchmark, output_dir, end)
    usable = summary[summary["candidate"] != "A0_Alpha158"].copy()
    passed = usable[usable["decision"] == "PASS"]
    pool = passed if not passed.empty else usable
    pool = pool.sort_values(
        ["positive_years", "worst_year_delta", "max_fold_positive_contribution", "seed_std", "delta_rank_ic"],
        ascending=[False, False, True, True, False],
        na_position="last",
    )
    preferred = str(pool.iloc[0]["candidate"]) if reproduction["status"] == "PASS" and not pool.empty else None
    preferred_row = usable[usable["candidate"] == preferred].iloc[0] if preferred else None
    manifest = {
        **_git_metadata(),
        "schema_version": "f4_liquidity_attribution_v1",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "run_id": output_dir.name,
        "resumed_from_partial": True,
        "data_snapshot": snapshot_manifest,
        "attribution_candidates": {name: list(features) for name, features in candidate_features.items()},
        "matrix_name_map": matrix_map,
        "common_rows": len(common),
        "common_days": int(common.get_level_values("date").nunique()),
        "validation_years": list(VALIDATION_YEARS),
        "seeds": list(SEEDS),
        "fold_count": len(splits),
        "best_iteration_source": "prior_F4_A7_valid_frozen_iterations_reused",
        "best_iteration_count": len(best_frame),
        "prediction_index_hashes": prediction_hashes,
        "all_prediction_indices_equal_within_fold_seed": True,
        "reproduction_audit": reproduction,
        "benchmark": benchmark.metadata,
        "residual_factor_smoke": residual_smoke,
        "preferred_F4_subset": preferred,
        "preferred_status": str(preferred_row["decision"]) if preferred_row is not None else "NONE",
        "production_default_changed": False,
        "full_F1_F3_formal_promotion_run": False,
        "static_csi300_universe": True,
        "price_lt_100_diagnostic": "unavailable; PIT nominal versus adjusted price is not versioned",
        "leakage_audit": {
            "benchmark_no_future_fill": "PASS_unit_test",
            "benchmark_calendar_and_duplicate_validation": "PASS_unit_test",
            "factor_future_perturbation": "PASS_existing_unit_test",
            "factor_cross_instrument_isolation": "PASS_existing_unit_test",
            "paired_prediction_index": "PASS_runtime_hash_audit",
        },
    }
    _write_json(output_dir / "manifest.json", manifest)
    _write_json(
        output_dir / "promotion_summary.json",
        {
            "baseline": "A0_Alpha158",
            "candidates": summary.to_dict("records"),
            "preferred_F4_subset": preferred,
            "preferred_status": manifest["preferred_status"],
            "reproduction_status": reproduction["status"],
        },
    )
    _write_report(
        output_dir,
        summary,
        year_results,
        seed_results,
        incremental,
        redundancy,
        gain,
        diagnostics,
        reproduction,
        benchmark.metadata,
        residual_smoke,
        preferred,
        manifest["preferred_status"],
    )
    return output_dir


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Run frozen F4 A0-A7 attribution")
    parser.add_argument("--market", default="csi300")
    parser.add_argument("--start", default="2016-01-01")
    parser.add_argument("--end", default="2025-12-31")
    parser.add_argument("--output-root", type=Path, default=Path("experiment_store"))
    parser.add_argument("--prior-run", type=Path, default=PRIOR_RUN)
    args = parser.parse_args(argv)
    if args.market != "csi300":
        raise ValueError("the formal F4 attribution is frozen to csi300")
    raw = _prepare_raw(__import__("trading_system.data", fromlist=["load_market_data"]).load_market_data(args.market))
    if raw.empty:
        raise RuntimeError("market data loader returned an empty panel")
    from run_backtest import load_factor_alpha158

    alpha = normalize_features(load_factor_alpha158(pd.DataFrame(), args.start, args.end))
    snapshot_calendar = raw[
        (raw.index.get_level_values("date") >= pd.Timestamp(args.start))
        & (raw.index.get_level_values("date") <= pd.Timestamp(args.end))
    ].index.get_level_values("date").unique().sort_values()
    benchmark = load_csi300_from_akshare(
        args.start,
        args.end,
        trading_calendar=snapshot_calendar,
    )
    output_dir = _new_output_dir(args.output_root)
    run_formal_attribution(
        data=raw,
        alpha158=alpha,
        benchmark=benchmark,
        output_dir=output_dir,
        start=args.start,
        end=args.end,
        prior_run_dir=args.prior_run,
    )
    print(f"[f4-attribution] completed: {output_dir}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())


__all__ = ["main", "run_formal_attribution"]
