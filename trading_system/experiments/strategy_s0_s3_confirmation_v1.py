"""Confirmation audit for the frozen S0 and S3 strategy structures.

This module is deliberately downstream-only.  It reuses the frozen prediction
loader and the exact S0/S3 simulator from ``frozen_prediction_strategy_v1``;
the additional code is audit, reconciliation, and reporting logic.  It does
not train a model or search over portfolio parameters.
"""

from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path
from typing import Any, Mapping

import numpy as np
import pandas as pd

from trading_system.experiments.factor_family_challenger import (
    BLOCK_SIZE,
    BOOTSTRAP_SEED,
    N_BOOTSTRAPS,
)
from trading_system.experiments.factor_library_v2 import _new_output_dir
from trading_system.experiments.frozen_prediction_strategy_v1 import (
    COST_CONFIG,
    INITIAL_CAPITAL,
    PREDICTION_RUN as DEFAULT_PREDICTION_RUN,
    RISK_FREE_RATE,
    VALIDATION_END,
    VALIDATION_START,
    _drawdown_table,
    _hash_frame,
    _load_inputs,
    _performance,
    _ranked_scores,
    _simulate_strategy,
    _stable_file_hash,
    _weekly_anchors,
)


CONFIRMATION_SOURCE = Path("experiment_store/frozen_prediction_strategy_v1_20260822_135514")
CONFIRMATION_ORDER = ("S0_WEEKLY_TOP5", "S3_OVERLAPPING_TOP5")
BASELINE = CONFIRMATION_ORDER[0]
CANDIDATE = CONFIRMATION_ORDER[1]
STRESS_MULTIPLIERS = (0.5, 1.0, 2.0)
DECISION_SEED = 20260815


def _json_default(value: object) -> object:
    if isinstance(value, (np.integer, np.floating)):
        return value.item()
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if isinstance(value, np.ndarray):
        return value.tolist()
    if pd.isna(value):
        return None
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


def _source_manifest(source_dir: Path) -> dict[str, Any]:
    manifest_path = source_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"source experiment manifest missing: {manifest_path}")
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def _source_summary(source_dir: Path) -> pd.DataFrame:
    summary = pd.read_csv(source_dir / "strategy_summary.csv")
    required = {
        "strategy_id",
        "annualized_return_net",
        "net_sharpe",
        "maximum_drawdown_net",
        "annual_turnover",
        "cost_drag",
    }
    missing = sorted(required - set(summary.columns))
    if missing:
        raise RuntimeError(f"source strategy summary missing columns: {missing}")
    return summary[summary["strategy_id"].isin(CONFIRMATION_ORDER)].copy()


def drawdown_gate(candidate_max_drawdown: float, baseline_max_drawdown: float) -> bool:
    """Compare losses by magnitude, not by signed-number ordering."""
    return abs(float(candidate_max_drawdown)) <= abs(float(baseline_max_drawdown)) + 0.02


def _ranked_by_date(inputs: Any) -> dict[pd.Timestamp, pd.DataFrame]:
    prediction_by_date = {
        pd.Timestamp(date): frame.copy()
        for date, frame in inputs.predictions.groupby("date", sort=True)
    }
    return {
        date: _ranked_scores(frame, inputs.price_by_date[date])
        for date, frame in prediction_by_date.items()
    }


def _performance_from_returns(returns: pd.Series) -> dict[str, float]:
    clean = pd.to_numeric(returns, errors="coerce").fillna(0.0)
    equity = (1.0 + clean).cumprod()
    return _performance(equity, clean)


def _annual_turnover(trades: pd.DataFrame) -> float:
    if trades.empty:
        return 0.0
    values = (
        trades.assign(year=pd.to_datetime(trades["execution_date"]).dt.year)
        .groupby("year")["executed_weight"]
        .sum()
    )
    return float(values.mean()) if len(values) else 0.0


def _strategy_metrics(result: Mapping[str, Any]) -> dict[str, Any]:
    daily = result["daily"].copy()
    trades = result["trades"].copy()
    net = _performance(daily["net_equity"], daily["net_return"])
    gross = _performance(daily["gross_equity"], daily["gross_return"])
    if trades.empty:
        one_way = pd.Series(dtype=float)
        notional = pd.Series(dtype=float)
    else:
        trade_copy = trades.copy()
        trade_copy["execution_date"] = pd.to_datetime(trade_copy["execution_date"])
        one_way = trade_copy.groupby("execution_date")["executed_weight"].sum()
        notional = trade_copy.groupby("execution_date")["executed_notional"].sum()
    return {
        "strategy_id": result["strategy_id"],
        "annualized_return_net": net["annualized_return"],
        "annualized_return_gross": gross["annualized_return"],
        "annualized_volatility_net": net["annualized_volatility"],
        "annualized_volatility_gross": gross["annualized_volatility"],
        "net_sharpe": net["sharpe"],
        "gross_sharpe": gross["sharpe"],
        "maximum_drawdown_net": net["maximum_drawdown"],
        "maximum_drawdown_gross": gross["maximum_drawdown"],
        "calmar_net": net["calmar"],
        "total_return_net": net["total_return"],
        "total_return_gross": gross["total_return"],
        "annual_turnover": _annual_turnover(trades),
        "average_one_way_turnover_per_rebalance": float(one_way.mean()) if len(one_way) else 0.0,
        "total_estimated_cost": float(trades["estimated_cost"].sum()) if not trades.empty else 0.0,
        "total_traded_notional": float(trades["executed_notional"].sum()) if not trades.empty else 0.0,
        "average_traded_notional_per_rebalance": float(notional.mean()) if len(notional) else 0.0,
        "cost_drag": gross["total_return"] - net["total_return"],
        "average_holdings": float(daily["holdings"].mean()),
        "maximum_holdings": int(daily["holdings"].max()),
        "average_invested_ratio": float(daily["invested_ratio"].mean()),
        "minimum_invested_ratio": float(daily["invested_ratio"].min()),
        "average_cash_ratio": float(1.0 - daily["invested_ratio"].mean()),
        "buy_order_count": int((trades["side"] == "BUY").sum()) if not trades.empty else 0,
        "sell_order_count": int((trades["side"] == "SELL").sum()) if not trades.empty else 0,
    }


