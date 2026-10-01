"""Daily T3 research-to-instruction workflow. No broker order placement."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Optional

import pandas as pd

from trading_system.t3_daily import (
    anchor_state_from_calendar, check_open, initial_state, load_state, plan_close,
    portfolio_value, ranked_scores,
    read_prices, reconcile, save_state,
)
from trading_system.t3_model import (
    FROZEN_RUN, build_live_features, score_model, train_frozen_model,
)


DEFAULT_STATE = Path("runtime/t3/state.json")
DEFAULT_MODEL = Path("model_store/t3_final")
DEFAULT_BENCHMARK = Path("runtime/t3/benchmark.csv")


def _write_csv(path: Path, frame: pd.DataFrame) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False)


def _prices_from_raw(date: str) -> dict[str, float]:
    from trading_system.data import load_market_data

    data = load_market_data("csi300")
    if data.empty or "date" not in data or "symbol" not in data:
        raise RuntimeError("updated raw CSI300 CSV data is missing")
    data = data[pd.to_datetime(data["date"]) == pd.Timestamp(date)]
    if data.empty:
        raise RuntimeError(f"raw close data unavailable for {date}")
    return {str(row.symbol): float(row.close) for row in data.itertuples()}


def _update_data(args: argparse.Namespace) -> None:
    from trading_system.config import data_config, time_config
    from trading_system.data_fetcher import update_data
    from trading_system.benchmark import load_csi300_from_akshare

    update_data(pool="csi300", full=False, skip_binary=False,
                start_date=time_config.DEFAULT_START.replace("-", ""),
                end_date=args.date.replace("-", ""), raw_dir=data_config.RAW_DIR,
                csv_dir=data_config.CSV_DIR, qlib_dir=data_config.QLIB_DIR)
    calendar = Path(data_config.QLIB_DIR) / "calendars" / "day.txt"
    if not calendar.exists() or calendar.read_text(encoding="utf-8").splitlines()[-1] < args.date:
        raise RuntimeError("Qlib binary calendar is stale after update")
    result = load_csi300_from_akshare("2016-01-01", args.date)
    benchmark = pd.DataFrame({"date": result.close.index, "close": result.close.values})
    if benchmark.empty or str(benchmark["date"].max().date()) != args.date:
        raise RuntimeError("CSI300 benchmark did not update through requested session")
    _write_csv(args.benchmark, benchmark)
    prices = _prices_from_raw(args.date)
    if len(prices) < 250:
        raise RuntimeError(f"CSI300 daily price coverage too low: {len(prices)} < 250")
    print(json.dumps({"date": args.date, "raw_symbols": len(prices),
                      "benchmark": str(args.benchmark)}, ensure_ascii=False))


def _train(args: argparse.Namespace) -> None:
    metadata = train_frozen_model(args.source, args.model, n_jobs=args.jobs)
    print(json.dumps({"model": str(args.model), "training_end": metadata["training_end"],
                      "rows": metadata["training_rows"]}, ensure_ascii=False))


def _score(args: argparse.Namespace) -> None:
    features = (pd.read_pickle(args.features) if args.features else
                build_live_features(args.date, args.benchmark))
    result = score_model(args.model, features, args.date,
                         verification_only=args.verification_only)
    _write_csv(args.output, result)
    print(json.dumps({"date": args.date, "scores": len(result),
                      "output": str(args.output)}, ensure_ascii=False))


def _init(args: argparse.Namespace) -> None:
    if args.state.exists() and not args.force:
        raise FileExistsError(f"state already exists: {args.state}")
    state = initial_state(args.cash, args.date)
    if args.anchor_count is None:
        from trading_system.config import data_config
        calendar = Path(data_config.QLIB_DIR) / "calendars" / "day.txt"
        count, last_week = anchor_state_from_calendar(calendar, args.date)
        state["anchor_count"] = count
        state["last_anchor_week"] = last_week
    else:
        if args.anchor_count < 0:
            raise ValueError("anchor count must be nonnegative")
        state["anchor_count"] = args.anchor_count
    save_state(args.state, state)
    print(str(args.state))


def _plan(args: argparse.Namespace) -> None:
    state = load_state(args.state)
    prices = read_prices(args.prices, args.date) if args.prices else _prices_from_raw(args.date)
    ranking = ranked_scores(args.scores, args.date) if args.scores else None
    plan = plan_close(state, args.date, args.previous_date or state["asof"],
                      prices, ranking, force_anchor=args.force_anchor)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    _write_csv(args.output.with_suffix(".csv"), pd.DataFrame(plan["orders"], columns=[
        "signal_date", "execution", "side", "symbol", "quantity", "reference_close",
        "reason", "status", "pair_id", "sizing", "cohort_id",
    ]))
    save_state(args.state, state)
    print(json.dumps({"date": args.date, "orders": len(plan["orders"]),
                      "plan": str(args.output), "state": str(args.state)}, ensure_ascii=False))


def _reconcile(args: argparse.Namespace) -> None:
    state = load_state(args.state)
    if not state["pending"]:
        raise RuntimeError("no pending orders to reconcile")
    fills = pd.read_csv(args.fills, dtype={"symbol": str}).fillna({"quantity": 0, "price": 0})
    reconcile(state, fills, args.date)
    save_state(args.state, state)
    print(json.dumps({"cash": state["cash"], "positions": state["positions"],
                      "needs_review": state["needs_review"]}, ensure_ascii=False))


def _check_open(args: argparse.Namespace) -> None:
    state = load_state(args.state)
    quotes = pd.read_csv(args.quotes, dtype={"symbol": str})
    checked = check_open(state, quotes, args.date)
    _write_csv(args.output, checked)
    print(json.dumps({"date": args.date, "eligible": int((checked["check_status"] == "ELIGIBLE").sum()),
                      "blocked": int((checked["check_status"] == "BLOCKED").sum()),
                      "output": str(args.output)}, ensure_ascii=False))


def _status(args: argparse.Namespace) -> None:
    state = load_state(args.state)
    summary: dict[str, Any] = {"asof_close": state["asof"], "last_fill": state["last_fill"],
                              "cash": state["cash"], "positions": state["positions"],
                              "cohorts": state["cohorts"], "pending": state["pending"],
                              "pending_transition": state.get("pending_transition"),
                              "needs_review": state["needs_review"]}
    if args.prices:
        summary["equity"] = portfolio_value(state, read_prices(args.prices, args.date))
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def _recover(args: argparse.Namespace) -> None:
    """Explicit manual recovery after broker rejects an order."""
    state = load_state(args.state)
    if not state.get("needs_review"):
        raise RuntimeError("state is not marked for review")
    positions = pd.read_csv(args.positions, dtype={"symbol": str})
    if not {"symbol", "quantity"}.issubset(positions.columns):
        raise ValueError("positions CSV requires symbol,quantity")
    if positions["symbol"].duplicated().any() or (positions["quantity"] < 0).any():
        raise ValueError("invalid broker position snapshot")
    cohorts = json.loads(args.cohorts.read_text(encoding="utf-8"))
    if not isinstance(cohorts, list) or len(cohorts) > 2:
        raise ValueError("cohort snapshot must contain zero to two cohorts")
    holdings = {str(row.symbol): int(row.quantity) for row in positions.itertuples()
                if int(row.quantity) > 0}
    allocated: dict[str, int] = {}
    for cohort in cohorts:
        if not {"id", "start", "symbols", "quantities"}.issubset(cohort):
            raise ValueError("cohort needs id,start,symbols,quantities")
        if len(cohort["symbols"]) != 5 or set(cohort["symbols"]) != set(cohort["quantities"]):
            raise ValueError("each cohort requires five matching symbols and quantities")
        for symbol, quantity in cohort["quantities"].items():
            if int(quantity) < 0:
                raise ValueError("negative cohort quantity")
            allocated[symbol] = allocated.get(symbol, 0) + int(quantity)
    if {s: q for s, q in allocated.items() if q > 0} != holdings:
        raise ValueError("cohort quantities must sum exactly to broker positions")
    if args.cash < 0:
        raise ValueError("cash must be nonnegative")
    state["positions"] = holdings
    state["cash"] = float(args.cash)
    state["cohorts"] = cohorts
    state["pending_transition"] = None
    state["needs_review"] = False
    save_state(args.state, state)
    print(str(args.state))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="T3 daily scoring and order instructions")
    commands = parser.add_subparsers(dest="command", required=True)
    update = commands.add_parser("update-data", help="update CSI300 raw/Qlib data and benchmark")
    update.add_argument("--date", required=True)
    update.add_argument("--benchmark", type=Path, default=DEFAULT_BENCHMARK)
    update.set_defaults(func=_update_data)
    train = commands.add_parser("train", help="fit the frozen T3 model once")
    train.add_argument("--source", type=Path, default=FROZEN_RUN)
    train.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    train.add_argument("--jobs", type=int, default=4)
    train.set_defaults(func=_train)
    score = commands.add_parser("score", help="produce daily cross-sectional scores")
    score.add_argument("--date", required=True)
    score.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    score.add_argument("--benchmark", type=Path, default=DEFAULT_BENCHMARK)
    score.add_argument("--features", type=Path, help="optional factor interface: prepared panel pickle")
    score.add_argument("--verification-only", action="store_true",
                       help="allow in-sample historical scores; output is not tradable")
    score.add_argument("--output", type=Path, required=True)
    score.set_defaults(func=_score)
    init = commands.add_parser("init", help="create a fresh paper portfolio state")
    init.add_argument("--date", required=True, help="previous confirmed close")
    init.add_argument("--cash", type=float, required=True)
    init.add_argument("--state", type=Path, default=DEFAULT_STATE)
    init.add_argument("--force", action="store_true")
    init.add_argument("--anchor-count", type=int,
                      help="manual cycle override when no verified Qlib calendar is available")
    init.set_defaults(func=_init)
    plan = commands.add_parser("plan", help="decide after close for next open")
    plan.add_argument("--date", required=True)
    plan.add_argument("--previous-date", help="previous actual trading session")
    plan.add_argument("--force-anchor", action="store_true",
                      help="use on a confirmed Monday-only exchange week")
    plan.add_argument("--state", type=Path, default=DEFAULT_STATE)
    plan.add_argument("--scores", type=Path, help="required on a refresh anchor")
    plan.add_argument("--prices", type=Path, help="optional date,symbol,close CSV")
    plan.add_argument("--output", type=Path, required=True)
    plan.set_defaults(func=_plan)
    fills = commands.add_parser("reconcile", help="record next-session executed or cancelled orders")
    fills.add_argument("--date", required=True)
    fills.add_argument("--state", type=Path, default=DEFAULT_STATE)
    fills.add_argument("--fills", type=Path, required=True)
    fills.set_defaults(func=_reconcile)
    opening = commands.add_parser("check-open", help="check suspension, limits, T+1 and cash")
    opening.add_argument("--date", required=True)
    opening.add_argument("--state", type=Path, default=DEFAULT_STATE)
    opening.add_argument("--quotes", type=Path, required=True)
    opening.add_argument("--output", type=Path, required=True)
    opening.set_defaults(func=_check_open)
    status = commands.add_parser("status", help="inspect cash, holdings and pending orders")
    status.add_argument("--state", type=Path, default=DEFAULT_STATE)
    status.add_argument("--prices", type=Path)
    status.add_argument("--date")
    status.set_defaults(func=_status)
    recover = commands.add_parser("recover", help="rebase from a verified broker snapshot")
    recover.add_argument("--state", type=Path, default=DEFAULT_STATE)
    recover.add_argument("--positions", type=Path, required=True)
    recover.add_argument("--cohorts", type=Path, required=True)
    recover.add_argument("--cash", type=float, required=True)
    recover.set_defaults(func=_recover)
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    args.func(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
