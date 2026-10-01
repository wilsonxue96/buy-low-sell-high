"""Qualification of the frozen replacement-only route with a breach-only guard.

The module deliberately keeps the upstream selection and replacement simulator
unchanged.  C0 is the approved replacement-only reference; C1 adds only the
frozen 25% single-name and 50% top-three breach trims, with all proceeds left
in cash.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any, Mapping

import numpy as np
import pandas as pd

from trading_system.backtest.engine import BacktestEngine
from trading_system.experiments.factor_family_challenger import (
    BLOCK_SIZE,
    BOOTSTRAP_SEED,
    N_BOOTSTRAPS,
)
from trading_system.experiments.factor_library_v2 import _new_output_dir
from trading_system.experiments.frozen_prediction_strategy_v1 import (
    COST_CONFIG,
    INITIAL_CAPITAL,
    PREDICTION_RUN,
    VALIDATION_END,
    VALIDATION_START,
    _load_inputs,
    _performance,
    _positions_frame,
)
from trading_system.experiments.no_trade_zone_budget_v3 import (
    MAX_DISCRETIONARY_REPLACEMENTS_PER_CALENDAR_MONTH,
    N2,
    _simulate_suppressed,
)
from trading_system.experiments.replacement_only_execution_v1 import (
    E1 as REPLACEMENT_ONLY,
    _cohort_schedule,
    _decision_frame,
    _decision_hash,
    _engine_and_daily,
    _rename_result,
    _simulate_e1,
)
from trading_system.experiments.strategy_s0_s3_confirmation_v1 import _strategy_metrics
from trading_system.backtest.cost import CostConfig


C0 = "C0_REPLACEMENT_ONLY_REFERENCE"
C1 = "C1_BREACH_ONLY_GUARD"
EXECUTION_ORDER = (C0, C1)
REFERENCE_SOURCE = Path("experiment_store/replacement_only_execution_v1_20260823_105621")
MAX_SINGLE_NAME_WEIGHT = 0.25
MAX_TOP3_WEIGHT = 0.50
EXECUTION_TOLERANCE = 1e-4
INITIAL_SLEEVE_WEIGHT = 0.10
TAXONOMY = (
    "INITIALIZATION_BUY",
    "DISCRETIONARY_REPLACEMENT_SELL",
    "DISCRETIONARY_REPLACEMENT_BUY",
    "RISK_TRIM_SINGLE_NAME",
    "RISK_TRIM_TOP3",
    "FORCED_EXIT",
    "FORCED_REFILL",
    "OTHER",
)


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


def _rename_execution(result: dict[str, Any], old: str, new: str) -> dict[str, Any]:
    renamed = _rename_result(result, old, new)
    renamed["strategy_id"] = new
    logical = renamed.get("logical_positions")
    if isinstance(logical, pd.DataFrame):
        logical = logical.copy()
        if "strategy_id" in logical.columns:
            logical["strategy_id"] = logical["strategy_id"].replace(old, new)
        renamed["logical_positions"] = logical
    for key in ("risk_guard_events", "risk_trim_ledger"):
        frame = renamed.get(key)
        if isinstance(frame, pd.DataFrame):
            frame = frame.copy()
            if "strategy_id" in frame.columns:
                frame["strategy_id"] = frame["strategy_id"].replace(old, new)
            renamed[key] = frame
    return renamed


def _tradability_row(inputs: Any, date: pd.Timestamp, instrument: str) -> dict[str, Any]:
    try:
        frame = inputs.tradability.frame.xs(date, level="datetime")
    except KeyError:
        return {"available": True, "can_sell": True, "reason": "no_row"}
    if instrument not in frame.index:
        return {"available": False, "can_sell": False, "reason": "missing_tradability"}
    row = frame.loc[instrument]
    available = bool(row.get("price_available", False))
    can_sell = bool(row.get("can_sell", False))
    return {"available": available, "can_sell": can_sell, "reason": "tradability"}


def _snapshot(engine: BacktestEngine, price_frame: pd.DataFrame) -> tuple[float, dict[str, float], dict[str, float]]:
    total = float(engine._calculate_portfolio_value(price_frame))
    values: dict[str, float] = {}
    for instrument, position in engine.positions.items():
        if instrument in price_frame.index and "close" in price_frame.columns:
            price = float(price_frame.loc[instrument, "close"])
        else:
            price = float(position.get("last_price", position.get("avg_cost", 0.0)))
        values[str(instrument)] = float(position["volume"] * price)
    weights = {instrument: value / total for instrument, value in values.items() if total > 0}
    return total, values, weights


def _allocate_logical_quantity(
    active_ids: list[str],
    logical_by_cohort: dict[str, list[dict[str, Any]]],
    instrument: str,
    volume: int,
) -> list[dict[str, Any]]:
    remaining = int(volume)
    allocations: list[dict[str, Any]] = []
    for cohort_id in active_ids:
        for slot in sorted(logical_by_cohort.get(cohort_id, []), key=lambda row: int(row["slot_index"])):
            if str(slot["instrument"]) != instrument or int(slot.get("quantity", 0)) <= 0:
                continue
            allocated = min(remaining, int(slot["quantity"]))
            slot["quantity"] = int(slot["quantity"]) - allocated
            allocations.append(
                {
                    "cohort_id": str(slot["cohort_id"]),
                    "slot_index": int(slot["slot_index"]),
                    "instrument": instrument,
                    "quantity": int(allocated),
                }
            )
            remaining -= allocated
            if remaining == 0:
                return allocations
    if remaining:
        raise RuntimeError(
            f"logical cohort allocation shortfall for {instrument}: remaining={remaining}"
        )
    return allocations


def _lot_rounded_trim_notional(excess: float, price_frame: pd.DataFrame, instrument: str) -> float:
    """Round the minimum breach excess up to the canonical 100-share lot."""
    if excess <= 0 or instrument not in price_frame.index or "close" not in price_frame.columns:
        return float(max(0.0, excess))
    price = float(price_frame.loc[instrument, "close"])
    if price <= 0:
        return float(max(0.0, excess))
    lots = int(np.ceil(excess / price / 100.0))
    return float(max(excess, lots * 100 * price))


def _guard_hook_factory(inputs: Any) -> tuple[Any, dict[str, Any]]:
    state: dict[str, Any] = {
        "events": [],
        "trims": [],
        "next_event_id": 1,
    }

    def record_breach_event(
        date: pd.Timestamp,
        engine: BacktestEngine,
        price_frame: pd.DataFrame,
        active_ids: list[str],
        logical_by_cohort: dict[str, list[dict[str, Any]]],
        order_contexts: list[dict[str, Any]],
        guard_type: str,
        instrument: str,
        breached_instruments: list[str],
        pre_total: float,
        pre_values: dict[str, float],
        pre_weights: dict[str, float],
        requested: float,
    ) -> bool:
        event_id = int(state["next_event_id"])
        state["next_event_id"] = event_id + 1
        reason = "RISK_TRIM_SINGLE_NAME" if guard_type == "SINGLE_NAME" else "RISK_TRIM_TOP3"
        pre_cash = float(engine.cash)
        pre_volume = int(engine.positions.get(instrument, {}).get("volume", 0))
        trade_index = len(engine.recorder.to_dataframes()["trades"])
        event: dict[str, Any] = {
            "strategy_id": C1,
            "event_id": event_id,
            "detection_date": date,
            "guard_type": guard_type,
            "reason": reason,
            "instrument": instrument,
            "breached_instruments": ",".join(breached_instruments),
            "pre_total_equity": pre_total,
            "pre_instrument_value": float(pre_values.get(instrument, 0.0)),
            "pre_instrument_weight": float(pre_weights.get(instrument, 0.0)),
            "pre_max_single_weight": float(max(pre_weights.values(), default=0.0)),
            "pre_top3_weight": float(sum(sorted(pre_weights.values(), reverse=True)[:3])),
            "threshold": MAX_SINGLE_NAME_WEIGHT if guard_type == "SINGLE_NAME" else MAX_TOP3_WEIGHT,
            "requested_trim_notional": float(max(0.0, requested)),
            "pre_cash": pre_cash,
            "pre_volume": pre_volume,
            "execution_price": np.nan,
            "executed_volume": 0,
            "executed_notional": 0.0,
            "estimated_cost": 0.0,
            "post_total_equity": pre_total,
            "post_instrument_weight": float(pre_weights.get(instrument, 0.0)),
            "post_max_single_weight": float(max(pre_weights.values(), default=0.0)),
            "post_top3_weight": float(sum(sorted(pre_weights.values(), reverse=True)[:3])),
            "post_cash": pre_cash,
            "logical_allocations": "[]",
            "status": "BLOCKED",
            "block_reason": "",
        }
        price = (
            float(price_frame.loc[instrument, "close"])
            if instrument in price_frame.index and "close" in price_frame.columns
            else 0.0
        )
        tradability = _tradability_row(inputs, date, instrument)
        if instrument not in engine.positions:
            event["block_reason"] = "missing_position"
        elif price <= 0:
            event["block_reason"] = "missing_price"
        elif not tradability["available"] or not tradability["can_sell"]:
            event["block_reason"] = str(tradability["reason"])
        elif requested <= 0:
            event["block_reason"] = "no_excess"
        else:
            before = len(engine.recorder.to_dataframes()["trades"])
            pre_trade_equity = float(engine._calculate_portfolio_value(price_frame))
            engine._execute_trade(
                instrument,
                0,
                price,
                str(date),
                is_buy=False,
                diff=float(requested),
            )
            trades = engine.recorder.to_dataframes()["trades"]
            if len(trades) > before:
                raw = trades.iloc[-1].to_dict()
                executed_volume = int(raw["volume"])
                executed_notional = float(raw["amount"])
                cost = float(raw["cost"])
                allocations = _allocate_logical_quantity(
                    active_ids,
                    logical_by_cohort,
                    instrument,
                    executed_volume,
                )
                order_contexts.append(
                    {
                        **raw,
                        "trade_index": trade_index,
                        "execution_date": date,
                        "side": "SELL",
                        "instrument": instrument,
                        "signal_date": date,
                        "primary_reason": reason,
                        "replacement_id": "",
                        "cohort_id": ";".join(item["cohort_id"] for item in allocations),
                        "slot_index": -1,
                        "forced": False,
                        "forced_refill": False,
                        "pre_trade_equity": pre_trade_equity,
                    }
                )
                post_total, _, post_weights = _snapshot(engine, price_frame)
                event.update(
                    {
                        "execution_price": float(raw["price"]),
                        "executed_volume": executed_volume,
                        "executed_notional": executed_notional,
                        "estimated_cost": cost,
                        "post_total_equity": post_total,
                        "post_instrument_weight": float(post_weights.get(instrument, 0.0)),
                        "post_max_single_weight": float(max(post_weights.values(), default=0.0)),
                        "post_top3_weight": float(sum(sorted(post_weights.values(), reverse=True)[:3])),
                        "post_cash": float(engine.cash),
                        "logical_allocations": json.dumps(allocations, ensure_ascii=False),
                        "status": "EXECUTED",
                        "block_reason": "",
                    }
                )
                state["trims"].append(
                    {
                        **event,
                        "date": date,
                        "side": "SELL",
                        "risk_trim_reason": reason,
                    }
                )
                state["events"].append(event)
                return True
            event["block_reason"] = "lot_or_engine_rejection"
        state["events"].append(event)
        return False

    def hook(
        date: pd.Timestamp,
        engine: BacktestEngine,
        hook_inputs: Any,
        active_ids: list[str],
        logical_by_cohort: dict[str, list[dict[str, Any]]],
        order_contexts: list[dict[str, Any]],
    ) -> None:
        if not engine.positions:
            return
        price_frame = hook_inputs.price_by_date[date]
        # Single-name breaches are resolved first, in descending breach size.
        for _ in range(20):
            total, values, weights = _snapshot(engine, price_frame)
            single_breaches = sorted(
                [instrument for instrument, weight in weights.items() if weight > MAX_SINGLE_NAME_WEIGHT],
                key=lambda instrument: (-weights[instrument], instrument),
            )
            if not single_breaches:
                break
            instrument = single_breaches[0]
            total, values, weights = _snapshot(engine, price_frame)
            current_weight = float(weights.get(instrument, 0.0))
            requested = _lot_rounded_trim_notional(
                values.get(instrument, 0.0) - MAX_SINGLE_NAME_WEIGHT * total,
                price_frame,
                instrument,
            )
            if current_weight <= MAX_SINGLE_NAME_WEIGHT:
                continue
            executed = record_breach_event(
                date,
                engine,
                price_frame,
                active_ids,
                logical_by_cohort,
                order_contexts,
                "SINGLE_NAME",
                instrument,
                [instrument],
                total,
                values,
                weights,
                requested,
            )
            if not executed:
                break
        # Recompute after every single-name trim and then trim only current top-three names.
        for _ in range(10):
            total, values, weights = _snapshot(engine, price_frame)
            top3 = sorted(weights, key=lambda instrument: (-weights[instrument], instrument))[:3]
            top3_weight = float(sum(weights[instrument] for instrument in top3))
            if top3_weight <= MAX_TOP3_WEIGHT:
                break
            instrument = top3[0]
            requested = _lot_rounded_trim_notional(
                sum(values[name] for name in top3) - MAX_TOP3_WEIGHT * total,
                price_frame,
                instrument,
            )
            executed = record_breach_event(
                date,
                engine,
                price_frame,
                active_ids,
                logical_by_cohort,
                order_contexts,
                "TOP3",
                instrument,
                top3,
                total,
                values,
                weights,
                requested,
            )
            if not executed:
                break

    return hook, state


def _simulate_c1(inputs: Any, e0: Mapping[str, Any]) -> dict[str, Any]:
    hook, state = _guard_hook_factory(inputs)
    result = _simulate_e1(inputs, e0, post_execution_hook=hook)
    result = _rename_execution(result, REPLACEMENT_ONLY, C1)
    events = pd.DataFrame(state["events"])
    trims = pd.DataFrame(state["trims"])
    result["risk_guard_events"] = events
    result["risk_trim_ledger"] = trims
    return result


def _empty_trim_frame() -> pd.DataFrame:
    return pd.DataFrame(
        columns=[
            "strategy_id",
            "event_id",
            "detection_date",
            "date",
            "guard_type",
            "reason",
            "risk_trim_reason",
            "instrument",
            "breached_instruments",
            "pre_total_equity",
            "pre_instrument_value",
            "pre_instrument_weight",
            "pre_max_single_weight",
            "pre_top3_weight",
            "threshold",
            "requested_trim_notional",
            "pre_cash",
            "pre_volume",
            "execution_price",
            "executed_volume",
            "executed_notional",
            "estimated_cost",
            "post_total_equity",
            "post_instrument_weight",
            "post_max_single_weight",
            "post_top3_weight",
            "post_cash",
            "logical_allocations",
            "side",
            "status",
            "block_reason",
        ]
    )


def _daily_concentration(results: Mapping[str, Mapping[str, Any]], calendar: pd.DatetimeIndex) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for strategy_id in EXECUTION_ORDER:
        if strategy_id not in results:
            continue
        result = results[strategy_id]
        positions = result["positions"]
        daily = result["daily"].set_index("date")
        for date in calendar:
            frame = positions[positions["date"] == date] if not positions.empty else positions
            weights = frame["weight"].astype(float).tolist() if not frame.empty else []
            positive = sorted((weight for weight in weights if weight > 0), reverse=True)
            cash_ratio = float(daily.loc[date, "cash"] / daily.loc[date, "net_equity"])
            rows.append(
                {
                    "strategy_id": strategy_id,
                    "date": date,
                    "max_single_name_weight": positive[0] if positive else 0.0,
                    "top3_weight": float(sum(positive[:3])),
                    "cash_ratio": cash_ratio,
                    "single_name_breach": bool(positive and positive[0] > MAX_SINGLE_NAME_WEIGHT),
                    "top3_breach": bool(sum(positive[:3]) > MAX_TOP3_WEIGHT),
                }
            )
    return pd.DataFrame(rows)


def _concentration_summary(
    daily_concentration: pd.DataFrame,
    results: Mapping[str, Mapping[str, Any]],
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for strategy_id in EXECUTION_ORDER:
        if strategy_id not in results:
            continue
        frame = daily_concentration[daily_concentration["strategy_id"] == strategy_id]
        metric_frame = frame[frame["max_single_name_weight"] > 0]
        trims = results[strategy_id].get("risk_trim_ledger", pd.DataFrame())
        trim_count = int(len(trims))
        max_single = float(metric_frame["max_single_name_weight"].max())
        avg_top3 = float(metric_frame["top3_weight"].mean())
        rows.append(
            {
                "strategy_id": strategy_id,
                "maximum_single_name_weight": max_single,
                "p95_max_single_name_weight": float(metric_frame["max_single_name_weight"].quantile(0.95)),
                "average_top3_weight": avg_top3,
                "maximum_top3_weight": float(metric_frame["top3_weight"].max()),
                "p95_top3_weight": float(metric_frame["top3_weight"].quantile(0.95)),
                "average_cash_ratio": float(frame["cash_ratio"].mean()),
                "risk_trim_order_count": trim_count,
                "concentration_gate": (
                    "PASS"
                    if max_single <= MAX_SINGLE_NAME_WEIGHT + EXECUTION_TOLERANCE
                    and avg_top3 <= MAX_TOP3_WEIGHT + EXECUTION_TOLERANCE
                    else "FAIL"
                ),
            }
        )
    return pd.DataFrame(rows)


def _order_reason_ledger(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []
    for strategy_id in EXECUTION_ORDER:
        trades = results[strategy_id]["trades"].copy()
        if trades.empty:
            continue
        trades["primary_reason"] = trades["reason"].where(trades["reason"].isin(TAXONOMY), "OTHER")
        trades["original_reason"] = trades["reason"]
        frames.append(trades)
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True, sort=False)


def _monthly_activity(
    results: Mapping[str, Mapping[str, Any]],
    calendar: pd.DatetimeIndex,
    reason_ledger: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    months = pd.period_range(calendar.min(), calendar.max(), freq="M")
    details: list[dict[str, Any]] = []
    summary: list[dict[str, Any]] = []
    for strategy_id in EXECUTION_ORDER:
        trades = reason_ledger[reason_ledger["strategy_id"] == strategy_id].copy()
        if not trades.empty:
            trades["month"] = pd.to_datetime(trades["execution_date"]).dt.to_period("M")
        records: list[dict[str, Any]] = []
        for month in months:
            frame = trades[trades["month"] == month] if not trades.empty else trades
            replacement_ids = (
                frame.loc[frame["replacement_id"].fillna("") != "", "replacement_id"].nunique()
                if not frame.empty
                else 0
            )
            record = {
                "strategy_id": strategy_id,
                "month": str(month),
                "actual_orders": int(len(frame)),
                "buy_orders": int((frame["side"] == "BUY").sum()) if not frame.empty else 0,
                "sell_orders": int((frame["side"] == "SELL").sum()) if not frame.empty else 0,
                "discretionary_replacements": int(replacement_ids),
                "risk_trim_orders": int(frame["primary_reason"].str.startswith("RISK_TRIM").sum()) if not frame.empty else 0,
                "unique_names_traded": int(frame["instrument"].nunique()) if not frame.empty else 0,
                "notional_turnover": float(frame["executed_notional"].sum()) if not frame.empty else 0.0,
                "weight_rebalance_orders": int(frame["primary_reason"].str.startswith("WEIGHT_REBALANCE").sum()) if not frame.empty else 0,
                "sleeve_rebalance_orders": int(frame["primary_reason"].str.startswith("SLEEVE_REBALANCE").sum()) if not frame.empty else 0,
                "cash_normalization_orders": int(frame["primary_reason"].str.startswith("CASH_NORMALIZATION").sum()) if not frame.empty else 0,
            }
            records.append(record)
            details.append(record)
        monthly = pd.DataFrame(records)
        steady = monthly.iloc[1:].copy()
        summary.append(
            {
                "strategy_id": strategy_id,
                "full_average_orders_per_month": float(monthly.actual_orders.mean()),
                "full_median_orders_per_month": float(monthly.actual_orders.median()),
                "full_pct_months_le_4": float((monthly.actual_orders <= 4).mean()),
                "full_pct_months_le_6": float((monthly.actual_orders <= 6).mean()),
                "steady_average_orders_per_month": float(steady.actual_orders.mean()),
                "steady_median_orders_per_month": float(steady.actual_orders.median()),
                "steady_pct_months_le_4": float((steady.actual_orders <= 4).mean()),
                "steady_pct_months_le_6": float((steady.actual_orders <= 6).mean()),
                "full_average_replacements_per_month": float(monthly.discretionary_replacements.mean()),
                "steady_average_replacements_per_month": float(steady.discretionary_replacements.mean()),
                "full_average_risk_trims_per_month": float(monthly.risk_trim_orders.mean()),
                "steady_average_risk_trims_per_month": float(steady.risk_trim_orders.mean()),
                "full_average_unique_names_per_month": float(monthly.unique_names_traded.mean()),
                "steady_average_unique_names_per_month": float(steady.unique_names_traded.mean()),
                "full_average_notional_turnover_per_month": float(monthly.notional_turnover.mean()),
                "steady_average_notional_turnover_per_month": float(steady.notional_turnover.mean()),
                "steady_weight_rebalance_orders": int(steady.weight_rebalance_orders.sum()),
                "steady_sleeve_rebalance_orders": int(steady.sleeve_rebalance_orders.sum()),
                "steady_cash_normalization_orders": int(steady.cash_normalization_orders.sum()),
            }
        )
    activity = pd.DataFrame(summary)
    for row in activity.to_dict("records"):
        pass
    return activity, pd.DataFrame(details)


def _metrics(
    results: Mapping[str, Mapping[str, Any]],
    activity: pd.DataFrame,
    concentration: pd.DataFrame,
) -> pd.DataFrame:
    reference = _strategy_metrics(results[C0])
    activity_index = activity.set_index("strategy_id")
    concentration_index = concentration.set_index("strategy_id")
    rows: list[dict[str, Any]] = []
    for strategy_id in EXECUTION_ORDER:
        metric = _strategy_metrics(results[strategy_id])
        row = {
            **metric,
            **activity_index.loc[strategy_id].to_dict(),
            **concentration_index.loc[strategy_id].to_dict(),
        }
        row["deployment_fit"] = (
            "PASS"
            if row["steady_average_orders_per_month"] <= 4
            and row["steady_median_orders_per_month"] <= 4
            and row["steady_pct_months_le_4"] >= 0.8
            else (
                "NEAR"
                if row["steady_average_orders_per_month"] <= 6
                and row["steady_median_orders_per_month"] <= 6
                and row["steady_pct_months_le_6"] >= 0.8
                else "FAIL"
            )
        )
        row["return_retention"] = metric["annualized_return_net"] / reference["annualized_return_net"]
        row["sharpe_retention"] = metric["net_sharpe"] / reference["net_sharpe"]
        row["drawdown_ratio"] = abs(metric["maximum_drawdown_net"]) / abs(reference["maximum_drawdown_net"])
        row["order_ratio"] = row["steady_average_orders_per_month"] / activity_index.loc[C0, "steady_average_orders_per_month"]
        row["turnover_ratio"] = metric["annual_turnover"] / reference["annual_turnover"]
        rows.append(row)
    return pd.DataFrame(rows)


def _year_results(
    results: Mapping[str, Mapping[str, Any]],
    activity_detail: pd.DataFrame,
    daily_concentration: pd.DataFrame,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for strategy_id in EXECUTION_ORDER:
        daily = results[strategy_id]["daily"].copy()
        daily["year"] = pd.to_datetime(daily["date"]).dt.year
        trades = results[strategy_id]["trades"].copy()
        if not trades.empty:
            trades["execution_date"] = pd.to_datetime(trades["execution_date"])
        for year, frame in daily.groupby("year"):
            perf = _performance(frame["net_equity"], frame["net_return"])
            year_trades = trades[trades["execution_date"].dt.year == year] if not trades.empty else trades
            month = activity_detail[activity_detail["strategy_id"] == strategy_id].copy()
            month["year"] = pd.to_datetime(month["month"]).dt.year
            year_month = month[month["year"] == year]
            conc = daily_concentration[
                (daily_concentration["strategy_id"] == strategy_id)
                & (pd.to_datetime(daily_concentration["date"]).dt.year == year)
            ]
            cash = frame["cash"] / frame["net_equity"]
            rows.append(
                {
                    "strategy_id": strategy_id,
                    "year": int(year),
                    "net_return": perf["total_return"],
                    "net_sharpe": perf["sharpe"],
                    "maximum_drawdown": perf["maximum_drawdown"],
                    "actual_orders_per_month": float(year_month["actual_orders"].mean()),
                    "risk_trims_per_month": float(year_month["risk_trim_orders"].mean()),
                    "annual_turnover": float(year_trades["executed_weight"].abs().sum()) if not year_trades.empty else 0.0,
                    "cost_drag": float(year_trades["estimated_cost"].sum()) / max(1.0, float(frame["net_equity"].iloc[0])) if not year_trades.empty else 0.0,
                    "average_cash_ratio": float(cash.mean()),
                    "maximum_single_name_weight": float(conc["max_single_name_weight"].max()),
                    "average_top3_weight": float(conc["top3_weight"].mean()),
                }
            )
    result = pd.DataFrame(rows)
    ref = result[result["strategy_id"] == C0].set_index("year")
    result["annual_net_return_delta_vs_c0"] = result.apply(lambda row: row.net_return - ref.loc[row.year, "net_return"], axis=1)
    result["annual_sharpe_delta_vs_c0"] = result.apply(lambda row: row.net_sharpe - ref.loc[row.year, "net_sharpe"], axis=1)
    result["annual_order_delta_vs_c0"] = result.apply(lambda row: row.actual_orders_per_month - ref.loc[row.year, "actual_orders_per_month"], axis=1)
    return result


def _cohort_weights(result: Mapping[str, Any], schedule: list[dict[str, Any]], inputs: Any, strategy_id: str) -> pd.DataFrame:
    logical = result["logical_positions"]
    rows: list[dict[str, Any]] = []
    execution_starts = {
        cohort["cohort_id"]: next(
            (date for date in inputs.calendar if date > cohort["cohort_start"]),
            cohort["cohort_start"],
        )
        for cohort in schedule
    }
    for date in inputs.calendar:
        active = [cohort for cohort in schedule if execution_starts[cohort["cohort_id"]] <= date][-2:]
        values = logical[logical["date"] == date].groupby("cohort_id")["value"].sum().to_dict() if not logical.empty else {}
        total = float(result["daily"].loc[result["daily"]["date"] == date, "net_equity"].iloc[0])
        ordered = list(reversed(active))
        rows.append(
            {
                "strategy_id": strategy_id,
                "date": date,
                "cohort_1_id": ordered[0]["cohort_id"] if ordered else "",
                "cohort_2_id": ordered[1]["cohort_id"] if len(ordered) > 1 else "",
                "cohort_1_actual_weight": float(values.get(ordered[0]["cohort_id"], 0.0) / total) if ordered and total > 0 else 0.0,
                "cohort_2_actual_weight": float(values.get(ordered[1]["cohort_id"], 0.0) / total) if len(ordered) > 1 and total > 0 else 0.0,
            }
        )
    weights = pd.DataFrame(rows)
    weights["cohort_weight_sum"] = weights["cohort_1_actual_weight"] + weights["cohort_2_actual_weight"]
    weights["absolute_deviation_from_50_50"] = np.where(
        weights["cohort_2_id"] == "",
        abs(weights["cohort_1_actual_weight"] - 0.5),
        abs(weights["cohort_1_actual_weight"] - weights["cohort_weight_sum"] / 2.0),
    )
    return weights


def _trade_sizes(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for strategy_id in EXECUTION_ORDER:
        trades = results[strategy_id]["trades"]
        if trades.empty:
            rows.append({"strategy_id": strategy_id, "median_order_notional": 0.0, "mean_order_notional": 0.0, "p10_order_notional": 0.0, "p90_order_notional": 0.0, "minimum_order_notional": 0.0, "orders_below_0_5pct_nav": 0, "orders_below_1pct_nav": 0})
            continue
        ratio = trades["executed_notional"] / trades["pre_trade_equity"].replace(0, np.nan)
        rows.append({"strategy_id": strategy_id, "median_order_notional": float(trades["executed_notional"].median()), "mean_order_notional": float(trades["executed_notional"].mean()), "p10_order_notional": float(trades["executed_notional"].quantile(0.1)), "p90_order_notional": float(trades["executed_notional"].quantile(0.9)), "minimum_order_notional": float(trades["executed_notional"].min()), "orders_below_0_5pct_nav": int((ratio < 0.005).sum()), "orders_below_1pct_nav": int((ratio < 0.01).sum())})
    return pd.DataFrame(rows)


def _attribution(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    base = results[C0]["daily"]
    base_gross = float(base["gross_equity"].iloc[-1] / base["gross_equity"].iloc[0] - 1)
    base_net = float(base["net_equity"].iloc[-1] / base["net_equity"].iloc[0] - 1)
    rows: list[dict[str, Any]] = []
    for strategy_id in EXECUTION_ORDER:
        daily = results[strategy_id]["daily"]
        gross = float(daily["gross_equity"].iloc[-1] / daily["gross_equity"].iloc[0] - 1)
        net = float(daily["net_equity"].iloc[-1] / daily["net_equity"].iloc[0] - 1)
        drag = gross - net
        rows.append({"strategy_id": strategy_id, "gross_return": gross, "net_return": net, "total_traded_notional": float(results[strategy_id]["trades"]["executed_notional"].sum()), "transaction_cost": float(results[strategy_id]["trades"]["estimated_cost"].sum()), "cost_drag": drag, "net_difference_vs_c0": net - base_net, "gross_portfolio_weight_path_effect_vs_c0": gross - base_gross, "transaction_cost_effect_vs_c0": (base_gross - base_net) - drag, "decomposition_residual": (net - base_net) - ((gross - base_gross) + ((base_gross - base_net) - drag))})
    return pd.DataFrame(rows)


def _cost_stress(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for strategy_id in EXECUTION_ORDER:
        daily = results[strategy_id]["daily"]
        for multiplier in (0.5, 1.0, 2.0):
            equity = daily["gross_equity"] - daily["cumulative_cost"] * multiplier
            returns = equity.pct_change().fillna(0.0)
            perf = _performance(equity, returns)
            rows.append({"strategy_id": strategy_id, "cost_multiplier": multiplier, "annualized_net_return": perf["annualized_return"], "net_sharpe": perf["sharpe"], "maximum_drawdown": perf["maximum_drawdown"]})
    return pd.DataFrame(rows)


def _bootstrap(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    base = results[C0]["daily"].set_index("date")["net_return"]
    candidate = results[C1]["daily"].set_index("date")["net_return"]
    delta = (candidate - base).dropna().to_numpy(dtype=float)
    blocks = [delta[index : index + BLOCK_SIZE] for index in range(0, len(delta), BLOCK_SIZE)]
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    means = np.empty(N_BOOTSTRAPS, dtype=float)
    for index in range(N_BOOTSTRAPS):
        chosen = rng.integers(0, len(blocks), size=len(blocks))
        means[index] = np.concatenate([blocks[item] for item in chosen]).mean()
    return pd.DataFrame([{"candidate": C1, "baseline": C0, "block_size": BLOCK_SIZE, "n_bootstraps": N_BOOTSTRAPS, "seed": BOOTSTRAP_SEED, "mean_daily_delta": float(delta.mean()), "ci_lower": float(np.quantile(means, 0.025)), "ci_upper": float(np.quantile(means, 0.975)), "probability_mean_gt_zero": float(np.mean(means > 0)), "n_days": len(delta)}])


def _accounting(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for strategy_id in EXECUTION_ORDER:
        result = results[strategy_id]
        daily = result["daily"]
        positions = result["positions"]
        trades = result["trades"]
        position_values = positions.groupby("date")["value"].sum().reindex(daily["date"], fill_value=0.0) if not positions.empty else pd.Series(0.0, index=daily["date"])
        costs = trades.groupby("execution_date")["estimated_cost"].sum() if not trades.empty else pd.Series(dtype=float)
        cumulative = costs.reindex(daily["date"], fill_value=0.0).cumsum().to_numpy()
        errors = np.concatenate([
            np.abs(position_values.to_numpy() - daily["positions_value"].to_numpy()),
            np.abs(daily["cash"].to_numpy() + daily["positions_value"].to_numpy() - daily["net_equity"].to_numpy()),
            np.abs(cumulative - daily["cumulative_cost"].to_numpy()),
            np.abs(daily["gross_equity"].to_numpy() - daily["net_equity"].to_numpy() - daily["cumulative_cost"].to_numpy()),
            np.abs(daily["net_return"].to_numpy() - daily["net_equity"].pct_change().fillna(0.0).to_numpy()),
        ])
        logical_pass = True
        logical = result["logical_positions"]
        for date, frame in logical.groupby("date"):
            aggregate = frame[frame["quantity"] > 0].groupby("instrument")["quantity"].sum().sort_index()
            broker = positions[positions["date"] == date].set_index("instrument")["volume"].sort_index()
            if not aggregate.equals(broker):
                logical_pass = False
                break
        trims = result.get("risk_trim_ledger", pd.DataFrame())
        trim_post_pass = True
        if not trims.empty:
            single_trim = trims[trims["guard_type"] == "SINGLE_NAME"]
            top3_trim = trims[trims["guard_type"] == "TOP3"]
            trim_post_pass = bool(
                (single_trim.empty or (single_trim["post_max_single_weight"] <= MAX_SINGLE_NAME_WEIGHT + EXECUTION_TOLERANCE).all())
                and (top3_trim.empty or (top3_trim["post_top3_weight"] <= MAX_TOP3_WEIGHT + EXECUTION_TOLERANCE).all())
            )
        rows.append({"strategy_id": strategy_id, "max_abs_reconciliation_error": float(errors.max()), "mean_abs_reconciliation_error": float(errors.mean()), "nav_cash_position_cost_return_status": "PASS" if float(errors.max()) <= 1e-6 else "FAIL", "logical_broker_position_status": "PASS" if logical_pass else "FAIL", "risk_trim_post_concentration_status": "PASS" if trim_post_pass else "FAIL"})
    return pd.DataFrame(rows)


def _cohort_integrity(result: Mapping[str, Any], schedule: list[dict[str, Any]], inputs: Any) -> dict[str, Any]:
    logical = result["logical_positions"]
    starts = {cohort["cohort_id"]: next((date for date in inputs.calendar if date > cohort["cohort_start"]), cohort["cohort_start"]) for cohort in schedule}
    ordered_starts = sorted(starts.values())
    steady_start = ordered_starts[1] if len(ordered_starts) > 1 else inputs.calendar[-1]
    slot_checks: list[bool] = []
    active_checks: list[bool] = []
    steady_days = 0
    for date in inputs.calendar:
        active = [cohort for cohort in schedule if starts[cohort["cohort_id"]] <= date][-2:]
        frame = logical[logical["date"] == date]
        counts = frame.groupby("cohort_id")["slot_index"].nunique().to_dict() if not frame.empty else {}
        expected = {cohort["cohort_id"] for cohort in active}
        active_checks.append(set(counts).issubset(expected))
        slot_checks.append(all(int(counts.get(cohort_id, 0)) == 5 for cohort_id in expected))
        if date >= steady_start:
            steady_days += int(len(active) == 2)
    broker_pass = True
    for date, frame in logical.groupby("date"):
        aggregate = frame[frame["quantity"] > 0].groupby("instrument")["quantity"].sum().sort_index()
        broker = result["positions"][result["positions"]["date"] == date].set_index("instrument")["volume"].sort_index()
        if not aggregate.equals(broker):
            broker_pass = False
            break
    expected_days = sum(pd.Timestamp(date) >= pd.Timestamp(steady_start) for date in inputs.calendar)
    status = all(active_checks + slot_checks) and steady_days == expected_days and broker_pass
    return {"status": "PASS" if status else "FAIL", "steady_two_cohort_days": steady_days, "steady_start": pd.Timestamp(steady_start), "required_logical_slots_per_cohort": 5, "logical_slot_counts_pass": bool(all(active_checks + slot_checks)), "logical_broker_position_status": "PASS" if broker_pass else "FAIL"}


def _risk_summary(
    results: Mapping[str, Mapping[str, Any]],
    daily_concentration: pd.DataFrame,
    activity_detail: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows: list[dict[str, Any]] = []
    bucket_rows: list[dict[str, Any]] = []
    for strategy_id in EXECUTION_ORDER:
        daily = daily_concentration[daily_concentration["strategy_id"] == strategy_id]
        events = results[strategy_id].get("risk_guard_events", pd.DataFrame())
        trims = results[strategy_id].get("risk_trim_ledger", pd.DataFrame())
        if strategy_id == C1 and not events.empty:
            single_count = int((events["guard_type"] == "SINGLE_NAME").sum())
            top3_count = int((events["guard_type"] == "TOP3").sum())
            breach_dates = pd.to_datetime(events["detection_date"]).nunique()
        else:
            single_count = int(daily["single_name_breach"].sum())
            top3_count = int(daily["top3_breach"].sum())
            breach_dates = int((daily["single_name_breach"] | daily["top3_breach"]).sum())
        monthly = activity_detail[activity_detail["strategy_id"] == strategy_id]
        trim_month_counts = monthly["risk_trim_orders"]
        buckets = {
            "0": int((trim_month_counts == 0).sum()),
            "1": int((trim_month_counts == 1).sum()),
            "2": int((trim_month_counts == 2).sum()),
            "3_4": int(trim_month_counts.between(3, 4).sum()),
            ">4": int((trim_month_counts > 4).sum()),
        }
        for bucket, count in buckets.items():
            bucket_rows.append({"strategy_id": strategy_id, "risk_trim_month_bucket": bucket, "month_count": count})
        repeat_5 = 0
        repeat_10 = 0
        chatter = False
        if not trims.empty:
            ordered = trims.sort_values(["instrument", "date"])
            for instrument, frame in ordered.groupby("instrument"):
                dates = pd.DatetimeIndex(pd.to_datetime(frame["date"]).unique()).sort_values()
                for left, right in zip(dates[:-1], dates[1:]):
                    days = int((right - left).days)
                    trading_days = int((pd.DatetimeIndex(daily["date"]).searchsorted(right) - pd.DatetimeIndex(daily["date"]).searchsorted(left)))
                    if trading_days <= 5:
                        repeat_5 += 1
                    if trading_days <= 10:
                        repeat_10 += 1
            chatter = repeat_5 > 0
        rows.append({"strategy_id": strategy_id, "single_name_breach_count": single_count, "top3_breach_count": top3_count, "unique_breach_dates": int(breach_dates), "risk_trim_order_count": int(len(trims)), "risk_trim_notional": float(trims["executed_notional"].sum()) if not trims.empty else 0.0, "risk_trim_transaction_cost": float(trims["estimated_cost"].sum()) if not trims.empty else 0.0, "same_name_repeat_trim_within_5_trading_days": repeat_5, "same_name_repeat_trim_within_10_trading_days": repeat_10, "MICRO_TRIM_CHATTER": "TRUE" if chatter else "FALSE", "event_count": int(len(events))})
    return pd.DataFrame(rows), pd.DataFrame(bucket_rows)


def _instrument_pnl(results: Mapping[str, Mapping[str, Any]], inputs: Any) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for strategy_id in EXECUTION_ORDER:
        result = results[strategy_id]
        positions = result["positions"]
        trades = result["trades"]
        values = positions.pivot_table(index="date", columns="instrument", values="value", aggfunc="sum").reindex(inputs.calendar).fillna(0.0) if not positions.empty else pd.DataFrame(index=inputs.calendar)
        trade_cash_flow = pd.DataFrame(index=inputs.calendar)
        if not trades.empty:
            trade_frame = trades.copy()
            trade_frame["signed_trade_value"] = np.where(
                trade_frame["side"] == "BUY",
                trade_frame["executed_notional"],
                -trade_frame["executed_notional"],
            )
            trade_cash_flow = trade_frame.pivot_table(index="execution_date", columns="instrument", values="signed_trade_value", aggfunc="sum").reindex(inputs.calendar).fillna(0.0)
        instruments = sorted(set(values.columns) | set(trade_cash_flow.columns))
        values = values.reindex(columns=instruments, fill_value=0.0)
        trade_cash_flow = trade_cash_flow.reindex(columns=instruments, fill_value=0.0)
        pnl: dict[str, float] = {}
        for index in range(len(inputs.calendar)):
            date = inputs.calendar[index]
            previous = values.iloc[index - 1] if index else pd.Series(0.0, index=instruments)
            for instrument in instruments:
                pnl[instrument] = pnl.get(instrument, 0.0) + float(values.loc[date, instrument] - previous[instrument] - trade_cash_flow.loc[date, instrument])
        if not trades.empty:
            for row in trades.to_dict("records"):
                instrument = str(row["instrument"])
                pnl[instrument] = pnl.get(instrument, 0.0) - float(row["estimated_cost"])
        total_pnl = float(result["daily"]["net_equity"].iloc[-1] - result["daily"]["net_equity"].iloc[0])
        ordered = sorted(pnl.items(), key=lambda item: item[1], reverse=True)
        for rank, (instrument, contribution) in enumerate(ordered, start=1):
            rows.append({"strategy_id": strategy_id, "instrument": instrument, "net_pnl_contribution": contribution, "net_pnl_contribution_ratio": contribution / total_pnl if total_pnl else np.nan, "rank": rank})
    return pd.DataFrame(rows)


def _breach_state_pnl(daily_concentration: pd.DataFrame, results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    reference = daily_concentration[daily_concentration["strategy_id"] == C0].copy()
    single_dates = set(reference.loc[reference["single_name_breach"], "date"])
    top3_dates = set(reference.loc[reference["top3_breach"], "date"])
    rows: list[dict[str, Any]] = []
    for strategy_id in EXECUTION_ORDER:
        daily = results[strategy_id]["daily"].copy().set_index("date")
        pnl = daily["net_equity"].diff().fillna(daily["net_equity"] - INITIAL_CAPITAL)
        rows.append({"strategy_id": strategy_id, "c0_single_breach_dates": len(single_dates), "c0_top3_breach_dates": len(top3_dates), "net_pnl_during_c0_single_breach_states": float(pnl.reindex(sorted(single_dates), fill_value=0.0).sum()), "net_pnl_during_c0_top3_breach_states": float(pnl.reindex(sorted(top3_dates), fill_value=0.0).sum()), "c0_breach_state_net_pnl_share": float(pnl.reindex(sorted(single_dates | top3_dates), fill_value=0.0).sum() / max(1.0, float(daily["net_equity"].iloc[-1] - daily["net_equity"].iloc[0])))})
    return pd.DataFrame(rows)


def _cash_diagnostics(daily_concentration: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for strategy_id, frame in daily_concentration.groupby("strategy_id"):
        frame = frame.copy()
        frame["year"] = pd.to_datetime(frame["date"]).dt.year
        rows.append({"strategy_id": strategy_id, "average_cash_ratio": float(frame["cash_ratio"].mean()), "median_cash_ratio": float(frame["cash_ratio"].median()), "p90_cash_ratio": float(frame["cash_ratio"].quantile(0.9)), "maximum_cash_ratio": float(frame["cash_ratio"].max()), "annual_average_cash_ratio": float(frame.groupby("year")["cash_ratio"].mean().mean())})
    return pd.DataFrame(rows)


def _reproduce_c0(
    source_dir: Path,
    c0: Mapping[str, Any],
    c0_hash: str,
    concentration: pd.DataFrame | None = None,
) -> dict[str, Any]:
    source_summary = pd.read_csv(source_dir / "strategy_summary.csv")
    expected = source_summary[source_summary["strategy_id"] == REPLACEMENT_ONLY].iloc[0]
    observed = _strategy_metrics(c0)
    fields = {field: float(observed[field] - expected[field]) for field in ("annualized_return_net", "net_sharpe", "maximum_drawdown_net", "annual_turnover", "cost_drag")}
    source_daily = pd.read_csv(source_dir / "daily_nav.csv", parse_dates=["date"])
    source_daily = source_daily[source_daily["strategy_id"] == REPLACEMENT_ONLY].reset_index(drop=True)
    observed_daily = c0["daily"].reset_index(drop=True)
    cols = ["net_equity", "gross_equity", "cash", "positions_value", "invested_ratio", "holdings", "cumulative_cost", "net_return", "gross_return"]
    same_daily = list(source_daily["date"]) == list(observed_daily["date"]) and np.allclose(source_daily[cols].to_numpy(float), observed_daily[cols].to_numpy(float), rtol=1e-10, atol=1e-7, equal_nan=True)
    source_trades = pd.read_csv(source_dir / "trade_ledger.csv", parse_dates=["execution_date", "signal_date"])
    source_trades = source_trades[source_trades["strategy_id"] == REPLACEMENT_ONLY].reset_index(drop=True)
    observed_trades = c0["trades"].reset_index(drop=True)
    trade_cols = ["execution_date", "instrument", "side", "executed_volume", "executed_notional", "estimated_cost", "reason", "replacement_id"]
    same_trades = list(source_trades["execution_date"]) == list(observed_trades["execution_date"]) and source_trades["instrument"].astype(str).tolist() == observed_trades["instrument"].astype(str).tolist() and source_trades["side"].tolist() == observed_trades["side"].tolist() and np.allclose(source_trades[["executed_volume", "executed_notional", "estimated_cost"]].to_numpy(float), observed_trades[["executed_volume", "executed_notional", "estimated_cost"]].to_numpy(float), rtol=1e-10, atol=1e-6)
    source_hash = json.loads((source_dir / "replacement_decision_hashes.json").read_text())["E1"]
    same_concentration = True
    if concentration is not None:
        source_conc = pd.read_csv(source_dir / "concentration_diagnostics.csv")
        source_c = source_conc[source_conc["strategy_id"] == REPLACEMENT_ONLY].iloc[0]
        observed_c = concentration[concentration["strategy_id"] == C0].iloc[0]
        same_concentration = np.isclose(float(source_c["maximum_single_name_weight"]), float(observed_c["maximum_single_name_weight"]), atol=1e-9) and np.isclose(float(source_c["average_top3_weight"]), float(observed_c["average_top3_weight"]), atol=1e-9)
    status = "PASS" if max(abs(value) for value in fields.values()) <= 1e-9 and same_daily and same_trades and source_hash == c0_hash and same_concentration else "FAIL"
    return {"status": status, "source_run": str(source_dir), "metric_deltas": fields, "same_daily_nav": bool(same_daily), "same_orders": bool(same_trades), "same_replacement_hash": bool(source_hash == c0_hash), "same_concentration_metrics": bool(same_concentration), "source_trade_count": int(len(source_trades)), "observed_trade_count": int(len(observed_trades))}


def _reproducibility(results: Mapping[str, Mapping[str, Any]], inputs: Any, e0: Mapping[str, Any]) -> dict[str, Any]:
    checks: dict[str, Any] = {}
    replay_c0 = _rename_execution(_simulate_e1(inputs, e0), REPLACEMENT_ONLY, C0)
    replay_c1 = _simulate_c1(inputs, e0)
    for strategy_id, replay in ((C0, replay_c0), (C1, replay_c1)):
        first = results[strategy_id]
        first_events = first.get("risk_guard_events", pd.DataFrame()).reset_index(drop=True)
        replay_events = replay.get("risk_guard_events", pd.DataFrame()).reset_index(drop=True)
        first_trims = first.get("risk_trim_ledger", pd.DataFrame()).reset_index(drop=True)
        replay_trims = replay.get("risk_trim_ledger", pd.DataFrame()).reset_index(drop=True)
        checks[strategy_id] = {"same_orders": first["trades"].equals(replay["trades"]), "same_holdings": first["positions"].equals(replay["positions"]), "same_daily_nav": first["daily"][["date", "net_equity", "net_return"]].equals(replay["daily"][["date", "net_equity", "net_return"]]), "same_final_nav": float(first["daily"]["net_equity"].iloc[-1]) == float(replay["daily"]["net_equity"].iloc[-1]), "same_breach_events": (first_events.empty and replay_events.empty) if strategy_id == C0 else first_events.equals(replay_events), "same_risk_trims": (first_trims.empty and replay_trims.empty) if strategy_id == C0 else first_trims.equals(replay_trims)}
    return {"status": "PASS" if all(all(values.values()) for values in checks.values()) else "FAIL", "checks": checks, "prediction_hash": inputs.prediction_hash}


def _gate_matrix(
    summary: pd.DataFrame,
    c0_reproduction: Mapping[str, Any],
    decision_hashes: Mapping[str, str],
    accounting: pd.DataFrame,
    cohort_integrity: Mapping[str, Any],
    replacement_forbidden: int,
    risk_summary: pd.DataFrame,
    reproducibility: Mapping[str, Any],
) -> pd.DataFrame:
    c0 = summary[summary["strategy_id"] == C0].iloc[0]
    c1 = summary[summary["strategy_id"] == C1].iloc[0]
    sharpe_threshold = 0.80 if c1["deployment_fit"] == "PASS" else 0.90 if c1["deployment_fit"] == "NEAR" else 0.80
    return_threshold = 0.75 if c1["deployment_fit"] == "PASS" else 0.85 if c1["deployment_fit"] == "NEAR" else 0.75
    rows = [
        {"gate": "H1", "type": "HARD", "rule": "C0 reproduction PASS", "observed": c0_reproduction["status"], "result": c0_reproduction["status"] == "PASS"},
        {"gate": "H2", "type": "HARD", "rule": "replacement-decision hashes identical", "observed": f"{decision_hashes['C0']} == {decision_hashes['C1']}", "result": decision_hashes["C0"] == decision_hashes["C1"]},
        {"gate": "H3", "type": "HARD", "rule": "no routine weight/sleeve/cash rebalance in C1", "observed": replacement_forbidden, "result": replacement_forbidden == 0},
        {"gate": "H4", "type": "HARD", "rule": "accounting/cohort reconciliation PASS", "observed": f"{accounting['nav_cash_position_cost_return_status'].eq('PASS').all()} / {cohort_integrity['status']}", "result": bool(accounting["nav_cash_position_cost_return_status"].eq("PASS").all() and cohort_integrity["status"] == "PASS" and reproducibility["status"] == "PASS")},
        {"gate": "H5", "type": "HARD", "rule": "max single-name weight gate PASS", "observed": c1["maximum_single_name_weight"], "result": c1["maximum_single_name_weight"] <= MAX_SINGLE_NAME_WEIGHT + EXECUTION_TOLERANCE},
        {"gate": "H6", "type": "HARD", "rule": "average top3 weight gate PASS", "observed": c1["average_top3_weight"], "result": c1["average_top3_weight"] <= MAX_TOP3_WEIGHT + EXECUTION_TOLERANCE},
        {"gate": "H7", "type": "HARD", "rule": "deployment fit PASS or qualifying NEAR", "observed": c1["deployment_fit"], "result": c1["deployment_fit"] in {"PASS", "NEAR"}},
        {"gate": "H8", "type": "HARD", "rule": f"Sharpe retention >= {sharpe_threshold:.2f}", "observed": c1["sharpe_retention"], "result": c1["sharpe_retention"] >= sharpe_threshold},
        {"gate": "H9", "type": "HARD", "rule": f"Return retention >= {return_threshold:.2f}", "observed": c1["return_retention"], "result": c1["return_retention"] >= return_threshold},
        {"gate": "H10", "type": "HARD", "rule": "drawdown gate passes", "observed": c1["drawdown_ratio"], "result": abs(c1["maximum_drawdown_net"]) <= abs(c0["maximum_drawdown_net"]) + 0.05},
    ]
    return pd.DataFrame(rows)


def _select(gates: pd.DataFrame) -> dict[str, Any]:
    hard = bool(gates["result"].all())
    return {"ConcentrationGuard_v1": C1 if hard else "NO_QUALIFIED_CONCENTRATION_GUARD", "DEPLOYMENT_FIT": "PASS" if bool(gates.loc[gates["gate"] == "H7", "result"].iloc[0]) else "FAIL", "all_hard_gates_pass": hard, "promotion_recommendation": "Freeze C1 and run final production-readiness / tradability validation" if hard else "Close execution-engineering route and separately preregister slower-horizon alpha/label research", "no_production_alias_change": True}


def _write_report(
    output_dir: Path,
    inputs: Any,
    summary: pd.DataFrame,
    risk_summary: pd.DataFrame,
    activity: pd.DataFrame,
    concentration: pd.DataFrame,
    attribution: pd.DataFrame,
    cost_stress: pd.DataFrame,
    bootstrap: pd.DataFrame,
    gates: pd.DataFrame,
    selection: Mapping[str, Any],
    c0_reproduction: Mapping[str, Any],
    reproducibility: Mapping[str, Any],
    cohort_integrity: Mapping[str, Any],
    cash: pd.DataFrame,
    breach_pnl: pd.DataFrame,
    instrument_pnl: pd.DataFrame,
) -> None:
    def table(frame: pd.DataFrame) -> str:
        return frame.to_markdown(index=False, floatfmt=".6f") if not frame.empty else "(empty)"

    deployment = summary[["strategy_id", "steady_average_orders_per_month", "steady_median_orders_per_month", "steady_pct_months_le_4", "steady_pct_months_le_6", "steady_average_risk_trims_per_month", "steady_average_unique_names_per_month", "deployment_fit"]]
    deployment.columns = ["Execution", "Avg Orders/Mo", "Median", "% Months <=4", "% Months <=6", "Risk Trims/Mo", "Unique Names/Mo", "Fit"]
    concentration_table = summary[["strategy_id", "maximum_single_name_weight", "p95_max_single_name_weight", "average_top3_weight", "maximum_top3_weight", "average_cash_ratio", "risk_trim_order_count", "concentration_gate"]]
    concentration_table.columns = ["Execution", "Max Single", "P95 Single Max", "Avg Top3", "Max Top3", "Avg Cash", "Risk Trim Count", "Gate"]
    economics = summary[["strategy_id", "annualized_return_net", "net_sharpe", "maximum_drawdown_net", "return_retention", "sharpe_retention", "annual_turnover", "cost_drag"]].copy()
    economics["Decision"] = economics["strategy_id"].map({C0: "REFERENCE", C1: selection["ConcentrationGuard_v1"]})
    economics.columns = ["Execution", "Ann. Net Return", "Net Sharpe", "Max DD", "Return Retention", "Sharpe Retention", "Annual Turnover", "Cost Drag", "Decision"]
    report = f"""# Breach-Only Concentration Guard Qualification v1

