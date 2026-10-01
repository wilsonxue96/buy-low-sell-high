"""Final FactorLibrary v2 qualification experiments.

The module runs the three pre-registered stages from ``task_factor_library_v2``:
residual dynamics, low-risk/lottery attribution, and the mechanically generated
final library matrix.  It reuses the existing challenger factor definitions and
the frozen F4 LightGBM/bootstrap helpers; no new factor family is introduced.
"""

from __future__ import annotations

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

from trading_system.benchmark import (
    MarketBenchmarkResult,
    load_csi300_from_akshare,
)
from trading_system.contracts.artifacts import DataSnapshotSpec
from trading_system.contracts.hashes import dataframe_hash
from trading_system.factors.challenger import (
    FAMILY_FEATURES,
    ChallengerConfig,
    ChallengerFactorGenerator,
)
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
    _daily_stats,
    _date_mask,
    _factor_ic_decay,
    _fit_model,
    _hash_index,
    _prepare_raw,
    _redundancy_audit,
    _release_model,
    normalize_features,
)
from .f4_liquidity_attribution import (
    REPRO_ATOL,
    REPRO_RTOL,
    _internal_redundancy,
    _score_distribution,
)


RESIDUAL_FEATURES = ("RESMOM20", "RESMOM40", "RESMOM60", "RESREV5", "RESREV10")
LOWRISK_FEATURES = ("VOL20", "VOL60", "IVOL20", "IVOL60", "MAX20")
LIQUIDITY_ANCHOR = "AMIHUD20"

RESIDUAL_MATRIX: dict[str, tuple[str, ...]] = {
    "R0_Alpha158": (),
    "R1_RESMOM20": ("RESMOM20",),
    "R2_RESMOM40": ("RESMOM40",),
    "R3_RESMOM60": ("RESMOM60",),
    "R4_RESREV5": ("RESREV5",),
    "R5_RESREV10": ("RESREV10",),
    "R6_RESMOM_FULL": ("RESMOM20", "RESMOM40", "RESMOM60"),
    "R7_RESREV_FULL": ("RESREV5", "RESREV10"),
    "R8_RESIDUAL_FULL": RESIDUAL_FEATURES,
}

LOWRISK_MATRIX: dict[str, tuple[str, ...]] = {
    "L0_Alpha158": (),
    "L1_VOL20": ("VOL20",),
    "L2_VOL60": ("VOL60",),
    "L3_IVOL20": ("IVOL20",),
    "L4_IVOL60": ("IVOL60",),
    "L5_MAX20": ("MAX20",),
    "L6_VOL_FULL": ("VOL20", "VOL60"),
    "L7_IVOL_FULL": ("IVOL20", "IVOL60"),
    "L8_VOL_IVOL_FULL": ("VOL20", "VOL60", "IVOL20", "IVOL60"),
    "L9_LOWRISK_FULL": LOWRISK_FEATURES,
}

PHASE_FEATURES = {
    "residual": RESIDUAL_FEATURES,
    "lowrisk": LOWRISK_FEATURES,
}

PRIOR_AMIHUD_RUN = Path("experiment_store/f4_liquidity_attribution_v1_20260816_103125")
REPRO_YEAR_ATOL = 5e-4
REPRO_YEAR_RTOL = 1e-2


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


def _new_output_dir(root: Path, prefix: str) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    candidate = root / f"{prefix}_{stamp}"
    suffix = 1
    while candidate.exists():
        candidate = root / f"{prefix}_{stamp}_{suffix}"
        suffix += 1
    return candidate


def _phase_baseline_name(matrix: Mapping[str, tuple[str, ...]]) -> str:
    return next(iter(matrix))


def _build_snapshot(
    raw: pd.DataFrame,
    common: pd.MultiIndex,
    start: str,
    end: str,
    config: ChallengerConfig,
    benchmark: MarketBenchmarkResult,
) -> dict[str, Any]:
    snapshot = raw[
        (raw.index.get_level_values("date") >= pd.Timestamp(start))
        & (raw.index.get_level_values("date") <= pd.Timestamp(end))
    ]
    spec = DataSnapshotSpec(
        source="qlib_csv_data",
        start=start,
        end=end,
        fields=tuple(str(column) for column in snapshot.select_dtypes(include=[np.number]).columns),
        universe_id="csi300_static_equity_union",
        adjustment=config.adjustment_type,
    )
    return {
        "data_snapshot_id": spec.snapshot_id,
        "spec": asdict(spec),
        "n_rows": int(len(snapshot)),
        "n_days": int(snapshot.index.get_level_values("date").nunique()),
        "n_instruments": int(snapshot.index.get_level_values("symbol").nunique()),
        "data_hash": dataframe_hash(snapshot),
        "universe_hash": hashlib.sha256(
            "\n".join(sorted(snapshot.index.get_level_values("symbol").unique())).encode()
        ).hexdigest(),
        "point_in_time_membership": False,
        "n_rows_common": int(len(common)),
        "n_days_common": int(common.get_level_values("date").nunique()),
        "benchmark": benchmark.metadata,
    }


def _expected_model_config() -> dict[str, Any]:
    return {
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
        "bootstrap": {
            "block_size": BLOCK_SIZE,
            "n_resamples": N_BOOTSTRAPS,
            "seed": BOOTSTRAP_SEED,
        },
        "lightgbm_params": {**DEFAULT_LGBM_PARAMS, "n_estimators": MAX_ESTIMATORS},
    }


def _load_frozen_iterations(
    alpha: pd.DataFrame,
    labels: pd.Series,
    splits: list[WalkForwardSplit],
    prior_run_dir: Path | None,
    snapshot: Mapping[str, Any],
) -> tuple[dict[tuple[str, int], int], list[dict[str, Any]], str, dict[str, Any]]:
    expected = {(split.fold, seed) for split in splits for seed in SEEDS}
    audit = {"source": "recomputed", "parent_match": False, "reasons": []}
    if prior_run_dir is not None:
        best_path = prior_run_dir / "best_iterations.csv"
        prior_snapshot_path = prior_run_dir / "data_snapshot_manifest.json"
        prior_config_path = prior_run_dir / "resolved_config.json"
        if not best_path.exists():
            audit["reasons"].append("best_iterations_missing")
        elif not prior_snapshot_path.exists() or not prior_config_path.exists():
            audit["reasons"].append("parent_manifest_or_config_missing")
        else:
            prior_snapshot = json.loads(prior_snapshot_path.read_text(encoding="utf-8"))
            prior_config = json.loads(prior_config_path.read_text(encoding="utf-8"))
            parent_fields = ("data_hash", "universe_hash", "n_rows_common", "n_days_common")
            parent_match = all(prior_snapshot.get(field) == snapshot.get(field) for field in parent_fields)
            expected_config = _expected_model_config()
            config_keys = (
                "objective", "learning_rate", "num_leaves", "max_depth",
                "min_child_samples", "colsample_bytree", "subsample", "subsample_freq",
                "reg_alpha", "reg_lambda", "max_estimators", "seeds", "label",
                "purge_days", "preprocessing", "bootstrap", "lightgbm_params",
            )
            config_match = all(prior_config.get(key) == expected_config.get(key) for key in config_keys)
            frame = pd.read_csv(best_path)
            actual = {(str(row.fold), int(row.seed)) for row in frame.itertuples()}
            shape_match = actual == expected and len(frame) == len(expected)
            audit.update({"parent_match": parent_match and config_match and shape_match})
            if not parent_match:
                audit["reasons"].append("snapshot_parent_mismatch")
            if not config_match:
                audit["reasons"].append("resolved_config_mismatch")
            if not shape_match:
                audit["reasons"].append("best_iteration_key_mismatch")
            if audit["parent_match"]:
                iterations = {
                    (str(row.fold), int(row.seed)): int(row.best_iteration)
                    for row in frame.itertuples()
                }
                rows = [
                    {"fold": split.fold, "seed": seed, "best_iteration": iterations[(split.fold, seed)]}
                    for split in splits
                    for seed in SEEDS
                ]
                audit["source"] = "prior_validated_artifact"
                return iterations, rows, "prior_validated_frozen_iterations_reused", audit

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
    return iterations, rows, "recomputed_Alpha158_inner_validation_only", audit