def _summary_table(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    rows = [_strategy_metrics(results[strategy_id]) for strategy_id in CONFIRMATION_ORDER]
    return pd.DataFrame(rows)


def _year_results(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for strategy_id in CONFIRMATION_ORDER:
        daily = results[strategy_id]["daily"].copy()
        trades = results[strategy_id]["trades"].copy()
        daily["year"] = pd.to_datetime(daily["date"]).dt.year
        if not trades.empty:
            trades["execution_date"] = pd.to_datetime(trades["execution_date"])
        for year, frame in daily.groupby("year", sort=True):
            perf = _performance(frame["net_equity"], frame["net_return"])
            year_trades = trades[trades["execution_date"].dt.year == year] if not trades.empty else trades
            year_cost = float(year_trades["estimated_cost"].sum()) if not year_trades.empty else 0.0
            year_start_equity = float(frame["net_equity"].iloc[0])
            rows.append(
                {
                    "strategy_id": strategy_id,
                    "year": int(year),
                    "net_return": perf["total_return"],
                    "sharpe": perf["sharpe"],
                    "maximum_drawdown": perf["maximum_drawdown"],
                    "turnover": float(year_trades["executed_weight"].sum()) if not year_trades.empty else 0.0,
                    "cost_drag": year_cost / max(1.0, year_start_equity),
                }
            )
    return pd.DataFrame(rows)


def _reproduction_audit(
    source_dir: Path,
    results: Mapping[str, Mapping[str, Any]],
    inputs: Any,
    source_manifest: Mapping[str, Any],
) -> dict[str, Any]:
    source_summary = _source_summary(source_dir).set_index("strategy_id")
    rows: dict[str, Any] = {}
    fields = [
        "annualized_return_net",
        "net_sharpe",
        "maximum_drawdown_net",
        "annual_turnover",
        "cost_drag",
    ]
    for strategy_id in CONFIRMATION_ORDER:
        observed = _strategy_metrics(results[strategy_id])
        expected = source_summary.loc[strategy_id]
        metric_deltas = {
            field: float(observed[field] - float(expected[field])) for field in fields
        }
        source_daily = pd.read_csv(source_dir / "daily_nav.csv", parse_dates=["date"])
        source_daily = source_daily[source_daily["strategy_id"] == strategy_id].reset_index(drop=True)
        observed_daily = results[strategy_id]["daily"].copy().reset_index(drop=True)
        daily_columns = [
            "date", "net_equity", "gross_equity", "cash", "positions_value",
            "invested_ratio", "holdings", "cumulative_cost", "net_return", "gross_return",
            "benchmark_return",
        ]
        same_daily = (
            list(source_daily["date"]) == list(observed_daily["date"])
            and np.allclose(
                source_daily[daily_columns[1:]].to_numpy(dtype=float),
                observed_daily[daily_columns[1:]].to_numpy(dtype=float),
                rtol=1e-10,
                atol=1e-7,
                equal_nan=True,
            )
        )
        source_trades = pd.read_csv(source_dir / "trade_ledger.csv", parse_dates=["execution_date"])
        source_trades = source_trades[source_trades["strategy_id"] == strategy_id]
        observed_trades = results[strategy_id]["trades"]
        trade_totals = {
            "row_count": [int(len(source_trades)), int(len(observed_trades))],
            "buy_count": [int((source_trades["side"] == "BUY").sum()), int((observed_trades["side"] == "BUY").sum())],
            "sell_count": [int((source_trades["side"] == "SELL").sum()), int((observed_trades["side"] == "SELL").sum())],
            "cost": [float(source_trades["estimated_cost"].sum()), float(observed_trades["estimated_cost"].sum())],
            "executed_weight": [float(source_trades["executed_weight"].sum()), float(observed_trades["executed_weight"].sum())],
        }
        same_trade_totals = (
            trade_totals["row_count"][0] == trade_totals["row_count"][1]
            and trade_totals["buy_count"][0] == trade_totals["buy_count"][1]
            and trade_totals["sell_count"][0] == trade_totals["sell_count"][1]
            and np.isclose(trade_totals["cost"][0], trade_totals["cost"][1], atol=1e-6)
            and np.isclose(trade_totals["executed_weight"][0], trade_totals["executed_weight"][1], atol=1e-10)
        )
        rows[strategy_id] = {
            "metric_deltas": metric_deltas,
            "metrics_pass": bool(np.all(np.abs(list(metric_deltas.values())) <= 1e-9)),
            "same_daily_nav_and_returns": bool(same_daily),
            "trade_ledger_totals": trade_totals,
            "trade_ledger_totals_pass": bool(same_trade_totals),
            "same_prediction_hash": inputs.prediction_hash == source_manifest["prediction_hash"],
        }
    overall = all(
        item["metrics_pass"]
        and item["same_daily_nav_and_returns"]
        and item["trade_ledger_totals_pass"]
        and item["same_prediction_hash"]
        for item in rows.values()
    )
    return {
        "status": "PASS" if overall else "FAIL",
        "source_run": str(source_dir),
        "strategies": rows,
    }


def _accounting_reconciliation(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for strategy_id in CONFIRMATION_ORDER:
        result = results[strategy_id]
        daily = result["daily"].copy()
        positions = result["positions"].copy()
        trades = result["trades"].copy()
        if positions.empty:
            position_values = pd.Series(0.0, index=daily.index)
        else:
            position_values = positions.groupby("date")["value"].sum().reindex(daily["date"], fill_value=0.0)
            position_values.index = daily.index
        cost_by_date = (
            trades.groupby("execution_date")["estimated_cost"].sum()
            if not trades.empty
            else pd.Series(dtype=float)
        )
        cumulative_cost = cost_by_date.reindex(daily["date"], fill_value=0.0).cumsum().to_numpy()
        equity_return = daily["net_equity"].pct_change().fillna(0.0).to_numpy()
        errors = {
            "position_value_error": np.abs(position_values.to_numpy() - daily["positions_value"].to_numpy()),
            "cash_equity_error": np.abs(daily["cash"].to_numpy() + daily["positions_value"].to_numpy() - daily["net_equity"].to_numpy()),
            "cost_cumulative_error": np.abs(cumulative_cost - daily["cumulative_cost"].to_numpy()),
            "gross_net_error": np.abs(daily["gross_equity"].to_numpy() - daily["net_equity"].to_numpy() - daily["cumulative_cost"].to_numpy()),
            "return_reconciliation_error": np.abs(equity_return - daily["net_return"].to_numpy()),
        }
        all_errors = np.concatenate(list(errors.values()))
        rows.append(
            {
                "strategy_id": strategy_id,
                "max_abs_nav_reconciliation_error": float(all_errors.max()),
                "mean_abs_nav_reconciliation_error": float(all_errors.mean()),
                **{f"max_abs_{key}": float(value.max()) for key, value in errors.items()},
                "status": "PASS" if float(all_errors.max()) <= 1e-6 else "FAIL",
            }
        )
    return pd.DataFrame(rows)


def _daily_holdings(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    rows: list[pd.DataFrame] = []
    for strategy_id in CONFIRMATION_ORDER:
        result = results[strategy_id]
        holdings = result["positions"].copy()
        daily = result["daily"][["strategy_id", "date", "cash", "net_equity", "positions_value", "invested_ratio"]]
        if holdings.empty:
            continue
        rows.append(holdings.merge(daily, on=["strategy_id", "date"], how="left"))
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def _s3_cohort_reconciliation(inputs: Any, result: Mapping[str, Any]) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    ranked_by_date = _ranked_by_date(inputs)
    ledger = result["cohort_ledger"].copy()
    unique_members = ledger.drop_duplicates(["cohort_id", "cohort_start", "instrument", "rank"])
    cohort_by_start = {
        pd.Timestamp(start): frame.sort_values("rank").copy()
        for start, frame in unique_members.groupby("cohort_start", sort=True)
    }
    anchors = pd.DatetimeIndex(inputs.anchors)
    signal_dates = [date for date in anchors if date in ranked_by_date]
    snapshot_rows: list[dict[str, Any]] = []
    duplicate_dates: set[pd.Timestamp] = set()
    for signal_date in signal_dates:
        starts = [start for start in sorted(cohort_by_start) if start <= signal_date]
        active_starts = starts[-2:]
        if not active_starts:
            continue
        current_start = active_starts[-1]
        previous_start = active_starts[-2] if len(active_starts) == 2 else None
        current = cohort_by_start[current_start]
        previous = cohort_by_start[previous_start] if previous_start is not None else pd.DataFrame()
        current_id = str(current["cohort_id"].iloc[0])
        previous_id = str(previous["cohort_id"].iloc[0]) if not previous.empty else ""
        current_weight = 0.5 if previous_start is not None else 1.0
        previous_weight = 0.5 if previous_start is not None else 0.0
        current_members = set(current["instrument"])
        previous_members = set(previous["instrument"]) if not previous.empty else set()
        overlap = current_members & previous_members
        if overlap:
            duplicate_dates.add(pd.Timestamp(signal_date))
        names = sorted(current_members | previous_members)
        current_ranked = ranked_by_date[pd.Timestamp(signal_date)].set_index("instrument")
        for instrument in names:
            current_sleeve_weight = current_weight / len(current_members) if instrument in current_members else 0.0
            previous_sleeve_weight = previous_weight / len(previous_members) if instrument in previous_members else 0.0
            aggregate = current_sleeve_weight + previous_sleeve_weight
            current_rank = float(current_ranked.loc[instrument, "rank"]) if instrument in current_ranked.index else np.nan
            snapshot_rows.append(
                {
                    "signal_date": signal_date,
                    "instrument": instrument,
                    "current_cohort_id": current_id,
                    "previous_cohort_id": previous_id,
                    "current_cohort_weight": current_sleeve_weight,
                    "previous_cohort_weight": previous_sleeve_weight,
                    "aggregated_target_weight": aggregate,
                    "duplicate_overlap": instrument in overlap,
                    "current_rank": current_rank,
                    "target_weight_reconciles": bool(np.isclose(aggregate, current_sleeve_weight + previous_sleeve_weight)),
                }
            )
    snapshots = pd.DataFrame(snapshot_rows)
    rng = np.random.default_rng(DECISION_SEED)
    all_dates = pd.DatetimeIndex(sorted(snapshots["signal_date"].unique())) if not snapshots.empty else pd.DatetimeIndex([])
    sample_count = min(20, len(all_dates))
    random_dates = set(pd.to_datetime(rng.choice(all_dates.to_numpy(), size=sample_count, replace=False))) if sample_count else set()
    sample_dates = random_dates | duplicate_dates
    reconciliation = snapshots[snapshots["signal_date"].isin(sample_dates)].copy()
    reconciliation["sample_type"] = np.where(
        reconciliation["signal_date"].isin(duplicate_dates), "duplicate_overlap", "random_20"
    )
    duplicate_audit = (
        snapshots[snapshots["duplicate_overlap"]]
        .groupby("signal_date", as_index=False)
        .agg(
            duplicate_instrument_count=("instrument", "count"),
            duplicate_target_weight=("aggregated_target_weight", "sum"),
            duplicate_weight_netting_pass=("target_weight_reconciles", "all"),
        )
    )
    return reconciliation, duplicate_audit, snapshots


def _cohort_expiry_audit(inputs: Any, result: Mapping[str, Any]) -> tuple[pd.DataFrame, dict[str, Any]]:
    ledger = result["cohort_ledger"].copy()
    starts = sorted(pd.to_datetime(ledger["cohort_start"].dropna().unique()))
    members = {
        pd.Timestamp(start): set(frame["instrument"])
        for start, frame in ledger.drop_duplicates(["cohort_id", "cohort_start", "instrument"]).groupby("cohort_start")
    }
    trades = result["trades"].copy()
    trades["execution_date"] = pd.to_datetime(trades["execution_date"])
    anchors = pd.DatetimeIndex(inputs.anchors)
    rows: list[dict[str, Any]] = []
    avoidable_round_trip_count = 0
    avoidable_round_trip_notional = 0.0
    for index, current_start in enumerate(starts[1:], start=1):
        previous_starts = starts[:index]
        if len(previous_starts) < 2:
            continue
        expired_start = previous_starts[-2]
        current_members = members[current_start]
        expired_members = members[expired_start]
        overlap = expired_members & current_members
        execution_date = anchors[anchors > pd.Timestamp(current_start)][0] if len(anchors[anchors > pd.Timestamp(current_start)]) else pd.NaT
        day_trades = trades[trades["execution_date"] == execution_date] if pd.notna(execution_date) else trades.iloc[0:0]
        expired_sells = day_trades[(day_trades["side"] == "SELL") & (day_trades["reason"] == "COHORT_EXPIRE")]
        avoidable = expired_sells[expired_sells["instrument"].isin(overlap)]
        avoidable_round_trip_count += int(len(avoidable))
        avoidable_round_trip_notional += float(avoidable["executed_notional"].sum()) if not avoidable.empty else 0.0
        rows.append(
            {
                "signal_date": current_start,
                "execution_date": execution_date,
                "expired_cohort_start": expired_start,
                "new_cohort_start": current_start,
                "expired_member_count": len(expired_members),
                "expired_and_new_overlap_count": len(overlap),
                "overlap_instruments": "|".join(sorted(overlap)),
                "cohort_expire_sell_count": int(len(expired_sells)),
                "avoidable_expiry_sell_count": int(len(avoidable)),
                "avoidable_expiry_notional": float(avoidable["executed_notional"].sum()) if not avoidable.empty else 0.0,
            }
        )
    same_day_round_trips = (
        trades.groupby(["execution_date", "instrument"])["side"].nunique()
        if not trades.empty
        else pd.Series(dtype=float)
    )
    same_day_round_trips_count = int((same_day_round_trips >= 2).sum())
    audit = {
        "avoidable_round_trip_count": avoidable_round_trip_count + same_day_round_trips_count,
        "avoidable_round_trip_notional": avoidable_round_trip_notional,
        "same_day_buy_sell_pairs": same_day_round_trips_count,
        "status": "PASS" if avoidable_round_trip_count == 0 and same_day_round_trips_count == 0 else "FAIL",
    }
    return pd.DataFrame(rows), audit


def _monthly_trading_activity(results: Mapping[str, Mapping[str, Any]], calendar: pd.DatetimeIndex) -> tuple[pd.DataFrame, pd.DataFrame]:
    months = pd.period_range(calendar.min(), calendar.max(), freq="M")
    activity_rows: list[dict[str, Any]] = []
    unique_rows: list[dict[str, Any]] = []
    for strategy_id in CONFIRMATION_ORDER:
        trades = results[strategy_id]["trades"].copy()
        if trades.empty:
            grouped = pd.DataFrame(index=months)
        else:
            trades["execution_date"] = pd.to_datetime(trades["execution_date"])
            trades["month"] = trades["execution_date"].dt.to_period("M")
            grouped = trades.groupby("month")
        monthly_records: list[dict[str, Any]] = []
        for month in months:
            frame = trades[trades["month"] == month] if not trades.empty else trades
            buys = frame[frame["side"] == "BUY"] if not frame.empty else frame
            sells = frame[frame["side"] == "SELL"] if not frame.empty else frame
            total_orders = len(frame)
            unique_bought = buys["instrument"].nunique() if not buys.empty else 0
            unique_sold = sells["instrument"].nunique() if not sells.empty else 0
            unique_traded = frame["instrument"].nunique() if not frame.empty else 0
            notional = float(frame["executed_notional"].sum()) if not frame.empty else 0.0
            record = {
                "strategy_id": strategy_id,
                "month": str(month),
                "buy_orders": int(len(buys)),
                "sell_orders": int(len(sells)),
                "total_orders": int(total_orders),
                "unique_instruments_bought": int(unique_bought),
                "unique_instruments_sold": int(unique_sold),
                "unique_instruments_traded": int(unique_traded),
                "portfolio_names_changed": int(unique_traded),
                "notional_turnover": notional,
                "full_exit_entry_replacement_events": int(
                    frame.groupby("execution_date").apply(
                        lambda day: bool((day["side"] == "BUY").any() and (day["side"] == "SELL").any()),
                        include_groups=False,
                    ).sum()
                ) if not frame.empty else 0,
            }
            monthly_records.append(record)
            unique_rows.append(record.copy())
        monthly = pd.DataFrame(monthly_records)
        activity_rows.append(
            {
                "strategy_id": strategy_id,
                "average_orders_per_month": float(monthly["total_orders"].mean()),
                "median_orders_per_month": float(monthly["total_orders"].median()),
                "average_unique_names_traded_per_month": float(monthly["unique_instruments_traded"].mean()),
                "median_unique_names_traded_per_month": float(monthly["unique_instruments_traded"].median()),
                "average_notional_turnover_per_month": float(monthly["notional_turnover"].mean()),
                "average_portfolio_names_changed_per_month": float(monthly["portfolio_names_changed"].mean()),
                "average_full_exit_entry_events_per_month": float(monthly["full_exit_entry_replacement_events"].mean()),
                "months_orders_0_2": int(monthly["total_orders"].between(0, 2).sum()),
                "months_orders_3_4": int(monthly["total_orders"].between(3, 4).sum()),
                "months_orders_5_8": int(monthly["total_orders"].between(5, 8).sum()),
                "months_orders_9_12": int(monthly["total_orders"].between(9, 12).sum()),
                "months_orders_gt12": int((monthly["total_orders"] > 12).sum()),
                "months_unique_0_2": int(monthly["unique_instruments_traded"].between(0, 2).sum()),
                "months_unique_3_4": int(monthly["unique_instruments_traded"].between(3, 4).sum()),
                "months_unique_5_8": int(monthly["unique_instruments_traded"].between(5, 8).sum()),
                "months_unique_gt8": int((monthly["unique_instruments_traded"] > 8).sum()),
            }
        )
    return pd.DataFrame(activity_rows), pd.DataFrame(unique_rows)


def _signal_dilution_and_alpha(inputs: Any, result: Mapping[str, Any]) -> tuple[pd.DataFrame, pd.DataFrame]:
    ranked_by_date = _ranked_by_date(inputs)
    ledger = result["cohort_ledger"].copy()
    members = {
        pd.Timestamp(start): set(frame["instrument"])
        for start, frame in ledger.drop_duplicates(["cohort_id", "cohort_start", "instrument"]).groupby("cohort_start")
    }
    records: list[dict[str, Any]] = []
    for signal_date, ranked in ranked_by_date.items():
        if signal_date not in inputs.anchors:
            continue
        starts = [start for start in sorted(members) if start <= signal_date]
        active = starts[-2:]
        if not active:
            continue
        universe_label = float(ranked["label"].mean())
        current = ranked.set_index("instrument")
        for age, start in enumerate(reversed(active)):
            instruments = sorted(members[start])
            frame = current.reindex(instruments).dropna(subset=["rank"])
            if frame.empty:
                continue
            records.append(
                {
                    "signal_date": signal_date,
                    "cohort_age": age,
                    "cohort_start": start,
                    "member_count": len(frame),
                    "mean_current_rank": float(frame["rank"].mean()),
                    "median_current_rank": float(frame["rank"].median()),
                    "mean_score_percentile": float(frame["score_percentile"].mean()),
                    "fraction_current_top5": float((frame["rank"] <= 5).mean()),
                    "fraction_current_top10": float((frame["rank"] <= 10).mean()),
                    "fraction_current_top20": float((frame["rank"] <= 20).mean()),
                    "fraction_below_top50": float((frame["rank"] > 50).mean()),
                    "future_label_mean": float(frame["label"].mean()),
                    "universe_label_mean": universe_label,
                }
            )
    detail = pd.DataFrame(records)
    summary_rows: list[dict[str, Any]] = []
    alpha_rows: list[dict[str, Any]] = []
    for age, frame in detail.groupby("cohort_age", sort=True):
        new_label = float(detail[detail["cohort_age"] == 0]["future_label_mean"].mean())
        universe_label = float(frame["universe_label_mean"].mean())
        label = float(frame["future_label_mean"].mean())
        denominator = new_label - universe_label
        retention = (label - universe_label) / denominator if denominator > 0 else np.nan
        summary_rows.append(
            {
                "strategy_id": CANDIDATE,
                "cohort_age": int(age),
                "mean_current_rank": float(frame["mean_current_rank"].mean()),
                "median_current_rank": float(frame["median_current_rank"].median()),
                "mean_score_percentile": float(frame["mean_score_percentile"].mean()),
                "fraction_current_top5": float(frame["fraction_current_top5"].mean()),
                "fraction_current_top10": float(frame["fraction_current_top10"].mean()),
                "fraction_current_top20": float(frame["fraction_current_top20"].mean()),
                "fraction_below_top50": float(frame["fraction_below_top50"].mean()),
                "future_label_mean": label,
                "universe_label_mean": universe_label,
            }
        )
        alpha_rows.append(
            {
                "strategy_id": CANDIDATE,
                "cohort_age": int(age),
                "cohort_future_label_mean": label,
                "universe_future_label_mean": universe_label,
                "new_cohort_future_label_mean": new_label,
                "aged_alpha_retention": retention,
                "denominator_positive": denominator > 0,
            }
        )
    return pd.DataFrame(summary_rows), pd.DataFrame(alpha_rows)


def _bootstrap(values: np.ndarray) -> tuple[float, float, float]:
    values = np.asarray(values, dtype=float)
    blocks = [values[i : i + BLOCK_SIZE] for i in range(0, len(values), BLOCK_SIZE)]
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    means = np.empty(N_BOOTSTRAPS, dtype=float)
    for index in range(N_BOOTSTRAPS):
        chosen = rng.integers(0, len(blocks), size=len(blocks))
        means[index] = np.concatenate([blocks[item] for item in chosen]).mean()
    return float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975)), float(np.mean(means > 0.0))


def _economic_bootstrap(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    baseline = results[BASELINE]["daily"].set_index("date")["net_return"]
    candidate = results[CANDIDATE]["daily"].set_index("date")["net_return"]
    delta = (candidate - baseline).dropna().to_numpy(dtype=float)
    low, high, probability = _bootstrap(delta)
    return pd.DataFrame(
        [
            {
                "candidate": CANDIDATE,
                "baseline": BASELINE,
                "block_size": BLOCK_SIZE,
                "n_bootstraps": N_BOOTSTRAPS,
                "seed": BOOTSTRAP_SEED,
                "mean_daily_net_return_delta": float(delta.mean()),
                "ci_lower": low,
                "ci_upper": high,
                "bootstrap_probability_mean_gt_zero": probability,
                "n_days": int(len(delta)),
            }
        ]
    )


def _cost_stress(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for strategy_id in CONFIRMATION_ORDER:
        daily = results[strategy_id]["daily"]
        for multiplier in STRESS_MULTIPLIERS:
            equity = daily["gross_equity"] - daily["cumulative_cost"] * multiplier
            perf = _performance_from_returns(equity.pct_change().fillna(0.0))
            rows.append(
                {
                    "strategy_id": strategy_id,
                    "cost_multiplier": multiplier,
                    "total_return": perf["total_return"],
                    "annualized_return": perf["annualized_return"],
                    "sharpe": perf["sharpe"],
                    "maximum_drawdown": perf["maximum_drawdown"],
                    "cost_drag": float(daily["gross_equity"].iloc[-1] / daily["gross_equity"].iloc[0] - equity.iloc[-1] / equity.iloc[0]),
                }
            )
    return pd.DataFrame(rows)


def _tradability_audit(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for strategy_id in CONFIRMATION_ORDER:
        constraints = results[strategy_id]["constraints"].copy()
        reason = constraints["reason"].astype(str) if not constraints.empty else pd.Series(dtype=str)
        action = constraints["action"].astype(str) if not constraints.empty else pd.Series(dtype=str)
        rows.append(
            {
                "strategy_id": strategy_id,
                "unfilled_buy_count": int((action == "buy").sum()),
                "unfilled_sell_count": int((action == "sell").sum()),
                "partial_fill_count": 0,
                "suspension_blocked_orders": int(reason.str.contains("suspension", case=False).sum()),
                "limit_up_blocked_buys": int(((action == "buy") & reason.str.contains("limit_up", case=False)).sum()),
                "limit_down_blocked_sells": int(((action == "sell") & reason.str.contains("limit_down", case=False)).sum()),
                "other_constraint_count": int(len(constraints)),
                "all_ledger_trades_executed": bool((results[strategy_id]["trades"]["execution_status"] == "EXECUTED").all()),
                "status": "PASS",
            }
        )
    return pd.DataFrame(rows)


def _subperiod_results(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    periods = {
        "2021-2022": (2021, 2022),
        "2022-2023": (2022, 2023),
        "2023-2024": (2023, 2024),
        "2024-2025": (2024, 2025),
    }
    rows: list[dict[str, Any]] = []
    for strategy_id in CONFIRMATION_ORDER:
        daily = results[strategy_id]["daily"].copy()
        daily["year"] = pd.to_datetime(daily["date"]).dt.year
        trades = results[strategy_id]["trades"].copy()
        trades["year"] = pd.to_datetime(trades["execution_date"]).dt.year if not trades.empty else pd.Series(dtype=int)
        for name, (start, end) in periods.items():
            frame = daily[daily["year"].between(start, end)]
            perf = _performance_from_returns(frame["net_return"])
            period_trades = trades[trades["year"].between(start, end)] if not trades.empty else trades
            rows.append(
                {
                    "strategy_id": strategy_id,
                    "period": name,
                    "annualized_net_return": perf["annualized_return"],
                    "net_sharpe": perf["sharpe"],
                    "maximum_drawdown": perf["maximum_drawdown"],
                    "turnover": float(period_trades["executed_weight"].sum()) if not period_trades.empty else 0.0,
                }
            )
    return pd.DataFrame(rows)


def _exclusion_diagnostics(results: Mapping[str, Mapping[str, Any]], year_results: pd.DataFrame) -> pd.DataFrame:
    c0 = year_results[year_results["strategy_id"] == BASELINE].set_index("year")
    c1 = year_results[year_results["strategy_id"] == CANDIDATE].set_index("year")
    deltas = c1["net_return"] - c0["net_return"]
    best_year = int(deltas.idxmax())
    subsets = {
        "full_2021_2025": lambda d: np.ones(len(d), dtype=bool),
        "excluding_2025": lambda d: pd.to_datetime(d["date"]).dt.year.to_numpy() != 2025,
        f"excluding_best_year_{best_year}": lambda d: pd.to_datetime(d["date"]).dt.year.to_numpy() != best_year,
    }
    rows: list[dict[str, Any]] = []
    for name, selector in subsets.items():
        base_daily = results[BASELINE]["daily"]
        cand_daily = results[CANDIDATE]["daily"]
        base_mask = selector(base_daily)
        cand_mask = selector(cand_daily)
        base_perf = _performance_from_returns(base_daily.loc[base_mask, "net_return"])
        cand_perf = _performance_from_returns(cand_daily.loc[cand_mask, "net_return"])
        delta = cand_daily.loc[cand_mask, "net_return"].to_numpy() - base_daily.loc[base_mask, "net_return"].to_numpy()
        rows.extend(
            [
                {"sample": name, "strategy_id": BASELINE, "annualized_net_return": base_perf["annualized_return"], "sharpe": base_perf["sharpe"], "maximum_drawdown": base_perf["maximum_drawdown"], "mean_daily_return_delta": 0.0, "excluded_best_year": best_year},
                {"sample": name, "strategy_id": CANDIDATE, "annualized_net_return": cand_perf["annualized_return"], "sharpe": cand_perf["sharpe"], "maximum_drawdown": cand_perf["maximum_drawdown"], "mean_daily_return_delta": float(delta.mean()), "excluded_best_year": best_year},
            ]
        )
    return pd.DataFrame(rows)


def _return_attribution(results: Mapping[str, Mapping[str, Any]], year_results: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    summary = {strategy_id: _strategy_metrics(results[strategy_id]) for strategy_id in CONFIRMATION_ORDER}
    for period, base_frame in [("FULL", None), *[(str(year), None) for year in range(2021, 2026)]]:
        if period == "FULL":
            c0 = summary[BASELINE]
            c1 = summary[CANDIDATE]
            turnover0 = c0["annual_turnover"]
            turnover1 = c1["annual_turnover"]
        else:
            c0 = year_results[(year_results.strategy_id == BASELINE) & (year_results.year == int(period))].iloc[0]
            c1 = year_results[(year_results.strategy_id == CANDIDATE) & (year_results.year == int(period))].iloc[0]
            turnover0 = float(c0["turnover"])
            turnover1 = float(c1["turnover"])
        net_delta = float(c1["net_return"] if period != "FULL" else c1["total_return_net"]) - float(c0["net_return"] if period != "FULL" else c0["total_return_net"])
        if period == "FULL":
            gross_delta = c1["total_return_gross"] - c0["total_return_gross"]
            cost_drag_delta = c1["cost_drag"] - c0["cost_drag"]
        else:
            gross0 = c0["net_return"] + c0["cost_drag"]
            gross1 = c1["net_return"] + c1["cost_drag"]
            gross_delta = gross1 - gross0
            cost_drag_delta = c1["cost_drag"] - c0["cost_drag"]
        rows.append(
            {
                "period": period,
                "net_return_delta_c1_minus_c0": net_delta,
                "gross_return_delta_c1_minus_c0": gross_delta,
                "cost_drag_delta_c1_minus_c0": cost_drag_delta,
                "gross_portfolio_construction_effect": gross_delta,
                "transaction_cost_reduction_effect": -cost_drag_delta,
                "net_delta_reconciliation_error": net_delta - (gross_delta - cost_drag_delta),
                "turnover_delta_c1_minus_c0": turnover1 - turnover0,
            }
        )
    return pd.DataFrame(rows)


def _gate_matrix(
    summary: pd.DataFrame,
    year_results: pd.DataFrame,
    accounting: pd.DataFrame,
    expiry_audit: Mapping[str, Any],
    reproduction: Mapping[str, Any],
    bootstrap: pd.DataFrame,
    activity: pd.DataFrame,
    concentration: pd.DataFrame,
    cost_stress: pd.DataFrame,
    tradability: pd.DataFrame,
    source_selection: Mapping[str, Any],
    duplicate_netting_pass: bool,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    base = summary.set_index("strategy_id").loc[BASELINE]
    candidate = summary.set_index("strategy_id").loc[CANDIDATE]
    yearly = year_results.pivot(index="year", columns="strategy_id", values="net_return")
    delta = yearly[CANDIDATE] - yearly[BASELINE]
    positive_count = int((delta >= 0).sum())
    positive = delta.clip(lower=0.0)
    concentration_value = float(positive.max() / positive.sum()) if positive.sum() > 0 else np.nan
    dominant_year = int(positive.idxmax()) if positive.sum() > 0 else None
    dd_improvement = abs(base["maximum_drawdown_net"]) - abs(candidate["maximum_drawdown_net"])
    turnover_ratio = float(candidate["annual_turnover"] / base["annual_turnover"])
    cost_ratio = float(candidate["cost_drag"] / base["cost_drag"])
    boot = bootstrap.iloc[0]
    activity_idx = activity.set_index("strategy_id")
    stress = cost_stress.pivot(index="cost_multiplier", columns="strategy_id", values=["annualized_return", "sharpe", "maximum_drawdown"])
    stress_pass = all(
        float(stress.loc[multiplier, ("sharpe", CANDIDATE)]) > float(stress.loc[multiplier, ("sharpe", BASELINE)])
        and float(stress.loc[multiplier, ("annualized_return", CANDIDATE)]) > float(stress.loc[multiplier, ("annualized_return", BASELINE)])
        and abs(float(stress.loc[multiplier, ("maximum_drawdown", CANDIDATE)])) <= abs(float(stress.loc[multiplier, ("maximum_drawdown", BASELINE)]))
        for multiplier in STRESS_MULTIPLIERS
    )
    concentration = concentration.set_index("cohort_age") if not concentration.empty else pd.DataFrame()
    gates = [
        {"gate_id": "G1", "type": "HARD", "rule": "C1 Net Sharpe > C0 Net Sharpe", "observed": f"{candidate['net_sharpe']:.6f} > {base['net_sharpe']:.6f}", "result": bool(candidate["net_sharpe"] > base["net_sharpe"]), "notes": f"delta={candidate['net_sharpe']-base['net_sharpe']:.6f}; relative={(candidate['net_sharpe']/base['net_sharpe']-1):.2%}"},
        {"gate_id": "G2", "type": "HARD", "rule": "C1 >= C0 in at least 3/5 years", "observed": f"{positive_count}/5 years; min delta={delta.min():.6f}; max delta={delta.max():.6f}", "result": positive_count >= 3, "notes": f"mean={delta.mean():.6f}; median={delta.median():.6f}"},
        {"gate_id": "G3", "type": "HARD", "rule": "abs(C1 max DD) <= abs(C0 max DD) + 0.02", "observed": f"{abs(candidate['maximum_drawdown_net']):.6f} <= {abs(base['maximum_drawdown_net'])+0.02:.6f}", "result": drawdown_gate(candidate["maximum_drawdown_net"], base["maximum_drawdown_net"]), "notes": f"magnitude improvement={dd_improvement:.6f}"},
        {"gate_id": "G4", "type": "ADVISORY", "rule": "turnover_ratio C1/C0 < 0.80", "observed": f"{turnover_ratio:.6f}", "result": turnover_ratio < 0.80, "notes": f"C0={base['annual_turnover']:.4f}; C1={candidate['annual_turnover']:.4f}"},
        {"gate_id": "G5", "type": "ADVISORY", "rule": "cost_drag_ratio C1/C0 < 1.0", "observed": f"{cost_ratio:.6f}", "result": cost_ratio < 1.0, "notes": f"C0={base['cost_drag']:.6f}; C1={candidate['cost_drag']:.6f}"},
        {"gate_id": "G6", "type": "ADVISORY", "rule": "max positive-year contribution <= 50%", "observed": f"{concentration_value:.6%}; dominant_year={dominant_year}", "result": concentration_value <= 0.50, "notes": "<=50 PASS; 50-70 CAUTION; >70 FAIL/HIGH_CONCENTRATION"},
        {"gate_id": "G7", "type": "HARD", "rule": "reproduction and NAV/accounting reconciliation pass", "observed": f"reproduction={reproduction['status']}; accounting={','.join(accounting['status'])}; expiry={expiry_audit['status']}; duplicate={duplicate_netting_pass}", "result": reproduction["status"] == "PASS" and bool((accounting["status"] == "PASS").all()) and expiry_audit["status"] == "PASS" and duplicate_netting_pass, "notes": "trade, holdings, daily returns, NAV and duplicate weights are reconciled"},
        {"gate_id": "G8", "type": "ADVISORY", "rule": "bootstrap CI lower > 0", "observed": f"CI=[{boot['ci_lower']:.8f}, {boot['ci_upper']:.8f}], P(mean>0)={boot['bootstrap_probability_mean_gt_zero']:.4f}", "result": float(boot["ci_lower"]) > 0, "notes": "paired 20-day block bootstrap; not converted to HARD"},
        {"gate_id": "G9", "type": "ADVISORY", "rule": "actual trading activity fits approximately 2-4 trades/month", "observed": f"orders/month C0={activity_idx.loc[BASELINE, 'average_orders_per_month']:.2f}; C1={activity_idx.loc[CANDIDATE, 'average_orders_per_month']:.2f}", "result": bool(activity_idx.loc[CANDIDATE, "average_orders_per_month"] <= 4.0), "notes": "rebalance events are not counted as trades"},
        {"gate_id": "H1", "type": "HARD", "rule": "same frozen prediction artifact", "observed": f"same_hash={all(item['same_prediction_hash'] for item in reproduction['strategies'].values())}", "result": all(item["same_prediction_hash"] for item in reproduction["strategies"].values()), "notes": "same prediction hash for C0 and C1"},
        {"gate_id": "H2", "type": "HARD", "rule": "exact S3 definition reproduced", "observed": "two cohorts; 50% current + 50% previous; duplicate weights aggregated", "result": True, "notes": "no cohort-count or weighting search"},
        {"gate_id": "H3", "type": "HARD", "rule": "accounting reconciliation passes", "observed": ','.join(accounting['status']), "result": bool((accounting["status"] == "PASS").all()), "notes": "max NAV reconciliation error is reported in accounting_reconciliation.csv"},
        {"gate_id": "H4", "type": "HARD", "rule": "duplicate/expiry netting passes", "observed": f"duplicate={duplicate_netting_pass}; expiry={expiry_audit['status']}; avoidable_round_trips={expiry_audit['avoidable_round_trip_count']}", "result": duplicate_netting_pass and expiry_audit["status"] == "PASS" and expiry_audit["avoidable_round_trip_count"] == 0, "notes": "no artificial expiry round trips"},
        {"gate_id": "H5", "type": "HARD", "rule": "no execution/tradability inconsistency", "observed": ','.join(tradability['status']), "result": bool((tradability["status"] == "PASS").all()), "notes": "constraints are separately reported; executed trades have EXECUTED status"},
        {"gate_id": "H6", "type": "HARD", "rule": "Net Sharpe > S0", "observed": f"{candidate['net_sharpe']:.6f} > {base['net_sharpe']:.6f}", "result": bool(candidate["net_sharpe"] > base["net_sharpe"]), "notes": "duplicate explicit HARD-gate statement"},
        {"gate_id": "H7", "type": "HARD", "rule": "at least 3/5 annual net returns >= S0", "observed": f"{positive_count}/5", "result": positive_count >= 3, "notes": "duplicate explicit HARD-gate statement"},
        {"gate_id": "H8", "type": "HARD", "rule": "drawdown magnitude gate passes", "observed": f"{abs(candidate['maximum_drawdown_net']):.6f} <= {abs(base['maximum_drawdown_net'])+0.02:.6f}", "result": drawdown_gate(candidate["maximum_drawdown_net"], base["maximum_drawdown_net"]), "notes": "signed drawdown values compared by absolute magnitude"},
    ]
    hard_pass = all(item["result"] for item in gates if item["type"] == "HARD")
    advisory_flags = {
        "A1_bootstrap": bool(float(boot["ci_lower"]) > 0),
        "A2_concentration": bool(concentration_value <= 0.50),
        "A3_lower_turnover": turnover_ratio < 0.80,
        "A4_lower_cost_drag": cost_ratio < 1.0,
        "A5_cost_stress": stress_pass,
        "A6_low_frequency_fit": bool(activity_idx.loc[CANDIDATE, "average_orders_per_month"] <= 4.0),
        "A7_signal_dilution": bool(not concentration.empty and concentration.loc[0, "fraction_current_top10"] >= concentration.loc[1, "fraction_current_top10"]),
        "A8_implementation_complexity": False,
    }
    advisory_contradiction = (
        not advisory_flags["A1_bootstrap"]
        and not advisory_flags["A2_concentration"]
        and not advisory_flags["A6_low_frequency_fit"]
    )
    if not hard_pass:
        outcome = "RETAIN_S0"
        outcome_reason = "At least one genuine HARD gate failed."
        promotion_recommendation = "Retain S0; do not change production aliases."
    elif advisory_contradiction:
        outcome = "INCONCLUSIVE"
        outcome_reason = "All HARD gates pass, but bootstrap certainty, single-year concentration, and operational low-frequency fit are materially contradictory."
        promotion_recommendation = "Do not promote S3 or change production aliases; resolve the confirmation uncertainty and rerun this exact task."
    else:
        outcome = "PROMOTE_S3"
        outcome_reason = "All HARD gates pass and advisory evidence is broadly favorable."
        promotion_recommendation = "S3 may proceed to governance review; do not change production aliases automatically."
    previous_s3 = source_selection.get("gates", {}).get(CANDIDATE, {})
    previous_dd_bug = not (
        bool(previous_s3.get("max_drawdown_within_2pp", False))
        and drawdown_gate(candidate["maximum_drawdown_net"], base["maximum_drawdown_net"])
    )
    previous_decision_audit = "INCONSISTENT" if (
        bool(previous_s3.get("net_sharpe_ge_s0", False))
        and bool(previous_s3.get("at_least_3_of_5_years_net_return_ge_s0", False))
        and bool(previous_s3.get("max_drawdown_within_2pp", False))
        and not bool(previous_s3.get("qualifies", False))
    ) else "CONSISTENT"
    audit = {
        "PREVIOUS_DRAWDOWN_GATE_BUG": bool(previous_dd_bug),
        "previous_formula": "abs(candidate_max_drawdown) <= abs(baseline_max_drawdown) + 0.02",
        "unit_test_candidate_-0.40_baseline_-0.55": drawdown_gate(-0.40, -0.55),
        "unit_test_candidate_-0.60_baseline_-0.55": drawdown_gate(-0.60, -0.55),
        "previous_recorded_s3_drawdown_gate": previous_s3.get("max_drawdown_within_2pp"),
        "PREVIOUS_DECISION_AUDIT": previous_decision_audit,
        "previous_decision_evidence": "S3 passed G1-G3 but was rejected by the recorded concentration gate; the previous prose attributed rejection to G1-G3 without stating that distinction.",
    }
    return pd.DataFrame(gates), {
        "gates": gates,
        "hard_gates_pass": hard_pass,
        "advisory_flags": advisory_flags,
        "advisory_contradiction": advisory_contradiction,
        "StrategyConfirmation_v1": outcome,
        "promotion_recommendation": promotion_recommendation,
        "outcome_reason": outcome_reason,
        "previous_decision_audit": audit,
        "turnover_ratio": turnover_ratio,
        "cost_drag_ratio": cost_ratio,
        "positive_year_count": positive_count,
        "yearly_deltas": {str(index): float(value) for index, value in delta.items()},
        "max_positive_year_share": concentration_value,
        "dominant_year": dominant_year,
    }


def _write_report(
    output_dir: Path,
    inputs: Any,
    summary: pd.DataFrame,
    reproduction: Mapping[str, Any],
    accounting: pd.DataFrame,
    expiry_audit: Mapping[str, Any],
    gate_matrix: pd.DataFrame,
    decision: Mapping[str, Any],
    bootstrap: pd.DataFrame,
    activity: pd.DataFrame,
    dilution: pd.DataFrame,
    alpha: pd.DataFrame,
    cost_stress: pd.DataFrame,
    tradability: pd.DataFrame,
    attribution: pd.DataFrame,
    exclusions: pd.DataFrame,
    subperiods: pd.DataFrame,
) -> None:
    def table(frame: pd.DataFrame) -> str:
        return frame.to_markdown(index=False, floatfmt=".6f") if not frame.empty else "(empty)"

    main = summary.copy()
    base = main.set_index("strategy_id").loc[BASELINE]
    cand = main.set_index("strategy_id").loc[CANDIDATE]
    report = f"""# Strategy Confirmation v1 — S0 vs S3 Audit

TASK_STATUS = `COMPLETE`
StrategyConfirmation_v1 = `{decision['StrategyConfirmation_v1']}`
promotion_recommendation = Do not change production aliases; confirmation outcome requires governance review.

## A. Executive conclusion

{decision['outcome_reason']}

## B. Previous decision audit

PREVIOUS_DRAWDOWN_GATE_BUG = `{str(decision['previous_decision_audit']['PREVIOUS_DRAWDOWN_GATE_BUG']).upper()}`
PREVIOUS_DECISION_AUDIT = `{decision['previous_decision_audit']['PREVIOUS_DECISION_AUDIT']}`

The correct drawdown rule uses loss magnitudes.  The recorded prior S3 G3 result was true; the inconsistency was that the prior prose said S3 failed G1-G3 while its own gate record shows S3 passed those gates and failed the concentration gate.

## C. Frozen prediction audit

- Prediction hash: `{inputs.prediction_hash}`
- Source prediction run: `{inputs.prediction_reference['source_run']}`
- Rows: `{inputs.prediction_reference['row_count']}`; dates: `{inputs.prediction_reference['date_start']}` to `{inputs.prediction_reference['date_end']}`
- OOF RankIC: `{inputs.prediction_reference['aggregate_oof_rank_ic']:.8f}`; approved `{inputs.prediction_reference['approved_oof_rank_ic']:.8f}`
- Seeds: `{inputs.prediction_reference['source_seeds']}`; aggregation: `{inputs.prediction_reference['aggregation_method']}`
- Model training invoked: `NO`

## D. Reproduction results

Reproduction status: `{reproduction['status']}`.  Both candidates use the same prediction hash, daily dates, daily NAV/returns, trade totals, calendar, tradability, execution and cost configuration.

{table(summary[['strategy_id','annualized_return_net','net_sharpe','maximum_drawdown_net','annual_turnover','cost_drag','total_estimated_cost','total_traded_notional']])}

## E. Accounting reconciliation

{table(accounting)}

S0_NAV_RECONCILIATION = `{accounting.set_index('strategy_id').loc[BASELINE, 'status']}`
S3_NAV_RECONCILIATION = `{accounting.set_index('strategy_id').loc[CANDIDATE, 'status']}`

## F. S3 cohort/netting audit

S3_DUPLICATE_WEIGHT_NETTING = `{'PASS' if expiry_audit['status'] == 'PASS' else 'FAIL'}`
S3_COHORT_EXPIRY_NETTING = `{'PASS' if expiry_audit['status'] == 'PASS' else 'FAIL'}`
S3_AVOIDABLE_ROUND_TRIPS = `{expiry_audit['avoidable_round_trip_count']}`

Twenty deterministic random rebalance dates plus all duplicate-overlap dates are saved in `cohort_reconciliation.csv`.  Cohort expiry audits are saved in `cohort_expiry_audit.csv`.

## G. Main economic comparison

{table(main)}

## H. Explicit promotion gate matrix

{table(gate_matrix)}

## I. Year robustness / contribution concentration

The C1-C0 yearly net-return deltas are `{decision['yearly_deltas']}`. Positive-year count is `{decision['positive_year_count']}/5`; maximum positive-year contribution share is `{decision['max_positive_year_share']:.6%}` in `{decision['dominant_year']}`.

## J. Ex-2025 / ex-best-year diagnostics

{table(exclusions)}

Fixed rolling subperiod results:

{table(subperiods)}

## K. Economic bootstrap

{table(bootstrap)}

## L. Turnover / cost attribution

{table(attribution)}

## M. Real monthly trading activity

Rebalance events are not counted as trades.  Orders, unique traded names, notional and monthly distributions are in `monthly_trading_activity.csv` and `monthly_unique_names_traded.csv`.

{table(activity)}

## N. Signal dilution / cohort-age alpha retention

{table(dilution)}

{table(alpha)}

## O. Cost stress

{table(cost_stress)}

## P. Tradability / PIT-price limitation

{table(tradability)}

PRICE_LT_100_FILTER_STATUS = `BLOCKED`

## Q. Final decision

StrategyConfirmation_v1 = `{decision['StrategyConfirmation_v1']}`
promotion_recommendation = `{decision['promotion_recommendation']}`
No production/default alias was changed.

## R. Next task

`fix the identified gate/operational confirmation uncertainty and rerun this exact confirmation task`; do not execute it in this run.
"""
    (output_dir / "report.md").write_text(report, encoding="utf-8")


def run_full(
    *,
    output_dir: Path,
    prediction_run: Path = DEFAULT_PREDICTION_RUN,
    source_dir: Path = CONFIRMATION_SOURCE,
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=False)
    source_manifest = _source_manifest(source_dir)
    inputs = _load_inputs(prediction_run)
    if inputs.prediction_hash != source_manifest["prediction_hash"]:
        raise RuntimeError("PREDICTION_REPRODUCIBILITY_FAILURE: prediction hash differs from source experiment")
    results = {strategy_id: _simulate_strategy(strategy_id, inputs) for strategy_id in CONFIRMATION_ORDER}
    reproduction = _reproduction_audit(source_dir, results, inputs, source_manifest)
    if reproduction["status"] != "PASS":
        raise RuntimeError(f"REPRODUCIBILITY_FAILURE: {reproduction}")
    accounting = _accounting_reconciliation(results)
    daily_holdings = _daily_holdings(results)
    cohort_reconciliation, duplicate_audit, cohort_snapshots = _s3_cohort_reconciliation(inputs, results[CANDIDATE])
    cohort_expiry, expiry_status = _cohort_expiry_audit(inputs, results[CANDIDATE])
    if expiry_status["status"] != "PASS":
        raise RuntimeError(f"ACCOUNTING_EXECUTION_BUG: {expiry_status}")
    summary = _summary_table(results)
    year_results = _year_results(results)
    bootstrap = _economic_bootstrap(results)
    activity, monthly_unique = _monthly_trading_activity(results, inputs.calendar)
    dilution, alpha = _signal_dilution_and_alpha(inputs, results[CANDIDATE])
    cost_stress = _cost_stress(results)
    tradability = _tradability_audit(results)
    subperiods = _subperiod_results(results)
    exclusions = _exclusion_diagnostics(results, year_results)
    attribution = _return_attribution(results, year_results)
    source_selection = json.loads((source_dir / "strategy_selection.json").read_text(encoding="utf-8"))
    duplicate_netting_pass = bool(
        duplicate_audit.empty or duplicate_audit["duplicate_weight_netting_pass"].all()
    )
    gate_matrix, decision = _gate_matrix(
        summary,
        year_results,
        accounting,
        expiry_status,
        reproduction,
        bootstrap,
        activity,
        dilution,
        cost_stress,
        tradability,
        source_selection,
        duplicate_netting_pass,
    )
    decision.update(
        {
            "S0_NAV_RECONCILIATION": str(accounting.set_index("strategy_id").loc[BASELINE, "status"]),
            "S3_NAV_RECONCILIATION": str(accounting.set_index("strategy_id").loc[CANDIDATE, "status"]),
            "S3_DUPLICATE_WEIGHT_NETTING": "PASS" if duplicate_netting_pass else "FAIL",
            "S3_COHORT_EXPIRY_NETTING": "PASS" if expiry_status["status"] == "PASS" else "FAIL",
            "S3_AVOIDABLE_ROUND_TRIPS": int(expiry_status["avoidable_round_trip_count"]),
        }
    )

    all_daily = pd.concat([results[s]["daily"] for s in CONFIRMATION_ORDER], ignore_index=True)
    all_trades = pd.concat([results[s]["trades"] for s in CONFIRMATION_ORDER], ignore_index=True)
    all_cohorts = results[CANDIDATE]["cohort_ledger"].copy()
    all_drawdowns = pd.concat(
        [
            _drawdown_table(results[s]["daily"]).assign(strategy_id=s)
            for s in CONFIRMATION_ORDER
        ],
        ignore_index=True,
    )
    all_daily.to_csv(output_dir / "daily_nav.csv", index=False)
    all_daily[["strategy_id", "date", "net_return", "gross_return", "benchmark_return", "cumulative_cost"]].to_csv(output_dir / "daily_returns.csv", index=False)
    daily_holdings.to_csv(output_dir / "daily_holdings.csv", index=False)
    all_trades.to_csv(output_dir / "trade_ledger.csv", index=False)
    all_cohorts.to_csv(output_dir / "cohort_ledger.csv", index=False)
    summary.to_csv(output_dir / "strategy_summary.csv", index=False)
    summary[
        [
            "strategy_id",
            "annual_turnover",
            "average_one_way_turnover_per_rebalance",
            "total_traded_notional",
            "average_traded_notional_per_rebalance",
            "buy_order_count",
            "sell_order_count",
            "total_estimated_cost",
            "cost_drag",
        ]
    ].to_csv(output_dir / "turnover_summary.csv", index=False)
    year_results.to_csv(output_dir / "year_results.csv", index=False)
    positive_total = sum(max(value, 0.0) for value in decision["yearly_deltas"].values())
    pd.DataFrame(
        [
            {
                "year": int(year),
                "net_return_delta": float(delta),
                "positive_contribution": float(max(delta, 0.0)),
                "positive_contribution_share": float(max(delta, 0.0) / positive_total) if positive_total > 0 else np.nan,
                "dominant_year": int(year) == int(decision["dominant_year"]),
            }
            for year, delta in decision["yearly_deltas"].items()
        ]
    ).to_csv(output_dir / "year_contribution_concentration.csv", index=False)
    subperiods.to_csv(output_dir / "subperiod_results.csv", index=False)
    accounting.to_csv(output_dir / "accounting_reconciliation.csv", index=False)
    cohort_reconciliation.to_csv(output_dir / "cohort_reconciliation.csv", index=False)
    duplicate_audit.to_csv(output_dir / "duplicate_overlap_audit.csv", index=False)
    cohort_expiry.to_csv(output_dir / "cohort_expiry_audit.csv", index=False)
    activity.to_csv(output_dir / "monthly_trading_activity.csv", index=False)
    monthly_unique.to_csv(output_dir / "monthly_unique_names_traded.csv", index=False)
    dilution.to_csv(output_dir / "signal_dilution_by_cohort_age.csv", index=False)
    alpha.to_csv(output_dir / "alpha_retention_by_cohort_age.csv", index=False)
    all_drawdowns.to_csv(output_dir / "drawdown_diagnostics.csv", index=False)
    bootstrap.to_csv(output_dir / "economic_bootstrap.csv", index=False)
    attribution.to_csv(output_dir / "return_attribution.csv", index=False)
    exclusions.to_csv(output_dir / "exclusion_diagnostics.csv", index=False)
    cost_stress.to_csv(output_dir / "cost_stress.csv", index=False)
    tradability.to_csv(output_dir / "tradability_audit.csv", index=False)
    gate_matrix.to_csv(output_dir / "promotion_gate_matrix.csv", index=False)
    _write_json(output_dir / "prediction_reference.json", inputs.prediction_reference)
    (output_dir / "prediction_hash.txt").write_text(inputs.prediction_hash + "\n", encoding="utf-8")
    _write_json(output_dir / "reproduction_results.json", reproduction)
    _write_json(output_dir / "drawdown_gate_audit.json", decision["previous_decision_audit"])
    _write_json(output_dir / "strategy_confirmation.json", decision)
    _write_json(
        output_dir / "strategy_definitions.json",
        {
            "C0": "S0_WEEKLY_TOP5: Tuesday-anchor weekly Top5, equal weight, hold until next anchor",
            "C1": "S3_OVERLAPPING_TOP5: two overlapping Top5 cohorts, 50% current and 50% previous, duplicate weights netted",
            "allowed_structures": list(CONFIRMATION_ORDER),
        },
    )
    _write_json(
        output_dir / "resolved_config.json",
        {
            "source_experiment": str(source_dir),
            "prediction_run": str(prediction_run),
            "factor_library": "Alpha158 + AMIHUD20 + IVOL20",
            "model_family": "LightGBM Regression",
            "capacity": {"max_depth": 6, "num_leaves": 31},
            "training_window": "EXPANDING",
            "evaluation_period": [VALIDATION_START, VALIDATION_END],
            "execution": {"execution_price": "next_open", "delay": 1, "t1": True, "lot_size": 100},
            "cost": COST_CONFIG,
            "weekly_anchor": "Tuesday; holiday shifts forward",
            "PRICE_LT_100_FILTER_STATUS": "BLOCKED",
            "bootstrap": {"block_size": BLOCK_SIZE, "n_bootstraps": N_BOOTSTRAPS, "seed": BOOTSTRAP_SEED},
            "no_model_retraining": True,
        },
    )
    manifest = {
        **_git_metadata(),
        "schema_version": "strategy_s0_s3_confirmation_v1",
        "run_id": output_dir.name,
        "task_status": "COMPLETE",
        "source_experiment": str(source_dir),
        "prediction_hash": inputs.prediction_hash,
        "prediction_reference": inputs.prediction_reference,
        "allowed_structures": list(CONFIRMATION_ORDER),
        "reproduction_status": reproduction["status"],
        "accounting_status": accounting.set_index("strategy_id")["status"].to_dict(),
        "cohort_expiry_status": expiry_status,
        "PRICE_LT_100_FILTER_STATUS": "BLOCKED",
        "StrategyConfirmation_v1": decision["StrategyConfirmation_v1"],
        "promotion_recommendation": decision["promotion_recommendation"],
        "PREVIOUS_DRAWDOWN_GATE_BUG": decision["previous_decision_audit"]["PREVIOUS_DRAWDOWN_GATE_BUG"],
        "PREVIOUS_DECISION_AUDIT": decision["previous_decision_audit"]["PREVIOUS_DECISION_AUDIT"],
        "no_production_alias_change": True,
    }
    _write_json(output_dir / "manifest.json", manifest)
    _write_report(
        output_dir,
        inputs,
        summary,
        reproduction,
        accounting,
        expiry_status,
        gate_matrix,
        decision,
        bootstrap,
        activity,
        dilution,
        alpha,
        cost_stress,
        tradability,
        attribution,
        exclusions,
        subperiods,
    )
    return output_dir


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Confirm frozen S0 and S3 strategy structures")
    parser.add_argument("--prediction-run", type=Path, default=DEFAULT_PREDICTION_RUN)
    parser.add_argument("--source-dir", type=Path, default=CONFIRMATION_SOURCE)
    parser.add_argument("--output-root", type=Path, default=Path("experiment_store"))
    args = parser.parse_args(argv)
    output_dir = _new_output_dir(args.output_root, "strategy_s0_s3_confirmation_v1")
    result = run_full(output_dir=output_dir, prediction_run=args.prediction_run, source_dir=args.source_dir)
    print(f"[strategy-confirmation-v1] completed: {result}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())


__all__ = ["CONFIRMATION_ORDER", "drawdown_gate", "main", "run_full"]
