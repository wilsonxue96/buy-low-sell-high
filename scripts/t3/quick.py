"""Scenario-oriented wrappers for the daily T3 CLI.

Examples:
    python scripts/t3/quick.py close --date 2026-09-29
    python scripts/t3/quick.py open-check --date 2026-09-30 --quotes quotes.csv
"""

from __future__ import annotations

import argparse
import sys
from datetime import date as Date
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from cli.t3 import DEFAULT_BENCHMARK, DEFAULT_MODEL, DEFAULT_STATE, main as t3_main
from trading_system.t3_daily import load_state


def _check_date(value: str) -> str:
    try:
        parsed = Date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("date must use YYYY-MM-DD") from exc
    if parsed.isoformat() != value:
        raise argparse.ArgumentTypeError("date must use YYYY-MM-DD")
    return value


def _close(args: argparse.Namespace) -> None:
    if not args.state.is_file():
        raise FileNotFoundError(
            f"T3 account state not found: {args.state}; initialize it first with cli.t3 init"
        )
    state = load_state(args.state)
    if state.get("needs_review"):
        raise RuntimeError("account requires manual recovery; run cli.t3 recover before close")
    if state.get("pending"):
        raise RuntimeError("prior orders are still pending; check-open and reconcile them first")
    if args.date <= state["asof"]:
        raise ValueError(f"close date {args.date} must be after last planned close {state['asof']}")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    scores = args.output_dir / f"scores_{args.date}.csv"
    plan = args.output_dir / f"plan_{args.date}.json"

    t3_main(["update-data", "--date", args.date, "--benchmark", str(args.benchmark)])
    t3_main(["score", "--date", args.date, "--model", str(args.model),
             "--benchmark", str(args.benchmark), "--output", str(scores)])
    plan_args = ["plan", "--date", args.date, "--state", str(args.state),
                 "--scores", str(scores), "--output", str(plan)]
    if args.previous_date:
        plan_args.extend(["--previous-date", args.previous_date])
    if args.prices:
        plan_args.extend(["--prices", str(args.prices)])
    if args.force_anchor:
        plan_args.append("--force-anchor")
    t3_main(plan_args)
    print(f"Scores: {scores}\nPlan: {plan}\nOrders: {plan.with_suffix('.csv')}")


def _open_check(args: argparse.Namespace) -> None:
    args.output_dir.mkdir(parents=True, exist_ok=True)
    checked = args.output_dir / f"open_checked_{args.date}.csv"
    t3_main(["check-open", "--date", args.date, "--state", str(args.state),
             "--quotes", str(args.quotes), "--output", str(checked)])

    checked_frame = pd.read_csv(checked, dtype={"symbol": str})
    template = pd.DataFrame({
        "side": checked_frame["side"],
        "symbol": checked_frame["symbol"],
        "quantity": checked_frame["check_quantity"].where(
            checked_frame["check_status"] == "ELIGIBLE", 0
        ).astype(int),
        "price": checked_frame["open_price"].where(
            checked_frame["check_status"] == "ELIGIBLE", 0.0
        ),
        "status": "REVIEW",
        "reason": checked_frame["reason"],
        "fee": "",
        "check_status": checked_frame["check_status"],
        "block_reason": checked_frame["block_reason"],
    })
    fills = args.output_dir / f"fills_{args.date}_template.csv"
    template.to_csv(fills, index=False)
    print(f"Checked orders: {checked}\nReview and complete actual fills: {fills}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run common T3 daily scenarios with one command"
    )
    commands = parser.add_subparsers(dest="scenario", required=True)

    close = commands.add_parser("close", help="update, score and build the next-open plan")
    close.add_argument("--date", required=True, type=_check_date)
    close.add_argument("--state", type=Path, default=DEFAULT_STATE)
    close.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    close.add_argument("--benchmark", type=Path, default=DEFAULT_BENCHMARK)
    close.add_argument("--prices", type=Path,
                       help="optional broker close panel: date,symbol,close")
    close.add_argument("--previous-date", type=_check_date,
                       help="actual previous session when daily operation was interrupted")
    close.add_argument("--output-dir", type=Path)
    close.add_argument("--force-anchor", action="store_true",
                       help="confirmed Monday-only exchange week")
    close.set_defaults(func=_close)

    opening = commands.add_parser(
        "open-check", help="check opening tradability and create a fill review template"
    )
    opening.add_argument("--date", required=True, type=_check_date,
                         help="next session date")
    opening.add_argument("--signal-date", required=True, type=_check_date,
                         help="date encoded in the plan filename")
    opening.add_argument("--state", type=Path, default=DEFAULT_STATE)
    opening.add_argument("--quotes", type=Path, required=True)
    opening.add_argument("--output-dir", type=Path)
    opening.set_defaults(func=_open_check)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.output_dir is None:
        folder_date = args.signal_date if args.scenario == "open-check" else args.date
        args.output_dir = Path("runtime/t3") / folder_date
    args.func(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
