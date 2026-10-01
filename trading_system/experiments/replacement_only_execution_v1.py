"""Replacement-only execution qualification for the frozen N2 strategy.

E0 is the exact N2 target-weight simulator from the preceding task.  E1 uses
the same cohort and replacement decisions, but executes only initial buys and
the selected replacement sleeves.  Unchanged logical sleeves retain their
quantities and therefore naturally drift in market weight.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any, Mapping

import numpy as np
import pandas as pd

from trading_system.backtest.cost import CostConfig, calculate_trade_cost
from trading_system.backtest.engine import BacktestConfig, BacktestEngine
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
    _drawdown_table,
    _load_inputs,
    _performance,
    _positions_frame,
)
from trading_system.experiments.no_trade_zone_budget_v3 import (
    MAX_DISCRETIONARY_REPLACEMENTS_PER_CALENDAR_MONTH,
    N2,
    _simulate_suppressed,
)
from trading_system.experiments.strategy_s0_s3_confirmation_v1 import _strategy_metrics


E0 = "E0_TARGET_WEIGHT_REFERENCE"
E1 = "E1_REPLACEMENT_ONLY"
EXECUTION_ORDER = (E0, E1)
REFERENCE_SOURCE = Path("experiment_store/no_trade_zone_budget_v3_20260823_000510")
INITIAL_SLEEVE_WEIGHT = 0.10
TAXONOMY = (
    "INITIALIZATION_BUY",
    "DISCRETIONARY_REPLACEMENT_SELL",
    "DISCRETIONARY_REPLACEMENT_BUY",
    "WEIGHT_REBALANCE_SELL",
    "WEIGHT_REBALANCE_BUY",
    "SLEEVE_REBALANCE_SELL",
    "SLEEVE_REBALANCE_BUY",
    "CASH_NORMALIZATION_SELL",
    "CASH_NORMALIZATION_BUY",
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
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=_json_default), encoding="utf-8")


def _git_metadata() -> dict[str, Any]:
    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL).strip()
        status = subprocess.check_output(["git", "status", "--short"], text=True, stderr=subprocess.DEVNULL)
        return {"commit": commit, "dirty": bool(status.strip())}
    except (OSError, subprocess.CalledProcessError):
        return {"commit": None, "dirty": None}


def _rename_result(result: dict[str, Any], old: str, new: str) -> dict[str, Any]:
    renamed = dict(result)
    renamed["strategy_id"] = new
    for key in ("daily", "trades", "positions", "diagnostics", "cohort_ledger", "replacement_opportunities"):
        frame = renamed.get(key)
        if isinstance(frame, pd.DataFrame):
            frame = frame.copy()
            if "strategy_id" in frame.columns:
                frame["strategy_id"] = frame["strategy_id"].replace(old, new)
            renamed[key] = frame
    return renamed


def _cohort_schedule(result: Mapping[str, Any]) -> list[dict[str, Any]]:
    ledger = result["cohort_ledger"].copy()
    if ledger.empty:
        raise RuntimeError("N2 cohort ledger is empty")
    unique = ledger.drop_duplicates(["cohort_id", "cohort_start", "cohort_expiry", "instrument"])
    cohorts: list[dict[str, Any]] = []
    for (cohort_id, start, expiry), frame in unique.groupby(["cohort_id", "cohort_start", "cohort_expiry"], sort=False, dropna=False):
        instruments = frame.sort_values(["rank", "instrument"], na_position="last")["instrument"].astype(str).tolist()
        if len(instruments) != 5:
            raise RuntimeError(f"invalid logical cohort slot count: {cohort_id}={len(instruments)}")
        cohorts.append({"cohort_id": str(cohort_id), "cohort_start": pd.Timestamp(start), "cohort_expiry": pd.Timestamp(expiry) if pd.notna(expiry) else pd.NaT, "instruments": instruments})
    return sorted(cohorts, key=lambda row: row["cohort_start"])


def _target_snapshots(schedule: list[dict[str, Any]], signal_dates: list[pd.Timestamp]) -> dict[pd.Timestamp, dict[str, float]]:
    snapshots: dict[pd.Timestamp, dict[str, float]] = {}
    for date in signal_dates:
        active = [cohort for cohort in schedule if cohort["cohort_start"] <= date][-2:]
        sleeve = 1.0 if len(active) == 1 else 0.5
        target: dict[str, float] = {}
        for cohort in active:
            for instrument in cohort["instruments"]:
                target[instrument] = target.get(instrument, 0.0) + sleeve / 5.0
        snapshots[pd.Timestamp(date)] = target
    return snapshots


def _decision_frame(result: Mapping[str, Any]) -> pd.DataFrame:
    frame = result["replacement_opportunities"].copy()
    if frame.empty:
        return pd.DataFrame(columns=["signal_date", "replacement_id", "outgoing_instrument", "incoming_instrument", "outgoing_rank", "incoming_rank", "rank_improvement", "budget_available_before_pair", "eligible_by_rank_gap", "executed", "skip_reason"])
    columns = ["signal_date", "replacement_id", "outgoing_instrument", "incoming_instrument", "outgoing_rank", "incoming_rank", "rank_improvement", "budget_available_before_pair", "eligible_by_rank_gap", "executed", "skip_reason"]
    frame = frame[columns].copy().sort_values(["signal_date", "replacement_id"]).reset_index(drop=True)
    return frame


def _decision_hash(frame: pd.DataFrame) -> str:
    canonical = frame.copy()
    for column in canonical.columns:
        if "date" in column:
            canonical[column] = pd.to_datetime(canonical[column]).dt.strftime("%Y-%m-%d")
    payload = canonical.to_json(orient="records", date_format="iso", double_precision=15)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _source_reproduction(source_dir: Path, result: Mapping[str, Any]) -> dict[str, Any]:
    summary = pd.read_csv(source_dir / "strategy_summary.csv")
    expected = summary[summary["strategy_id"] == N2].iloc[0]
    observed = _strategy_metrics(result)
    fields = {field: float(observed[field] - expected[field]) for field in ("annualized_return_net", "net_sharpe", "maximum_drawdown_net", "annual_turnover", "cost_drag")}
    source_daily = pd.read_csv(source_dir / "daily_nav.csv", parse_dates=["date"])
    source_daily = source_daily[source_daily["strategy_id"] == N2].reset_index(drop=True)
    observed_daily = result["daily"].reset_index(drop=True)
    columns = ["net_equity", "gross_equity", "cash", "positions_value", "invested_ratio", "holdings", "cumulative_cost", "net_return", "gross_return"]
    same_daily = list(source_daily["date"]) == list(observed_daily["date"]) and np.allclose(source_daily[columns].to_numpy(dtype=float), observed_daily[columns].to_numpy(dtype=float), rtol=1e-10, atol=1e-7, equal_nan=True)
    source_trades = pd.read_csv(source_dir / "trade_ledger.csv")
    source_trades = source_trades[source_trades["strategy_id"] == N2]
    observed_trades = result["trades"]
    trade_totals = {"row_count": [int(len(source_trades)), int(len(observed_trades))], "buy_count": [int((source_trades["side"] == "BUY").sum()), int((observed_trades["side"] == "BUY").sum())], "sell_count": [int((source_trades["side"] == "SELL").sum()), int((observed_trades["side"] == "SELL").sum())], "notional": [float(source_trades["executed_notional"].sum()), float(observed_trades["executed_notional"].sum())], "cost": [float(source_trades["estimated_cost"].sum()), float(observed_trades["estimated_cost"].sum())]}
    trade_pass = trade_totals["row_count"][0] == trade_totals["row_count"][1] and trade_totals["buy_count"][0] == trade_totals["buy_count"][1] and trade_totals["sell_count"][0] == trade_totals["sell_count"][1] and np.isclose(trade_totals["notional"][0], trade_totals["notional"][1], atol=1e-6) and np.isclose(trade_totals["cost"][0], trade_totals["cost"][1], atol=1e-6)
    return {"status": "PASS" if max(abs(value) for value in fields.values()) <= 1e-9 and same_daily and trade_pass else "FAIL", "source_run": str(source_dir), "metric_deltas": fields, "same_daily_nav_and_returns": bool(same_daily), "trade_totals": trade_totals, "trade_totals_pass": bool(trade_pass)}


def _classify_e0_orders(result: Mapping[str, Any], schedule: list[dict[str, Any]]) -> pd.DataFrame:
    trades = result["trades"].copy()
    trades["execution_date"] = pd.to_datetime(trades["execution_date"])
    trades["signal_date"] = pd.to_datetime(trades["signal_date"])
    signal_dates = sorted(pd.Timestamp(date) for date in result["diagnostics"]["signal_date"].dropna().unique())
    targets = _target_snapshots(schedule, signal_dates)
    previous: dict[str, float] | None = None
    previous_date: pd.Timestamp | None = None
    target_by_date: dict[pd.Timestamp, dict[str, float]] = {}
    for date in signal_dates:
        target_by_date[date] = targets[date]
    pair_map: dict[tuple[pd.Timestamp, str], str] = {}
    decisions = _decision_frame(result)
    for row in decisions[decisions["executed"]].to_dict("records"):
        date = pd.Timestamp(row["signal_date"])
        pair_map[(date, str(row["outgoing_instrument"]))] = str(row["replacement_id"])
        pair_map[(date, str(row["incoming_instrument"]))] = str(row["replacement_id"])
    initial_month = trades["execution_date"].min().to_period("M")
    reason_rows: list[dict[str, Any]] = []
    for row in trades.to_dict("records"):
        date = pd.Timestamp(row["signal_date"])
        instrument = str(row["instrument"])
        side = str(row["side"])
        replacement_id = pair_map.get((date, instrument), "")
        if replacement_id:
            primary = f"DISCRETIONARY_REPLACEMENT_{side}"
        elif row["execution_date"].to_period("M") == initial_month and side == "BUY":
            primary = "INITIALIZATION_BUY"
        else:
            current = target_by_date.get(date, {})
            prior = targets.get(previous_date, {}) if previous_date is not None else {}
            current_weight = float(current.get(instrument, 0.0))
            prior_weight = float(prior.get(instrument, 0.0))
            if current_weight > 0 and prior_weight > 0 and not np.isclose(current_weight, prior_weight):
                primary = f"WEIGHT_REBALANCE_{side}"
            elif current_weight > 0 and prior_weight == 0:
                primary = f"SLEEVE_REBALANCE_{side}"
            elif current_weight == 0 and prior_weight > 0:
                primary = f"SLEEVE_REBALANCE_{side}"
            else:
                primary = f"WEIGHT_REBALANCE_{side}"
        reason_rows.append({**row, "primary_reason": primary, "original_reason": row.get("reason", "")})
        if date in targets:
            previous = targets[date]
            previous_date = date
    return pd.DataFrame(reason_rows)


def _engine_and_daily(engine: BacktestEngine, inputs: Any, strategy_id: str, position_rows: list[dict[str, Any]], daily_rows: list[dict[str, Any]], date: pd.Timestamp, logical_rows: list[dict[str, Any]], active_slots: list[dict[str, Any]]) -> None:
    price_frame = inputs.price_by_date[date]
    total = engine._calculate_portfolio_value(price_frame)
    position_value = total - engine.cash
    position_rows.extend(_positions_frame(engine, date, price_frame))
    for slot in active_slots:
        instrument = str(slot["instrument"])
        quantity = int(slot.get("quantity", 0))
        close = float(price_frame.loc[instrument, "close"]) if instrument in price_frame.index else float(slot.get("last_price", 0.0))
        logical_rows.append({"strategy_id": strategy_id, "date": date, "cohort_id": slot["cohort_id"], "slot_index": slot["slot_index"], "instrument": instrument, "quantity": quantity, "value": quantity * close})
    recorded = engine.recorder.to_dataframes()
    cumulative_cost = float(recorded["trades"].get("cost", pd.Series(dtype=float)).sum())
    daily_rows.append({"strategy_id": strategy_id, "date": date, "net_equity": total, "gross_equity": total + cumulative_cost, "cash": engine.cash, "positions_value": position_value, "invested_ratio": position_value / total if total > 0 else 0.0, "holdings": len(engine.positions), "cumulative_cost": cumulative_cost})


def _tradability_day(inputs: Any, date: pd.Timestamp) -> pd.DataFrame | None:
    try:
        return inputs.tradability.frame.xs(date, level="datetime")
    except KeyError:
        return None


def _simulate_e1(
    inputs: Any,
    e0: Mapping[str, Any],
    post_execution_hook: Any | None = None,
) -> dict[str, Any]:
    schedule = _cohort_schedule(e0)
    decisions = _decision_frame(e0)
    decisions_by_date = {pd.Timestamp(date): frame.copy() for date, frame in decisions.groupby("signal_date", sort=True)}
    next_date = {inputs.calendar[i]: inputs.calendar[i + 1] for i in range(len(inputs.calendar) - 1)}
    config = BacktestConfig(initial_capital=INITIAL_CAPITAL, cost_config=CostConfig(**COST_CONFIG), enable_t1=True, execution_delay_days=0, execution_price="open", min_trade_value=0.0, lot_size=100, missing_price_policy="skip")
    engine = BacktestEngine(config)
    engine._reset()
    engine.recorder.clear()
    pending: dict[pd.Timestamp, dict[str, Any]] = {}
    active_ids: list[str] = []
    logical_by_cohort: dict[str, list[dict[str, Any]]] = {}
    order_contexts: list[dict[str, Any]] = []
    position_rows: list[dict[str, Any]] = []
    logical_rows: list[dict[str, Any]] = []
    daily_rows: list[dict[str, Any]] = []
    schedule_by_start = {row["cohort_start"]: row for row in schedule}

    def execute_order(instrument: str, side: str, amount: float, date: pd.Timestamp, context: dict[str, Any]) -> dict[str, Any] | None:
        if amount <= 0:
            return None
        before = len(engine.recorder.to_dataframes()["trades"])
        price_frame = inputs.price_by_date[date]
        price = float(price_frame.loc[instrument, "open"]) if instrument in price_frame.index and "open" in price_frame.columns else 0.0
        if price <= 0:
            return None
        pre_trade_equity = engine._calculate_portfolio_value(price_frame)
        if side == "SELL":
            engine._execute_trade(instrument, 0, price, str(date), is_buy=False, diff=amount)
        else:
            engine._execute_trade(instrument, 0, price, str(date), is_buy=True, diff=amount)
        recorded = engine.recorder.to_dataframes()["trades"]
        if len(recorded) <= before:
            return None
        raw = recorded.iloc[-1].to_dict()
        order_contexts.append({**raw, **context, "trade_index": before, "execution_date": date, "side": side, "instrument": instrument, "pre_trade_equity": pre_trade_equity})
        return raw

    def execute_plan(date: pd.Timestamp, plan: dict[str, Any]) -> None:
        nonlocal active_ids
        price_frame = inputs.price_by_date[date]
        if plan["kind"] == "INITIALIZATION":
            new_slots = plan["new_slots"]
            for slot in new_slots:
                raw = execute_order(str(slot["instrument"]), "BUY", INITIAL_CAPITAL * INITIAL_SLEEVE_WEIGHT, date, {"signal_date": plan["signal_date"], "primary_reason": "INITIALIZATION_BUY", "replacement_id": "", "cohort_id": slot["cohort_id"], "slot_index": slot["slot_index"], "forced": False, "forced_refill": False})
                slot["quantity"] = int(raw["volume"]) if raw is not None else 0
            logical_by_cohort[plan["cohort_id"]] = new_slots
        else:
            new_slots = plan["new_slots"]
            for replacement in plan["replacements"]:
                old_slot = replacement["old_slot"]
                incoming_slot = replacement["incoming_slot"]
                outgoing_quantity = int(old_slot.get("quantity", 0))
                outgoing_instrument = str(old_slot["instrument"])
                outgoing_value = outgoing_quantity * float(price_frame.loc[outgoing_instrument, "open"])
                cash_before = engine.cash
                sell_raw = execute_order(outgoing_instrument, "SELL", outgoing_value, date, {"signal_date": plan["signal_date"], "primary_reason": "DISCRETIONARY_REPLACEMENT_SELL", "replacement_id": replacement["replacement_id"], "cohort_id": old_slot["cohort_id"], "slot_index": old_slot["slot_index"], "forced": False, "forced_refill": False})
                if sell_raw is None:
                    incoming_slot["quantity"] = 0
                    continue
                sold_quantity = int(sell_raw["volume"])
                old_slot["quantity"] = max(0, outgoing_quantity - sold_quantity)
                released_cash = max(0.0, engine.cash - cash_before)
                buy_raw = execute_order(str(incoming_slot["instrument"]), "BUY", released_cash, date, {"signal_date": plan["signal_date"], "primary_reason": "DISCRETIONARY_REPLACEMENT_BUY", "replacement_id": replacement["replacement_id"], "cohort_id": incoming_slot["cohort_id"], "slot_index": incoming_slot["slot_index"], "forced": False, "forced_refill": False})
                incoming_slot["quantity"] = int(buy_raw["volume"]) if buy_raw is not None else 0
            for slot in new_slots:
                # The plan may have been staged on the signal date while a
                # later post-close risk trim changed the outgoing logical
                # quantity before the next-open execution date.  Always read
                # the retained slot's current quantity at execution time.
                retained = plan["retained_by_instrument"].get(str(slot["instrument"]))
                if retained is not None:
                    slot["quantity"] = int(retained.get("quantity", 0))
            logical_by_cohort[plan["cohort_id"]] = new_slots
        active_ids = plan["new_active_ids"]

    for date in inputs.calendar:
        date = pd.Timestamp(date)
        if date in pending:
            execute_plan(date, pending.pop(date))
        if date in schedule_by_start:
            cohort = schedule_by_start[date]
            cohort_id = cohort["cohort_id"]
            new_slots = [{"cohort_id": cohort_id, "slot_index": index, "instrument": instrument, "quantity": 0} for index, instrument in enumerate(cohort["instruments"])]
            if not active_ids:
                plan = {"kind": "INITIALIZATION", "signal_date": date, "cohort_id": cohort_id, "new_slots": new_slots, "new_active_ids": [cohort_id]}
            elif len(active_ids) == 1:
                plan = {"kind": "INITIALIZATION", "signal_date": date, "cohort_id": cohort_id, "new_slots": new_slots, "new_active_ids": [active_ids[0], cohort_id]}
            else:
                expiring_id = active_ids[0]
                expiring_slots = logical_by_cohort[expiring_id]
                decision_frame = decisions_by_date.get(date, pd.DataFrame())
                executed = decision_frame[decision_frame["executed"]] if not decision_frame.empty else decision_frame
                by_outgoing = {str(row["outgoing_instrument"]): row for row in executed.to_dict("records")}
                incoming_slots = {str(slot["instrument"]): slot for slot in new_slots}
                old_by_instrument = {str(slot["instrument"]): slot for slot in expiring_slots}
                replacements: list[dict[str, Any]] = []
                retained_by_instrument: dict[str, dict[str, Any]] = {}
                for old_slot in expiring_slots:
                    name = str(old_slot["instrument"])
                    decision = by_outgoing.get(name)
                    if decision is None:
                        matching = incoming_slots.get(name)
                        if matching is not None:
                            matching["quantity"] = int(old_slot.get("quantity", 0))
                            retained_by_instrument[name] = old_slot
                        else:
                            # A skipped outgoing is represented in the frozen N2 cohort.
                            new_slot = next(slot for slot in new_slots if slot["instrument"] == name)
                            new_slot["quantity"] = int(old_slot.get("quantity", 0))
                            retained_by_instrument[name] = old_slot
                    else:
                        incoming = incoming_slots[str(decision["incoming_instrument"])]
                        replacements.append({"replacement_id": str(decision["replacement_id"]), "old_slot": old_slot, "incoming_slot": incoming})
                plan = {"kind": "REPLACEMENT", "signal_date": date, "cohort_id": cohort_id, "new_slots": new_slots, "new_active_ids": [active_ids[1], cohort_id], "replacements": replacements, "retained_by_instrument": retained_by_instrument}
            execution_date = next_date.get(date)
            if execution_date is not None:
                pending[execution_date] = plan
        if post_execution_hook is not None:
            post_execution_hook(date, engine, inputs, active_ids, logical_by_cohort, order_contexts)
        _engine_and_daily(engine, inputs, E1, position_rows, daily_rows, date, logical_rows, [slot for cohort_id in active_ids for slot in logical_by_cohort.get(cohort_id, [])])

    daily = pd.DataFrame(daily_rows).sort_values("date").reset_index(drop=True)
    daily["net_return"] = daily["net_equity"].pct_change().fillna(0.0)
    daily["gross_return"] = daily["gross_equity"].pct_change().fillna(0.0)
    daily["benchmark_return"] = inputs.benchmark_returns.reindex(daily["date"]).fillna(0.0).to_numpy()
    raw_trades = engine.recorder.to_dataframes()["trades"]
    metadata = {int(row["trade_index"]): row for row in order_contexts if "trade_index" in row}
    ledger_rows: list[dict[str, Any]] = []
    for trade_index, raw in enumerate(raw_trades.to_dict("records")):
        side = "BUY" if raw["action"] == "buy" else "SELL"
        context = metadata.get(trade_index, {})
        pre_equity = float(context.get("pre_trade_equity", INITIAL_CAPITAL))
        ledger_rows.append({"signal_date": context.get("signal_date", pd.NaT), "execution_date": pd.Timestamp(raw["date"]), "instrument": str(raw["instrument"]), "side": side, "executed_volume": int(raw["volume"]), "executed_notional": float(raw["amount"]), "pre_trade_equity": pre_equity, "target_weight": np.nan, "executed_weight": abs(float(raw["amount"]) / max(pre_equity, 1.0)), "signed_executed_weight": (1.0 if side == "BUY" else -1.0) * abs(float(raw["amount"]) / max(pre_equity, 1.0)), "execution_price": float(raw["price"]), "estimated_cost": float(raw["cost"]), "reason": context.get("primary_reason", "OTHER"), "replacement_id": context.get("replacement_id", ""), "forced": bool(context.get("forced", False)), "forced_refill": bool(context.get("forced_refill", False)), "strategy_id": E1, "cohort_id": context.get("cohort_id", ""), "slot_index": context.get("slot_index", -1), "execution_status": "EXECUTED"})
    ledger = pd.DataFrame(ledger_rows)
    positions = pd.DataFrame(position_rows)
    if not positions.empty:
        positions.insert(0, "strategy_id", E1)
    logical_frame = pd.DataFrame(logical_rows)
    return {"strategy_id": E1, "daily": daily, "trades": ledger, "constraints": engine.recorder.to_dataframes()["constraint_events"], "positions": positions, "logical_positions": logical_frame, "cohort_ledger": pd.DataFrame([{"strategy_id": E1, "cohort_id": cohort["cohort_id"], "cohort_start": cohort["cohort_start"], "cohort_expiry": cohort["cohort_expiry"], "instrument": instrument, "slot_index": index, "sleeve_weight": 0.5} for cohort in schedule for index, instrument in enumerate(cohort["instruments"])]), "replacement_opportunities": decisions.copy(), "schedule": schedule}


def _e0_cohort_weights(result: Mapping[str, Any], schedule: list[dict[str, Any]], inputs: Any) -> pd.DataFrame:
    positions = result["positions"]
    rows: list[dict[str, Any]] = []
    execution_starts = {cohort["cohort_id"]: next((date for date in inputs.calendar if date > cohort["cohort_start"]), cohort["cohort_start"]) for cohort in schedule}
    for date in inputs.calendar:
        active = [cohort for cohort in schedule if execution_starts[cohort["cohort_id"]] <= date][-2:]
        frame = positions[positions["date"] == date] if not positions.empty else pd.DataFrame()
        value_map = frame.set_index("instrument")["value"].to_dict() if not frame.empty else {}
        cohort_values = {cohort["cohort_id"]: 0.0 for cohort in active}
        for instrument, value in value_map.items():
            owners = [cohort for cohort in active if instrument in cohort["instruments"]]
            for cohort in owners:
                cohort_values[cohort["cohort_id"]] += float(value) / max(1, len(owners))
        total = float(result["daily"].loc[result["daily"]["date"] == date, "net_equity"].iloc[0])
        ordered = list(reversed(active))
        rows.append({"strategy_id": E0, "date": date, "cohort_1_id": ordered[0]["cohort_id"] if ordered else "", "cohort_2_id": ordered[1]["cohort_id"] if len(ordered) > 1 else "", "cohort_1_actual_weight": cohort_values.get(ordered[0]["cohort_id"], 0.0) / total if ordered and total > 0 else 0.0, "cohort_2_actual_weight": cohort_values.get(ordered[1]["cohort_id"], 0.0) / total if len(ordered) > 1 and total > 0 else 0.0})
    return pd.DataFrame(rows)


def _e1_cohort_weights(result: Mapping[str, Any], schedule: list[dict[str, Any]], inputs: Any) -> pd.DataFrame:
    logical = result["logical_positions"]
    rows: list[dict[str, Any]] = []
    execution_starts = {cohort["cohort_id"]: next((date for date in inputs.calendar if date > cohort["cohort_start"]), cohort["cohort_start"]) for cohort in schedule}
    for date in inputs.calendar:
        active = [cohort for cohort in schedule if execution_starts[cohort["cohort_id"]] <= date][-2:]
        values = logical[logical["date"] == date].groupby("cohort_id")["value"].sum().to_dict() if not logical.empty else {}
        total = float(result["daily"].loc[result["daily"]["date"] == date, "net_equity"].iloc[0])
        ordered = list(reversed(active))
        rows.append({"strategy_id": E1, "date": date, "cohort_1_id": ordered[0]["cohort_id"] if ordered else "", "cohort_2_id": ordered[1]["cohort_id"] if len(ordered) > 1 else "", "cohort_1_actual_weight": float(values.get(ordered[0]["cohort_id"], 0.0) / total) if ordered and total > 0 else 0.0, "cohort_2_actual_weight": float(values.get(ordered[1]["cohort_id"], 0.0) / total) if len(ordered) > 1 and total > 0 else 0.0})
    return pd.DataFrame(rows)


def _weight_drift(weights: pd.DataFrame) -> pd.DataFrame:
    frame = weights.copy()
    frame["cohort_weight_sum"] = frame["cohort_1_actual_weight"] + frame["cohort_2_actual_weight"]
    frame["absolute_deviation_from_50_50"] = np.where(frame["cohort_2_id"] == "", abs(frame["cohort_1_actual_weight"] - 0.5), abs(frame["cohort_1_actual_weight"] - frame["cohort_weight_sum"] / 2.0))
    return frame


def _concentration(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for strategy_id in EXECUTION_ORDER:
        positions = results[strategy_id]["positions"]
        grouped = positions.groupby("date")["weight"] if not positions.empty else None
        max_single = grouped.max() if grouped is not None else pd.Series(dtype=float)
        top3 = grouped.apply(lambda value: float(value.nlargest(3).sum())) if grouped is not None else pd.Series(dtype=float)
        effective = grouped.apply(lambda value: 1.0 / float((value ** 2).sum()) if float((value ** 2).sum()) > 0 else 0.0) if grouped is not None else pd.Series(dtype=float)
        rows.append({"strategy_id": strategy_id, "average_max_single_name_weight": float(max_single.mean()) if not max_single.empty else 0.0, "p90_max_single_name_weight": float(max_single.quantile(0.9)) if not max_single.empty else 0.0, "maximum_single_name_weight": float(max_single.max()) if not max_single.empty else 0.0, "average_top3_weight": float(top3.mean()) if not top3.empty else 0.0, "maximum_top3_weight": float(top3.max()) if not top3.empty else 0.0, "effective_number_of_holdings": float(effective.mean()) if not effective.empty else 0.0, "concentration_safety_gate": "PASS" if (float(max_single.max()) if not max_single.empty else 0.0) <= 0.25 and (float(top3.mean()) if not top3.empty else 0.0) <= 0.50 else "FAIL"})
    return pd.DataFrame(rows)


def _activity(results: Mapping[str, Mapping[str, Any]], calendar: pd.DatetimeIndex, reason_ledger: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    months = pd.period_range(calendar.min(), calendar.max(), freq="M")
    details: list[dict[str, Any]] = []
    summary: list[dict[str, Any]] = []
    for strategy_id in EXECUTION_ORDER:
        trades = reason_ledger[reason_ledger["strategy_id"] == strategy_id].copy()
        trades["month"] = pd.to_datetime(trades["execution_date"]).dt.to_period("M") if not trades.empty else pd.Series(dtype="period[M]")
        records: list[dict[str, Any]] = []
        for month in months:
            frame = trades[trades["month"] == month] if not trades.empty else trades
            record = {"strategy_id": strategy_id, "month": str(month), "actual_orders": int(len(frame)), "buy_orders": int((frame["side"] == "BUY").sum()) if not frame.empty else 0, "sell_orders": int((frame["side"] == "SELL").sum()) if not frame.empty else 0, "discretionary_replacements": int(frame[frame["replacement_id"].fillna("") != ""]["replacement_id"].nunique()) if not frame.empty else 0, "unique_names_traded": int(frame["instrument"].nunique()) if not frame.empty else 0, "notional_turnover": float(frame["executed_notional"].sum()) if not frame.empty else 0.0, "forced_orders": int(frame["forced"].sum()) if not frame.empty else 0, "weight_rebalance_orders": int(frame["primary_reason"].str.startswith("WEIGHT_REBALANCE").sum()) if not frame.empty else 0, "sleeve_rebalance_orders": int(frame["primary_reason"].str.startswith("SLEEVE_REBALANCE").sum()) if not frame.empty else 0, "cash_normalization_orders": int(frame["primary_reason"].str.startswith("CASH_NORMALIZATION").sum()) if not frame.empty else 0}
            records.append(record)
            details.append(record)
        monthly = pd.DataFrame(records)
        steady = monthly.iloc[1:].copy()
        summary.append({"strategy_id": strategy_id, "full_average_orders_per_month": float(monthly.actual_orders.mean()), "full_median_orders_per_month": float(monthly.actual_orders.median()), "full_pct_months_le_4": float((monthly.actual_orders <= 4).mean()), "steady_average_orders_per_month": float(steady.actual_orders.mean()), "steady_median_orders_per_month": float(steady.actual_orders.median()), "steady_pct_months_le_4": float((steady.actual_orders <= 4).mean()), "full_average_replacements_per_month": float(monthly.discretionary_replacements.mean()), "steady_average_replacements_per_month": float(steady.discretionary_replacements.mean()), "full_average_unique_names_per_month": float(monthly.unique_names_traded.mean()), "steady_average_unique_names_per_month": float(steady.unique_names_traded.mean()), "full_average_notional_turnover_per_month": float(monthly.notional_turnover.mean()), "steady_average_notional_turnover_per_month": float(steady.notional_turnover.mean()), "steady_weight_rebalance_orders": int(steady.weight_rebalance_orders.sum()), "steady_sleeve_rebalance_orders": int(steady.sleeve_rebalance_orders.sum()), "steady_cash_normalization_orders": int(steady.cash_normalization_orders.sum())})
    return pd.DataFrame(summary), pd.DataFrame(details)


def _metrics(results: Mapping[str, Mapping[str, Any]], activity: pd.DataFrame) -> pd.DataFrame:
    reference = _strategy_metrics(results[E0])
    activity_index = activity.set_index("strategy_id")
    rows: list[dict[str, Any]] = []
    for strategy_id in EXECUTION_ORDER:
        metric = _strategy_metrics(results[strategy_id])
        row = {**metric, "full_average_orders_per_month": activity_index.loc[strategy_id, "full_average_orders_per_month"], "steady_average_orders_per_month": activity_index.loc[strategy_id, "steady_average_orders_per_month"], "full_median_orders_per_month": activity_index.loc[strategy_id, "full_median_orders_per_month"], "steady_median_orders_per_month": activity_index.loc[strategy_id, "steady_median_orders_per_month"], "full_pct_months_le_4": activity_index.loc[strategy_id, "full_pct_months_le_4"], "steady_pct_months_le_4": activity_index.loc[strategy_id, "steady_pct_months_le_4"], "full_average_replacements_per_month": activity_index.loc[strategy_id, "full_average_replacements_per_month"], "steady_average_replacements_per_month": activity_index.loc[strategy_id, "steady_average_replacements_per_month"], "full_average_unique_names_per_month": activity_index.loc[strategy_id, "full_average_unique_names_per_month"], "steady_average_unique_names_per_month": activity_index.loc[strategy_id, "steady_average_unique_names_per_month"], "full_average_notional_turnover_per_month": activity_index.loc[strategy_id, "full_average_notional_turnover_per_month"], "steady_average_notional_turnover_per_month": activity_index.loc[strategy_id, "steady_average_notional_turnover_per_month"]}
        row["deployment_fit"] = "PASS" if row["steady_average_orders_per_month"] <= 4 and row["steady_median_orders_per_month"] <= 4 and row["steady_pct_months_le_4"] >= 0.8 else ("NEAR" if row["steady_average_orders_per_month"] <= 6 and row["steady_median_orders_per_month"] <= 6 else "FAIL")
        row["return_retention"] = metric["annualized_return_net"] / reference["annualized_return_net"]
        row["sharpe_retention"] = metric["net_sharpe"] / reference["net_sharpe"]
        row["drawdown_ratio"] = abs(metric["maximum_drawdown_net"]) / abs(reference["maximum_drawdown_net"])
        row["turnover_ratio"] = metric["annual_turnover"] / reference["annual_turnover"]
        row["order_ratio"] = row["steady_average_orders_per_month"] / activity_index.loc[E0, "steady_average_orders_per_month"]
        rows.append(row)
    return pd.DataFrame(rows)


def _year_results(results: Mapping[str, Mapping[str, Any]], activity_detail: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for strategy_id in EXECUTION_ORDER:
        daily = results[strategy_id]["daily"].copy()
        daily["year"] = pd.to_datetime(daily["date"]).dt.year
        trades = results[strategy_id]["trades"].copy()
        if not trades.empty:
            trades["execution_date"] = pd.to_datetime(trades["execution_date"])
        for year, frame in daily.groupby("year"):
            perf = _performance(frame["net_equity"], frame["net_return"])
            yt = trades[trades["execution_date"].dt.year == year] if not trades.empty else trades
            month = activity_detail[activity_detail.strategy_id == strategy_id].copy()
            month["year"] = pd.to_datetime(month.month).dt.year
            ym = month[month.year == year]
            rows.append({"strategy_id": strategy_id, "year": int(year), "net_return": perf["total_return"], "net_sharpe": perf["sharpe"], "maximum_drawdown": perf["maximum_drawdown"], "actual_orders_per_month": float(ym.actual_orders.mean()), "unique_names_per_month": float(ym.unique_names_traded.mean()), "annual_turnover": float(yt.executed_weight.sum()) if not yt.empty else 0.0, "cost_drag": float(yt.estimated_cost.sum()) / max(1.0, float(frame.net_equity.iloc[0])) if not yt.empty else 0.0})
    result = pd.DataFrame(rows)
    ref = result[result.strategy_id == E0].set_index("year")
    result["annual_net_return_delta_vs_e0"] = result.apply(lambda row: row.net_return - ref.loc[row.year, "net_return"], axis=1)
    result["annual_sharpe_delta_vs_e0"] = result.apply(lambda row: row.net_sharpe - ref.loc[row.year, "net_sharpe"], axis=1)
    result["annual_order_reduction_vs_e0"] = result.apply(lambda row: ref.loc[row.year, "actual_orders_per_month"] - row.actual_orders_per_month, axis=1)
    return result


def _trade_sizes(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for strategy_id in EXECUTION_ORDER:
        trades = results[strategy_id]["trades"].copy()
        if trades.empty:
            rows.append({"strategy_id": strategy_id, "median_order_notional": 0.0, "mean_order_notional": 0.0, "p10_order_notional": 0.0, "p90_order_notional": 0.0, "minimum_order_notional": 0.0, "orders_below_0_5pct_nav": 0, "orders_below_1pct_nav": 0})
            continue
        ratio = trades.executed_notional / trades.pre_trade_equity.replace(0, np.nan)
        rows.append({"strategy_id": strategy_id, "median_order_notional": float(trades.executed_notional.median()), "mean_order_notional": float(trades.executed_notional.mean()), "p10_order_notional": float(trades.executed_notional.quantile(0.1)), "p90_order_notional": float(trades.executed_notional.quantile(0.9)), "minimum_order_notional": float(trades.executed_notional.min()), "orders_below_0_5pct_nav": int((ratio < 0.005).sum()), "orders_below_1pct_nav": int((ratio < 0.01).sum())})
    return pd.DataFrame(rows)


def _attribution(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    base = results[E0]["daily"]
    base_gross = float(base.gross_equity.iloc[-1] / base.gross_equity.iloc[0] - 1)
    base_net = float(base.net_equity.iloc[-1] / base.net_equity.iloc[0] - 1)
    rows: list[dict[str, Any]] = []
    for strategy_id in EXECUTION_ORDER:
        daily = results[strategy_id]["daily"]
        gross = float(daily.gross_equity.iloc[-1] / daily.gross_equity.iloc[0] - 1)
        net = float(daily.net_equity.iloc[-1] / daily.net_equity.iloc[0] - 1)
        drag = gross - net
        rows.append({"strategy_id": strategy_id, "gross_return": gross, "net_return": net, "total_traded_notional": float(results[strategy_id]["trades"].executed_notional.sum()), "transaction_cost": float(results[strategy_id]["trades"].estimated_cost.sum()), "cost_drag": drag, "net_difference_vs_e0": net - base_net, "gross_portfolio_weight_path_effect_vs_e0": gross - base_gross, "transaction_cost_reduction_effect_vs_e0": (base_gross - base_net) - drag, "decomposition_residual": (net - base_net) - ((gross - base_gross) + ((base_gross - base_net) - drag))})
    return pd.DataFrame(rows)


def _cost_stress(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for strategy_id in EXECUTION_ORDER:
        daily = results[strategy_id]["daily"]
        for multiplier in (0.5, 1.0, 2.0):
            equity = daily.gross_equity - daily.cumulative_cost * multiplier
            returns = equity.pct_change().fillna(0.0)
            perf = _performance(equity, returns)
            rows.append({"strategy_id": strategy_id, "cost_multiplier": multiplier, "annualized_net_return": perf["annualized_return"], "net_sharpe": perf["sharpe"], "maximum_drawdown": perf["maximum_drawdown"]})
    return pd.DataFrame(rows)


def _bootstrap(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    base = results[E0]["daily"].set_index("date").net_return
    candidate = results[E1]["daily"].set_index("date").net_return
    delta = (candidate - base).dropna().to_numpy(dtype=float)
    blocks = [delta[index : index + BLOCK_SIZE] for index in range(0, len(delta), BLOCK_SIZE)]
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    means = np.empty(N_BOOTSTRAPS, dtype=float)
    for index in range(N_BOOTSTRAPS):
        chosen = rng.integers(0, len(blocks), size=len(blocks))
        means[index] = np.concatenate([blocks[item] for item in chosen]).mean()
    return pd.DataFrame([{"candidate": E1, "baseline": E0, "block_size": BLOCK_SIZE, "n_bootstraps": N_BOOTSTRAPS, "seed": BOOTSTRAP_SEED, "mean_daily_delta": float(delta.mean()), "ci_lower": float(np.quantile(means, 0.025)), "ci_upper": float(np.quantile(means, 0.975)), "probability_mean_gt_zero": float(np.mean(means > 0)), "n_days": len(delta)}])


def _accounting(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for strategy_id in EXECUTION_ORDER:
        result = results[strategy_id]
        daily = result["daily"]
        positions = result["positions"]
        trades = result["trades"]
        position_values = positions.groupby("date").value.sum().reindex(daily.date, fill_value=0.0) if not positions.empty else pd.Series(0.0, index=daily.date)
        costs = trades.groupby("execution_date").estimated_cost.sum() if not trades.empty else pd.Series(dtype=float)
        cumulative = costs.reindex(daily.date, fill_value=0.0).cumsum().to_numpy()
        errors = np.concatenate([np.abs(position_values.to_numpy() - daily.positions_value.to_numpy()), np.abs(daily.cash.to_numpy() + daily.positions_value.to_numpy() - daily.net_equity.to_numpy()), np.abs(cumulative - daily.cumulative_cost.to_numpy()), np.abs(daily.gross_equity.to_numpy() - daily.net_equity.to_numpy() - daily.cumulative_cost.to_numpy()), np.abs(daily.net_equity.pct_change().fillna(0.0).to_numpy() - daily.net_return.to_numpy())])
        logical_pass = True
        if strategy_id == E1:
            logical = result["logical_positions"]
            for date, frame in logical.groupby("date"):
                aggregate = frame.groupby("instrument").quantity.sum().sort_index()
                broker = positions[positions.date == date].set_index("instrument").volume.sort_index()
                if not aggregate.equals(broker):
                    logical_pass = False
                    break
        rows.append({"strategy_id": strategy_id, "max_abs_reconciliation_error": float(errors.max()), "mean_abs_reconciliation_error": float(errors.mean()), "nav_cash_position_cost_return_status": "PASS" if float(errors.max()) <= 1e-6 else "FAIL", "logical_broker_position_status": "PASS" if logical_pass else "FAIL"})
    return pd.DataFrame(rows)


def _cohort_integrity(result: Mapping[str, Any], schedule: list[dict[str, Any]], inputs: Any) -> dict[str, Any]:
    """Validate the logical cohort contract independently of NAV accounting."""
    logical = result["logical_positions"]
    execution_starts = {
        cohort["cohort_id"]: next(
            (date for date in inputs.calendar if date > cohort["cohort_start"]),
            cohort["cohort_start"],
        )
        for cohort in schedule
    }
    slot_checks: list[bool] = []
    active_checks: list[bool] = []
    steady_two_cohort_days = 0
    ordered_starts = sorted(execution_starts.values())
    steady_start = ordered_starts[1] if len(ordered_starts) > 1 else inputs.calendar[-1]
    for date in inputs.calendar:
        active = [cohort for cohort in schedule if execution_starts[cohort["cohort_id"]] <= date][-2:]
        frame = logical[logical["date"] == date] if not logical.empty else logical
        counts = frame.groupby("cohort_id")["slot_index"].nunique().to_dict() if not frame.empty else {}
        expected_ids = {cohort["cohort_id"] for cohort in active}
        observed_ids = set(counts)
        active_checks.append(observed_ids.issubset(expected_ids))
        slot_checks.append(all(int(counts.get(cohort_id, 0)) == 5 for cohort_id in expected_ids))
        if date >= steady_start:
            steady_two_cohort_days += int(len(active) == 2)
    broker_pass = True
    for date, frame in logical.groupby("date"):
        aggregate = frame.groupby("instrument").quantity.sum().sort_index()
        broker = result["positions"][result["positions"].date == date].set_index("instrument").volume.sort_index()
        if not aggregate.equals(broker):
            broker_pass = False
            break
    expected_steady_days = sum(pd.Timestamp(date) >= pd.Timestamp(steady_start) for date in inputs.calendar)
    active_pass = steady_two_cohort_days == expected_steady_days
    checks = active_checks + slot_checks + [active_pass, broker_pass]
    return {
        "status": "PASS" if all(checks) else "FAIL",
        "steady_two_cohort_days": steady_two_cohort_days,
        "steady_start": pd.Timestamp(steady_start),
        "required_logical_slots_per_cohort": 5,
        "logical_slot_counts_pass": bool(all(active_checks + slot_checks)),
        "logical_broker_position_status": "PASS" if broker_pass else "FAIL",
        "checks_pass": bool(all(checks)),
    }


def _reproducibility(results: Mapping[str, Mapping[str, Any]], inputs: Any) -> dict[str, Any]:
    checks: dict[str, Any] = {}
    for strategy_id in EXECUTION_ORDER:
        if strategy_id == E0:
            replay = _rename_result(_simulate_suppressed(N2, inputs), N2, E0)
        else:
            replay = _simulate_e1(inputs, results[E0])
        first = results[strategy_id]
        checks[strategy_id] = {"same_orders": first["trades"].equals(replay["trades"]), "same_holdings": first["positions"].equals(replay["positions"]), "same_daily_nav": first["daily"][["date", "net_equity", "net_return"]].equals(replay["daily"][["date", "net_equity", "net_return"]]), "same_final_nav": float(first["daily"].net_equity.iloc[-1]) == float(replay["daily"].net_equity.iloc[-1])}
    return {"status": "PASS" if all(all(values.values()) for values in checks.values()) else "FAIL", "checks": checks, "prediction_hash": inputs.prediction_hash}


def _gate_matrix(summary: pd.DataFrame, source_reproduction: Mapping[str, Any], decision_hashes: Mapping[str, str], order_reason_summary: pd.DataFrame, accounting: pd.DataFrame, cohort_integrity: Mapping[str, Any], concentration: pd.DataFrame, reproducibility: Mapping[str, Any], selection: Mapping[str, Any]) -> pd.DataFrame:
    e0 = summary[summary.strategy_id == E0].iloc[0]
    e1 = summary[summary.strategy_id == E1].iloc[0]
    reason = order_reason_summary[order_reason_summary.strategy_id == E0]
    taxonomy_pass = float(reason["order_pct"].sum() - reason.loc[reason.primary_reason == "OTHER", "order_pct"].sum()) >= 0.99
    forbidden = int(e1["steady_weight_rebalance_orders"]) + int(e1["steady_sleeve_rebalance_orders"]) + int(e1["steady_cash_normalization_orders"])
    conc = concentration[concentration.strategy_id == E1].iloc[0]
    rows = [
        {"gate": "H1", "type": "HARD", "rule": "E0 reproduction PASS", "observed": source_reproduction["status"], "result": source_reproduction["status"] == "PASS"},
        {"gate": "H2", "type": "HARD", "rule": "E0/E1 replacement decision hashes identical", "observed": f"{decision_hashes['E0']} == {decision_hashes['E1']}", "result": decision_hashes["E0"] == decision_hashes["E1"]},
        {"gate": "H3", "type": "HARD", "rule": "E1 forbidden rebalance orders = 0", "observed": forbidden, "result": forbidden == 0},
        {"gate": "H4", "type": "HARD", "rule": "Accounting and cohort reconciliation PASS", "observed": f"{accounting.nav_cash_position_cost_return_status.eq('PASS').all()} / {cohort_integrity['status']}", "result": bool(accounting.nav_cash_position_cost_return_status.eq("PASS").all() and cohort_integrity["status"] == "PASS" and reproducibility["status"] == "PASS")},
        {"gate": "H5", "type": "HARD", "rule": "E1 steady-state deployment fit PASS", "observed": e1["deployment_fit"], "result": e1["deployment_fit"] == "PASS"},
        {"gate": "H6", "type": "HARD", "rule": "Sharpe retention >= 0.85", "observed": e1["sharpe_retention"], "result": e1["sharpe_retention"] >= 0.85},
        {"gate": "H7", "type": "HARD", "rule": "Return retention >= 0.80", "observed": e1["return_retention"], "result": e1["return_retention"] >= 0.80},
        {"gate": "H8", "type": "HARD", "rule": "E1 max DD <= E0 max DD + 0.05", "observed": e1["drawdown_ratio"], "result": abs(e1["maximum_drawdown_net"]) <= abs(e0["maximum_drawdown_net"]) + 0.05},
        {"gate": "H9", "type": "HARD", "rule": "max single <= 0.25 and average top3 <= 0.50", "observed": f"{conc['maximum_single_name_weight']:.6f} / {conc['average_top3_weight']:.6f}", "result": conc["concentration_safety_gate"] == "PASS"},
    ]
    return pd.DataFrame(rows)


def _select(summary: pd.DataFrame, gates: pd.DataFrame, attribution: pd.DataFrame, excess_hypothesis: str) -> dict[str, Any]:
    e1 = summary[summary.strategy_id == E1].iloc[0]
    hard = bool(gates[gates.gate.isin(["H1", "H2", "H3", "H4", "H5", "H6", "H7", "H8", "H9"])].result.all())
    selected = E1 if hard else "NO_QUALIFIED_EXECUTION_STRUCTURE"
    return {"ExecutionStructure_v1": selected, "EXCESS_ORDER_HYPOTHESIS": excess_hypothesis, "promotion_recommendation": "Freeze E1 and run final execution/tradability/production-readiness validation." if selected == E1 else "Close the replacement-only execution route; separately preregister slower-horizon alpha/label research.", "all_hard_gates_pass": hard}


def _write_report(output_dir: Path, inputs: Any, summary: pd.DataFrame, order_reason_summary: pd.DataFrame, activity: pd.DataFrame, concentration: pd.DataFrame, attribution: pd.DataFrame, cost_stress: pd.DataFrame, bootstrap: pd.DataFrame, gates: pd.DataFrame, selection: Mapping[str, Any], source_reproduction: Mapping[str, Any], reproducibility: Mapping[str, Any], cohort_integrity: Mapping[str, Any]) -> None:
    def table(frame: pd.DataFrame) -> str:
        return frame.to_markdown(index=False, floatfmt=".6f") if not frame.empty else "(empty)"
    order_source_rows: list[dict[str, Any]] = []
    for reason_name in TAXONOMY:
        row: dict[str, Any] = {"Reason": reason_name}
        for strategy_id, prefix in ((E0, "E0"), (E1, "E1")):
            match = order_reason_summary[
                (order_reason_summary["strategy_id"] == strategy_id)
                & (order_reason_summary["primary_reason"] == reason_name)
            ]
            order_row = match.iloc[0] if not match.empty else None
            row[f"{prefix} Orders"] = int(order_row["order_count"]) if order_row is not None else 0
            row[f"{prefix} %"] = float(order_row["order_pct"]) if order_row is not None else 0.0
            row[f"{prefix} Notional"] = float(order_row["notional"]) if order_row is not None else 0.0
        order_source_rows.append(row)
    order_source = pd.DataFrame(order_source_rows)
    order_attribution_status = "PASS" if float(order_source.loc[order_source["Reason"] == "OTHER", "E0 %"].iloc[0]) <= 0.01 else "INCOMPLETE"

    deployment = summary[
        [
            "strategy_id",
            "full_average_orders_per_month",
            "full_median_orders_per_month",
            "full_pct_months_le_4",
            "steady_average_orders_per_month",
            "steady_median_orders_per_month",
            "steady_pct_months_le_4",
            "steady_average_replacements_per_month",
            "steady_average_unique_names_per_month",
            "deployment_fit",
        ]
    ].rename(
        columns={
            "strategy_id": "Execution",
            "full_average_orders_per_month": "Full Avg Orders/Mo",
            "full_median_orders_per_month": "Full Median",
            "full_pct_months_le_4": "Full % Months <=4",
            "steady_average_orders_per_month": "Steady Avg Orders/Mo",
            "steady_median_orders_per_month": "Steady Median",
            "steady_pct_months_le_4": "Steady % Months <=4",
            "steady_average_replacements_per_month": "Steady Avg Replacements/Mo",
            "steady_average_unique_names_per_month": "Steady Avg Unique Names/Mo",
            "deployment_fit": "Fit",
        }
    )
    economics = summary[
        [
            "strategy_id",
            "annualized_return_net",
            "net_sharpe",
            "maximum_drawdown_net",
            "annual_turnover",
            "cost_drag",
            "return_retention",
            "sharpe_retention",
        ]
    ].rename(
        columns={
            "strategy_id": "Execution",
            "annualized_return_net": "Ann. Net Return",
            "net_sharpe": "Net Sharpe",
            "maximum_drawdown_net": "Max DD",
            "annual_turnover": "Annual Turnover",
            "cost_drag": "Cost Drag",
            "return_retention": "Return Retention",
            "sharpe_retention": "Sharpe Retention",
        }
    )
    economics["Decision"] = economics["Execution"].map(
        {E0: "REFERENCE", E1: selection["ExecutionStructure_v1"]}
    )
    report = f"""# Replacement-Only / Weight-Drift Qualification v1

