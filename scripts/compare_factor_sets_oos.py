"""Compare Alpha158, custom, and their combination without model training."""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

import pandas as pd

from run_backtest import (
    load_factor_alpha158,
    load_factor_custom,
    prepare_data_for_factors,
)
from scripts.evaluate_custom_factors_oos import (
    create_forward_return_label,
    evaluate_factor_library,
)
from trading_system.data import load_market_data
from trading_system.factors.evaluator import generate_eval_report


PROJECT_ROOT = Path(__file__).resolve().parent.parent
FACTOR_SETS = ("alpha158", "custom", "custom_combo")


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Compare factor sets with daily IC/RankIC on a common OOS sample.",
    )
    parser.add_argument("--start", default="2021-01-01", help="OOS evaluation start date")
    parser.add_argument("--end", default="2026-07-31", help="Requested OOS evaluation end date")
    parser.add_argument("--horizon", type=int, default=5, help="Forward-return horizon")
    parser.add_argument("--quantiles", type=int, default=10, help="Long-short quantile count")
    parser.add_argument(
        "--factor-set",
        action="append",
        choices=FACTOR_SETS,
        help="Evaluate only this factor set; repeat the option to select multiple sets",
    )
    return parser.parse_args()


def normalize_index(factors: pd.DataFrame) -> pd.DataFrame:
    """Standardize factor indexes to (date, symbol) for cross-source alignment."""
    normalized = factors.copy()
    normalized.index = normalized.index.set_names(["date", "symbol"])
    return normalized.sort_index()


def build_factor_sets(
    data: pd.DataFrame,
    start: str,
    end: str,
    selected_sets: tuple[str, ...],
) -> dict[str, pd.DataFrame]:
    """Load each supported factor set and construct the Alpha158 + custom combination."""
    factor_sets: dict[str, pd.DataFrame] = {}
    alpha158: pd.DataFrame | None = None
    custom: pd.DataFrame | None = None

    if "alpha158" in selected_sets or "custom_combo" in selected_sets:
        alpha158 = normalize_index(load_factor_alpha158(data, start, end))
    if "custom" in selected_sets or "custom_combo" in selected_sets:
        custom = normalize_index(load_factor_custom(data))
    if "alpha158" in selected_sets and alpha158 is not None:
        factor_sets["alpha158"] = alpha158
    if "custom" in selected_sets and custom is not None:
        factor_sets["custom"] = custom
    if "custom_combo" in selected_sets and alpha158 is not None and custom is not None:
        combo_index = alpha158.index.intersection(custom.index)
        factor_sets["custom_combo"] = pd.concat(
            [alpha158.loc[combo_index], custom.loc[combo_index]],
            axis=1,
        )
    return factor_sets


def common_evaluation_index(
    factor_sets: dict[str, pd.DataFrame],
    labels: pd.Series,
    start: str,
    end: str,
) -> pd.MultiIndex:
    """Return the sample intersection shared by every compared factor set."""
    common_index = labels.index
    for factors in factor_sets.values():
        common_index = common_index.intersection(factors.index)

    dates = common_index.get_level_values("date")
    return common_index[(dates >= pd.Timestamp(start)) & (dates <= pd.Timestamp(end))]


def main() -> int:
    """Run the three factor-set evaluations and save comparable reports."""
    args = parse_args()
    if args.horizon < 1:
        raise ValueError("--horizon must be at least 1")
    if args.quantiles < 2:
        raise ValueError("--quantiles must be at least 2")
    selected_sets = tuple(args.factor_set or FACTOR_SETS)

    raw_data = load_market_data()
    if raw_data.empty:
        raise RuntimeError("No market data is available")

    data = prepare_data_for_factors(raw_data)
    labels = create_forward_return_label(data, args.horizon)
    factor_sets = build_factor_sets(data, args.start, args.end, selected_sets)
    evaluation_index = common_evaluation_index(factor_sets, labels, args.start, args.end)
    if evaluation_index.empty:
        raise RuntimeError("There is no common sample across the requested factor sets")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = PROJECT_ROOT / "experiment_store" / f"factor_set_comparison_oos_{timestamp}"
    output_dir.mkdir(parents=True, exist_ok=False)
    summary_rows = []

    for factor_set in selected_sets:
        features = factor_sets[factor_set].loc[evaluation_index]
        metrics = evaluate_factor_library(features, labels.loc[evaluation_index], args.quantiles)
        report_path = generate_eval_report(
            metrics,
            feature_df=features,
            save_dir=str(output_dir / factor_set),
            dataset_name=f"{factor_set} OOS {args.start} to {args.end}, {args.horizon}d return",
        )
        metrics.to_csv(output_dir / f"{factor_set}_metrics.csv", index=False, float_format="%.6f")
        top = metrics.iloc[0]
        summary_rows.append({
            "factor_set": factor_set,
            "n_factors": len(metrics),
            "mean_rank_ic": metrics["RankIC_mean"].mean(),
            "mean_rank_ic_ir": metrics["RankIC_IR"].mean(),
            "positive_rank_ic_factors": int((metrics["RankIC_mean"] > 0).sum()),
            "rank_ic_ir_ge_0_1": int((metrics["RankIC_IR"] >= 0.1).sum()),
            "top_factor": top["factor_name"],
            "top_factor_rank_ic": top["RankIC_mean"],
            "top_factor_rank_ic_ir": top["RankIC_IR"],
            "report_path": str(report_path),
        })

    summary = pd.DataFrame(summary_rows)
    summary.to_csv(output_dir / "summary.csv", index=False, float_format="%.6f")
    metadata = {
        "factor_sets": list(selected_sets),
        "requested_start": args.start,
        "requested_end": args.end,
        "actual_start": str(evaluation_index.get_level_values("date").min().date()),
        "actual_end": str(evaluation_index.get_level_values("date").max().date()),
        "forward_return_horizon": args.horizon,
        "n_common_samples": len(evaluation_index),
        "n_common_trading_days": int(evaluation_index.get_level_values("date").nunique()),
        "label": "close[t+horizon] / close[t] - 1",
    }
    (output_dir / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"Comparison directory: {output_dir}")
    print(summary.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