TASK_STATUS = `COMPLETE`
ConcentrationGuard_v1 = `{selection['ConcentrationGuard_v1']}`
DEPLOYMENT_FIT = `{selection['DEPLOYMENT_FIT']}`
PRICE_LT_100_FILTER_STATUS = `BLOCKED`
promotion_recommendation = `{selection['promotion_recommendation']}`

## A. Executive conclusion

C0 is the exact approved E1 replacement-only reference. C1 adds only the frozen breach-only 25% single-name / 50% top-three trims; proceeds remain cash. The final outcome is `{selection['ConcentrationGuard_v1']}`.

## B. Frozen prediction / selection audit

Prediction hash: `{inputs.prediction_hash}`; source: `{inputs.prediction_reference['source_run']}`; OOF RankIC: `{inputs.prediction_reference['aggregate_oof_rank_ic']:.8f}`. No factor, model, label, horizon, cadence, budget, or replacement decision changed.

## C. C0 reproduction

Status: `{c0_reproduction['status']}`. C0 was compared with the approved E1 artifact on NAV, orders, metrics, replacement hash, and concentration metrics.

## D. Exact C1 definition

C1 uses the same replacement-only engine and decisions as C0. It detects only post-execution close valuation breaches, trims the minimum excess from the largest current name/top-three name, uses close prices for this post-valuation risk order, and leaves all proceeds in cash. No redistribution, deadband, scheduled rebalance, or alternative threshold was introduced.