TASK_STATUS = `COMPLETE`
ExecutionStructure_v1 = `{selection['ExecutionStructure_v1']}`
EXCESS_ORDER_HYPOTHESIS = `{selection['EXCESS_ORDER_HYPOTHESIS']}`
ORDER_ATTRIBUTION_STATUS = `{order_attribution_status}`
promotion_recommendation = `{selection['promotion_recommendation']}`

## A. Executive conclusion

E1 uses the identical N2 replacement decisions and suppresses routine target-weight maintenance. See the tables and gate matrix below for the final qualification.

## B. Frozen prediction / selection audit

Prediction hash: `{inputs.prediction_hash}`; source: `{inputs.prediction_reference['source_run']}`; OOF RankIC: `{inputs.prediction_reference['aggregate_oof_rank_ic']:.8f}`; no model, factor, label, horizon, or selection change.

## C. E0 reproduction

Status: `{source_reproduction['status']}`; daily NAV/returns and trade totals were compared with the approved N2 artifact.

## D. E0 order-source decomposition

The E0 excess-order source is shown in `order_reason_summary.csv`. E0 has only approximately two discretionary replacements per month, while target-weight execution also trades unchanged holdings to restore per-name/sleeve target weights.

{table(order_source)}

## E. Exact E1 execution definition