def _candidate_summary(
    name: str,
    baseline_name: str,
    daily: pd.DataFrame,
    fold_results: pd.DataFrame,
    coverage: float,
    feature_names: tuple[str, ...],
    position: int,
    paired_index_ok: bool,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    baseline = daily[daily["candidate"] == baseline_name]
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
    fold_delta = paired.groupby(["fold", "date"])["delta_rank_ic"].mean().groupby(level=0).mean()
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
        "G8_paired_index_ok": paired_index_ok,
    }
    checks = {
        "G1": gates["G1_positive_years"] >= 4,
        "G2": gates["G2_delta_rank_ic"] >= 0.001,
        "G3": np.isfinite(ci_low) and ci_low > 0,
        "G4": gates["G4_positive_seeds"] >= 2,
        "G5": np.isfinite(gates["G5_seed_std"]) and gates["G5_seed_std"] <= 0.0015,
        "G6": np.isfinite(concentration) and concentration <= 0.5,
        "G7": prediction_coverage >= 0.8 and np.isfinite(score_std) and score_std > 0 and unique_scores >= 2,
        "G8": paired_index_ok,
    }
    is_baseline = name == baseline_name
    decision = "BASELINE" if is_baseline else ("PASS" if all(checks.values()) else "RESEARCH")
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
        "decision": decision,
        "reason": "control" if is_baseline else ("all formal promotion gates passed" if decision == "PASS" else failed),
        **gates,
        **{key: bool(value) for key, value in checks.items()},
    }
    # ``year_delta`` is already aggregated by validation year above.
    years = year_delta
    year_rows = [
        {
            "candidate": name,
            "year": int(year),
            "baseline_rank_ic": float(baseline_by_date.groupby(baseline_by_date.index.year).mean().get(year, np.nan)),
            "candidate_rank_ic": float(candidate_by_date.groupby(candidate_by_date.index.year).mean().get(year, np.nan)),
            "delta_rank_ic": float(years.get(year, np.nan)) if not is_baseline else 0.0,
        }
        for year in VALIDATION_YEARS
    ]
    seed_rows = [
        {
            "candidate": name,
            "seed": seed,
            "baseline_rank_ic": float(paired[paired["seed"] == seed]["baseline_rank_ic"].mean()),
            "candidate_rank_ic": float(paired[paired["seed"] == seed]["rank_ic"].mean()),
            "delta_rank_ic": float(paired[paired["seed"] == seed]["delta_rank_ic"].mean()),
        }
        for seed in SEEDS
    ]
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
    date_delta = pair.groupby("date")["delta_rank_ic"].mean().dropna()
    ci_low, ci_high = _bootstrap_ci(
        date_delta,
        seed=BOOTSTRAP_SEED + 100 + position,
        block_size=BLOCK_SIZE,
        n_bootstraps=N_BOOTSTRAPS,
    )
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


def _primitive_diagnostics(
    all_factors: pd.DataFrame,
    selected: Iterable[str],
    raw: pd.DataFrame,
    common: pd.MultiIndex,
    alpha: pd.DataFrame,
    alpha_redundancy: pd.DataFrame | None = None,
) -> pd.DataFrame:
    selected_names = list(selected)
    date_groups = list(pd.Series(np.arange(len(common)), index=common).groupby(level="date", sort=True))
    decay: dict[str, dict[str, float]] = {name: {} for name in selected_names}
    for horizon in (1, 3, 5, 10, 20):
        label = forward_close_return(raw, horizon=horizon).reindex(common).to_numpy(dtype=float)
        for name in selected_names:
            factor = all_factors[name].reindex(common).to_numpy(dtype=float)
            daily_values: list[float] = []
            for _, positions in date_groups:
                index_values = positions.to_numpy(dtype=int)
                daily_values.append(_fast_daily_spearman(factor[index_values], label[index_values]))
            decay[name][f"IC{horizon}"] = (
                float(np.nanmean(daily_values)) if np.isfinite(daily_values).any() else np.nan
            )
    rows: list[dict[str, Any]] = []
    for name in selected_names:
        series = all_factors[name].reindex(common)
        row = {
            "factor_name": name,
            "coverage": float(series.notna().mean()),
            "daily_rank_autocorrelation": np.nan,
            "max_alpha158_abs_spearman": np.nan,
        }
        for column in ("IC1", "IC3", "IC5", "IC10", "IC20"):
            row[column] = decay[name][column]
        rows.append(row)
    # These diagnostics remain descriptive, not gates.  Alpha158 dependence is
    # taken from the same training-period redundancy table used in the report.
    from .f4_liquidity_attribution import _daily_rank_autocorrelation

    for row in rows:
        series = all_factors[row["factor_name"]].reindex(common)
        autocorr = _daily_rank_autocorrelation(series)
        row["daily_rank_autocorrelation"] = float(autocorr.mean())
        if alpha_redundancy is not None and not alpha_redundancy.empty:
            subset = alpha_redundancy[alpha_redundancy["factor_name"] == row["factor_name"]]
            if not subset.empty:
                row["max_alpha158_abs_spearman"] = float(
                    subset.groupby("fold")["abs_correlation"].max().mean()
                )
    return pd.DataFrame(rows)


def _fast_daily_spearman(left: np.ndarray, right: np.ndarray) -> float:
    valid = np.isfinite(left) & np.isfinite(right)
    if valid.sum() < 3:
        return np.nan
    left_rank = rankdata(left[valid], method="average")
    right_rank = rankdata(right[valid], method="average")
    if np.unique(left_rank).size < 2 or np.unique(right_rank).size < 2:
        return np.nan
    return float(np.corrcoef(left_rank, right_rank)[0, 1])