## E. Replacement-decision identity

See `replacement_decision_hashes.json`; C0 and C1 hashes are identical.

## F. Concentration breaches

{table(risk_summary)}

## G. Risk-trim activity

{table(pd.read_csv(output_dir / 'risk_guard_summary.csv'))}

Micro-trim chatter and monthly buckets are in `risk_guard_summary.csv` and `risk_trim_ledger.csv`.

## H. Deployment activity

{table(deployment)}

Both full-sample and steady-state monthly detail is in `monthly_order_activity.csv`; the first calendar month is excluded from formal fit.

## I. Economic retention

{table(economics)}

## J. Cash / concentration diagnostics

{table(cash)}

{table(concentration_table)}

## K. Year-level robustness

See `year_results.csv` for 2021–2025 results, risk trims, cash, concentration, and C1-C0 deltas.

## L. PnL concentration dependence

{table(breach_pnl)}

Top instrument contributions are in `instrument_pnl_contribution.csv`; the C1 PnL concentration status is advisory.

## M. Return / cost attribution

{table(attribution)}

## N. Cost stress / bootstrap

{table(cost_stress)}

{table(bootstrap)}

## O. Accounting / reproducibility

{table(pd.read_csv(output_dir / 'accounting_reconciliation.csv'))}

Cohort integrity: `{cohort_integrity['status']}`; deterministic reproduction: `{reproducibility['status']}`.