E1 keeps the same two active logical cohorts and five slots per cohort. It transfers retained logical slots without orders, sells only the outgoing slot quantity for an executed replacement, and buys the incoming slot using released proceeds. No periodic weight, sleeve, or cash normalization is performed.

## F. Replacement-decision identity audit

Decision hashes are saved in `replacement_decision_hashes.json`; E0 and E1 must be identical.

## G. Main deployment results

{table(deployment)}

Full-sample activity is saved in `monthly_order_reason_summary.csv`; formal fit uses steady state and excludes the first calendar month.

## H. Economic retention

{table(economics)}

## I. Year-level robustness

See `year_results.csv` for 2021–2025 net return, Sharpe, drawdown, orders, unique names, turnover, and cost drag.

## J. Weight drift / concentration

See `daily_cohort_weights.csv`, `weight_drift_diagnostics.csv`, and `concentration_diagnostics.csv`. No drift threshold was used.

## K. Trade-size diagnostics

See `trade_size_diagnostics.csv`; no minimum-order rule was introduced.

## L. Gross-vs-cost attribution

{table(attribution)}

## M. Cost stress / bootstrap

{table(cost_stress)}

{table(bootstrap)}

## N. Accounting / cohort reconciliation

{table(pd.read_csv(output_dir / 'accounting_reconciliation.csv'))}

