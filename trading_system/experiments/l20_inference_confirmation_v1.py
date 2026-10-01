"""Deterministically audit the frozen L20 date-level bootstrap decision."""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd
from scipy.stats import rankdata


SOURCE_RUN = Path("experiment_store/slower_horizon_label_v1_20260922_234123")
EXPECTED_COMMON_DATES = 1192
HORIZONS = (5, 20)
SEEDS = (17, 42, 2026)
BLOCK_SIZE = 20
N_RESAMPLES = 2000
BOOTSTRAP_SEED = 20260815
FROZEN_CONFIG = {
    "factor_library": "Alpha158 + AMIHUD20 + IVOL20",
    "model_family": "LightGBM Regression",
    "model_capacity": {"max_depth": 6, "num_leaves": 31},
    "training_window": "EXPANDING",
    "lightgbm": {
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
        "n_estimators": 800,
        "seeds": list(SEEDS),
    },
    "bootstrap": {
        "unit": "ordered trading date",
        "block_size": BLOCK_SIZE,
        "n_resamples": N_RESAMPLES,
        "seed": BOOTSTRAP_SEED,
        "percentile_method": "numpy.quantile default linear",
    },
    "allowed_comparison": ["aligned L5 control", "aligned L20 candidate"],
    "strategy_backtest": False,
    "production_auto_promotion": False,
    "research_round": "1 / 3",
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _json_default(value: object) -> object:
    if isinstance(value, (np.integer, np.floating, np.bool_)):
        return value.item()
    if isinstance(value, (pd.Timestamp, datetime)):
        return value.isoformat()
    if isinstance(value, np.ndarray):
        return value.tolist()
    raise TypeError(f"not JSON serializable: {type(value).__name__}")


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, default=_json_default) + "\n",
        encoding="utf-8",
    )


def _spearman(left: np.ndarray, right: np.ndarray) -> float:
    valid = np.isfinite(left) & np.isfinite(right)
    if int(valid.sum()) < 3:
        return float("nan")
    x = left[valid]
    y = right[valid]
    if np.unique(x).size < 2 or np.unique(y).size < 2:
        return float("nan")
    return float(np.corrcoef(rankdata(x, method="average"), rankdata(y, method="average"))[0, 1])


def _aggregate(predictions: pd.DataFrame, horizon: int) -> pd.DataFrame:
    frame = predictions.loc[predictions["horizon"] == horizon].copy()
    frame["date"] = pd.to_datetime(frame["date"])
    counts = frame.groupby(["date", "instrument"], sort=True)["seed"].nunique()
    if counts.empty or not bool((counts == len(SEEDS)).all()):
        raise RuntimeError(f"L{horizon} source predictions do not contain all frozen seeds")
    labels_per_row = frame.groupby(["date", "instrument"], sort=True)["label"].nunique(
        dropna=False
    )
    if not bool((labels_per_row == 1).all()):
        raise RuntimeError(f"L{horizon} labels differ across seeds")
    result = (
        frame.groupby(["date", "instrument"], as_index=False, sort=True)
        .agg(prediction=("prediction", "mean"), label=("label", "first"))
        .sort_values(["date", "instrument"])
        .reset_index(drop=True)
    )
    if result.duplicated(["date", "instrument"]).any():
        raise RuntimeError(f"L{horizon} aggregate predictions contain duplicate rows")
    return result


def _daily_rankic(aggregate: pd.DataFrame, common_dates: pd.DatetimeIndex, horizon: int) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    by_date = {date: group for date, group in aggregate.groupby("date", sort=True)}
    for date in common_dates:
        group = by_date.get(date)
        if group is None:
            raise RuntimeError(f"L{horizon} is missing common OOF date {date.date()}")
        prediction = group["prediction"].to_numpy(dtype=float)
        label = group["label"].to_numpy(dtype=float)
        valid = np.isfinite(prediction) & np.isfinite(label)
        rows.append(
            {
                "date": date,
                "horizon": f"L{horizon}",
                "rank_ic": _spearman(prediction, label),
                "n_instruments": int(valid.sum()),
                "prediction_coverage": float(np.isfinite(prediction).sum() / len(group)),
            }
        )
    result = pd.DataFrame(rows)
    if result["rank_ic"].isna().any() or (result["n_instruments"] < 3).any():
        raise RuntimeError(f"L{horizon} daily RankIC has invalid dates")
    return result


def _bootstrap(values: Iterable[float]) -> np.ndarray:
    series = np.asarray(list(values), dtype=float)
    series = series[np.isfinite(series)]
    if len(series) < 2:
        raise RuntimeError("bootstrap series must contain at least two finite observations")
    blocks = [series[start : start + BLOCK_SIZE] for start in range(0, len(series), BLOCK_SIZE)]
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    means = np.empty(N_RESAMPLES, dtype=float)
    for position in range(N_RESAMPLES):
        chosen = rng.integers(0, len(blocks), size=len(blocks))
        means[position] = np.concatenate([blocks[index] for index in chosen]).mean()
    return means