## P. Gate matrix

{table(gates)}

## Q. PIT nominal-price limitation

`PRICE_LT_100_FILTER_STATUS = BLOCKED`; it was not applied or approximated.

## R. Final decision

`ConcentrationGuard_v1 = {selection['ConcentrationGuard_v1']}`
`DEPLOYMENT_FIT = {selection['DEPLOYMENT_FIT']}`

## S. Limitations

Static CSI300 universe; blocked PIT nominal-price filter; one fixed guard timing; no minimum trim, deadband, redistribution, threshold search, or alternate budget/cadence.

## T. Next task

{('Freeze C1 and run final production-readiness / tradability validation.' if selection['ConcentrationGuard_v1'] == C1 else 'Close execution-engineering route and separately preregister slower-horizon alpha/label research. Do not execute the next task here.')}
"""
    (output_dir / "report.md").write_text(report, encoding="utf-8")


def run_full(
    *,
    output_dir: Path,
    prediction_run: Path = PREDICTION_RUN,
    source_dir: Path = REFERENCE_SOURCE,
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=False)
    inputs = _load_inputs(prediction_run)
    e0_raw = _rename_result(_simulate_suppressed(N2, inputs), N2, "N2")
    c0 = _rename_execution(_simulate_e1(inputs, e0_raw), REPLACEMENT_ONLY, C0)
    schedule = _cohort_schedule(e0_raw)
    decisions_c0 = _decision_frame(c0)
    c0_hash = _decision_hash(decisions_c0)
    c0_reproduction = _reproduce_c0(source_dir, c0, c0_hash)
    if c0_reproduction["status"] != "PASS":
        raise RuntimeError(f"E1_REPRODUCIBILITY_FAILURE: {c0_reproduction}")
    c1 = _simulate_c1(inputs, e0_raw)
    results = {C0: c0, C1: c1}
    decisions_c1 = _decision_frame(c1)
    decision_hashes = {"C0": c0_hash, "C1": _decision_hash(decisions_c1)}
    if decision_hashes["C0"] != decision_hashes["C1"]:
        raise RuntimeError("SELECTION_LAYER_CONTAMINATION: replacement decisions differ")
    # C0 has no guard events or risk trims; its daily concentration is the source
    # of the breach-state diagnostic, while C1 uses the same canonical valuation.
    c0["risk_guard_events"] = pd.DataFrame(columns=["strategy_id", "guard_type", "status"])
    c0["risk_trim_ledger"] = _empty_trim_frame()
    daily_concentration = _daily_concentration(results, inputs.calendar)
    concentration = _concentration_summary(daily_concentration, results)
    c0_reproduction = _reproduce_c0(source_dir, c0, c0_hash, concentration)
    if c0_reproduction["status"] != "PASS":
        raise RuntimeError(f"E1_REPRODUCIBILITY_FAILURE: {c0_reproduction}")
    reason_ledger = _order_reason_ledger(results)
    reason_summary = reason_ledger.groupby(["strategy_id", "primary_reason"], as_index=False).agg(order_count=("instrument", "size"), notional=("executed_notional", "sum"), cost=("estimated_cost", "sum"))
    reason_summary["order_pct"] = reason_summary["order_count"] / reason_summary.groupby("strategy_id")["order_count"].transform("sum")
    activity, activity_detail = _monthly_activity(results, inputs.calendar, reason_ledger)
    risk_summary, risk_buckets = _risk_summary(results, daily_concentration, activity_detail)
    summary = _metrics(results, activity, concentration)
    attribution = _attribution(results)
    cost_stress = _cost_stress(results)
    bootstrap = _bootstrap(results)
    year = _year_results(results, activity_detail, daily_concentration)
    weights = pd.concat([_cohort_weights(c0, schedule, inputs, C0), _cohort_weights(c1, schedule, inputs, C1)], ignore_index=True)
    drift = weights.groupby("strategy_id")["absolute_deviation_from_50_50"].agg(mean_absolute_deviation="mean", median_deviation="median", p90_deviation=lambda value: value.quantile(0.9), maximum_deviation="max").reset_index()
    max_drift = weights.loc[weights.groupby("strategy_id")["absolute_deviation_from_50_50"].idxmax(), ["strategy_id", "date", "absolute_deviation_from_50_50"]].rename(columns={"date": "maximum_drift_date"})
    drift = drift.merge(max_drift, on="strategy_id")
    summary = summary.merge(drift, on="strategy_id", how="left")
    sizes = _trade_sizes(results)
    cash = _cash_diagnostics(daily_concentration)
    breach_pnl = _breach_state_pnl(daily_concentration, results)
    instrument_pnl = _instrument_pnl(results, inputs)
    cohort_integrity = _cohort_integrity(c1, schedule, inputs)
    accounting = _accounting(results)
    reproducibility = _reproducibility(results, inputs, e0_raw)
    forbidden = int((reason_ledger[(reason_ledger["strategy_id"] == C1) & reason_ledger["primary_reason"].str.startswith(("WEIGHT_REBALANCE", "SLEEVE_REBALANCE", "CASH_NORMALIZATION"))].shape[0]))
    gates = _gate_matrix(summary, c0_reproduction, decision_hashes, accounting, cohort_integrity, forbidden, risk_summary, reproducibility)
    selection = _select(gates)
    trim_ledger = c1["risk_trim_ledger"].copy()
    if trim_ledger.empty:
        trim_ledger = _empty_trim_frame()
    events = c1["risk_guard_events"].copy()
    all_daily = pd.concat([results[s]["daily"] for s in EXECUTION_ORDER], ignore_index=True)
    all_positions = pd.concat([results[s]["positions"] for s in EXECUTION_ORDER], ignore_index=True)
    all_trades = pd.concat([results[s]["trades"] for s in EXECUTION_ORDER], ignore_index=True)
    all_daily.to_csv(output_dir / "daily_nav.csv", index=False)
    all_daily[["strategy_id", "date", "net_return", "gross_return", "benchmark_return", "cumulative_cost"]].to_csv(output_dir / "daily_returns.csv", index=False)
    all_positions.to_csv(output_dir / "daily_holdings.csv", index=False)
    all_trades.to_csv(output_dir / "trade_ledger.csv", index=False)
    pd.concat([decisions_c0.assign(execution=C0), decisions_c1.assign(execution=C1)], ignore_index=True).to_csv(output_dir / "replacement_decisions.csv", index=False)
    weights.to_csv(output_dir / "daily_cohort_weights.csv", index=False)
    daily_concentration.to_csv(output_dir / "daily_concentration.csv", index=False)
    trim_ledger.to_csv(output_dir / "risk_trim_ledger.csv", index=False)
    events.to_csv(output_dir / "risk_guard_events.csv", index=False)
    risk_summary.to_csv(output_dir / "risk_guard_summary.csv", index=False)
    risk_buckets.to_csv(output_dir / "risk_trim_month_buckets.csv", index=False)
    reason_ledger.to_csv(output_dir / "order_reason_ledger.csv", index=False)
    reason_summary.to_csv(output_dir / "order_reason_summary.csv", index=False)
    activity_detail.to_csv(output_dir / "monthly_order_activity.csv", index=False)
    activity.to_csv(output_dir / "deployment_fit.csv", index=False)
    summary.to_csv(output_dir / "strategy_summary.csv", index=False)
    year.to_csv(output_dir / "year_results.csv", index=False)
    drift.to_csv(output_dir / "weight_drift_diagnostics.csv", index=False)
    cash.to_csv(output_dir / "cash_diagnostics.csv", index=False)
    concentration.to_csv(output_dir / "concentration_diagnostics.csv", index=False)
    instrument_pnl.to_csv(output_dir / "instrument_pnl_contribution.csv", index=False)
    breach_pnl.to_csv(output_dir / "breach_state_pnl_diagnostics.csv", index=False)
    sizes.to_csv(output_dir / "trade_size_diagnostics.csv", index=False)
    summary[["strategy_id", "annual_turnover", "total_traded_notional", "total_estimated_cost", "cost_drag"]].to_csv(output_dir / "turnover_summary.csv", index=False)
    attribution.to_csv(output_dir / "return_attribution.csv", index=False)
    cost_stress.to_csv(output_dir / "cost_stress.csv", index=False)
    bootstrap.to_csv(output_dir / "economic_bootstrap.csv", index=False)
    accounting.to_csv(output_dir / "accounting_reconciliation.csv", index=False)
    pd.concat([c0["cohort_ledger"], c1["cohort_ledger"]], ignore_index=True).to_csv(output_dir / "cohort_reconciliation.csv", index=False)
    _write_json(output_dir / "reproducibility_results.json", reproducibility)
    _write_json(output_dir / "replacement_decision_hashes.json", {**decision_hashes, "same": decision_hashes["C0"] == decision_hashes["C1"]})
    _write_json(output_dir / "concentration_guard_selection.json", selection)
    _write_json(output_dir / "prediction_reference.json", inputs.prediction_reference)
    _write_json(output_dir / "execution_definitions.json", {"C0": "Exact E1 replacement-only reference", "C1": "C0 plus breach-only concentration guard", "allowed_structures": list(EXECUTION_ORDER), "max_single_name_weight": MAX_SINGLE_NAME_WEIGHT, "max_top3_weight": MAX_TOP3_WEIGHT, "risk_trim_proceeds": "cash", "risk_timing": "post-scheduled-execution close valuation; same-day close trim", "replacement_budget": MAX_DISCRETIONARY_REPLACEMENTS_PER_CALENDAR_MONTH, "taxonomy": list(TAXONOMY)})
    _write_json(output_dir / "resolved_config.json", {"source_experiment": str(source_dir), "prediction_run": str(prediction_run), "factor_library": "Alpha158 + AMIHUD20 + IVOL20", "model_family": "LightGBM Regression", "capacity": {"max_depth": 6, "num_leaves": 31}, "training_window": "EXPANDING", "evaluation_period": [VALIDATION_START, VALIDATION_END], "anchor": "Tuesday", "biweekly_step": 2, "cohort_horizon": 4, "replacement_budget": 2, "execution": {"price": "next_open for replacement; close for post-valuation guard", "delay": 1, "t1": True, "lot_size": 100}, "guard": {"max_single_name_weight": MAX_SINGLE_NAME_WEIGHT, "max_top3_weight": MAX_TOP3_WEIGHT, "redistribution": False, "deadband": False}, "cost": COST_CONFIG, "PRICE_LT_100_FILTER_STATUS": "BLOCKED", "no_model_retraining": True})
    (output_dir / "prediction_hash.txt").write_text(inputs.prediction_hash + "\n", encoding="utf-8")
    gates.to_csv(output_dir / "gate_matrix.csv", index=False)
    manifest = {**_git_metadata(), "schema_version": "breach_only_concentration_guard_v1", "run_id": output_dir.name, "task_status": "COMPLETE", "prediction_hash": inputs.prediction_hash, "allowed_structures": list(EXECUTION_ORDER), "c0_reproduction_status": c0_reproduction["status"], "replacement_decision_identity": decision_hashes["C0"] == decision_hashes["C1"], "reproducibility_status": reproducibility["status"], "accounting_status": accounting.set_index("strategy_id")["nav_cash_position_cost_return_status"].to_dict(), "cohort_integrity_status": cohort_integrity["status"], "PRICE_LT_100_FILTER_STATUS": "BLOCKED", **selection}
    _write_json(output_dir / "manifest.json", manifest)
    _write_json(output_dir / "c0_reproduction.json", c0_reproduction)
    _write_json(output_dir / "cohort_integrity.json", cohort_integrity)
    _write_report(output_dir, inputs, summary, risk_summary, activity, concentration, attribution, cost_stress, bootstrap, gates, selection, c0_reproduction, reproducibility, cohort_integrity, cash, breach_pnl, instrument_pnl)
    return output_dir


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Run breach-only concentration guard qualification v1")
    parser.add_argument("--prediction-run", type=Path, default=PREDICTION_RUN)
    parser.add_argument("--source-dir", type=Path, default=REFERENCE_SOURCE)
    parser.add_argument("--output-root", type=Path, default=Path("experiment_store"))
    args = parser.parse_args(argv)
    output_dir = _new_output_dir(args.output_root, "breach_only_concentration_guard_v1")
    result = run_full(output_dir=output_dir, prediction_run=args.prediction_run, source_dir=args.source_dir)
    print(f"[breach-only-concentration-guard-v1] completed: {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["C0", "C1", "EXECUTION_ORDER", "main", "run_full"]