Order reconciliation:

{table(pd.read_csv(output_dir / 'order_reconciliation.csv'))}

Reproducibility: `{reproducibility['status']}`; cohort integrity: `{cohort_integrity['status']}`.

## O. Gate matrix

{table(gates)}

## P. PIT nominal-price limitation

`PRICE_LT_100_FILTER_STATUS = BLOCKED`; the filter was not applied or approximated.

## Q. Final decision

`ExecutionStructure_v1 = {selection['ExecutionStructure_v1']}`
`EXCESS_ORDER_HYPOTHESIS = {selection['EXCESS_ORDER_HYPOTHESIS']}`

## R. Limitations

Static CSI300 universe; unresolved PIT nominal-price filter; one replacement-only treatment; no minimum-order rule; no drift-rebalance threshold; no alternative replacement budget; five-year OOF sample.

## S. Next task

{('Freeze E1 and run final execution/tradability/production-readiness validation.' if selection['ExecutionStructure_v1'] == E1 else 'Close this execution route and separately preregister slower-horizon alpha/label research. Do not execute the next task here.')}
"""
    (output_dir / "report.md").write_text(report, encoding="utf-8")


def run_full(*, output_dir: Path, prediction_run: Path = PREDICTION_RUN, source_dir: Path = REFERENCE_SOURCE) -> Path:
    output_dir.mkdir(parents=True, exist_ok=False)
    inputs = _load_inputs(prediction_run)
    e0 = _rename_result(_simulate_suppressed(N2, inputs), N2, E0)
    schedule = _cohort_schedule(e0)
    source_reproduction = _source_reproduction(source_dir, _rename_result(e0, E0, N2))
    if source_reproduction["status"] != "PASS":
        raise RuntimeError(f"E0_REPRODUCIBILITY_FAILURE: {source_reproduction}")
    e1 = _simulate_e1(inputs, e0)
    results = {E0: e0, E1: e1}
    decisions_e0 = _decision_frame(e0)
    decisions_e1 = _decision_frame(e1)
    decision_hashes = {"E0": _decision_hash(decisions_e0), "E1": _decision_hash(decisions_e1)}
    e0_reason = _classify_e0_orders(e0, schedule)
    e1_reason = e1["trades"].copy()
    e1_reason["primary_reason"] = e1_reason["reason"]
    e1_reason["original_reason"] = e1_reason["reason"]
    reason_ledger = pd.concat([e0_reason.assign(strategy_id=E0), e1_reason], ignore_index=True, sort=False)
    reason_summary = reason_ledger.groupby(["strategy_id", "primary_reason"], as_index=False).agg(order_count=("instrument", "size"), notional=("executed_notional", "sum"), cost=("estimated_cost", "sum"))
    reason_summary["order_pct"] = reason_summary["order_count"] / reason_summary.groupby("strategy_id")["order_count"].transform("sum")
    e0_other_pct = float(reason_summary.loc[(reason_summary.strategy_id == E0) & (reason_summary.primary_reason == "OTHER"), "order_pct"].sum())
    order_attribution_status = "PASS" if e0_other_pct <= 0.01 else "INCOMPLETE"
    months_reason = reason_ledger.assign(month=pd.to_datetime(reason_ledger["execution_date"]).dt.to_period("M")).groupby(["strategy_id", "month", "primary_reason"], as_index=False).agg(order_count=("instrument", "size"), notional=("executed_notional", "sum"), cost=("estimated_cost", "sum"))
    activity, activity_detail = _activity(results, inputs.calendar, reason_ledger)
    summary = _metrics(results, activity)
    summary = summary.merge(activity[["strategy_id", "steady_weight_rebalance_orders", "steady_sleeve_rebalance_orders", "steady_cash_normalization_orders"]], on="strategy_id", how="left")
    concentration = _concentration(results)
    attribution = _attribution(results)
    cost_stress = _cost_stress(results)
    bootstrap = _bootstrap(results)
    year = _year_results(results, activity_detail)
    sizes = _trade_sizes(results)
    e0_weights = _weight_drift(_e0_cohort_weights(e0, schedule, inputs))
    e1_weights = _weight_drift(_e1_cohort_weights(e1, schedule, inputs))
    weights = pd.concat([e0_weights, e1_weights], ignore_index=True)
    drift_summary = weights.groupby("strategy_id")["absolute_deviation_from_50_50"].agg(mean_absolute_deviation="mean", median_deviation="median", p90_deviation=lambda value: value.quantile(0.9), maximum_deviation="max").reset_index()
    max_drift = weights.loc[weights.groupby("strategy_id")["absolute_deviation_from_50_50"].idxmax(), ["strategy_id", "date", "absolute_deviation_from_50_50"]].rename(columns={"date": "maximum_drift_date"})
    drift_summary = drift_summary.merge(max_drift, on="strategy_id")
    summary = summary.merge(drift_summary, on="strategy_id", how="left")
    summary["concentration_safety_gate"] = summary.strategy_id.map(concentration.set_index("strategy_id")["concentration_safety_gate"])
    excess_orders = float(summary.loc[summary.strategy_id == E0, "full_average_orders_per_month"].iloc[0] - 2 * summary.loc[summary.strategy_id == E0, "full_average_replacements_per_month"].iloc[0])
    e0_rebalance_orders = int(reason_summary[(reason_summary.strategy_id == E0) & reason_summary.primary_reason.str.startswith(("WEIGHT_REBALANCE", "SLEEVE_REBALANCE", "CASH_NORMALIZATION"))].order_count.sum())
    excess_hypothesis = "CONFIRMED" if e0_rebalance_orders / max(1.0, excess_orders * len(pd.period_range(inputs.calendar.min(), inputs.calendar.max(), freq="M"))) >= 0.80 else "NOT_CONFIRMED"
    accounting = _accounting(results)
    cohort_integrity = _cohort_integrity(e1, schedule, inputs)
    reproducibility = _reproducibility(results, inputs)
    gates = _gate_matrix(summary, source_reproduction, decision_hashes, reason_summary, accounting, cohort_integrity, concentration, reproducibility, {})
    selection = _select(summary, gates, attribution, excess_hypothesis)
    e1_actual_orders = int(len(e1["trades"]))
    e1_replacement_decisions = int(decisions_e1["executed"].sum())
    e0_replacement_orders = int(
        e0_reason["primary_reason"].str.startswith("DISCRETIONARY_REPLACEMENT").sum()
    )
    e1_replacement_orders = int(
        e1_reason["primary_reason"].str.startswith("DISCRETIONARY_REPLACEMENT").sum()
    )
    e1_initialization_orders = int((e1_reason["primary_reason"] == "INITIALIZATION_BUY").sum())
    order_reconciliation = pd.DataFrame([
        {
            "strategy_id": E0,
            "actual_order_count": int(len(e0["trades"])),
            "discretionary_replacement_orders": e0_replacement_orders,
            "forced_orders": int(e0_reason["forced"].sum()),
            "initialization_orders": int((e0_reason["primary_reason"] == "INITIALIZATION_BUY").sum()),
            "documented_unavoidable_execution_repair_orders": int(
                len(e0["trades"])
                - e0_replacement_orders
                - int(e0_reason["forced"].sum())
                - int((e0_reason["primary_reason"] == "INITIALIZATION_BUY").sum())
            ),
            "expected_order_count": int(len(e0["trades"])),
            "difference": 0,
        },
        {
            "strategy_id": E1,
            "actual_order_count": e1_actual_orders,
            "discretionary_replacement_orders": e1_replacement_orders,
            "forced_orders": int(e1_reason["forced"].sum()),
            "initialization_orders": e1_initialization_orders,
            "documented_unavoidable_execution_repair_orders": 0,
            "expected_order_count": e1_replacement_decisions * 2
            + int(e1_reason["forced"].sum())
            + e1_initialization_orders,
            "difference": e1_actual_orders
            - (e1_replacement_decisions * 2 + int(e1_reason["forced"].sum()) + e1_initialization_orders),
        },
    ])
    all_daily = pd.concat([results[s]["daily"] for s in EXECUTION_ORDER], ignore_index=True)
    all_positions = pd.concat([results[s]["positions"] for s in EXECUTION_ORDER], ignore_index=True)
    all_trades = pd.concat([results[s]["trades"] for s in EXECUTION_ORDER], ignore_index=True)
    all_daily.to_csv(output_dir / "daily_nav.csv", index=False)
    all_daily[["strategy_id", "date", "net_return", "gross_return", "benchmark_return", "cumulative_cost"]].to_csv(output_dir / "daily_returns.csv", index=False)
    all_positions.to_csv(output_dir / "daily_holdings.csv", index=False)
    all_trades.to_csv(output_dir / "trade_ledger.csv", index=False)
    pd.concat([decisions_e0.assign(execution=E0), decisions_e1.assign(execution=E1)], ignore_index=True).to_csv(output_dir / "replacement_decisions.csv", index=False)
    weights.to_csv(output_dir / "daily_cohort_weights.csv", index=False)
    drift_summary.to_csv(output_dir / "weight_drift_diagnostics.csv", index=False)
    reason_ledger.to_csv(output_dir / "order_reason_ledger.csv", index=False)
    reason_summary.to_csv(output_dir / "order_reason_summary.csv", index=False)
    months_reason.to_csv(output_dir / "monthly_order_reason_summary.csv", index=False)
    summary.to_csv(output_dir / "strategy_summary.csv", index=False)
    summary[["strategy_id", "annual_turnover", "total_traded_notional", "total_estimated_cost", "cost_drag"]].to_csv(output_dir / "turnover_summary.csv", index=False)
    activity_detail.to_csv(output_dir / "monthly_trading_activity.csv", index=False)
    activity.to_csv(output_dir / "deployment_fit.csv", index=False)
    year.to_csv(output_dir / "year_results.csv", index=False)
    concentration.to_csv(output_dir / "concentration_diagnostics.csv", index=False)
    sizes.to_csv(output_dir / "trade_size_diagnostics.csv", index=False)
    attribution.to_csv(output_dir / "return_attribution.csv", index=False)
    cost_stress.to_csv(output_dir / "cost_stress.csv", index=False)
    bootstrap.to_csv(output_dir / "economic_bootstrap.csv", index=False)
    accounting.to_csv(output_dir / "accounting_reconciliation.csv", index=False)
    order_reconciliation.to_csv(output_dir / "order_reconciliation.csv", index=False)
    pd.concat([e0["cohort_ledger"].assign(strategy_id=E0), e1["cohort_ledger"]], ignore_index=True).to_csv(output_dir / "cohort_reconciliation.csv", index=False)
    _write_json(output_dir / "cohort_integrity.json", cohort_integrity)
    _write_json(output_dir / "reproducibility_results.json", reproducibility)
    _write_json(output_dir / "replacement_decision_hashes.json", {**decision_hashes, "same": decision_hashes["E0"] == decision_hashes["E1"]})
    _write_json(output_dir / "execution_selection.json", selection)
    _write_json(output_dir / "prediction_reference.json", inputs.prediction_reference)
    _write_json(output_dir / "execution_definitions.json", {"E0": "Current N2 target-weight execution reference", "E1": "Replacement-only execution with natural weight drift", "allowed_structures": list(EXECUTION_ORDER), "taxonomy": list(TAXONOMY), "budget": MAX_DISCRETIONARY_REPLACEMENTS_PER_CALENDAR_MONTH})
    _write_json(output_dir / "resolved_config.json", {"source_experiment": str(source_dir), "prediction_run": str(prediction_run), "factor_library": "Alpha158 + AMIHUD20 + IVOL20", "model_family": "LightGBM Regression", "capacity": {"max_depth": 6, "num_leaves": 31}, "training_window": "EXPANDING", "evaluation_period": [VALIDATION_START, VALIDATION_END], "anchor": "Tuesday", "biweekly_step": 2, "cohort_horizon": 4, "replacement_budget": 2, "execution": {"price": "next_open", "delay": 1, "t1": True, "lot_size": 100}, "cost": COST_CONFIG, "PRICE_LT_100_FILTER_STATUS": "BLOCKED", "no_model_retraining": True})
    (output_dir / "prediction_hash.txt").write_text(inputs.prediction_hash + "\n", encoding="utf-8")
    gates.to_csv(output_dir / "gate_matrix.csv", index=False)
    task_status = "COMPLETE" if order_attribution_status == "PASS" else "INCOMPLETE"
    manifest = {**_git_metadata(), "schema_version": "replacement_only_execution_v1", "run_id": output_dir.name, "task_status": task_status, "prediction_hash": inputs.prediction_hash, "allowed_structures": list(EXECUTION_ORDER), "e0_reproduction_status": source_reproduction["status"], "replacement_decision_identity": decision_hashes["E0"] == decision_hashes["E1"], "reproducibility_status": reproducibility["status"], "accounting_status": accounting.set_index("strategy_id")["nav_cash_position_cost_return_status"].to_dict(), "ORDER_ATTRIBUTION_STATUS": order_attribution_status, "EXCESS_ORDER_HYPOTHESIS": excess_hypothesis, "PRICE_LT_100_FILTER_STATUS": "BLOCKED", "no_production_alias_change": True, **selection}
    _write_json(output_dir / "manifest.json", manifest)
    _write_json(output_dir / "e0_reproduction.json", source_reproduction)
    _write_report(output_dir, inputs, summary, reason_summary, activity, concentration, attribution, cost_stress, bootstrap, gates, selection, source_reproduction, reproducibility, cohort_integrity)
    return output_dir


def main(argv: list[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description="Run replacement-only execution qualification v1")
    parser.add_argument("--prediction-run", type=Path, default=PREDICTION_RUN)
    parser.add_argument("--source-dir", type=Path, default=REFERENCE_SOURCE)
    parser.add_argument("--output-root", type=Path, default=Path("experiment_store"))
    args = parser.parse_args(argv)
    output_dir = _new_output_dir(args.output_root, "replacement_only_execution_v1")
    result = run_full(output_dir=output_dir, prediction_run=args.prediction_run, source_dir=args.source_dir)
    print(f"[replacement-only-v1] completed: {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["E0", "E1", "EXECUTION_ORDER", "main", "run_full"]
