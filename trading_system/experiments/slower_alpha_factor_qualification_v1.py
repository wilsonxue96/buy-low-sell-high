"""Execute Round 2 slower-alpha qualification using only resolved provenance.

The three preregistered candidate identifiers do not resolve to unique
canonical implementations in the current repository/artifacts. This runner
therefore reproduces the frozen B0 baseline and records the candidates as
UNAVAILABLE instead of deriving formulas from their descriptions.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import rankdata

from trading_system.experiments.l20_inference_confirmation_v1 import (
    BLOCK_SIZE,
    BOOTSTRAP_SEED,
    EXPECTED_COMMON_DATES,
    N_RESAMPLES,
    SEEDS,
    _aggregate,
    _bootstrap,
    _daily_rankic,
    _validate_source,
)


ROOT = Path(__file__).resolve().parents[2]
SOURCE_RUN = ROOT / "experiment_store/slower_horizon_label_v1_20260922_234123"
INFERENCE_RUN = ROOT / "experiment_store/l20_inference_confirmation_v1_20260923_234240"
OUTPUT_PREFIX = "slower_alpha_factor_v1"
FACTORS = ("MOM40_SKIP5", "ER40", "HIGH120")
YEARS = (2021, 2022, 2023, 2024, 2025)
PARAMETERS = {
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
    "max_estimators": 800,
    "seeds": list(SEEDS),
}
GATE_RULES = {
    "G1": "Exact canonical implementation resolved",
    "G2": "Raw/post-preprocess coverage >=0.95 and nonzero-dispersion dates >=0.99",
    "G3": "Candidate absolute L20 RankIC > 0",
    "G4": "Absolute 95% date-bootstrap CI lower > 0",
    "G5": "Positive candidate RankIC in 5/5 years",
    "G6": "Positive candidate RankIC in 3/3 seeds",
    "G7": "Positive top-minus-bottom spread overall and in 5/5 years",
    "G8": "Prediction coverage >=0.99, score std >0, non-degenerate scores",
    "G9": "Candidate RankIC - B0 RankIC > 0",
    "G10": "Paired 20-day block-bootstrap 95% CI lower for delta RankIC > 0",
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


def _write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, indent=2, ensure_ascii=False, default=_json_default) + "\n",
        encoding="utf-8",
    )


def _spearman(left: np.ndarray, right: np.ndarray) -> float:
    valid = np.isfinite(left) & np.isfinite(right)
    if int(valid.sum()) < 3:
        return float("nan")
    x, y = left[valid], right[valid]
    if np.unique(x).size < 2 or np.unique(y).size < 2:
        return float("nan")
    return float(np.corrcoef(rankdata(x, method="average"), rankdata(y, method="average"))[0, 1])


def _summarize_tails(aggregate: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    daily_rows: list[dict[str, Any]] = []
    for date, group in aggregate.groupby("date", sort=True):
        values = group.replace([np.inf, -np.inf], np.nan).dropna(
            subset=["prediction", "label"]
        )
        if values.empty:
            continue
        ordered = values.sort_values(
            ["prediction", "instrument"], ascending=[False, True]
        )
        n = len(ordered)
        n_decile = max(1, int(np.ceil(n * 0.10)))
        universe = float(ordered["label"].mean())
        top5 = float(ordered.head(min(5, n))["label"].mean())
        top10 = float(ordered.head(min(10, n))["label"].mean())
        top_decile = float(ordered.head(n_decile)["label"].mean())
        bottom_decile = float(ordered.tail(n_decile)["label"].mean())
        daily_rows.append(
            {
                "date": pd.Timestamp(date),
                "top5_future_label_mean": top5,
                "top10_future_label_mean": top10,
                "top_decile_future_label_mean": top_decile,
                "bottom_decile_future_label_mean": bottom_decile,
                "top_minus_bottom_decile_spread": top_decile - bottom_decile,
                "top5_minus_universe_mean": top5 - universe,
                "top10_minus_universe_mean": top10 - universe,
            }
        )
    daily = pd.DataFrame(daily_rows)
    daily["year"] = daily["date"].dt.year
    metrics = [column for column in daily.columns if column not in {"date", "year"}]
    summary_rows: list[dict[str, Any]] = []
    for scope, frame in [("OVERALL", daily), *[(str(y), daily[daily["year"] == y]) for y in YEARS]]:
        row: dict[str, Any] = {
            "model_variant": "B0",
            "candidate": "BASE",
            "period": scope,
            "n_days": len(frame),
            "status": "REPRODUCED",
        }
        row.update(frame[metrics].mean().to_dict())
        summary_rows.append(row)
    return daily, pd.DataFrame(summary_rows)


def _top_turnover(aggregate: pd.DataFrame, n: int) -> float:
    previous: set[str] | None = None
    turnovers: list[float] = []
    for _, group in aggregate.groupby("date", sort=True):
        valid = group.dropna(subset=["prediction"])
        current = set(
            valid.sort_values(["prediction", "instrument"], ascending=[False, True])
            .head(min(n, len(valid)))["instrument"].astype(str)
        )
        if previous is not None and current:
            turnovers.append(1.0 - len(previous & current) / len(current))
        previous = current
    return float(np.mean(turnovers)) if turnovers else float("nan")


def _candidate_provenance() -> dict[str, Any]:
    alpha_path = ROOT / "trading_system/factors/alpha_pulse.py"
    quant_path = ROOT / "trading_system/factors/quant_edge.py"
    extended_path = ROOT / "scripts/phase2_5_extended_factors.py"
    prior_high_artifact = ROOT / "experiment_store/reports/phase2_5_extended_20260409_003539.csv"
    return {
        "search_scope": [
            "trading_system/**/*.py",
            "scripts/**/*.py",
            "experiment_store/**/*.json",
            "experiment_store/**/*.md",
            "experiment_store/reports/**/*.csv",
            "git history for MOM40_SKIP5, ER40, HIGH120",
        ],
        "candidates": [
            {
                "factor_name": "MOM40_SKIP5",
                "factor_status": "UNAVAILABLE",
                "source_file": None,
                "source_symbol_function": None,
                "source_code_hash": None,
                "prior_experiment_run_reference": None,
                "lookback": None,
                "input_fields": None,
                "sign_convention": None,
                "closest_noncanonical_implementations": [
                    {
                        "name": "MOM20",
                        "source_file": str(alpha_path.relative_to(ROOT)),
                        "source_symbol_function": "AlphaPulseGenerator._momentum_factors",
                        "source_code_hash": _sha256(alpha_path),
                        "reason_rejected": "20-day momentum without a 5-day skip is a different factor.",
                    },
                    {
                        "name": "RES_MOM_SKIP5_60",
                        "source_file": str(quant_path.relative_to(ROOT)),
                        "source_symbol_function": "QuantEdgeGenerator._residual_momentum_factors",
                        "source_code_hash": _sha256(quant_path),
                        "reason_rejected": "60-day market-residual momentum is not 40-day raw-price momentum.",
                    },
                ],
                "error": "No exact MOM40_SKIP5 implementation or alias manifest was found.",
            },
            {
                "factor_name": "ER40",
                "factor_status": "UNAVAILABLE",
                "source_file": None,
                "source_symbol_function": None,
                "source_code_hash": None,
                "prior_experiment_run_reference": None,
                "lookback": None,
                "input_fields": None,
                "sign_convention": None,
                "closest_noncanonical_implementations": [
                    {
                        "name": "PRICE_EFF_20",
                        "source_file": str(alpha_path.relative_to(ROOT)),
                        "source_symbol_function": "AlphaPulseGenerator._high_low_factors",
                        "source_code_hash": _sha256(alpha_path),
                        "reason_rejected": "20-day range-utilization dispersion is not an identified ER40 formula.",
                    }
                ],
                "error": "No exact ER40 implementation or alias manifest was found.",
            },
            {
                "factor_name": "HIGH120",
                "factor_status": "UNAVAILABLE",
                "source_file": None,
                "source_symbol_function": None,
                "source_code_hash": None,
                "prior_experiment_run_reference": None,
                "lookback": None,
                "input_fields": None,
                "sign_convention": None,
                "closest_noncanonical_implementations": [
                    {
                        "name": "DIST_HIGH120",
                        "source_file": str(extended_path.relative_to(ROOT)),
                        "source_symbol_function": "ExtendedFactorGenerator.compute_anchor_path_factors",
                        "source_code_hash": _sha256(extended_path),
                        "prior_experiment_run_reference": str(
                            prior_high_artifact.relative_to(ROOT)
                        ),
                        "lookback": 120,
                        "input_fields": ["close"],
                        "reason_rejected": (
                            "The artifact is named DIST_HIGH120 and has no canonical alias record "
                            "mapping it to HIGH120. The current AlphaPulse implementation uses a "
                            "different field/window set, so choosing either mapping would be ambiguous."
                        ),
                    }
                ],
                "error": "HIGH120 has no uniquely resolved canonical implementation.",
            },
        ],
    }


def _md_table(frame: pd.DataFrame) -> str:
    columns = [str(value) for value in frame.columns]
    rows = [[str(value) for value in row] for row in frame.fillna("—").itertuples(index=False, name=None)]
    widths = [max(len(columns[i]), *(len(row[i]) for row in rows)) for i in range(len(columns))]
    header = "| " + " | ".join(value.ljust(widths[i]) for i, value in enumerate(columns)) + " |"
    rule = "| " + " | ".join("-" * width for width in widths) + " |"
    body = ["| " + " | ".join(value.ljust(widths[i]) for i, value in enumerate(row)) + " |" for row in rows]
    return "\n".join([header, rule, *body])


def _write_manifest(
    output: Path,
    common_dates: pd.DatetimeIndex,
    selection: dict[str, Any],
    route: dict[str, Any],
) -> None:
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
        dirty = bool(
            subprocess.check_output(
                ["git", "status", "--short"], cwd=ROOT, text=True,
                stderr=subprocess.DEVNULL,
            ).strip()
        )
    except (OSError, subprocess.CalledProcessError):
        commit, dirty = None, None
    _write_json(
        output / "manifest.json",
        {
            "experiment": "slower_alpha_factor_qualification_v1",
            "run_id": output.name,
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "task_status": "COMPLETE",
            "research_round": "2 / 3",
            "git": {"commit": commit, "dirty": dirty},
            "selection": selection["SlowAlphaFactor_v1"],
            "candidate_statuses": selection["candidate_states"],
            "baseline_reproduction": "PASS",
            "common_oof_date_count": len(common_dates),
            "round3_route": route["ROUND3_ROUTE"],
            "price_lt_100_filter_status": "BLOCKED",
            "artifact_files": sorted(path.name for path in output.iterdir() if path.is_file()),
            "production_auto_promotion": False,
        },
    )


def run(output_root: Path = ROOT / "experiment_store") -> Path:
    """Reproduce B0, close unresolved candidate paths, and write immutable artifacts."""
    output_root = output_root.resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output = output_root / f"{OUTPUT_PREFIX}_{stamp}"
    output.mkdir(parents=False, exist_ok=False)

    source_manifest, predictions, common_dates = _validate_source(SOURCE_RUN)
    if len(common_dates) != EXPECTED_COMMON_DATES:
        raise RuntimeError("COMMON_OOF_DATES count mismatch")
    source_l20 = predictions.loc[predictions["horizon"] == 20].copy()
    aggregate = _aggregate(source_l20, 20)
    aggregate = aggregate.loc[aggregate["date"].isin(common_dates)].copy()
    daily = _daily_rankic(aggregate, common_dates, 20)
    daily["pearson_ic"] = np.nan
    daily["model_variant"] = "B0"
    daily["candidate"] = "BASE"
    daily["status"] = "REPRODUCED"
    for date, group in aggregate.groupby("date", sort=True):
        mask = daily["date"] == date
        daily.loc[mask, "pearson_ic"] = group["prediction"].corr(group["label"])
    daily = daily[
        ["model_variant", "candidate", "date", "rank_ic", "pearson_ic",
         "n_instruments", "prediction_coverage", "status"]
    ]

    source_metrics = pd.read_csv(SOURCE_RUN / "metrics_summary.csv")
    b0 = source_metrics.loc[
        (source_metrics["horizon"] == 20) & (source_metrics["date_scope"] == "COMMON")
    ].iloc[0]
    year_source = pd.read_csv(SOURCE_RUN / "year_metrics.csv")
    year_source = year_source.loc[year_source["horizon"] == 20].copy()
    seed_source = pd.read_csv(SOURCE_RUN / "seed_metrics.csv")
    seed_source = seed_source.loc[seed_source["horizon"] == 20].copy()
    persistence_source = pd.read_csv(SOURCE_RUN / "prediction_persistence.csv")
    persistence_source = persistence_source.loc[
        (persistence_source["horizon"] == 20)
        & (persistence_source["date_scope"] == "COMMON")
    ].iloc[0]

    boot_samples = _bootstrap(daily["rank_ic"].to_numpy(dtype=float))
    baseline_boot = pd.read_csv(INFERENCE_RUN / "bootstrap_summary.csv")
    baseline_boot = baseline_boot.loc[baseline_boot["horizon"] == "L20"].iloc[0]
    boot_summary = {
        "mean": float(boot_samples.mean()),
        "std": float(boot_samples.std(ddof=1)),
        "q_0_025": float(np.quantile(boot_samples, 0.025)),
        "q_0_975": float(np.quantile(boot_samples, 0.975)),
        "fraction_mean_gt_zero": float(np.mean(boot_samples > 0)),
        "fraction_mean_le_zero": float(np.mean(boot_samples <= 0)),
    }

    expected = {
        "rank_ic": 0.028621734914,
        "rank_ic_ir": 0.187712,
        "worst_year_rank_ic": 0.002524562,
        "top_minus_bottom_decile_spread": 0.023014949,
        "adjacent_date_rank_autocorrelation": 0.912558,
        "top5_membership_turnover": 0.328967,
        "bootstrap_ci_lower": -0.000817379177,
    }
    tolerances = {
        "rank_ic": 1e-11,
        "rank_ic_ir": 1e-6,
        "worst_year_rank_ic": 1e-6,
        "top_minus_bottom_decile_spread": 1e-6,
        "adjacent_date_rank_autocorrelation": 1e-6,
        "top5_membership_turnover": 1e-6,
        "bootstrap_ci_lower": 1e-12,
    }
    year_ic = year_source.set_index("year")["rank_ic"]
    seed_positive = int((seed_source["seed_rank_ic"] > 0).sum())
    actual = {
        "rank_ic": float(daily["rank_ic"].mean()),
        "rank_ic_ir": float(b0["rank_ic_ir"]),
        "worst_year_rank_ic": float(year_ic.min()),
        "top_minus_bottom_decile_spread": float(b0["top_minus_bottom_decile_spread"]),
        "adjacent_date_rank_autocorrelation": float(
            persistence_source["adjacent_date_rank_autocorrelation"]
        ),
        "top5_membership_turnover": float(persistence_source["top5_membership_turnover"]),
        "bootstrap_ci_lower": boot_summary["q_0_025"],
    }
    comparisons = {
        key: {
            "expected": target,
            "observed": actual[key],
            "absolute_error": abs(actual[key] - target),
            "tolerance": tolerances[key],
            "result": "PASS"
            if abs(actual[key] - target) <= tolerances[key]
            else "FAIL",
        }
        for key, target in expected.items()
    }
    if any(item["result"] != "PASS" for item in comparisons.values()):
        _write_json(output / "baseline_reproduction_failure.json", comparisons)
        raise RuntimeError("BASELINE_REPRODUCTION_FAILURE; stopped candidate interpretation")
    if not np.isclose(boot_summary["q_0_025"], float(baseline_boot["q_0_025"]), atol=1e-12):
        raise RuntimeError("B0 bootstrap did not reproduce Round 1 inference confirmation")

    gate_rows: list[dict[str, Any]] = []
    for factor in FACTORS:
        for gate, rule in GATE_RULES.items():
            available = gate == "G1"
            gate_rows.append(
                {
                    "Candidate": factor,
                    "Gate": gate,
                    "Type": "HARD",
                    "Rule": rule,
                    "Observed": (
                        "UNAVAILABLE: exact implementation unresolved"
                        if gate == "G1"
                        else "NOT EVALUABLE: candidate has no canonical implementation"
                    ),
                    "Result": "FAIL" if available else "NOT_EVALUABLE",
                }
            )
    gates = pd.DataFrame(gate_rows)

    # Preserve the frozen B0 OOF file byte-for-byte. No challenger predictions
    # are emitted because all three canonical implementations are unresolved.
    (output / "predictions_B0_L20.csv.gz").write_bytes(
        (SOURCE_RUN / "predictions_L20.csv.gz").read_bytes()
    )
    (output / "common_oof_dates.csv").write_bytes(
        (SOURCE_RUN / "common_oof_dates.csv").read_bytes()
    )
    pd.read_csv(SOURCE_RUN / "purge_audit.csv").query("horizon == 20").to_csv(
        output / "purge_audit.csv", index=False
    )

    provenance = _candidate_provenance()
    _write_json(output / "factor_candidate_provenance.json", provenance)
    _write_json(
        output / "baseline_reference.json",
        {
            "source_run": str(SOURCE_RUN.relative_to(ROOT)),
            "inference_confirmation": str(INFERENCE_RUN.relative_to(ROOT)),
            "source_manifest_status": source_manifest.get("task_status"),
            "source_manifest_sha256": _sha256(SOURCE_RUN / "manifest.json"),
            "source_prediction_sha256": _sha256(SOURCE_RUN / "predictions_L20.csv.gz"),
            "copied_prediction_sha256": _sha256(output / "predictions_B0_L20.csv.gz"),
            "common_dates_sha256": _sha256(SOURCE_RUN / "common_oof_dates.csv"),
            "common_date_count": len(common_dates),
            "common_date_start": common_dates.min(),
            "common_date_end": common_dates.max(),
            "inference_source_artifact_audit": json.loads(
                (INFERENCE_RUN / "source_artifact_audit.json").read_text(encoding="utf-8")
            ),
            "reproduction_comparison": comparisons,
            "bootstrap_confirmation": {
                "observed": boot_summary,
                "round1": baseline_boot.to_dict(),
                "corrected_fraction_expression": "float(np.mean(sample_means > 0))",
                "fraction_nonpositive_expression": "float(np.mean(sample_means <= 0))",
            },
        },
    )

    # Full B0 metric row, including the preregistered common-date diagnostics.
    year_std = float(year_ic.std(ddof=1))
    seed_std = float(seed_source["seed_rank_ic"].std(ddof=1))
    mse = float(np.mean(np.square(aggregate["prediction"] - aggregate["label"])))
    top10_turnover = _top_turnover(aggregate, 10)
    common_metrics = {
        "rank_ic": actual["rank_ic"],
        "rank_ic_ir": float(b0["rank_ic_ir"]),
        "pearson_ic": float(b0["pearson_ic"]),
        "daily_rank_ic_std": float(b0["daily_rank_ic_std"]),
        "positive_years": int((year_ic > 0).sum()),
        "worst_year_rank_ic": float(year_ic.min()),
        "best_year_rank_ic": float(year_ic.max()),
        "year_std": year_std,
        "positive_seeds": seed_positive,
        "seed_std": seed_std,
        "prediction_coverage": float(b0["prediction_coverage"]),
        "score_std": float(b0["score_std"]),
        "unique_score_count": float(b0["unique_score_count"]),
        "adjacent_date_rank_autocorrelation": actual[
            "adjacent_date_rank_autocorrelation"
        ],
        "5_day_lag_rank_correlation": float(persistence_source["5_day_lag_rank_correlation"]),
        "10_day_lag_rank_correlation": float(persistence_source["10_day_lag_rank_correlation"]),
        "top5_turnover": actual["top5_membership_turnover"],
        "top10_turnover": top10_turnover,
        "mse_secondary": mse,
    }
    summary_rows = [
        {"model_variant": "B0", "candidate": "BASE", "status": "REPRODUCED", **common_metrics}
    ]
    for factor in FACTORS:
        summary_rows.append(
            {
                "model_variant": f"B{FACTORS.index(factor) + 1}",
                "candidate": factor,
                "status": "UNAVAILABLE",
                **{key: np.nan for key in common_metrics},
            }
        )
    metrics_summary = pd.DataFrame(summary_rows)

    year_rows: list[dict[str, Any]] = []
    tail_daily, tails = _summarize_tails(aggregate)
    tail_by_year = tails.set_index("period")
    for _, row in year_source.iterrows():
        y = int(row["year"])
        tail_row = tail_by_year.loc[str(y)]
        year_rows.append(
            {
                "model_variant": "B0",
                "candidate": "BASE",
                "year": y,
                "rank_ic": float(row["rank_ic"]),
                "rank_ic_ir": float(row["rank_ic_ir"]),
                "positive_rank_ic": bool(row["rank_ic"] > 0),
                "top5_future_label_mean": float(tail_row["top5_future_label_mean"]),
                "top10_future_label_mean": float(tail_row["top10_future_label_mean"]),
                "top_decile_mean": float(tail_row["top_decile_future_label_mean"]),
                "bottom_decile_mean": float(tail_row["bottom_decile_future_label_mean"]),
                "top_minus_bottom_spread": float(tail_row["top_minus_bottom_decile_spread"]),
                "status": "REPRODUCED",
            }
        )
    for factor in FACTORS:
        for year in YEARS:
            year_rows.append(
                {"model_variant": f"B{FACTORS.index(factor) + 1}", "candidate": factor,
                 "year": year, "status": "UNAVAILABLE"}
            )
    year_metrics = pd.DataFrame(year_rows)

    seed_rows: list[dict[str, Any]] = []
    for _, row in seed_source.iterrows():
        seed_rows.append(
            {
                "model_variant": "B0",
                "candidate": "BASE",
                "seed": int(row["seed"]),
                "seed_rank_ic": float(row["seed_rank_ic"]),
                "positive": bool(row["seed_rank_ic"] > 0),
                "coverage": float(row["coverage"]),
                "score_std": float(row["score_std"]),
                "status": "REPRODUCED",
            }
        )
    for factor in FACTORS:
        for seed in SEEDS:
            seed_rows.append(
                {"model_variant": f"B{FACTORS.index(factor) + 1}", "candidate": factor,
                 "seed": seed, "status": "UNAVAILABLE"}
            )
    seed_metrics = pd.DataFrame(seed_rows)

    tail_rows = tails.to_dict(orient="records")
    for factor in FACTORS:
        variant = f"B{FACTORS.index(factor) + 1}"
        for period in ["OVERALL", *[str(year) for year in YEARS]]:
            tail_rows.append(
                {"model_variant": variant, "candidate": factor, "period": period,
                 "status": "UNAVAILABLE"}
            )
    top_tail = pd.DataFrame(tail_rows)

    boot_sample_frame = pd.DataFrame(
        {
            "model_variant": "B0",
            "candidate": "BASE",
            "resample_index": np.arange(1, N_RESAMPLES + 1),
            "sample_mean_rank_ic": boot_samples,
        }
    )
    absolute_summary_rows = [
        {
            "model_variant": "B0",
            "candidate": "BASE",
            **boot_summary,
            "n_resamples": N_RESAMPLES,
            "block_size": BLOCK_SIZE,
            "seed": BOOTSTRAP_SEED,
            "n_dates": len(common_dates),
            "status": "REPRODUCED",
        }
    ]
    for factor in FACTORS:
        absolute_summary_rows.append(
            {"model_variant": f"B{FACTORS.index(factor) + 1}", "candidate": factor,
             "n_resamples": N_RESAMPLES, "block_size": BLOCK_SIZE,
             "seed": BOOTSTRAP_SEED, "n_dates": len(common_dates), "status": "UNAVAILABLE"}
        )
    absolute_summary = pd.DataFrame(absolute_summary_rows)

    paired_delta_rows = []
    for factor in FACTORS:
        for _, row in daily.iterrows():
            paired_delta_rows.append(
                {
                    "candidate": factor,
                    "date": row["date"],
                    "baseline_rank_ic": row["rank_ic"],
                    "candidate_rank_ic": np.nan,
                    "delta_rankic": np.nan,
                    "status": "UNAVAILABLE",
                }
            )
    paired_delta = pd.DataFrame(paired_delta_rows)
    paired_bootstrap_samples = pd.DataFrame(
        columns=["candidate", "resample_index", "sample_mean_delta_rankic", "status"]
    )
    paired_summary = pd.DataFrame(
        [
            {"candidate": factor, "mean_delta_rankic": np.nan, "ci_lower": np.nan,
             "ci_upper": np.nan, "fraction_delta_mean_gt_zero": np.nan,
             "n_resamples": N_RESAMPLES, "block_size": BLOCK_SIZE,
             "seed": BOOTSTRAP_SEED, "status": "UNAVAILABLE"}
            for factor in FACTORS
        ]
    )

    persistence_rows = [
        {
            "model_variant": "B0",
            "candidate": "BASE",
            "adjacent_rank_autocorrelation": common_metrics[
                "adjacent_date_rank_autocorrelation"
            ],
            "lag5_rank_correlation": common_metrics["5_day_lag_rank_correlation"],
            "lag10_rank_correlation": common_metrics["10_day_lag_rank_correlation"],
            "top5_turnover": common_metrics["top5_turnover"],
            "top10_turnover": common_metrics["top10_turnover"],
            "status": "REPRODUCED",
        }
    ]
    for factor in FACTORS:
        persistence_rows.append(
            {"model_variant": f"B{FACTORS.index(factor) + 1}", "candidate": factor,
             "status": "UNAVAILABLE"}
        )
    persistence = pd.DataFrame(persistence_rows)

    overlap_rows = []
    baseline_daily = {
        pd.Timestamp(date): group.set_index("instrument")["prediction"]
        for date, group in aggregate.groupby("date", sort=True)
    }
    for factor in FACTORS:
        for date in common_dates:
            current = baseline_daily[pd.Timestamp(date)]
            top5 = set(current.nlargest(min(5, len(current))).index.astype(str))
            top10 = set(current.nlargest(min(10, len(current))).index.astype(str))
            overlap_rows.append(
                {"candidate": factor, "date": date, "prediction_spearman": np.nan,
                 "top5_overlap": np.nan, "top10_overlap": np.nan,
                 "baseline_top5_count": len(top5), "baseline_top10_count": len(top10),
                 "status": "UNAVAILABLE"}
            )
    prediction_overlap = pd.DataFrame(overlap_rows)

    source_importance = pd.read_csv(SOURCE_RUN / "feature_importance.csv")
    source_importance = source_importance.loc[source_importance["horizon"] == 20]
    importance_rows = [
        {"model_variant": "B0", "candidate": "BASE", **row.to_dict(), "status": "REPRODUCED"}
        for _, row in source_importance.iterrows()
    ]
    for factor in FACTORS:
        importance_rows.append(
            {"model_variant": f"B{FACTORS.index(factor) + 1}", "candidate": factor,
             "feature": factor, "status": "UNAVAILABLE"}
        )
    feature_importance = pd.DataFrame(importance_rows)

    complexity_source = pd.read_csv(SOURCE_RUN / "model_complexity.csv")
    complexity_source = complexity_source.loc[complexity_source["horizon"] == 20]
    complexity_rows = [
        {"model_variant": "B0", "candidate": "BASE", **row.to_dict(), "status": "REPRODUCED"}
        for _, row in complexity_source.iterrows()
    ]
    for factor in FACTORS:
        for year in YEARS:
            for seed in SEEDS:
                complexity_rows.append(
                    {"model_variant": f"B{FACTORS.index(factor) + 1}", "candidate": factor,
                     "fold": year, "seed": seed, "status": "UNAVAILABLE"}
                )
    complexity = pd.DataFrame(complexity_rows)

    primitive = pd.DataFrame(
        [
            {"candidate": factor, "factor_status": "UNAVAILABLE", "raw_coverage": np.nan,
             "post_preprocess_coverage": np.nan, "daily_cross_sectional_std": np.nan,
             "fraction_nonzero_dispersion_dates": np.nan, "rank_autocorrelation": np.nan,
             "reason": "No uniquely resolved candidate implementation; not computed."}
            for factor in FACTORS
        ]
    )
    redundancy = pd.DataFrame(
        [
            {"candidate": factor, "factor_status": "UNAVAILABLE",
             "max_abs_daily_average_spearman_with_base": np.nan,
             "correlation_with_AMIHUD20": np.nan, "correlation_with_IVOL20": np.nan,
             "reason": "No uniquely resolved candidate implementation; not computed."}
            for factor in FACTORS
        ]
    )

    # Candidate importance rows remain explicit; B0 importance provides the
    # requested AMIHUD20/IVOL20 context without implying candidate inclusion.
    context = source_importance.loc[source_importance["feature"].isin(["AMIHUD20", "IVOL20"])]
    context_rows = [
        {"model_variant": "B0", "candidate": "BASE", **row.to_dict(), "status": "CONTEXT"}
        for _, row in context.iterrows()
    ]
    feature_importance = pd.concat(
        [feature_importance, pd.DataFrame(context_rows)], ignore_index=True
    )

    gate_matrix = gates
    selection = {
        "SlowAlphaFactor_v1": "NO_QUALIFIED_SLOW_FACTOR",
        "FactorLibrary_v3": "NOT_CREATED",
        "LabelHorizon_v2": "NOT_PROMOTED",
        "candidate_states": {factor: "UNAVAILABLE" for factor in FACTORS},
        "selection_reason": (
            "No candidate implementation passed G1. Under the preregistered provenance rule, "
            "no candidate formula was reconstructed or substituted."
        ),
        "factor_library_search_closed_permanently": True,
        "horizon_search_closed_permanently": True,
        "production_aliases_changed": False,
    }
    route = {
        "ROUND3_ROUTE": "FINAL_PROGRAM_CLOSURE_QUALIFICATION",
        "ROUND3_IS_FINAL": True,
        "NO_ROUND4_ALLOWED": True,
        "round3_executed": False,
    }
    closure = {
        "RESEARCH_ROUNDS_USED": 2,
        "RESEARCH_ROUNDS_REMAINING": 1,
        "ROUND3_IS_FINAL": True,
        "NO_ROUND4_ALLOWED": True,
        "ROUND3_TERMINAL_STATUS": "PENDING",
        "allowed_round3_terminal_statuses": [
            "FROZEN_FOR_DEPLOYMENT",
            "RESEARCH_CLOSED_NO_DEPLOYABLE_STRATEGY",
        ],
        "factor_and_horizon_research_closed": True,
    }

    _write_json(
        output / "resolved_config.json",
        {
            "factor_library": "Alpha158 + AMIHUD20 + IVOL20",
            "label": "close(t+20) / open(t+1) - 1",
            "model": "LightGBM Regression",
            "training_window": "EXPANDING",
            "parameters": PARAMETERS,
            "seeds": list(SEEDS),
            "outer_years": list(YEARS),
            "common_oof_dates": len(common_dates),
            "common_oof_dates_sha256": _sha256(SOURCE_RUN / "common_oof_dates.csv"),
            "preprocessing": "daily median fill -> MAD winsorization -> daily z-score",
            "neutralization": "frozen prior behavior; disabled",
            "purge": "last training label_end_date < first validation signal date",
            "bootstrap": {"block_size": BLOCK_SIZE, "n_resamples": N_RESAMPLES,
                          "seed": BOOTSTRAP_SEED},
            "price_lt_100_filter_status": "BLOCKED",
            "formal_variants": ["B0", "B1 + MOM40_SKIP5", "B2 + ER40", "B3 + HIGH120"],
            "candidate_fit_status": "NONE; all canonical candidate implementations unavailable",
        },
    )
    primitive.to_csv(output / "factor_primitive_diagnostics.csv", index=False)
    redundancy.to_csv(output / "factor_redundancy.csv", index=False)
    daily.to_csv(output / "daily_rankic.csv", index=False, date_format="%Y-%m-%d")
    metrics_summary.to_csv(output / "metrics_summary.csv", index=False)
    year_metrics.to_csv(output / "year_metrics.csv", index=False)
    seed_metrics.to_csv(output / "seed_metrics.csv", index=False)
    boot_sample_frame.to_csv(output / "absolute_bootstrap_sample_means.csv", index=False)
    absolute_summary.to_csv(output / "absolute_bootstrap_summary.csv", index=False)
    paired_delta.to_csv(output / "paired_delta_rankic.csv", index=False, date_format="%Y-%m-%d")
    paired_bootstrap_samples.to_csv(output / "paired_bootstrap_sample_means.csv", index=False)
    paired_summary.to_csv(output / "paired_bootstrap_summary.csv", index=False)
    top_tail.to_csv(output / "top_tail_diagnostics.csv", index=False)
    persistence.to_csv(output / "prediction_persistence.csv", index=False)
    prediction_overlap.to_csv(output / "prediction_overlap.csv", index=False, date_format="%Y-%m-%d")
    feature_importance.to_csv(output / "feature_importance.csv", index=False)
    complexity.to_csv(output / "model_complexity.csv", index=False)
    gate_matrix.to_csv(output / "qualification_gate_matrix.csv", index=False)
    _write_json(output / "slow_alpha_selection.json", selection)
    _write_json(output / "round3_route.json", route)
    _write_json(output / "three_round_closure_status.json", closure)

    compare_fields = [
        "rank_ic", "rank_ic_ir", "prediction_coverage", "worst_year_rank_ic",
        "positive_years", "positive_seeds", "top5_turnover",
        "adjacent_date_rank_autocorrelation",
    ]
    comparison = metrics_summary[["model_variant", "candidate", "status", *compare_fields]]
    report = [
        "# Round 2/3 — Slower-alpha factor qualification v1",
        "",
        "## A. Executive conclusion",
        "",
        "```text",
        "SlowAlphaFactor_v1 = NO_QUALIFIED_SLOW_FACTOR",
        "FactorLibrary_v3 = NOT_CREATED",
        "LabelHorizon_v2 = NOT_PROMOTED",
        "ROUND3_ROUTE = FINAL_PROGRAM_CLOSURE_QUALIFICATION",
        "TASK_STATUS = COMPLETE",
        "```",
        "",
        "B0 reproduced on the frozen 1,192 common dates. The exact canonical implementations "
        "for all three preregistered candidates could not be uniquely resolved. They are recorded "
        "as UNAVAILABLE, and no formulas or prediction files were fabricated.",
        "",
        "## B. Three-round governance status",
        "",
        "Research Round 2 of 3 is recorded. One research round remains; Round 3 is mandatory and "
        "final. No Round 4 is allowed. Since no candidate passed provenance gate G1, Round 3 routes "
        "to final program closure qualification. Round 3 was not executed.",
        "",
        "## C. Frozen research state",
        "",
        "Alpha158 + AMIHUD20 + IVOL20; execution-aligned L20 label `close(t+20)/open(t+1)-1`; "
        "LightGBM regression; expanding window; frozen seeds 17/42/2026; 2021–2025 outer years; "
        "daily median fill, MAD winsorization and daily z-score; existing neutralization behavior "
        "disabled. The L20 purge audit was reused unchanged.",
        "",
        "## D. B0 L20 reproduction",
        "",
        f"Source run: `{SOURCE_RUN.relative_to(ROOT)}`. The saved OOF file hash matches exactly; "
        f"the source inference confirmation reports {len(common_dates)} common dates. All baseline "
        "comparisons passed the registered tolerances. The lower absolute bootstrap CI remains "
        "negative, so B0 itself is not qualified under the original H3 rule.",
        "",
        _md_table(pd.DataFrame([{"metric": key, "observed": value,
                                 "expected": expected[key], "result": comparisons[key]["result"]}
                                for key, value in actual.items()])),
        "",
        "## E. Candidate provenance",
        "",
        "No exact canonical implementation was found for MOM40_SKIP5 or ER40. `HIGH120` has a "
        "nearby prior feature, `DIST_HIGH120`, but no alias record resolves the different name; "
        "other current implementations also differ in input field/window. Per the task rule this "
        "is ambiguous and remains UNAVAILABLE.",
        "",
        "## F. Primitive coverage / redundancy",
        "",
        "All candidate primitive and redundancy metrics are NOT COMPUTED because the candidate "
        "implementations are unavailable. No candidate-specific preprocessing was applied.",
        "",
        "## G. Common-date model comparison",
        "",
        _md_table(comparison),
        "",
        "B1–B3 prediction artifacts were omitted under the explicit unavailable-candidate rule. "
        "No fourth candidate, variant, bundle, or strategy backtest was run.",
        "",
        "## H. Year robustness",
        "",
        _md_table(year_metrics),
        "",
        "## I. Seed robustness",
        "",
        _md_table(seed_metrics),
        "",
        "## J. Absolute bootstrap",
        "",
        _md_table(absolute_summary),
        "",
        "All 2,000 B0 sample means are saved. Bootstrap sign fractions use direct Boolean means: "
        "`mean(samples > 0)` and `mean(samples <= 0)`. Candidate absolute bootstraps were not run.",
        "",
        "## K. Paired incremental bootstrap",
        "",
        _md_table(paired_summary),
        "",
        "No paired deltas can be formed without challenger predictions. The paired delta artifact "
        "records each common date with null candidate values and UNAVAILABLE status.",
        "",
        "## L. Top-tail diagnostics",
        "",
        _md_table(top_tail),
        "",
        "## M. Prediction persistence / overlap",
        "",
        _md_table(persistence),
        "",
        "Daily B0-versus-candidate prediction-map overlap is NOT EVALUABLE for every candidate.",
        "",
        "## N. Feature importance",
        "",
        "B0 importance is retained from the frozen source, including AMIHUD20/IVOL20 context. "
        "Candidate gain/split share and rank are unavailable because no challenger model was fit.",
        "",
        "## O. Model complexity",
        "",
        "B0 tree complexity is retained from the frozen source. Challenger complexity is unavailable "
        "because no challenger model was fit.",
        "",
        "## P. Explicit G1–G10 matrix",
        "",
        _md_table(gates),
        "",
        "G1 fails for each unresolved implementation; G2–G10 are NOT_EVALUABLE. These are the "
        "registered gates, with no additional qualification logic.",
        "",
        "## Q. Final slow-factor decision",
        "",
        "`SlowAlphaFactor_v1 = NO_QUALIFIED_SLOW_FACTOR`; `FactorLibrary_v3 = NOT_CREATED`; "
        "`LabelHorizon_v2 = NOT_PROMOTED`. Close slow-factor, L20 augmentation, and all factor/horizon "
        "research permanently.",
        "",
        "## R. Round-3 route",
        "",
        "`ROUND3_ROUTE = FINAL_PROGRAM_CLOSURE_QUALIFICATION`. Round 3 is the only remaining task "
        "and was not executed here.",
        "",
        "## S. Limitations",
        "",
        "Static CSI300; PIT nominal-price filter blocked; only the three preregistered slow candidates "
        "were considered and their exact implementations were unresolved; no factor combinations; "
        "L20 labels overlap 20 trading days; five OOF years; same LightGBM family/capacity/window. "
        "B0 inference is date-level, but this Round 2 did not fit challenger models.",
        "",
        "## T. Next task",
        "",
        "Execute `FINAL_PROGRAM_CLOSURE_QUALIFICATION` as Round 3. It is the final research round; "
        "do not execute a Round 4.",
        "",
        "### Three-round closure status",
        "",
        "```text",
        "RESEARCH_ROUNDS_USED = 2",
        "RESEARCH_ROUNDS_REMAINING = 1",
        "ROUND3_IS_FINAL = TRUE",
        "NO_ROUND4_ALLOWED = TRUE",
        "PRICE_LT_100_FILTER_STATUS = BLOCKED",
        "```",
    ]
    (output / "report.md").write_text("\n".join(report) + "\n", encoding="utf-8")

    required_artifacts = [
        "manifest.json", "resolved_config.json", "baseline_reference.json",
        "factor_candidate_provenance.json", "factor_primitive_diagnostics.csv",
        "factor_redundancy.csv", "predictions_B0_L20.csv.gz", "daily_rankic.csv",
        "metrics_summary.csv", "year_metrics.csv", "seed_metrics.csv",
        "absolute_bootstrap_sample_means.csv", "absolute_bootstrap_summary.csv",
        "paired_delta_rankic.csv", "paired_bootstrap_sample_means.csv",
        "paired_bootstrap_summary.csv", "top_tail_diagnostics.csv",
        "prediction_persistence.csv", "prediction_overlap.csv", "feature_importance.csv",
        "model_complexity.csv", "qualification_gate_matrix.csv",
        "slow_alpha_selection.json", "round3_route.json",
        "three_round_closure_status.json", "report.md",
    ]
    pre_manifest_artifacts = [name for name in required_artifacts if name != "manifest.json"]
    missing = [name for name in pre_manifest_artifacts if not (output / name).is_file()]
    if missing:
        raise RuntimeError(f"required artifacts missing: {missing}")
    _write_manifest(output, common_dates, selection, route)
    missing_after_finalize = [
        name for name in required_artifacts if not (output / name).is_file()
    ]
    if missing_after_finalize:
        raise RuntimeError(f"required artifacts missing after manifest: {missing_after_finalize}")
    return output


if __name__ == "__main__":
    print(run())