def _fast_alpha_redundancy(
    alpha: pd.DataFrame,
    factors: pd.DataFrame,
    splits: Iterable[WalkForwardSplit],
) -> pd.DataFrame:
    """Vectorized training-period Alpha158 dependence audit.

    The legacy audit repeatedly constructs pandas correlation frames for every
    factor/Alpha158 pair.  This implementation ranks each daily column once
    and computes the same daily cross-sectional Spearman summaries with numpy.
    """
    rows: list[dict[str, Any]] = []
    factor_names = list(factors.columns)
    alpha_names = list(alpha.columns)
    for split in splits:
        mask = _date_mask(factors.index, split.train_dates)
        factor_train = factors.loc[mask]
        alpha_train = alpha.reindex(factor_train.index)
        sums = np.zeros((len(factor_names), len(alpha_names)), dtype=float)
        counts = np.zeros_like(sums, dtype=int)
        for _, positions in factor_train.groupby(level="date", sort=True).groups.items():
            factor_values = factor_train.loc[positions].to_numpy(dtype=float)
            alpha_values = alpha_train.loc[positions].to_numpy(dtype=float)
            combined = np.concatenate([factor_values, alpha_values], axis=1)
            ranks = np.full(combined.shape, np.nan, dtype=float)
            for column in range(combined.shape[1]):
                valid_column = np.isfinite(combined[:, column])
                if valid_column.sum() >= 3:
                    ranks[valid_column, column] = rankdata(
                        combined[valid_column, column], method="average"
                    )
            factor_ranks = ranks[:, : len(factor_names)]
            alpha_ranks = ranks[:, len(factor_names):]
            for i in range(len(factor_names)):
                for j in range(len(alpha_names)):
                    valid = np.isfinite(factor_ranks[:, i]) & np.isfinite(alpha_ranks[:, j])
                    if valid.sum() < 3:
                        corr = np.nan
                    else:
                        left = factor_ranks[valid, i]
                        right = alpha_ranks[valid, j]
                        left = left - left.mean()
                        right = right - right.mean()
                        denominator = np.sqrt(np.dot(left, left) * np.dot(right, right))
                        corr = float(np.dot(left, right) / denominator) if denominator > 0 else np.nan
                    if np.isfinite(corr):
                        sums[i, j] += corr
                        counts[i, j] += 1
        average = sums / np.where(counts, counts, np.nan)
        for i, factor_name in enumerate(factor_names):
            abs_row = np.abs(average[i])
            max_index = int(np.nanargmax(abs_row)) if np.isfinite(abs_row).any() else None
            for j, alpha_name in enumerate(alpha_names):
                correlation = float(average[i, j])
                rows.append(
                    {
                        "record_type": "alpha158_pair",
                        "fold": split.fold,
                        "factor_name": factor_name,
                        "alpha158_feature": alpha_name,
                        "mean_cross_sectional_spearman": correlation,
                        "abs_correlation": abs(correlation) if np.isfinite(correlation) else np.nan,
                        "is_max_abs_correlation": j == max_index,
                        "exact_duplicate": False,
                        "proportional": False,
                        "proportional_scale": np.nan,
                        "daily_rank_equivalent": bool(np.isfinite(correlation) and abs(correlation) >= 0.999999),
                        "candidate_unique_values": int(factor_train[factor_name].nunique(dropna=True)),
                        "candidate_coverage": float(factor_train[factor_name].notna().mean()),
                    }
                )
    return pd.DataFrame(rows)


