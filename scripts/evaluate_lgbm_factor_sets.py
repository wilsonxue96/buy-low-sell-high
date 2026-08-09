"""Run the leakage-safe LGBM factor-set effectiveness experiment.

This is the single research entry point for the Alpha158/Pulse/QuantEdge
comparison.  It reports OOF daily cross-sectional RankIC only; it does not run
portfolio construction or a trading backtest.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from trading_system.data import load_market_data
from trading_system.experiments.lgbm_factor_effectiveness import (
    FACTOR_SET_NAMES,
    build_factor_sets,
    normalize_panel,
    run_experiment,
)

def _parse_int_values(values: list[str] | list[int]) -> list[int]:
    """Accept both ``--seeds 17 42`` and ``--seeds 17,42`` forms."""
    tokens: list[str] = []
    for value in values:
        tokens.extend(str(value).split(","))
    try:
        return [int(item.strip()) for item in tokens if item.strip()]
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer list: {values!r}") from exc


def _factor_names(values: list[str] | None) -> list[str]:
    if not values:
        return [
            "pulse",
            "quant_edge",
            "all_custom",
            "alpha158_pulse",
            "alpha158_quant_edge",
            "alpha158_all_custom",
            "n1_shuffled_custom",
            "n2_duplicate_alpha158",
        ]
    names: list[str] = []
    for value in values:
        names.extend(item.strip() for item in value.split(",") if item.strip())
    unknown = sorted(set(names) - set(FACTOR_SET_NAMES))
    if unknown:
        raise argparse.ArgumentTypeError(f"unknown factor set(s): {unknown}")
    return list(dict.fromkeys(names))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--market", default="csi300", help="Qlib market used by Alpha158")
    parser.add_argument(
        "--data",
        type=Path,
        default=None,
        help="Optional CSV/Parquet panel with date,symbol and OHLCV columns",
    )
    parser.add_argument(
        "--data-start",
        default="2015-01-01",
        help="Earliest raw date loaded for factor warm-up",
    )
    parser.add_argument(
        "--train-start",
        default="2016-01-01",
        help="Earliest date eligible for expanding training history",
    )
    parser.add_argument("--end", default="2025-12-31", help="Last date included in the experiment")
    parser.add_argument("--horizon", type=int, default=5, choices=[1, 5, 10])
    parser.add_argument(
        "--validation-years",
        nargs="+",
        default=["2021,2022,2023,2024,2025"],
        help="Comma-separated outer validation years",
    )
    parser.add_argument(
        "--factor-set",
        action="append",
        dest="factor_sets",
        help="Factor set name, repeatable or comma-separated; default compares all planned sets",
    )
    parser.add_argument("--seeds", nargs="+", default=["17,42,2026"])
    parser.add_argument("--max-estimators", type=int, default=800)
    parser.add_argument("--min-train-days", type=int, default=252)
    parser.add_argument(
        "--run-p2",
        action="store_true",
        help="Run training-fold deduplication, family add-one/LOFO and permutation analysis",
    )
    parser.add_argument(
        "--run-p3",
        action="store_true",
        help="Run objective/preprocessing/capacity and isolated RSRS robustness experiments",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Output directory; defaults to experiment_store/lgbm_factor_effectiveness_<timestamp>",
    )
    return parser.parse_args()


def _load_panel(path: Path | None, market: str) -> pd.DataFrame:
    if path is None:
        raw = load_market_data(market)
    elif path.suffix.lower() in {".parquet", ".pq"}:
        raw = pd.read_parquet(path)
    else:
        raw = pd.read_csv(path)
    if raw.empty:
        raise RuntimeError("No market panel data is available")
    panel = normalize_panel(raw)
    required = {"open", "close", "high", "low", "volume", "amount"}
    missing = sorted(required - set(panel.columns))
    if missing:
        raise ValueError(f"market panel is missing required columns: {missing}")
    for column in required:
        panel[column] = pd.to_numeric(panel[column], errors="coerce")
    return panel


def main() -> int:
    args = parse_args()
    if args.max_estimators < 1 or args.min_train_days < 1:
        raise ValueError("--max-estimators and --min-train-days must be positive")
    args.validation_years = _parse_int_values(args.validation_years)
    args.seeds = _parse_int_values(args.seeds)
    data = _load_panel(args.data, args.market)
    data_start = pd.Timestamp(args.data_start)
    data_end = pd.Timestamp(args.end)
    data = data[
        (data.index.get_level_values("date") >= data_start)
        & (data.index.get_level_values("date") <= data_end)
    ]
    if data.empty:
        raise RuntimeError("No rows remain after --data-start/--end filtering")

    selected = _factor_names(args.factor_sets)
    factor_sets = build_factor_sets(
        data,
        selected=selected,
        market=args.market,
        data_start=str(data.index.get_level_values("date").min().date()),
        data_end=args.end,
    )
    output_dir = args.output_dir or (
        PROJECT_ROOT
        / "experiment_store"
        / f"lgbm_factor_effectiveness_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    )
    run_experiment(
        data=data,
        factor_sets=factor_sets,
        start=args.train_start,
        end=args.end,
        validation_years=args.validation_years,
        output_dir=output_dir,
        seeds=args.seeds,
        max_estimators=args.max_estimators,
        min_train_days=args.min_train_days,
        requested_factor_sets=selected,
        horizon=args.horizon,
        run_p2=args.run_p2,
        run_p3=args.run_p3,
    )
    print(f"LGBM factor effectiveness report: {output_dir / 'report.md'}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