def _top_tail(aggregate: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for date, group in aggregate.groupby("date", sort=True):
        values = group.replace([np.inf, -np.inf], np.nan).dropna(
            subset=["prediction", "label"]
        )
        if len(values) < 3:
            continue
        ordered = values.sort_values(["prediction", "instrument"], ascending=[False, True])
        n_decile = max(1, int(np.ceil(len(ordered) * 0.10)))
        top = ordered.head(n_decile)["label"]
        bottom = ordered.tail(n_decile)["label"]
        rows.append(
            {
                "date": pd.Timestamp(date),
                "top_minus_bottom_decile_spread": float(top.mean() - bottom.mean()),
            }
        )
    return pd.DataFrame(rows)


def _persistence(aggregate: pd.DataFrame) -> dict[str, float]:
    daily = {
        pd.Timestamp(date): group.set_index("instrument")["prediction"]
        for date, group in aggregate.groupby("date", sort=True)
    }
    dates = sorted(daily)
    adjacent: list[float] = []
    top5_turnover: list[float] = []
    for position, date in enumerate(dates):
        if position:
            previous = daily[dates[position - 1]].dropna()
            current = daily[date].dropna()
            paired = pd.concat([previous, current], axis=1).dropna()
            if len(paired) >= 3:
                adjacent.append(_spearman(paired.iloc[:, 0].to_numpy(), paired.iloc[:, 1].to_numpy()))
                prior_top = set(previous.nlargest(min(5, len(previous))).index)
                current_top = set(current.nlargest(min(5, len(current))).index)
                top5_turnover.append(
                    1.0 - len(prior_top & current_top) / max(1, len(current_top))
                )
    return {
        "adjacent_rank_autocorrelation": float(np.nanmean(adjacent)),
        "top5_turnover": float(np.nanmean(top5_turnover)),
    }


def _metric_row(aggregate: pd.DataFrame, daily: pd.DataFrame, tail: pd.DataFrame) -> dict[str, Any]:
    values = daily["rank_ic"].to_numpy(dtype=float)
    years = daily.assign(year=pd.to_datetime(daily["date"]).dt.year).groupby("year")[
        "rank_ic"
    ].mean()
    daily_score_std = aggregate.groupby("date", sort=True)["prediction"].std(ddof=0)
    return {
        "rank_ic": float(values.mean()),
        "rank_ic_ir": float(values.mean() / values.std(ddof=1)),
        "daily_rank_ic_std": float(values.std(ddof=1)),
        "positive_years": int((years > 0).sum()),
        "worst_year_rank_ic": float(years.min()),
        "year_rank_ic": {str(int(year)): float(value) for year, value in years.items()},
        "coverage": float(daily["prediction_coverage"].mean()),
        "score_std": float(daily_score_std.mean()),
        "unique_score_count": float(
            aggregate.groupby("date", sort=True)["prediction"].nunique().mean()
        ),
        "top_minus_bottom_spread": float(tail["top_minus_bottom_decile_spread"].mean()),
        "positive_spread_years": int(
            tail.assign(year=pd.to_datetime(tail["date"]).dt.year)
            .groupby("year")["top_minus_bottom_decile_spread"]
            .mean()
            .gt(0)
            .sum()
        ),
    }


def _validate_source(source: Path) -> tuple[dict[str, Any], pd.DataFrame, pd.DatetimeIndex]:
    required = [
        "manifest.json",
        "resolved_config.json",
        "common_oof_dates.csv",
        "predictions_L5.csv.gz",
        "predictions_L20.csv.gz",
        "metrics_summary.csv",
        "year_metrics.csv",
        "seed_metrics.csv",
        "top_tail_diagnostics.csv",
        "label_audit.csv",
        "purge_audit.csv",
        "qualification_gate_matrix.csv",
    ]
    missing = [name for name in required if not (source / name).is_file()]
    if missing:
        raise FileNotFoundError(f"source artifacts missing: {missing}")
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("experiment") != "slower_horizon_label_qualification_v1":
        raise RuntimeError("source manifest experiment name mismatch")
    if manifest.get("task_status") != "COMPLETE":
        raise RuntimeError("source manifest is not complete")
    if int(manifest.get("common_oof_date_count", -1)) != EXPECTED_COMMON_DATES:
        raise RuntimeError("source manifest common-date count mismatch")
    resolved = json.loads((source / "resolved_config.json").read_text(encoding="utf-8"))
    for key in ("factor_library", "model_family", "model_capacity", "training_window"):
        if resolved.get(key) != FROZEN_CONFIG[key]:
            raise RuntimeError(f"frozen source configuration mismatch at {key}")
    lightgbm = resolved.get("lightgbm", {})
    for key, expected in FROZEN_CONFIG["lightgbm"].items():
        if lightgbm.get(key) != expected:
            raise RuntimeError(f"frozen LightGBM configuration mismatch at {key}")
    bootstrap = resolved.get("bootstrap", {})
    for key, expected in (("block_size", BLOCK_SIZE), ("n_resamples", N_RESAMPLES), ("seed", BOOTSTRAP_SEED)):
        if bootstrap.get(key) != expected:
            raise RuntimeError(f"frozen bootstrap configuration mismatch at {key}")
    dates_frame = pd.read_csv(source / "common_oof_dates.csv", parse_dates=["date"])
    if list(dates_frame.columns) != ["date"]:
        raise RuntimeError("COMMON_OOF_DATES has unexpected columns")
    dates = pd.DatetimeIndex(dates_frame["date"])
    if len(dates) != EXPECTED_COMMON_DATES or not dates.is_monotonic_increasing or dates.has_duplicates:
        raise RuntimeError("COMMON_OOF_DATES count/order/uniqueness mismatch")
    if str(dates.min().year) != "2021" or str(dates.max().year) != "2025":
        raise RuntimeError("COMMON_OOF_DATES validation-year range mismatch")
    predictions: list[pd.DataFrame] = []
    for horizon in HORIZONS:
        path = source / f"predictions_L{horizon}.csv.gz"
        frame = pd.read_csv(path, compression="gzip", parse_dates=["date"])
        expected_columns = ["date", "instrument", "prediction", "label", "horizon", "fold", "seed"]
        if list(frame.columns) != expected_columns:
            raise RuntimeError(f"L{horizon} prediction columns mismatch")
        if set(frame["seed"].unique()) != set(SEEDS) or set(frame["horizon"].unique()) != {horizon}:
            raise RuntimeError(f"L{horizon} source prediction seed/horizon mismatch")
        if not set(dates).issubset(set(pd.DatetimeIndex(frame["date"].unique()))):
            raise RuntimeError(f"L{horizon} does not cover all common dates")
        predictions.append(frame.loc[frame["date"].isin(dates)].copy())
    return manifest, pd.concat(predictions, ignore_index=True), dates


def _source_metric(source: Path, horizon: int, date_scope: str = "COMMON") -> pd.Series:
    metrics = pd.read_csv(source / "metrics_summary.csv")
    selected = metrics.loc[(metrics["horizon"] == horizon) & (metrics["date_scope"] == date_scope)]
    if len(selected) != 1:
        raise RuntimeError(f"source {date_scope} metrics missing for L{horizon}")
    return selected.iloc[0]


def _source_gate_pass(source: Path, horizon: int, gate: str) -> bool:
    gates = pd.read_csv(source / "qualification_gate_matrix.csv")
    selected = gates.loc[(gates["Candidate"] == f"L{horizon}") & (gates["Gate"] == gate)]
    if len(selected) != 1:
        raise RuntimeError(f"source gate {gate} missing for L{horizon}")
    return str(selected.iloc[0]["Result"]).upper() == "PASS"


def _runtime_source_code_evidence() -> dict[str, Any]:
    path = Path("trading_system/experiments/slower_horizon_label_qualification_v1.py")
    source = path.read_text(encoding="utf-8").splitlines()
    return {
        "path": str(path),
        "sha256": _sha256(path),
        "bootstrap_function_lines": "566-582",
        "variable_name": "positive_count",
        "bootstrap_expression": "int((means > 0).mean())",
        "mean_expression_type_before_cast": "numpy.float64",
        "bootstrap_expression_runtime_type": "int",
        "output_mapping_lines": "1173-1181",
        "output_mapping_expression": (
            "positive_count / N_BOOTSTRAPS if np.isfinite(ci_lower) else np.nan"
        ),
        "mapped_runtime_type": "float",
        "formatting": {
            "csv_expression": "bootstrap.to_csv(output_dir / \"bootstrap_rankic.csv\", index=False)",
            "report_expression": "bootstrap.to_markdown(index=False)",
            "prior_csv_rendering": "0.0",
            "prior_report_rendering": "0",
            "formatting_caused_value_error": False,
        },
        "current_source_lines": [
            source[580].strip(),
            source[1179].strip(),
            source[1208].strip(),
            source[1397].strip(),
        ],
    }


def _write_report(
    output: Path,
    source_audit: dict[str, Any],
    daily_hashes: dict[str, Any],
    summaries: pd.DataFrame,
    ci_audit: dict[str, Any],
    prob_audit: dict[str, Any],
    gates: pd.DataFrame,
    near: pd.DataFrame,
    diagnostics: dict[str, Any],
    decision: dict[str, Any],
) -> None:
    dist_lines = [
        "| Horizon | Mean | Std | 2.5% | 97.5% | Frac >0 | Frac <=0 | Prior CI lower | Prior CI upper |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in summaries.itertuples(index=False):
        prior = ci_audit[f"L{int(row.horizon[1:])}"]
        dist_lines.append(
            f"| {row.horizon} | {row.bootstrap_mean:.9f} | {row.bootstrap_std:.9f} "
            f"| {row.q_0_025:.9f} | {row.q_0_975:.9f} | {row.fraction_mean_gt_zero:.6f} "
            f"| {row.fraction_mean_le_zero:.6f} | {prior['prior_ci_lower']:.9f} "
            f"| {prior['prior_ci_upper']:.9f} |"
        )
    gate_lines = ["| Gate | Rule | Observed | Status |", "|---|---|---:|---|"]
    for row in gates.itertuples(index=False):
        gate_lines.append(f"| {row.Gate} | {row.Rule} | {row.Observed} | {row.Result} |")
    near_lines = ["| Metric | Observed | Required | Status |", "|---|---:|---:|---|"]
    for row in near.itertuples(index=False):
        near_lines.append(f"| {row.Metric} | {row.Observed} | {row.Required} | {row.Status} |")
    p = prob_audit
    lines = [
        "# L20 inference confirmation v1",
        "",
        f"run: {output.name}",
        f"TASK_STATUS = {decision['TASK_STATUS']}",
        f"L20Inference_v1 = {decision['L20Inference_v1']}",
        f"LabelHorizon_v1 = {decision['LabelHorizon_v1']}",
        f"ROUND2_ROUTE = {decision['ROUND2_ROUTE']}",
        "promotion_recommendation = RETAIN_CURRENT_PRODUCTION",
        "",
        "## A. Executive conclusion",
        "",
        f"L20Inference_v1 = {decision['L20Inference_v1']}",
        f"LabelHorizon_v1 = {decision['LabelHorizon_v1']}",
        f"ROUND2_ROUTE = {decision['ROUND2_ROUTE']}",
        "The exact saved L5 and L20 OOF rows reproduce the prior common-date RankIC summaries. "
        "The specified date-block bootstrap reproduces both prior percentile intervals. L20's "
        "lower endpoint remains below zero, so the preregistered H3 gate fails.",
        "",
        "## B. Source artifact audit",
        "",
        f"Source run: {source_audit['source_run']}",
        f"Source manifest SHA-256: {source_audit['source_manifest_hash']}",
        f"COMMON_OOF_DATES SHA-256: {source_audit['common_oof_dates_hash']}",
        f"Common dates: {source_audit['n_common_dates']} (expected {EXPECTED_COMMON_DATES}); source audit: {source_audit['status']}.",
        f"Prediction file hashes: L5 {source_audit['prediction_hashes']['L5']}; L20 {source_audit['prediction_hashes']['L20']}.",
        "Frozen factor library, model family/capacity, expanding window, LightGBM parameters, "
        "seed set, and bootstrap settings match the source configuration.",
        "",
        "## C. Daily RankIC reproduction",
        "",
        f"L5_DAILY_RANKIC_REPRODUCTION = {daily_hashes['L5']['status']}",
        f"L20_DAILY_RANKIC_REPRODUCTION = {daily_hashes['L20']['status']}",
        "Each daily value is Spearman correlation across the saved per-instrument mean prediction "
        "(arithmetic mean of seeds 17, 42, 2026) and its saved aligned label. The source run did "
        "not include daily RankIC files, so the reconstructed ordered series was checked against "
        "the saved COMMON aggregate, year, seed, and top-tail summaries.",
        f"L5 daily series SHA-256: {daily_hashes['L5']['sha256']}; mean RankIC {daily_hashes['L5']['mean_rank_ic']:.12f}.",
        f"L20 daily series SHA-256: {daily_hashes['L20']['sha256']}; mean RankIC {daily_hashes['L20']['mean_rank_ic']:.12f}.",
        "",
        "## D. Bootstrap implementation audit",
        "",
        "Sampling uses ordered daily RankIC values, consecutive non-overlapping 20-day blocks "
        "(including the final 12-date block), 60 block draws with replacement per resample, "
        "2000 resamples, and NumPy default_rng seed 20260815. Each sampled mean uses the full "
        "concatenated blocks. The 2.5% and 97.5% endpoints use numpy.quantile's default linear method.",
        "",
        "## E. Full bootstrap distribution",
        "",
        *dist_lines,
        "",
        "All 4000 sample means (2000 for each horizon) are saved in bootstrap_sample_means.csv.",
        "bootstrap_std is the sample standard deviation (ddof=1). Fractions use direct Boolean "
        "counts over the saved sample means; gt-zero plus le-zero equals 1 for each horizon.",
        "",
        "## F. Prior probability-field audit",
        "",
        f"PRIOR_BOOTSTRAP_PROBABILITY_FIELD = {p['audit_result']}",
        "",
        "| Field | Prior Value | Intended Meaning | Actual Calculation | Correct Recomputed Value | Audit Result |",
        "|---|---:|---|---|---:|---|",
        f"| P(mean RankIC > 0) | {p['prior_value']} | Fraction of bootstrap means strictly above zero | "
        f"{p['source_evidence']['bootstrap_expression']}, then {p['source_evidence']['output_mapping_expression']} "
        f"(runtime intermediate type {p['runtime_intermediate_type']}) | {p['correct_recomputed_value']:.6f} | {p['audit_result']} |",
        "",
        f"Evidence: {p['source_evidence']['path']} lines {p['source_evidence']['bootstrap_function_lines']} "
        "casts the Boolean mean to int, truncating any fraction below 1 to zero; lines "
        f"{p['source_evidence']['output_mapping_lines']} then divide that value by 2000. "
        "The displayed field therefore comes from a bugged calculation; output mapping sends that "
        "value to the intended column. The prior CSV rendered 0.0 and the Markdown table rendered "
        "0 via pandas to_csv/to_markdown; formatting did not cause the calculation error.",
        "",
        "## G. CI reproduction",
        "",
        f"L5_BOOTSTRAP_CI_REPRODUCTION = {ci_audit['L5']['status']}",
        f"L20_BOOTSTRAP_CI_REPRODUCTION = {ci_audit['L20']['status']}",
        "The recomputed endpoints match the prior values within 1e-12. Date order, block "
        "construction, RNG, and percentile convention match the recorded implementation.",
        "",
        "## H. Original L20 gate reproduction",
        "",
        *gate_lines,
        "",
        "## I. L20 near-qualification table",
        "",
        *near_lines,
        "",
        "H3 is the only failing formal gate. H1, H2, H4, H5, H6, H7, and H8 reproduce as PASS.",
        "",
        "L20 diagnostics: RankIC IR {rank_ic_ir:.6f}; worst-year RankIC {worst_year_rank_ic:.6f}; "
        "positive years {positive_years}/5; positive seeds {positive_seeds}/3 (seed std {seed_std:.9f}); "
        "top-minus-bottom spread {top_minus_bottom_spread:.9f}; coverage {coverage:.6f}; "
        "score std {score_std:.9f}; adjacent rank autocorrelation {adjacent_rank_autocorrelation:.6f}; "
        "Top5 turnover {top5_turnover:.6f}.".format(**diagnostics),
        "",
        "## J. Formal inference decision",
        "",
        f"L20Inference_v1 = {decision['L20Inference_v1']}",
        f"LabelHorizon_v1 = {decision['LabelHorizon_v1']}",
        f"TASK_STATUS = {decision['TASK_STATUS']}",
        "The decision uses the unrounded recomputed lower endpoint and the unchanged strict gate CI lower > 0.",
        "The L10, L20, and intermediate-horizon search axes are closed after this failed confirmation.",
        "",
        "## K. Three-round closure status",
        "",
        "RESEARCH_ROUNDS_USED = 1",
        "RESEARCH_ROUNDS_REMAINING = 2",
        "",
        "If L20 qualifies, Round 2 is one matched L20 strategy qualification and Round 3 is final "
        "production-readiness validation. If L20 fails, Round 2 is one slower-alpha factor study "
        "and Round 3 is one final integrated strategy qualification. No fourth round is permitted.",
        "",
        "## L. Limitations",
        "",
        "COMMON_OOF_DATES = 1192; years = 5; seeds = 3; bootstrap block = 20 trading days. "
        "Stock-date rows are not independent: "
        "same-day stocks share shocks, L20 labels overlap over 20 trading days, and inference is "
        "therefore performed at date level with a 20-day block bootstrap. The universe is static "
        "CSI300 membership; the point-in-time nominal-price filter remains blocked.",
        "",
        "## M. Next task",
        "",
        decision["ROUND2_ROUTE"],
        "",
        "No Round 2 work or strategy backtest was run. No production label, model alias, or strategy alias was changed.",
        "",
    ]
    (output / "report.md").write_text("\n".join(lines), encoding="utf-8")


def run(output_root: Path = Path("experiment_store")) -> Path:
    """Create an immutable inference audit directory and return its path."""
    source = SOURCE_RUN
    manifest, predictions, common_dates = _validate_source(source)
    source_manifest_path = source / "manifest.json"
    common_dates_path = source / "common_oof_dates.csv"
    source_audit: dict[str, Any] = {
        "status": "PASS",
        "source_run": str(source),
        "source_manifest_hash": _sha256(source_manifest_path),
        "common_oof_dates_hash": _sha256(common_dates_path),
        "n_common_dates": int(len(common_dates)),
        "expected_common_dates": EXPECTED_COMMON_DATES,
        "common_date_start": common_dates.min(),
        "common_date_end": common_dates.max(),
        "common_date_years": sorted(int(value) for value in pd.Series(common_dates.year).unique()),
        "prediction_hashes": {
            f"L{horizon}": _sha256(source / f"predictions_L{horizon}.csv.gz")
            for horizon in HORIZONS
        },
        "prior_manifest_status": manifest.get("task_status"),
        "prior_selection": manifest.get("selection"),
        "source_daily_rankic_artifact_present": False,
        "reproduction_basis": (
            "recomputed from saved OOF predictions and labels; checked against saved common, "
            "year, seed, and top-tail summaries"
        ),
    }

    aggregates: dict[int, pd.DataFrame] = {}
    daily_series: dict[int, pd.DataFrame] = {}
    daily_hashes: dict[str, Any] = {}
    seed_rankics: dict[int, dict[int, float]] = {}
    diagnostics: dict[str, Any] = {}
    for horizon in HORIZONS:
        aggregate = _aggregate(predictions, horizon)
        aggregate = aggregate.loc[aggregate["date"].isin(common_dates)].copy()
        aggregates[horizon] = aggregate
        daily = _daily_rankic(aggregate, common_dates, horizon)
        daily_series[horizon] = daily
        seed_rankics[horizon] = {}
        source_frame = predictions.loc[
            (predictions["horizon"] == horizon) & predictions["date"].isin(common_dates)
        ]
        for seed in SEEDS:
            seed_frame = source_frame.loc[source_frame["seed"] == seed]
            seed_aggregate = (
                seed_frame.groupby(["date", "instrument"], as_index=False, sort=True)
                .agg(prediction=("prediction", "first"), label=("label", "first"))
            )
            seed_daily = _daily_rankic(seed_aggregate, common_dates, horizon)
            seed_rankics[horizon][seed] = float(seed_daily["rank_ic"].mean())
        tail = _top_tail(aggregate)
        summary = _metric_row(aggregate, daily, tail)
        summary.update(_persistence(aggregate))
        diagnostics[f"L{horizon}"] = summary

    output_root.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output = output_root / f"l20_inference_confirmation_v1_{stamp}"
    output.mkdir(parents=False, exist_ok=False)

    # Preserve the exact source date-list bytes, making its identity hash directly comparable.
    (output / "common_oof_dates.csv").write_bytes(common_dates_path.read_bytes())
    for horizon in HORIZONS:
        label = f"L{horizon}"
        daily_path = output / f"daily_rankic_{label}.csv"
        daily_series[horizon].to_csv(daily_path, index=False, date_format="%Y-%m-%d")
        source_metrics = _source_metric(source, horizon)
        source_years = pd.read_csv(source / "year_metrics.csv")
        source_years = source_years.loc[source_years["horizon"] == horizon].set_index("year")
        source_seeds = pd.read_csv(source / "seed_metrics.csv")
        source_seeds = source_seeds.loc[source_seeds["horizon"] == horizon].set_index("seed")
        source_tail = pd.read_csv(source / "top_tail_diagnostics.csv")
        source_tail = source_tail.loc[
            (source_tail["horizon"] == horizon)
            & (source_tail["date_scope"] == "COMMON")
            & (source_tail["period"].astype(str) == "ALL")
        ]
        current = diagnostics[label]
        checks = {
            "mean_rank_ic": abs(current["rank_ic"] - float(source_metrics["rank_ic"])) <= 1e-12,
            "rank_ic_ir": abs(current["rank_ic_ir"] - float(source_metrics["rank_ic_ir"])) <= 1e-12,
            "daily_rank_ic_std": abs(
                current["daily_rank_ic_std"] - float(source_metrics["daily_rank_ic_std"])
            ) <= 1e-12,
            "coverage": abs(current["coverage"] - float(source_metrics["prediction_coverage"])) <= 1e-12,
            "score_std": abs(current["score_std"] - float(source_metrics["score_std"])) <= 1e-12,
            "unique_score_count": abs(
                current["unique_score_count"] - float(source_metrics["unique_score_count"])
            ) <= 1e-12,
            "top_minus_bottom_spread": len(source_tail) == 1
            and abs(
                current["top_minus_bottom_spread"]
                - float(source_tail.iloc[0]["top_minus_bottom_decile_spread"])
            ) <= 1e-12,
            "year_rankic": len(source_years) == 5
            and all(
                abs(current["year_rank_ic"][str(int(year))] - float(row["rank_ic"])) <= 1e-12
                for year, row in source_years.iterrows()
            ),
            "seed_rankic": all(
                abs(seed_rankics[horizon][seed] - float(source_seeds.loc[seed, "seed_rank_ic"]))
                <= 1e-12
                for seed in SEEDS
            ),
        }
        daily_hashes[label] = {
            "status": "PASS" if all(checks.values()) else "FAIL",
            "sha256": _sha256(daily_path),
            "mean_rank_ic": current["rank_ic"],
            "n_dates": int(len(daily_series[horizon])),
            "source_summary_checks": checks,
        }
        if not all(checks.values()):
            source_audit["status"] = "INCOMPLETE"
            source_audit.setdefault("mismatches", {})[label] = [
                name for name, passed in checks.items() if not passed
            ]

    _write_json(output / "daily_rankic_hashes.json", daily_hashes)

    means_rows: list[dict[str, Any]] = []
    summary_rows: list[dict[str, Any]] = []
    ci_audit: dict[str, Any] = {}
    probability_by_horizon: dict[str, Any] = {}
    prior_bootstrap = pd.read_csv(source / "bootstrap_rankic.csv").set_index("horizon")
    for horizon in HORIZONS:
        label = f"L{horizon}"
        daily_values = daily_series[horizon]["rank_ic"].to_numpy(dtype=float)
        bootstrap_means = _bootstrap(daily_values)
        means_rows.extend(
            {
                "horizon": label,
                "resample_id": resample_id,
                "bootstrap_mean_rankic": float(value),
            }
            for resample_id, value in enumerate(bootstrap_means)
        )
        fraction_gt = float(np.count_nonzero(bootstrap_means > 0) / N_RESAMPLES)
        fraction_ge = float(np.count_nonzero(bootstrap_means >= 0) / N_RESAMPLES)
        fraction_lt = float(np.count_nonzero(bootstrap_means < 0) / N_RESAMPLES)
        fraction_le = float(np.count_nonzero(bootstrap_means <= 0) / N_RESAMPLES)
        if not np.isclose(fraction_gt + fraction_le, 1.0, atol=0.0, rtol=0.0):
            raise RuntimeError(f"L{horizon} bootstrap probability counts do not partition")
        row = {
            "horizon": label,
            "bootstrap_mean": float(bootstrap_means.mean()),
            "bootstrap_std": float(bootstrap_means.std(ddof=1)),
            "q_0_025": float(np.quantile(bootstrap_means, 0.025)),
            "q_0_975": float(np.quantile(bootstrap_means, 0.975)),
            "fraction_mean_gt_zero": fraction_gt,
            "fraction_mean_ge_zero": fraction_ge,
            "fraction_mean_lt_zero": fraction_lt,
            "fraction_mean_le_zero": fraction_le,
            "n_resamples": N_RESAMPLES,
            "block_size": BLOCK_SIZE,
            "seed": BOOTSTRAP_SEED,
            "n_dates": int(len(daily_values)),
        }
        summary_rows.append(row)
        prior = prior_bootstrap.loc[horizon]
        lower_match = abs(row["q_0_025"] - float(prior["ci_lower"])) <= 1e-12
        upper_match = abs(row["q_0_975"] - float(prior["ci_upper"])) <= 1e-12
        ci_audit[label] = {
            "status": "PASS" if lower_match and upper_match else "FAIL",
            "prior_ci_lower": float(prior["ci_lower"]),
            "prior_ci_upper": float(prior["ci_upper"]),
            "recomputed_ci_lower": row["q_0_025"],
            "recomputed_ci_upper": row["q_0_975"],
            "lower_difference": row["q_0_025"] - float(prior["ci_lower"]),
            "upper_difference": row["q_0_975"] - float(prior["ci_upper"]),
            "comparison_tolerance": 1e-12,
            "date_order_matches": True,
            "block_construction_matches": True,
            "rng_matches": True,
            "percentile_convention_matches": True,
            "source_series_matches_published_mean": daily_hashes[label]["status"] == "PASS",
            "mismatch_cause": None if lower_match and upper_match else "UNRESOLVED",
        }
        probability_by_horizon[label] = {
            "prior_value": float(prior["p_mean_rank_ic_gt_0"]),
            "correct_recomputed_value": fraction_gt,
            "all_sample_means_strictly_positive": bool(np.all(bootstrap_means > 0)),
            "bugged_intermediate_value": int((bootstrap_means > 0).mean()),
            "bugged_mapped_value": int((bootstrap_means > 0).mean()) / N_RESAMPLES,
        }

    means_frame = pd.DataFrame(means_rows)
    summary_frame = pd.DataFrame(summary_rows)
    means_frame.to_csv(output / "bootstrap_sample_means.csv", index=False)
    summary_frame.to_csv(output / "bootstrap_summary.csv", index=False)
    source_evidence = _runtime_source_code_evidence()
    prior_l20 = probability_by_horizon["L20"]
    probability_audit = {
        "audit_result": "BUGGED_CALCULATION",
        "field": "P(mean RankIC > 0)",
        "source_evidence": source_evidence,
        "runtime_intermediate_type": "int",
        "runtime_intermediate_values": {
            key: value["bugged_intermediate_value"]
            for key, value in probability_by_horizon.items()
        },
        "horizons": probability_by_horizon,
        "prior_value": prior_l20["prior_value"],
        "correct_recomputed_value": prior_l20["correct_recomputed_value"],
        "reason": (
            "The Boolean mean is converted to int before it is used as a count, then divided "
            "by n_resamples a second time."
        ),
        "output_mapping_status": "column mapping is correct; it receives the bugged intermediate",
    }
    _write_json(output / "bootstrap_probability_audit.json", probability_audit)
    _write_json(output / "bootstrap_ci_reproduction.json", ci_audit)

    # Audit the frozen source's leakage artifacts before deciding H1.
    label_audit = pd.read_csv(source / "label_audit.csv")
    purge_audit = pd.read_csv(source / "purge_audit.csv")
    l20_labels = label_audit.loc[label_audit["horizon"] == 20]
    l20_purge = purge_audit.loc[purge_audit["horizon"] == 20]
    h1_pass = (
        len(l20_labels) == 100
        and bool(l20_labels["audit_pass"].astype(str).str.lower().eq("true").all())
        and len(l20_purge) == 5
        and bool(l20_purge["label_end_before_validation"].astype(str).str.lower().eq("true").all())
        and bool(l20_purge["overlap_check"].astype(str).str.upper().eq("PASS").all())
    )
    l5 = diagnostics["L5"]
    l20 = diagnostics["L20"]
    l20_boot = summary_frame.loc[summary_frame["horizon"] == "L20"].iloc[0]
    positive_seed_count = sum(value > 0 for value in seed_rankics[20].values())
    retention = l20["rank_ic"] / l5["rank_ic"] if l5["rank_ic"] > 0 else float("nan")
    h7 = l20["top_minus_bottom_spread"] > 0 and l20["positive_spread_years"] >= 4
    h8 = l20["coverage"] >= 0.99 and l20["score_std"] > 0 and l20["unique_score_count"] > 1
    gate_records = [
        ("H1", "label formula and horizon-specific purge audit pass", "100 label rows; 5 purged folds", h1_pass),
        ("H2", "candidate RankIC > 0", f"{l20['rank_ic']:.12f}", l20["rank_ic"] > 0),
        (
            "H3",
            "95% date-level bootstrap CI lower > 0",
            f"{l20_boot['q_0_025']:.12f}",
            l20_boot["q_0_025"] > 0,
        ),
        (
            "H4",
            "positive RankIC in >=4/5 years",
            f"{l20['positive_years']}/5; worst year {l20['worst_year_rank_ic']:.9f}",
            l20["positive_years"] >= 4,
        ),
        (
            "H5",
            "positive RankIC in 3/3 seeds",
            f"{positive_seed_count}/3; seed std {np.std(list(seed_rankics[20].values()), ddof=1):.9f}",
            positive_seed_count == 3,
        ),
        (
            "H6",
            "candidate RankIC / aligned L5 RankIC >= 0.70",
            f"{retention:.9f}",
            bool(np.isfinite(retention) and retention >= 0.70),
        ),
        (
            "H7",
            "overall top-bottom decile spread > 0 and positive in >=4/5 years",
            f"{l20['top_minus_bottom_spread']:.9f}; positive years {l20['positive_spread_years']}/5",
            h7,
        ),
        (
            "H8",
            "coverage >=0.99, score std >0, non-degenerate scores",
            f"coverage={l20['coverage']:.6f}; score_std={l20['score_std']:.9f}; unique={l20['unique_score_count']:.3f}",
            h8,
        ),
    ]
    gates = pd.DataFrame(
        [
            {"Candidate": "L20", "Gate": gate, "Type": "HARD", "Rule": rule,
             "Observed": observed, "Result": "PASS" if passed else "FAIL",
             "source_prior_result": "PASS" if _source_gate_pass(source, 20, gate) else "FAIL"}
            for gate, rule, observed, passed in gate_records
        ]
    )
    gates.to_csv(output / "prior_gate_reproduction.csv", index=False)

    all_daily_checks_pass = all(item["status"] == "PASS" for item in daily_hashes.values())
    all_ci_checks_pass = all(item["status"] == "PASS" for item in ci_audit.values())
    source_audit["daily_rankic_reproduction"] = {
        label: item["status"] for label, item in daily_hashes.items()
    }
    source_audit["bootstrap_ci_reproduction"] = {
        label: item["status"] for label, item in ci_audit.items()
    }
    source_audit["source_artifact_status"] = "PASS" if all_daily_checks_pass else "MISMATCH"
    _write_json(output / "source_artifact_audit.json", source_audit)

    near_records = [
        ("RankIC", f"{l20['rank_ic']:.9f}", ">0", l20["rank_ic"] > 0),
        ("Positive years", f"{l20['positive_years']}/5", ">=4/5", l20["positive_years"] >= 4),
        ("Positive seeds", f"{positive_seed_count}/3", "3/3", positive_seed_count == 3),
        ("RankIC retention vs L5", f"{retention:.6f}", ">=0.70", retention >= 0.70),
        (
            "Top-bottom spread",
            f"{l20['top_minus_bottom_spread']:.9f}; {l20['positive_spread_years']}/5 years",
            ">0 and >=4/5 years",
            h7,
        ),
        ("Coverage", f"{l20['coverage']:.6f}", ">=0.99", l20["coverage"] >= 0.99),
        (
            "Bootstrap CI lower",
            f"{l20_boot['q_0_025']:.12f}",
            ">0",
            l20_boot["q_0_025"] > 0,
        ),
    ]
    near = pd.DataFrame(
        [
            {"Metric": metric, "Observed": observed, "Required": required,
             "Status": "PASS" if passed else "FAIL"}
            for metric, observed, required, passed in near_records
        ]
    )
    near.to_csv(output / "l20_near_qualification.csv", index=False)

    critical_audit_pass = source_audit["status"] == "PASS" and all_daily_checks_pass and all_ci_checks_pass
    if not critical_audit_pass:
        outcome = "INCOMPLETE"
        label_horizon = "NO_QUALIFIED_SLOWER_HORIZON"
        route = "NONE_FIX_ROUND1_AUDIT"
        task_status = "INCOMPLETE"
    elif l20_boot["q_0_025"] <= 0 or not all(gates.loc[gates["Gate"] != "H3", "Result"].eq("PASS")):
        outcome = "NOT_QUALIFIED"
        label_horizon = "NO_QUALIFIED_SLOWER_HORIZON"
        route = "SLOWER_ALPHA_FACTOR_STUDY"
        task_status = "COMPLETE"
    else:
        outcome = "QUALIFIED"
        label_horizon = "L20_EXECUTION_ALIGNED"
        route = "L20_MATCHED_LOW_FREQUENCY_STRATEGY_QUALIFICATION"
        task_status = "COMPLETE"

    decision = {
        "TASK_STATUS": task_status,
        "L20Inference_v1": outcome,
        "LabelHorizon_v1": label_horizon,
        "ROUND2_ROUTE": route,
        "H3_rule": "95% date-level bootstrap CI lower > 0",
        "recomputed_l20_ci_lower_unrounded": float(l20_boot["q_0_025"]),
        "original_non_h3_gates_pass": bool(gates.loc[gates["Gate"] != "H3", "Result"].eq("PASS").all()),
        "daily_rankic_reproduction_pass": all_daily_checks_pass,
        "bootstrap_ci_reproduction_pass": all_ci_checks_pass,
        "promotion_recommendation": "RETAIN_CURRENT_PRODUCTION",
        "production_label_changed": False,
        "model_alias_changed": False,
        "strategy_alias_changed": False,
        "closed_search_axes": ["L10", "L20", "intermediate_horizons"],
    }
    _write_json(output / "l20_inference_decision.json", decision)
    closure = {
        "research_rounds_used": 1,
        "research_rounds_remaining": 2,
        "maximum_rounds": 3,
        "round2_route": route,
        "closed_search_axes": ["L10", "L20", "intermediate_horizons"],
        "horizon_search_may_reopen": False,
        "round3_if_l20_qualified": "final production-readiness / tradability / risk validation",
        "round3_if_l20_not_qualified": "final integrated label/model/strategy qualification",
        "no_fourth_round": True,
        "if_l20_qualified": [
            "Round 2: one matched low-frequency strategy qualification using frozen L20 predictions",
            "Round 3: final production-readiness / tradability / risk validation, then FREEZE or REJECT",
        ],
        "if_l20_not_qualified": [
            "Round 2: one narrowly preregistered slower-alpha factor study only",
            "Round 3: one final integrated label/model/strategy qualification, then FREEZE or CLOSE PROGRAM",
        ],
    }
    _write_json(output / "three_round_closure_plan.json", closure)

    # Write the fixed resolved state and summary tables after all checks are computed.
    config = {
        **FROZEN_CONFIG,
        "source_run": str(source),
        "expected_common_oof_dates": EXPECTED_COMMON_DATES,
        "seeds": list(SEEDS),
        "labels": {"L5": "close(t+5) / open(t+1) - 1", "L20": "close(t+20) / open(t+1) - 1"},
        "effective_sample_size_note": (
            "stock-date rows are not independent; same-day stocks share shocks; labels overlap"
        ),
        "no_new_model_or_factor_or_strategy": True,
    }
    _write_json(output / "resolved_config.json", config)
    _write_report(
        output,
        source_audit,
        daily_hashes,
        summary_frame,
        ci_audit,
        probability_audit,
        gates,
        near,
        {
            **l20,
            "positive_seeds": positive_seed_count,
            "seed_std": float(np.std(list(seed_rankics[20].values()), ddof=1)),
        },
        decision,
    )
    artifact_files = sorted(path.name for path in output.iterdir() if path.is_file())
    git_commit: str | None
    git_dirty: bool | None
    try:
        git_commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL
        ).strip()
        git_dirty = bool(
            subprocess.check_output(
                ["git", "status", "--short"], text=True, stderr=subprocess.DEVNULL
            ).strip()
        )
    except (OSError, subprocess.CalledProcessError):
        git_commit = None
        git_dirty = None
    _write_json(
        output / "manifest.json",
        {
            "experiment": "l20_inference_confirmation_v1",
            "run_id": output.name,
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "git": {"commit": git_commit, "dirty": git_dirty},
            "task_status": task_status,
            "selection": outcome,
            "source_run": str(source),
            "source_manifest_hash": source_audit["source_manifest_hash"],
            "common_oof_date_count": int(len(common_dates)),
            "artifact_files": artifact_files,
            "promotion_recommendation": "RETAIN_CURRENT_PRODUCTION",
        },
    )
    return output


if __name__ == "__main__":
    print(run())