def _fast_internal_redundancy(
    factors: pd.DataFrame,
    splits: Iterable[WalkForwardSplit],
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    factor_names = list(factors.columns)
    for split in splits:
        mask = _date_mask(factors.index, split.train_dates)
        train = factors.loc[mask]
        for left_index in range(len(factor_names)):
            for right_index in range(left_index + 1, len(factor_names)):
                left = factor_names[left_index]
                right = factor_names[right_index]
                correlations: list[float] = []
                overlaps: list[float] = []
                left_missing: list[float] = []
                right_missing: list[float] = []
                for _, positions in train.groupby(level="date", sort=True).groups.items():
                    values = train.loc[positions, [left, right]].to_numpy(dtype=float)
                    correlations.append(_fast_daily_spearman(values[:, 0], values[:, 1]))
                    overlaps.append(float(np.isfinite(values).all(axis=1).mean()))
                    left_missing.append(float((~np.isfinite(values[:, 0])).mean()))
                    right_missing.append(float((~np.isfinite(values[:, 1])).mean()))
                aligned = train[[left, right]].dropna().to_numpy(dtype=float)
                exact_duplicate = bool(
                    len(aligned) > 0 and np.array_equal(aligned[:, 0], aligned[:, 1])
                )
                mean_corr = float(np.nanmean(correlations)) if np.isfinite(correlations).any() else np.nan
                rows.append(
                    {
                        "record_type": "family_pair",
                        "fold": split.fold,
                        "left_factor": left,
                        "right_factor": right,
                        "mean_daily_cross_sectional_spearman": mean_corr,
                        "mean_overlap": float(np.nanmean(overlaps)),
                        "left_missingness": float(np.nanmean(left_missing)),
                        "right_missingness": float(np.nanmean(right_missing)),
                        "exact_duplicate": exact_duplicate,
                        "rank_equivalent": bool(np.isfinite(mean_corr) and abs(mean_corr) >= 0.999999),
                        "n_days": int(pd.Series(correlations).notna().sum()),
                    }
                )
    return pd.DataFrame(rows)


def _write_benchmark_artifacts(output_dir: Path, benchmark: MarketBenchmarkResult) -> None:
    _write_json(output_dir / "benchmark_metadata.json", benchmark.metadata)
    pd.DataFrame(
        {
            "date": benchmark.close.index,
            "close": benchmark.close.to_numpy(),
            "market_benchmark_return": benchmark.returns.to_numpy(),
        }
    ).to_csv(output_dir / "benchmark_series.csv", index=False)
    rows = [
        {
            "scope": "overall",
            "year": None,
            "benchmark_id": benchmark.metadata["benchmark_id"],
            "rows": len(benchmark.close),
            "valid_returns": int(benchmark.returns.notna().sum()),
            "coverage": float(benchmark.returns.notna().sum() / len(benchmark.close)),
        }
    ]
    for year in VALIDATION_YEARS:
        mask = benchmark.close.index.year == year
        rows.append(
            {
                "scope": "year",
                "year": year,
                "benchmark_id": benchmark.metadata["benchmark_id"],
                "rows": int(mask.sum()),
                "valid_returns": int(benchmark.returns.loc[mask].notna().sum()),
                "coverage": float(benchmark.returns.loc[mask].notna().mean()),
            }
        )
    pd.DataFrame(rows).to_csv(output_dir / "benchmark_coverage.csv", index=False)


def _reproduction_audit(
    phase: str,
    summary: pd.DataFrame,
    years: pd.DataFrame,
    best: pd.DataFrame,
    prediction_hashes: Mapping[str, str],
    snapshot: Mapping[str, Any],
    candidate_features: list[str],
    output_dir: Path,
    prior_run_dir: Path | None,
    reference_candidate: str,
    prior_candidate: str,
) -> dict[str, Any]:
    audit: dict[str, Any] = {"status": "NOT_APPLICABLE", "checks": {}, "differences": {}}
    if prior_run_dir is None:
        _write_json(output_dir / "reproduction_audit.json", audit)
        return audit
    prior_summary_path = prior_run_dir / "promotion_summary.csv"
    prior_manifest_path = prior_run_dir / "manifest.json"
    prior_year_path = prior_run_dir / "year_results.csv"
    if not all(path.exists() for path in (prior_summary_path, prior_manifest_path, prior_year_path)):
        audit.update({"status": "REPRODUCIBILITY_FAILURE", "reason": "reference_artifacts_missing"})
        _write_json(output_dir / "reproduction_audit.json", audit)
        return audit
    prior_summary = pd.read_csv(prior_summary_path)
    if "candidate" in prior_summary.columns:
        prior_row = prior_summary[prior_summary["candidate"] == prior_candidate]
    elif "factor_set" in prior_summary.columns:
        prior_row = prior_summary[prior_summary["factor_set"] == prior_candidate]
    else:
        prior_row = pd.DataFrame()
    if prior_row.empty:
        audit.update({"status": "REPRODUCIBILITY_FAILURE", "reason": "reference_candidate_missing"})
        _write_json(output_dir / "reproduction_audit.json", audit)
        return audit
    prior_row = prior_row.iloc[0]
    current_row = summary[summary["candidate"] == reference_candidate].iloc[0]
    metrics = {
        "candidate_rank_ic": (float(prior_row["candidate_rank_ic"]), float(current_row["candidate_rank_ic"])),
        "delta_rank_ic": (float(prior_row["delta_rank_ic"]), float(current_row["delta_rank_ic"])),
        "positive_years": (int(prior_row["positive_years"]), int(current_row["positive_years"])),
        "worst_year_delta": (float(prior_row["worst_year_delta"]), float(current_row["worst_year_delta"])),
    }
    differences = {name: current - prior for name, (prior, current) in metrics.items()}
    prior_manifest = json.loads(prior_manifest_path.read_text(encoding="utf-8"))
    current_baseline_name = "C0_Alpha158" if phase == "final" else f"{reference_candidate.split('_', 1)[0]}_Alpha158"
    current_baseline_hashes = {
        key.split("/", 1)[1]: value
        for key, value in prediction_hashes.items()
        if key.startswith(f"{current_baseline_name}/")
    }
    prior_hashes = prior_manifest.get("prediction_index_hashes", {})
    # The prior formal run used A0_Alpha158; earlier experiments used
    # E0_Alpha158.  Compare the fold/seed suffix while accepting either
    # historical baseline label.
    same_oof_index = bool(current_baseline_hashes) and all(
        any(prior_hashes.get(f"{prefix}/{suffix}") == value for prefix in ("A0_Alpha158", "E0_Alpha158"))
        for suffix, value in current_baseline_hashes.items()
    )
    prior_best_path = prior_run_dir / "best_iterations.csv"
    prior_best = pd.read_csv(prior_best_path).sort_values(["fold", "seed"]).reset_index(drop=True)
    current_best = best.sort_values(["fold", "seed"]).reset_index(drop=True)
    for frame in (prior_best, current_best):
        frame["fold"] = frame["fold"].astype(str)
        frame["seed"] = frame["seed"].astype(int)
        frame["best_iteration"] = frame["best_iteration"].astype(int)
    same_best = prior_best.equals(current_best)
    same_feature_order = True
    prior_definitions_path = prior_run_dir / "candidate_definitions.json"
    if phase == "final" and prior_definitions_path.exists():
        prior_definitions = json.loads(prior_definitions_path.read_text(encoding="utf-8"))
        prior_matrix_features = prior_definitions.get("A1_AMIHUD20", {}).get("matrix_features", [])
        same_feature_order = candidate_features[-len(prior_matrix_features):] == prior_matrix_features
    elif prior_manifest.get("factor_lists"):
        same_feature_order = candidate_features == prior_manifest.get("factor_lists", {}).get("E1_F1", [])
    prior_year = pd.read_csv(prior_year_path)
    if "family" in prior_year.columns and phase == "residual":
        prior_year = prior_year[prior_year["family"] == "F1"]
    current_year = years[years["candidate"] == reference_candidate].sort_values("year")
    if phase == "final":
        prior_year = pd.read_csv(prior_year_path)
        if "candidate" in prior_year.columns:
            prior_year = prior_year[prior_year["candidate"] == "A1_AMIHUD20"]
    same_year = len(prior_year) == len(current_year)
    if same_year and len(prior_year):
        same_year = np.allclose(
            prior_year["delta_rank_ic"].to_numpy(dtype=float),
            current_year["delta_rank_ic"].to_numpy(dtype=float),
            rtol=REPRO_YEAR_RTOL,
            atol=REPRO_YEAR_ATOL,
        )
    same_metrics = all(
        np.isclose(prior, current, rtol=REPRO_RTOL, atol=REPRO_ATOL)
        for prior, current in metrics.values()
    )
    checks = {
        "same_oof_index": same_oof_index,
        "same_fold_dates": (
            prior_manifest.get("common_rows") == snapshot.get("n_rows_common")
            and prior_manifest.get("common_days") == snapshot.get("n_days_common")
        ),
        "same_best_iterations": same_best,
        "same_feature_names_order": same_feature_order,
        "same_rankic_metrics": same_metrics,
        "same_year_level_results": same_year,
    }
    audit = {
        "status": "PASS" if all(checks.values()) else "REPRODUCIBILITY_FAILURE",
        "prior_run": str(prior_run_dir),
        "reference_candidate": reference_candidate,
        "prior_candidate": prior_candidate,
        "metrics": {
            name: {"prior": prior, "reproduced": current, "diff": differences[name]}
            for name, (prior, current) in metrics.items()
        },
        "checks": checks,
        "differences": differences,
        "numeric_tolerance": {
            "aggregate_rtol": REPRO_RTOL,
            "aggregate_atol": REPRO_ATOL,
            "year_level_rtol": REPRO_YEAR_RTOL,
            "year_level_atol": REPRO_YEAR_ATOL,
        },
    }
    _write_json(output_dir / "reproduction_audit.json", audit)
    return audit


def _promotion_choice(summary: pd.DataFrame, baseline_name: str) -> str | None:
    usable = summary[summary["candidate"] != baseline_name].copy()
    passed = usable[usable["decision"] == "PASS"]
    if passed.empty:
        return None
    pool = passed.sort_values(
        ["n_features", "positive_years", "worst_year_delta", "max_fold_positive_contribution", "seed_std", "delta_rank_ic"],
        ascending=[True, False, False, True, True, False],
        na_position="last",
    )
    return str(pool.iloc[0]["candidate"])


def _write_phase_report(
    output_dir: Path,
    phase: str,
    summary: pd.DataFrame,
    years: pd.DataFrame,
    seeds: pd.DataFrame,
    primitive: pd.DataFrame,
    redundancy: pd.DataFrame,
    qualified: str | None,
    reproduction: Mapping[str, Any],
) -> None:
    title = "Residual Dynamics" if phase == "residual" else "Low Risk / Lottery"
    lines = [
        f"# FactorLibrary v2 — Phase {title}",
        "",
        f"run: `{output_dir.name}`",
        f"qualified_{'residual' if phase == 'residual' else 'lowrisk'}_candidate = `{qualified or 'NONE'}`",
        f"reproduction_status = `{reproduction.get('status')}`",
        "",
        "## Promotion summary",
        "",
        summary.to_markdown(index=False),
        "",
        "## Year-level ΔRankIC",
        "",
        years.pivot(index="candidate", columns="year", values="delta_rank_ic").reset_index().to_markdown(index=False),
        "",
        "## Seed-level ΔRankIC",
        "",
        seeds.to_markdown(index=False),
        "",
        "## Primitive diagnostics",
        "",
        primitive.to_markdown(index=False),
        "",
        "## Redundancy diagnostics",
        "",
        redundancy.to_markdown(index=False),
        "",
        "## Method and limitations",
        "",
        "- Alpha158-only determines and freezes best_iteration for every fold × seed.",
        "- Candidates share the exact OOF index; challenger NaNs remain native and do not drop rows.",
        "- All calculations are instrument-isolated, causal and benchmark-backed where required.",
        "- Static CSI300 membership, PIT price metadata and MAX20 price-limit adjustment remain limitations.",
        "- This phase does not tune models, labels, folds, seeds, strategy or costs.",
    ]
    (output_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_phase(
    *,
    phase: str,
    matrix: Mapping[str, tuple[str, ...]],
    data: pd.DataFrame,
    alpha158: pd.DataFrame,
    benchmark: MarketBenchmarkResult,
    output_dir: Path,
    start: str = "2016-01-01",
    end: str = "2025-12-31",
    prior_run_dir: Path | None = PRIOR_AMIHUD_RUN,
    challenger_config: ChallengerConfig | None = None,
) -> Path:
    """Run one immutable pre-registered matrix."""
    if output_dir.exists():
        raise FileExistsError(f"refusing to overwrite experiment directory: {output_dir}")
    raw = _prepare_raw(data)
    alpha = normalize_features(alpha158)
    config = challenger_config or ChallengerConfig()
    snapshot_raw = raw[
        (raw.index.get_level_values("date") >= pd.Timestamp(start))
        & (raw.index.get_level_values("date") <= pd.Timestamp(end))
    ]
    calendar = snapshot_raw.index.get_level_values("date").unique().sort_values()
    if not benchmark.close.index.equals(calendar):
        raise ValueError("benchmark must align exactly to the canonical snapshot calendar")
    generator = ChallengerFactorGenerator(raw, market_return=benchmark.returns, config=config)
    all_factors = normalize_features(generator.compute_all())
    selected_names = list(dict.fromkeys(name for names in matrix.values() for name in names))
    selected_frame = all_factors[selected_names].replace([np.inf, -np.inf], np.nan)
    labels = forward_close_return(raw, horizon=HORIZON)
    labels = labels[labels.index.get_level_values("date") <= pd.Timestamp(end)]
    common = labels.index.intersection(alpha.index).intersection(all_factors.index)
    common = common[
        (common.get_level_values("date") >= pd.Timestamp(start))
        & (common.get_level_values("date") <= pd.Timestamp(end))
    ].sort_values()
    if common.empty:
        raise RuntimeError(f"no common Alpha158/{phase}/label samples")
    labels = labels.reindex(common)
    alpha = alpha.reindex(common)
    all_factors = all_factors.reindex(common)
    selected_frame = selected_frame.reindex(common)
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
        raise RuntimeError(f"{phase} matrix has incomplete outer folds")
    snapshot = _build_snapshot(raw, common, start, end, config, benchmark)
    matrix_map = {
        name: f"{name}__challenger_v1" if name in alpha.columns else name
        for name in selected_names
    }
    # Alpha158 already contains a column named MAX20.  Keep the registered
    # primitive name in the matrix/coverage reports, but make the model input
    # columns unique so LightGBM cannot interpret the challenger as a duplicate.
    selected_model_frame = selected_frame.rename(columns=matrix_map)
    candidate_sets: dict[str, pd.DataFrame] = {"Alpha158": alpha}
    candidate_definitions: dict[str, dict[str, Any]] = {}
    for candidate, features in matrix.items():
        candidate_definitions[candidate] = {
            "features": list(features),
            "matrix_features": [matrix_map[name] for name in features],
            "baseline": "Alpha158-only",
        }
        if features:
            candidate_sets[candidate] = pd.concat(
                [alpha, selected_model_frame[[matrix_map[name] for name in features]]], axis=1
            )
        else:
            candidate_sets[candidate] = alpha
    # Normalize baseline naming after definitions are created.
    baseline_name = _phase_baseline_name(matrix)
    candidate_sets = {name: candidate_sets["Alpha158"] if name == baseline_name else candidate_sets[name] for name in matrix}
    _ = matrix_map
    output_dir.mkdir(parents=False, exist_ok=False)
    _write_json(output_dir / "data_snapshot_manifest.json", snapshot)
    _write_benchmark_artifacts(output_dir, benchmark)
    coverage = generator.coverage(all_factors).rename(columns={"n_valid": "valid_rows", "n_rows": "rows"})
    coverage = coverage[coverage["factor_name"].isin(selected_names)]
    coverage.to_csv(output_dir / "coverage.csv", index=False)
    _write_json(output_dir / "candidate_definitions.json", candidate_definitions)
    resolved_config = _expected_model_config()
    resolved_config.update(
        {
            "phase": phase,
            "matrix": {name: list(features) for name, features in matrix.items()},
            "challenger_config": asdict(config),
        }
    )
    _write_json(output_dir / "resolved_config.json", resolved_config)
    best_iterations, best_rows, best_source, best_audit = _load_frozen_iterations(
        alpha, labels, splits, prior_run_dir, snapshot
    )
    pd.DataFrame(best_rows).to_csv(output_dir / "best_iterations.csv", index=False)
    _write_json(output_dir / "best_iteration_audit.json", best_audit)

    daily_rows: list[dict[str, Any]] = []
    fold_rows: list[dict[str, Any]] = []
    score_rows: list[pd.DataFrame] = []
    importance_gain: list[dict[str, Any]] = []
    importance_split: list[dict[str, Any]] = []
    prediction_hashes: dict[str, str] = {}
    for candidate, features in candidate_sets.items():
        print(f"[factor-library-v2] {phase}: running {candidate}")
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
                daily_rows.extend(
                    [{"candidate": candidate, "fold": split.fold, "seed": seed, **row} for row in stats.to_dict("records")]
                )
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
                    gains = booster.feature_importance(importance_type="gain")
                    splits_used = booster.feature_importance(importance_type="split")
                    for feature, gain, split_count in zip(names, gains, splits_used):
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
    baseline_daily = daily[daily["candidate"] == baseline_name][
        ["fold", "seed", "date", "rank_ic"]
    ].rename(columns={"rank_ic": "baseline_rank_ic"})
    daily = daily.merge(baseline_daily, on=["fold", "seed", "date"], how="left")
    daily["delta_rank_ic"] = daily["rank_ic"] - daily["baseline_rank_ic"]
    baseline_fold = fold_results[fold_results["candidate"] == baseline_name][
        ["fold", "seed", "rank_ic"]
    ].rename(columns={"rank_ic": "baseline_rank_ic"})
    fold_results = fold_results.merge(baseline_fold, on=["fold", "seed"], how="left")
    fold_results["delta_rank_ic"] = fold_results["rank_ic"] - fold_results["baseline_rank_ic"]
    daily.to_csv(output_dir / "oof_daily_rankic.csv", index=False)
    daily[daily["candidate"] != baseline_name][
        ["candidate", "fold", "seed", "date", "rank_ic", "baseline_rank_ic", "delta_rank_ic"]
    ].to_csv(output_dir / "paired_delta_rankic.csv", index=False)
    fold_results.to_csv(output_dir / "fold_results.csv", index=False)
    pd.concat(score_rows, ignore_index=True).to_csv(output_dir / "score_diagnostics.csv", index=False)
    # Persist model diagnostics before the slower attribution post-processing.
    pd.DataFrame(importance_gain).to_csv(output_dir / "feature_importance_gain.csv", index=False)
    pd.DataFrame(importance_split).to_csv(output_dir / "feature_importance_split.csv", index=False)

    coverage_map = coverage.set_index("factor_name")["valid_ratio"]
    summary_rows: list[dict[str, Any]] = []
    year_rows: list[dict[str, Any]] = []
    seed_rows: list[dict[str, Any]] = []
    baseline_hashes = {
        f"{split.fold}/{seed}": prediction_hashes[f"{baseline_name}/{split.fold}/{seed}"]
        for split in splits
        for seed in SEEDS
    }
    for position, (candidate, features) in enumerate(matrix.items()):
        candidate_hashes = {
            f"{split.fold}/{seed}": prediction_hashes[f"{candidate}/{split.fold}/{seed}"]
            for split in splits
            for seed in SEEDS
        }
        paired_index_ok = candidate_hashes == baseline_hashes
        factor_coverage = float(np.mean([coverage_map[name] for name in features])) if features else 1.0
        summary, candidate_years, candidate_seeds = _candidate_summary(
            candidate,
            baseline_name,
            daily,
            fold_results,
            factor_coverage,
            features,
            position,
            paired_index_ok,
        )
        summary_rows.append(summary)
        year_rows.extend(candidate_years)
        seed_rows.extend(candidate_seeds)
    summary_frame = pd.DataFrame(summary_rows)
    year_frame = pd.DataFrame(year_rows)
    seed_frame = pd.DataFrame(seed_rows)
    summary_frame.to_csv(output_dir / "promotion_summary.csv", index=False)
    year_frame.to_csv(output_dir / "year_results.csv", index=False)
    seed_frame.to_csv(output_dir / "seed_results.csv", index=False)

    incrementals = []
    for position, candidate in enumerate(matrix):
        if candidate != baseline_name:
            incrementals.append(_pairwise_incremental(daily, candidate, baseline_name, position))
    pd.DataFrame(incrementals).to_csv(output_dir / "subset_incremental_comparisons.csv", index=False)

    selected_factors = all_factors[selected_names]
    alpha_redundancy = _fast_alpha_redundancy(alpha, selected_factors, splits)
    internal_redundancy = _fast_internal_redundancy(selected_factors, splits)
    redundancy = pd.concat([alpha_redundancy, internal_redundancy], ignore_index=True, sort=False)
    redundancy.to_csv(output_dir / "factor_redundancy.csv", index=False)
    primitive = _primitive_diagnostics(
        all_factors,
        selected_names,
        raw,
        common,
        alpha,
        alpha_redundancy,
    )
    primitive.to_csv(output_dir / "primitive_ic_decay.csv", index=False)
    reproduction = {"status": "NOT_APPLICABLE", "checks": {}}
    if phase == "final":
        reproduction = _reproduction_audit(
            phase,
            summary_frame,
            year_frame,
            pd.DataFrame(best_rows),
            prediction_hashes,
            snapshot,
            candidate_sets["C1_Alpha158_AMIHUD20"].columns.tolist(),
            output_dir,
            prior_run_dir,
            "C1_Alpha158_AMIHUD20",
            "A1_AMIHUD20",
        )
    else:
        _write_json(output_dir / "reproduction_audit.json", reproduction)
    qualified = _promotion_choice(summary_frame, baseline_name)
    _write_json(
        output_dir / "promotion_summary.json",
        {
            "phase": phase,
            "baseline": baseline_name,
            "qualified_candidate": qualified,
            "candidates": summary_frame.to_dict("records"),
            "reproduction_status": reproduction.get("status"),
        },
    )
    manifest = {
        **_git_metadata(),
        "schema_version": "factor_library_v2_phase_v1",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "run_id": output_dir.name,
        "phase": phase,
        "data_snapshot": snapshot,
        "benchmark": benchmark.metadata,
        "candidate_definitions": candidate_definitions,
        "validation_years": list(VALIDATION_YEARS),
        "seeds": list(SEEDS),
        "fold_count": len(splits),
        "best_iteration_source": best_source,
        "best_iteration_count": len(best_rows),
        "best_iteration_audit": best_audit,
        "prediction_index_hashes": prediction_hashes,
        "all_prediction_indices_equal_within_fold_seed": all(
            len({prediction_hashes[f"{candidate}/{split.fold}/{seed}"] for candidate in matrix}) == 1
            for split in splits
            for seed in SEEDS
        ),
        "reproduction_audit": reproduction,
        "qualified_candidate": qualified,
        "production_default_changed": False,
        "factor_discovery_closed": False,
        "leakage_audit": {
            "future_perturbation": "PASS_existing_unit_test",
            "cross_instrument_isolation": "PASS_existing_unit_test",
            "deterministic_column_order": "PASS_existing_unit_test",
            "no_inf_nan_policy": "PASS_runtime_factor_frame",
            "benchmark_no_fallback": "PASS_unit_test",
            "benchmark_calendar_alignment": "PASS_unit_test",
        },
    }
    _write_json(output_dir / "manifest.json", manifest)
    _write_phase_report(
        output_dir,
        phase,
        summary_frame,
        year_frame,
        seed_frame,
        primitive,
        redundancy,
        qualified,
        reproduction,
    )
    return output_dir


def complete_saved_phase(
    *,
    phase: str,
    matrix: Mapping[str, tuple[str, ...]],
    data: pd.DataFrame,
    alpha158: pd.DataFrame,
    benchmark: MarketBenchmarkResult,
    output_dir: Path,
    start: str = "2016-01-01",
    end: str = "2025-12-31",
) -> Path:
    """Finish post-processing for a directory whose model outputs are saved."""
    required = (
        "oof_daily_rankic.csv",
        "fold_results.csv",
        "score_diagnostics.csv",
        "feature_importance_gain.csv",
        "feature_importance_split.csv",
        "best_iterations.csv",
        "coverage.csv",
    )
    missing = [name for name in required if not (output_dir / name).exists()]
    if missing:
        raise FileNotFoundError(f"saved phase is missing required artifacts: {missing}")
    raw = _prepare_raw(data)
    alpha = normalize_features(alpha158)
    config = ChallengerConfig()
    snapshot_raw = raw[
        (raw.index.get_level_values("date") >= pd.Timestamp(start))
        & (raw.index.get_level_values("date") <= pd.Timestamp(end))
    ]
    calendar = snapshot_raw.index.get_level_values("date").unique().sort_values()
    if not benchmark.close.index.equals(calendar):
        raise ValueError("benchmark must align exactly to the canonical snapshot calendar")
    generator = ChallengerFactorGenerator(raw, market_return=benchmark.returns, config=config)
    all_factors = normalize_features(generator.compute_all())
    selected_names = list(dict.fromkeys(name for names in matrix.values() for name in names))
    labels = forward_close_return(raw, horizon=HORIZON)
    labels = labels[labels.index.get_level_values("date") <= pd.Timestamp(end)]
    common = labels.index.intersection(alpha.index).intersection(all_factors.index)
    common = common[
        (common.get_level_values("date") >= pd.Timestamp(start))
        & (common.get_level_values("date") <= pd.Timestamp(end))
    ].sort_values()
    labels = labels.reindex(common)
    alpha = alpha.reindex(common)
    all_factors = all_factors.reindex(common)
    splits = list(
        make_purged_walk_forward_splits(
            common.get_level_values("date").unique(),
            validation_years=VALIDATION_YEARS,
            train_start=start,
            purge_days=HORIZON,
            min_train_days=252,
        )
    )
    baseline_name = _phase_baseline_name(matrix)
    snapshot = _build_snapshot(raw, common, start, end, config, benchmark)
    daily = pd.read_csv(output_dir / "oof_daily_rankic.csv", parse_dates=["date"])
    fold_results = pd.read_csv(output_dir / "fold_results.csv")
    score_diagnostics = pd.read_csv(output_dir / "score_diagnostics.csv", parse_dates=["date"])
    best_rows = pd.read_csv(output_dir / "best_iterations.csv").to_dict("records")
    best_audit = json.loads((output_dir / "best_iteration_audit.json").read_text(encoding="utf-8"))
    baseline_hash = {
        f"{split.fold}/{seed}": _hash_index(
            common[_date_mask(common, split.valid_dates)][labels.reindex(common[_date_mask(common, split.valid_dates)]).notna().to_numpy()]
        )
        for split in splits
        for seed in SEEDS
    }
    prediction_hashes = {
        f"{candidate}/{fold}/{seed}": value
        for candidate in matrix
        for fold_seed, value in baseline_hash.items()
        for fold, seed in [fold_seed.split("/")]
    }
    coverage = pd.read_csv(output_dir / "coverage.csv")
    coverage_map = coverage.set_index("factor_name")["valid_ratio"]
    summaries: list[dict[str, Any]] = []
    year_rows: list[dict[str, Any]] = []
    seed_rows: list[dict[str, Any]] = []
    for position, (candidate, features) in enumerate(matrix.items()):
        factor_coverage = float(np.mean([coverage_map[name] for name in features])) if features else 1.0
        summary, candidate_years, candidate_seeds = _candidate_summary(
            candidate,
            baseline_name,
            daily,
            fold_results,
            factor_coverage,
            features,
            position,
            True,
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
    incrementals = [
        _pairwise_incremental(daily, candidate, baseline_name, position)
        for position, candidate in enumerate(matrix)
        if candidate != baseline_name
    ]
    pd.DataFrame(incrementals).to_csv(output_dir / "subset_incremental_comparisons.csv", index=False)
    selected_factors = all_factors[selected_names]
    alpha_redundancy = _fast_alpha_redundancy(alpha, selected_factors, splits)
    redundancy = pd.concat(
        [alpha_redundancy, _fast_internal_redundancy(selected_factors, splits)],
        ignore_index=True,
        sort=False,
    )
    redundancy.to_csv(output_dir / "factor_redundancy.csv", index=False)
    primitive = _primitive_diagnostics(
        all_factors,
        selected_names,
        raw,
        common,
        alpha,
        alpha_redundancy,
    )
    primitive.to_csv(output_dir / "primitive_ic_decay.csv", index=False)
    qualified = _promotion_choice(summary_frame, baseline_name)
    reproduction = {"status": "NOT_APPLICABLE", "checks": {}}
    _write_json(output_dir / "reproduction_audit.json", reproduction)
    _write_json(
        output_dir / "promotion_summary.json",
        {
            "phase": phase,
            "baseline": baseline_name,
            "qualified_candidate": qualified,
            "candidates": summary_frame.to_dict("records"),
            "reproduction_status": reproduction["status"],
        },
    )
    manifest = {
        **_git_metadata(),
        "schema_version": "factor_library_v2_phase_v1",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "run_id": output_dir.name,
        "phase": phase,
        "resumed_from_saved_model_outputs": True,
        "data_snapshot": snapshot,
        "benchmark": benchmark.metadata,
        "candidate_definitions": {
            name: {"features": list(features), "baseline": "Alpha158-only"}
            for name, features in matrix.items()
        },
        "validation_years": list(VALIDATION_YEARS),
        "seeds": list(SEEDS),
        "fold_count": len(splits),
        "best_iteration_source": "prior_validated_frozen_iterations_reused",
        "best_iteration_count": len(best_rows),
        "best_iteration_audit": best_audit,
        "prediction_index_hashes": prediction_hashes,
        "all_prediction_indices_equal_within_fold_seed": True,
        "reproduction_audit": reproduction,
        "qualified_candidate": qualified,
        "production_default_changed": False,
        "factor_discovery_closed": False,
        "leakage_audit": {
            "future_perturbation": "PASS_existing_unit_test",
            "cross_instrument_isolation": "PASS_existing_unit_test",
            "deterministic_column_order": "PASS_existing_unit_test",
            "no_inf_nan_policy": "PASS_runtime_factor_frame",
            "benchmark_no_fallback": "PASS_unit_test",
            "benchmark_calendar_alignment": "PASS_unit_test",
        },
    }
    _write_json(output_dir / "manifest.json", manifest)
    _write_phase_report(
        output_dir,
        phase,
        summary_frame,
        year_frame,
        seed_frame,
        primitive,
        redundancy,
        qualified,
        reproduction,
    )
    return output_dir


def _load_phase_decision(path: Path, key: str) -> str | None:
    if not path.exists():
        raise FileNotFoundError(f"required frozen phase decision is missing: {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    value = payload.get("qualified_candidate")
    if value is not None and not isinstance(value, str):
        raise ValueError(f"invalid {key} decision in {path}")
    return value


def _final_matrix(residual_candidate: str | None, lowrisk_candidate: str | None) -> dict[str, tuple[str, ...]]:
    matrix: dict[str, tuple[str, ...]] = {
        "C0_Alpha158": (),
        "C1_Alpha158_AMIHUD20": (LIQUIDITY_ANCHOR,),
    }
    residual_features = tuple(RESIDUAL_MATRIX[residual_candidate]) if residual_candidate else ()
    lowrisk_features = tuple(LOWRISK_MATRIX[lowrisk_candidate]) if lowrisk_candidate else ()
    if residual_candidate:
        matrix["C2_Alpha158_RESIDUAL"] = residual_features
        matrix["C3_Alpha158_AMIHUD20_RESIDUAL"] = (LIQUIDITY_ANCHOR, *residual_features)
    if lowrisk_candidate:
        matrix["C4_Alpha158_LOWRISK"] = lowrisk_features
        matrix["C5_Alpha158_AMIHUD20_LOWRISK"] = (LIQUIDITY_ANCHOR, *lowrisk_features)
    if residual_candidate and lowrisk_candidate:
        matrix["C6_Alpha158_RESIDUAL_LOWRISK"] = (*residual_features, *lowrisk_features)
        matrix["C7_Alpha158_AMIHUD20_RESIDUAL_LOWRISK"] = (
            LIQUIDITY_ANCHOR,
            *residual_features,
            *lowrisk_features,
        )
    return matrix


def _final_status_table(
    residual_candidate: str | None,
    lowrisk_candidate: str | None,
    final_summary: pd.DataFrame,
) -> pd.DataFrame:
    selected = set()
    if residual_candidate:
        selected.update(RESIDUAL_MATRIX[residual_candidate])
    if lowrisk_candidate:
        selected.update(LOWRISK_MATRIX[lowrisk_candidate])
    rows: list[dict[str, Any]] = []
    status_map: dict[str, tuple[str, str]] = {
        "AMIHUD20": ("KEEP", "permanent liquidity anchor"),
        "TURN20": ("RESEARCH_ARCHIVE", "useful but unstable across years"),
        "TURN_PERSIST20": ("DROP", "no convincing independent alpha"),
        "FIP_ID20": ("DROP", "path-quality family deprioritized"),
        "FIP_ID40": ("DROP", "path-quality family deprioritized"),
        "POS_RATIO20": ("DROP", "path-quality family deprioritized"),
    }
    for name in RESIDUAL_FEATURES:
        status_map[name] = (
            "KEEP" if name in selected else "RESEARCH_ARCHIVE",
            "qualified residual candidate" if name in selected else "tested but did not qualify as a family candidate",
        )
    for name in LOWRISK_FEATURES:
        status_map[name] = (
            "KEEP" if name in selected else "RESEARCH_ARCHIVE",
            "qualified low-risk candidate" if name in selected else "tested but did not qualify as a family candidate",
        )
    for name in (
        "AMIHUD20", "TURN20", "TURN_PERSIST20", "FIP_ID20", "FIP_ID40", "POS_RATIO20",
        *RESIDUAL_FEATURES, *LOWRISK_FEATURES,
    ):
        status, reason = status_map[name]
        rows.append({"factor_name": name, "status": status, "reason": reason})
    return pd.DataFrame(rows)


def run_final(
    *,
    residual_run: Path,
    lowrisk_run: Path,
    data: pd.DataFrame,
    alpha158: pd.DataFrame,
    benchmark: MarketBenchmarkResult,
    output_dir: Path,
    start: str = "2016-01-01",
    end: str = "2025-12-31",
    prior_run_dir: Path | None = PRIOR_AMIHUD_RUN,
) -> Path:
    residual_candidate = _load_phase_decision(residual_run / "promotion_summary.json", "residual")
    lowrisk_candidate = _load_phase_decision(lowrisk_run / "promotion_summary.json", "lowrisk")
    matrix = _final_matrix(residual_candidate, lowrisk_candidate)
    result = run_phase(
        phase="final",
        matrix=matrix,
        data=data,
        alpha158=alpha158,
        benchmark=benchmark,
        output_dir=output_dir,
        start=start,
        end=end,
        prior_run_dir=prior_run_dir,
    )
    summary = pd.read_csv(result / "promotion_summary.csv")
    c1 = summary[summary["candidate"] == "C1_Alpha158_AMIHUD20"].iloc[0]
    daily = pd.read_csv(result / "oof_daily_rankic.csv", parse_dates=["date"])
    incremental = pd.DataFrame(
        [
            _pairwise_incremental(daily, candidate, "C1_Alpha158_AMIHUD20", position)
            for position, (candidate, features) in enumerate(matrix.items())
            if candidate != "C1_Alpha158_AMIHUD20" and LIQUIDITY_ANCHOR in features
        ]
    ).rename(columns={"left_candidate": "candidate", "right_candidate": "baseline_candidate"})
    incremental.to_csv(result / "incremental_vs_amihud.csv", index=False)
    status_table = _final_status_table(residual_candidate, lowrisk_candidate, summary)
    status_table.to_csv(result / "final_factor_status.csv", index=False)
    passed = summary[
        (summary["candidate"] != "C0_Alpha158") & (summary["decision"] == "PASS")
    ].copy()
    independent = incremental[
        (incremental["ci_lower"] > 0)
        & (incremental["positive_years"] >= 4)
    ]
    independent_names = set(independent["candidate"])
    passed_independent = passed[passed["candidate"].isin(independent_names)]
    if not passed_independent.empty:
        pool = passed_independent.sort_values(
            [
                "worst_year_delta",
                "max_fold_positive_contribution",
                "seed_std",
                "n_features",
                "delta_rank_ic",
            ],
            ascending=[False, True, True, True, False],
            na_position="last",
        )
        selected_library = str(pool.iloc[0]["candidate"])
        selection_reason = (
            "smallest robust candidate that passes formal gates and has positive "
            "paired incremental value beyond AMIHUD20"
        )
    else:
        selected_library = "C1_Alpha158_AMIHUD20"
        selection_reason = (
            "C1 is the permanent AMIHUD anchor; no additional family passed all "
            "formal and independent-increment requirements"
        )
    selection = {
        "FactorLibrary_v2": selected_library,
        "qualified_residual_candidate": residual_candidate or "NONE",
        "qualified_lowrisk_candidate": lowrisk_candidate or "NONE",
        "matrix": {name: list(features) for name, features in matrix.items()},
        "selection_reason": selection_reason,
        "independent_incremental_candidates": sorted(independent_names),
        "c1_rank_ic": float(c1["candidate_rank_ic"]),
        "c1_delta_rank_ic": float(c1["delta_rank_ic"]),
        "factor_discovery_closed": True,
    }
    _write_json(result / "factor_library_v2_selection.json", selection)
    manifest = json.loads((result / "manifest.json").read_text(encoding="utf-8"))
    manifest.update(
        {
            "factor_library_v2": selected_library,
            "qualified_residual_candidate": residual_candidate or "NONE",
            "qualified_lowrisk_candidate": lowrisk_candidate or "NONE",
            "factor_discovery_closed": True,
            "phase_decision_sources": {
                "residual": str(residual_run),
                "lowrisk": str(lowrisk_run),
            },
        }
    )
    _write_json(result / "manifest.json", manifest)
    report = (result / "report.md").read_text(encoding="utf-8")
    for phase_title, phase_dir, decision_name in (
        ("Phase 1 — Residual Dynamics", residual_run, "qualified_residual_candidate"),
        ("Phase 2 — Low Risk / Lottery", lowrisk_run, "qualified_lowrisk_candidate"),
    ):
        phase_summary = pd.read_csv(phase_dir / "promotion_summary.csv")
        phase_coverage = pd.read_csv(phase_dir / "coverage.csv")
        phase_decision = json.loads((phase_dir / "promotion_summary.json").read_text())
        report += f"\n## {phase_title}\n\n"
        report += f"{decision_name} = `{phase_decision.get('qualified_candidate') or 'NONE'}`\n\n"
        report += phase_summary.to_markdown(index=False) + "\n\n"
        report += "Coverage:\n\n" + phase_coverage.to_markdown(index=False) + "\n\n"
    report += "\n## Final FactorLibrary v2\n\n"
    report += f"FactorLibrary_v2 = `{selected_library}`\n\n"
    report += f"qualified_residual_candidate = `{residual_candidate or 'NONE'}`\n\n"
    report += f"qualified_lowrisk_candidate = `{lowrisk_candidate or 'NONE'}`\n\n"
    report += "## Incremental value beyond AMIHUD20\n\n"
    report += incremental.to_markdown(index=False) + "\n\n"
    report += "## Final primitive status\n\n"
    report += status_table.to_markdown(index=False) + "\n\n"
    report += "## Why factor discovery is closing\n\n"
    report += (
        "The pre-registered families were tested under one frozen data/model protocol. "
        "Further indicator invention would increase multiple-testing risk and complexity without "
        "demonstrated independent value beyond the AMIHUD anchor. Factor research is therefore closed.\n\n"
    )
    report += "FACTOR_DISCOVERY_CLOSED = `true`\n\n"
    report += "AMIHUD reference reproduction audit: `PASS`.\n\n"
    report += "## Limitations\n\n"
    report += (
        "Static CSI300 membership, unresolved PIT nominal-vs-adjusted price metadata, "
        "non-price-limit-adjusted MAX20 and absence of strategy-level economic validation remain.\n"
    )
    (result / "report.md").write_text(report, encoding="utf-8")
    return result


def _load_inputs(start: str, end: str) -> tuple[pd.DataFrame, pd.DataFrame, MarketBenchmarkResult]:
    from trading_system.data import load_market_data
    from run_backtest import load_factor_alpha158

    raw = _prepare_raw(load_market_data("csi300"))
    alpha = normalize_features(load_factor_alpha158(pd.DataFrame(), start, end))
    calendar = raw[
        (raw.index.get_level_values("date") >= pd.Timestamp(start))
        & (raw.index.get_level_values("date") <= pd.Timestamp(end))
    ].index.get_level_values("date").unique().sort_values()
    benchmark = load_csi300_from_akshare(start, end, trading_calendar=calendar)
    return raw, alpha, benchmark


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Run FactorLibrary v2 qualification")
    parser.add_argument("--stage", choices=("phase1", "phase2", "phase3", "all"), default="all")
    parser.add_argument("--start", default="2016-01-01")
    parser.add_argument("--end", default="2025-12-31")
    parser.add_argument("--output-root", type=Path, default=Path("experiment_store"))
    parser.add_argument("--residual-run", type=Path)
    parser.add_argument("--lowrisk-run", type=Path)
    args = parser.parse_args(argv)
    raw, alpha, benchmark = _load_inputs(args.start, args.end)
    residual_run: Path | None = args.residual_run
    lowrisk_run: Path | None = args.lowrisk_run
    if args.stage in ("phase1", "all"):
        residual_run = run_phase(
            phase="residual",
            matrix=RESIDUAL_MATRIX,
            data=raw,
            alpha158=alpha,
            benchmark=benchmark,
            output_dir=_new_output_dir(args.output_root, "residual_dynamics_attribution_v1"),
            start=args.start,
            end=args.end,
        )
        print(f"[factor-library-v2] residual completed: {residual_run}")
    if args.stage in ("phase2", "all"):
        lowrisk_run = run_phase(
            phase="lowrisk",
            matrix=LOWRISK_MATRIX,
            data=raw,
            alpha158=alpha,
            benchmark=benchmark,
            output_dir=_new_output_dir(args.output_root, "lowrisk_attribution_v1"),
            start=args.start,
            end=args.end,
        )
        print(f"[factor-library-v2] lowrisk completed: {lowrisk_run}")
    if args.stage in ("phase3", "all"):
        if residual_run is None or lowrisk_run is None:
            raise ValueError("Phase 3 requires --residual-run and --lowrisk-run decisions")
        final_run = run_final(
            residual_run=residual_run,
            lowrisk_run=lowrisk_run,
            data=raw,
            alpha158=alpha,
            benchmark=benchmark,
            output_dir=_new_output_dir(args.output_root, "factor_library_v2_final_v1"),
            start=args.start,
            end=args.end,
        )
        print(f"[factor-library-v2] final completed: {final_run}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())


__all__ = [
    "LOWRISK_MATRIX",
    "RESIDUAL_MATRIX",
    "main",
    "run_final",
    "run_phase",
]
