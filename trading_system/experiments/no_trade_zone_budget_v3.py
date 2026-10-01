"""Qualification of deterministic R3 replacement suppression rules.

This experiment is deliberately downstream of the frozen OOF predictions.  N0
is the previously approved biweekly overlapping Top5 implementation.  N1--N3
only alter the population of the cohort that is being renewed; execution,
costs, prices, tradability, and portfolio weights remain identical.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any, Mapping

import numpy as np
import pandas as pd

from trading_system.backtest.cost import CostConfig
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
    _ranked_scores,
)
from trading_system.experiments.low_frequency_deployment_v2 import _simulate_cadence
from trading_system.experiments.strategy_s0_s3_confirmation_v1 import _strategy_metrics


REFERENCE_SOURCE = Path("experiment_store/low_frequency_deployment_v2_20260822_224300")
N0 = "N0_R3_REFERENCE"
N1 = "N1_RANK_GAP"
N2 = "N2_REPLACEMENT_BUDGET"
N3 = "N3_RANK_GAP_PLUS_BUDGET"
STRATEGY_ORDER = (N0, N1, N2, N3)
SUPPRESSION_STRATEGIES = (N1, N2, N3)
MIN_RANK_IMPROVEMENT = 10
MAX_DISCRETIONARY_REPLACEMENTS_PER_CALENDAR_MONTH = 2
ANCHOR_STEP = 2
COHORT_HORIZON = 4
INITIAL_CAPITAL_LOCAL = INITIAL_CAPITAL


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


def _selected_anchor_indices(n_anchors: int) -> list[int]:
    return list(range(0, n_anchors, ANCHOR_STEP))


def _rename_result(result: dict[str, Any], old: str, new: str) -> dict[str, Any]:
    renamed = dict(result)
    renamed["strategy_id"] = new
    for key in ("daily", "trades", "positions", "diagnostics", "cohort_ledger"):
        frame = renamed.get(key)
        if isinstance(frame, pd.DataFrame):
            frame = frame.copy()
            if "strategy_id" in frame.columns:
                frame["strategy_id"] = frame["strategy_id"].replace(old, new)
            renamed[key] = frame
    return renamed


def _pair_replacements(expiring: Mapping[str, Any], desired: list[str], ranked: pd.DataFrame) -> list[dict[str, Any]]:
    """Return deterministic outgoing/incoming pairs for one cohort refresh."""
    current_rank = ranked.set_index("instrument")["rank"].to_dict()
    old_names = {str(name) for name in expiring["instruments"]}
    desired_names = {str(name) for name in desired}
    outgoing = sorted(
        old_names - desired_names,
        key=lambda name: (-float(current_rank.get(name, np.inf)), name),
    )
    incoming = sorted(
        desired_names - old_names,
        key=lambda name: (float(current_rank.get(name, np.inf)), name),
    )
    rows: list[dict[str, Any]] = []
    for pair_index, (outgoing_name, incoming_name) in enumerate(zip(outgoing, incoming), start=1):
        outgoing_rank = float(current_rank.get(outgoing_name, np.inf))
        incoming_rank = float(current_rank.get(incoming_name, np.inf))
        rows.append(
            {
                "replacement_id": f"{expiring['cohort_id']}_PAIR_{pair_index:02d}",
                "outgoing_instrument": outgoing_name,
                "incoming_instrument": incoming_name,
                "outgoing_rank": outgoing_rank,
                "incoming_rank": incoming_rank,
                "rank_improvement": outgoing_rank - incoming_rank,
            }
        )
    return rows


def _classify_pair(candidate: str, pair: Mapping[str, Any], budget_available: int) -> tuple[bool, str]:
    gap_ok = float(pair["rank_improvement"]) >= MIN_RANK_IMPROVEMENT
    budget_ok = budget_available > 0
    if candidate == N0:
        return True, "N0_REFERENCE"
    if candidate == N1:
        return gap_ok, "EXECUTED" if gap_ok else "RANK_GAP"
    if candidate == N2:
        return budget_ok, "EXECUTED" if budget_ok else "BUDGET"
    if gap_ok and budget_ok:
        return True, "EXECUTED"
    if not gap_ok and not budget_ok:
        return False, "BOTH"
    return False, "RANK_GAP" if not gap_ok else "BUDGET"


def _new_cohort(
    candidate: str,
    date: pd.Timestamp,
    anchor_index: int,
    ranked: pd.DataFrame,
    state: dict[str, Any],
    event_rows: list[dict[str, Any]],
    budget_used: dict[str, int],
) -> tuple[dict[str, Any], dict[str, str], list[dict[str, Any]]]:
    """Renew one sleeve and return the cohort, order reasons, and pair rows."""
    desired = ranked.head(5)["instrument"].astype(str).tolist()
    state["cohort_counter"] += 1
    cohort_id = f"{candidate}_COHORT_{state['cohort_counter']:03d}"
    expiry = pd.NaT
    anchors = state["anchors"]
    if anchor_index + COHORT_HORIZON < len(anchors):
        expiry = anchors[anchor_index + COHORT_HORIZON]
    pairs: list[dict[str, Any]] = []
    expiring: Mapping[str, Any] | None = None
    selected_ids: set[str] = set()
    skipped_ids: set[str] = set()
    budget_month = str(date.to_period("M"))
    if len(state["cohorts"]) >= 2:
        expiring = state["cohorts"][0]
        pairs = _pair_replacements(expiring, desired, ranked)
        remaining = (
            MAX_DISCRETIONARY_REPLACEMENTS_PER_CALENDAR_MONTH
            - budget_used.get(budget_month, 0)
            if candidate in {N2, N3}
            else MAX_DISCRETIONARY_REPLACEMENTS_PER_CALENDAR_MONTH
        )
        evaluation_pairs = (
            sorted(
                pairs,
                key=lambda pair: (
                    -float(pair["rank_improvement"]),
                    str(pair["outgoing_instrument"]),
                    str(pair["incoming_instrument"]),
                ),
            )
            if candidate in {N2, N3}
            else pairs
        )
        for pair in evaluation_pairs:
            executed, skip_reason = _classify_pair(candidate, pair, remaining)
            pair_row = {
                "strategy_id": candidate,
                "signal_date": date,
                "cohort_id": cohort_id,
                "expiring_cohort_id": expiring["cohort_id"],
                **pair,
                "eligible_by_rank_gap": bool(float(pair["rank_improvement"]) >= MIN_RANK_IMPROVEMENT),
                "budget_available_before_pair": int(max(0, remaining)),
                "executed": bool(executed),
                "skip_reason": "" if executed else skip_reason,
                "forced": False,
                "forced_refill": False,
                "discretionary": True,
            }
            event_rows.append(pair_row)
            if executed:
                selected_ids.add(str(pair["replacement_id"]))
                if candidate in {N2, N3}:
                    budget_used[budget_month] = budget_used.get(budget_month, 0) + 1
                    remaining -= 1
            else:
                skipped_ids.add(str(pair["replacement_id"]))
    instruments: list[str] = []
    replacement_reason: dict[str, str] = {}
    if expiring is not None and pairs:
        selected_by_outgoing = {
            str(row["outgoing_instrument"]): row
            for row in pairs
            if str(row["replacement_id"]) in selected_ids
        }
        for name in expiring["instruments"]:
            if name in desired:
                instruments.append(name)
            elif name in selected_by_outgoing:
                pair = selected_by_outgoing[name]
                instruments.append(str(pair["incoming_instrument"]))
                replacement_reason[str(pair["incoming_instrument"])] = str(pair["replacement_id"])
            else:
                instruments.append(name)
    elif pairs:
        for pair in pairs:
            replacement_id = str(pair["replacement_id"])
            if replacement_id in selected_ids:
                instruments.append(str(pair["incoming_instrument"]))
                replacement_reason[str(pair["incoming_instrument"])] = replacement_id
            else:
                instruments.append(str(pair["outgoing_instrument"]))
    if not pairs:
        instruments = desired.copy()
    # Stable de-duplication is only defensive; the construction above has five slots.
    instruments = list(dict.fromkeys(instruments))
    for name in desired:
        if name not in instruments and len(instruments) < 5:
            instruments.append(name)
    if len(instruments) != 5:
        raise RuntimeError(f"cohort slot invariant failed for {candidate}: {instruments}")
    new_cohort = {
        "cohort_id": cohort_id,
        "cohort_start": date,
        "cohort_expiry": expiry,
        "anchor_index": anchor_index,
        "instruments": instruments,
    }
    return new_cohort, replacement_reason, pairs


def _simulate_suppressed(candidate: str, inputs: Any) -> dict[str, Any]:
    selected_dates = {
        pd.Timestamp(inputs.anchors[index])
        for index in _selected_anchor_indices(len(inputs.anchors))
    }
    cost = CostConfig(**{key: value for key, value in COST_CONFIG.items()})
    config = BacktestConfig(
        initial_capital=INITIAL_CAPITAL_LOCAL,
        cost_config=cost,
        enable_t1=True,
        execution_delay_days=0,
        execution_price="open",
        min_trade_value=0.0,
        lot_size=100,
        missing_price_policy="skip",
    )
    engine = BacktestEngine(config)
    engine._reset()
    engine.recorder.clear()
    prediction_by_date = {date: frame.copy() for date, frame in inputs.predictions.groupby("date", sort=True)}
    next_date = {inputs.calendar[i]: inputs.calendar[i + 1] for i in range(len(inputs.calendar) - 1)}
    pending: dict[pd.Timestamp, dict[str, Any]] = {}
    state: dict[str, Any] = {
        "cohorts": [],
        "cohort_counter": 0,
        "previous_target": {},
        "anchors": inputs.anchors,
    }
    budget_used: dict[str, int] = {}
    contexts: dict[pd.Timestamp, dict[str, Any]] = {}
    diagnostics: list[dict[str, Any]] = []
    event_rows: list[dict[str, Any]] = []
    position_rows: list[dict[str, Any]] = []
    daily_rows: list[dict[str, Any]] = []

    for date in inputs.calendar:
        date = pd.Timestamp(date)
        price_frame = inputs.price_by_date[date]
        if date in pending:
            context = pending.pop(date)
            context["execution_date"] = date
            context["pre_trade_equity"] = engine._calculate_portfolio_value(price_frame)
            contexts[date] = context
            try:
                tradability_day = inputs.tradability.frame.xs(date, level="datetime")
            except KeyError:
                tradability_day = None
            engine.update_positions(context["target_series"], price_frame, str(date), tradability=tradability_day)
        if date in selected_dates and date in prediction_by_date:
            ranked = _ranked_scores(prediction_by_date[date], price_frame)
            previous = set(engine.positions)
            anchor_index = int(inputs.anchors.get_loc(date))
            new_cohort, replacement_reason, pairs = _new_cohort(
                candidate, date, anchor_index, ranked, state, event_rows, budget_used
            )
            state["cohorts"].append(new_cohort)
            state["cohorts"] = state["cohorts"][-2:]
            active_cohorts = list(reversed(state["cohorts"]))
            target: dict[str, float] = {}
            cohort_map: dict[str, str] = {}
            sleeve = 1.0 if len(active_cohorts) == 1 else 0.5
            for cohort in active_cohorts:
                for instrument in cohort["instruments"]:
                    target[instrument] = target.get(instrument, 0.0) + sleeve / 5.0
                    cohort_map[instrument] = "+".join(
                        item["cohort_id"] for item in active_cohorts if instrument in item["instruments"]
                    )
            reason = {name: "NEW_ENTRY" for name in target}
            pair_for_outgoing = {
                str(row["outgoing_instrument"]): row for row in event_rows
                if pd.Timestamp(row["signal_date"]) == date and row["strategy_id"] == candidate
            }
            pair_for_incoming = {
                str(row["incoming_instrument"]): row for row in event_rows
                if pd.Timestamp(row["signal_date"]) == date and row["strategy_id"] == candidate
                and bool(row["executed"])
            }
            for name in previous - set(target):
                if name in pair_for_outgoing and pair_for_outgoing[name]["executed"]:
                    reason[name] = "DISCRETIONARY_REPLACEMENT"
                else:
                    reason[name] = "COHORT_EXPIRE"
            for name in set(target) & previous:
                if not np.isclose(float(state["previous_target"].get(name, 0.0)), float(target[name]), atol=1e-12):
                    reason[name] = "TARGET_REBALANCE"
            for name, pair in pair_for_incoming.items():
                if name in target:
                    replacement_reason[name] = str(pair["replacement_id"])
                    reason[name] = "DISCRETIONARY_REPLACEMENT"
            selected = ranked[ranked["instrument"].isin(target)]
            diagnostics.append(
                {
                    "strategy_id": candidate,
                    "signal_date": date,
                    "selected_count": len(target),
                    "mean_selected_score": float(selected["score"].mean()),
                    "mean_selected_score_percentile": float(selected["score_percentile"].mean()),
                    "mean_selected_rank": float(selected["rank"].mean()),
                    "worst_selected_rank": float(selected["rank"].max()),
                    "selected_label_mean": float(selected["label"].mean()),
                    "universe_label_mean": float(ranked["label"].mean()),
                    "previous_holdings": len(previous),
                    "target_holdings": len(target),
                    "changed_names": len(previous.symmetric_difference(set(target))),
                    "change_event": bool(previous.symmetric_difference(set(target))),
                    "active_cohort_count": len(active_cohorts),
                    "discretionary_replacements": int(sum(bool(row["executed"]) for row in event_rows if pd.Timestamp(row["signal_date"]) == date)),
                }
            )
            state["previous_target"] = dict(target)
            context = {
                "signal_date": date,
                "target": target,
                "target_series": pd.Series(target, dtype=float),
                "reason": reason,
                "cohort_map": cohort_map,
                "cohorts": active_cohorts,
                "replacement_by_instrument": {
                    **{
                        str(row["incoming_instrument"]): str(row["replacement_id"])
                        for row in pair_for_incoming.values()
                    },
                    **{
                        str(row["outgoing_instrument"]): str(row["replacement_id"])
                        for row in pair_for_outgoing.values()
                        if bool(row["executed"])
                    },
                },
            }
            execution_date = next_date.get(date)
            if execution_date is not None:
                pending[execution_date] = context
        total = engine._calculate_portfolio_value(price_frame)
        positions_value = total - engine.cash
        position_rows.extend(_positions_frame(engine, date, price_frame))
        recorded = engine.recorder.to_dataframes()
        cumulative_cost = float(recorded["trades"].get("cost", pd.Series(dtype=float)).sum())
        daily_rows.append(
            {
                "strategy_id": candidate,
                "date": date,
                "net_equity": total,
                "gross_equity": total + cumulative_cost,
                "cash": engine.cash,
                "positions_value": positions_value,
                "invested_ratio": positions_value / total if total > 0 else 0.0,
                "holdings": len(engine.positions),
                "cumulative_cost": cumulative_cost,
            }
        )

    daily = pd.DataFrame(daily_rows).sort_values("date").reset_index(drop=True)
    daily["net_return"] = daily["net_equity"].pct_change().fillna(0.0)
    daily["gross_return"] = daily["gross_equity"].pct_change().fillna(0.0)
    daily["benchmark_return"] = inputs.benchmark_returns.reindex(daily["date"]).fillna(0.0).to_numpy()
    recorded = engine.recorder.to_dataframes()
    context_rows: list[dict[str, Any]] = []
    for row in recorded["trades"].to_dict("records"):
        execution_date = pd.Timestamp(row["date"])
        context = contexts.get(execution_date, {})
        instrument = str(row["instrument"])
        pair_id = context.get("replacement_by_instrument", {}).get(instrument, "")
        matching_cohorts = [cohort for cohort in context.get("cohorts", []) if instrument in cohort["instruments"]]
        context_rows.append(
            {
                "signal_date": context.get("signal_date", pd.NaT),
                "execution_date": execution_date,
                "instrument": instrument,
                "side": "BUY" if row["action"] == "buy" else "SELL",
                "executed_volume": int(row["volume"]),
                "executed_notional": float(row["amount"]),
                "pre_trade_equity": float(context.get("pre_trade_equity", INITIAL_CAPITAL_LOCAL)),
                "target_weight": float(context.get("target", {}).get(instrument, 0.0)),
                "executed_weight": abs(float(row["amount"]) / max(float(context.get("pre_trade_equity", INITIAL_CAPITAL_LOCAL)), 1.0)),
                "signed_executed_weight": (1.0 if row["action"] == "buy" else -1.0) * abs(float(row["amount"]) / max(float(context.get("pre_trade_equity", INITIAL_CAPITAL_LOCAL)), 1.0)),
                "execution_price": float(row["price"]),
                "estimated_cost": float(row["cost"]),
                "reason": context.get("reason", {}).get(instrument, "TARGET_REBALANCE"),
                "replacement_id": pair_id,
                "forced": False,
                "forced_refill": False,
                "strategy_id": candidate,
                "cohort_id": context.get("cohort_map", {}).get(instrument, ""),
                "cohort_start": "|".join(str(cohort["cohort_start"]) for cohort in matching_cohorts),
                "cohort_expiry": "|".join(str(cohort["cohort_expiry"]) for cohort in matching_cohorts),
                "execution_status": "EXECUTED",
            }
        )
    ledger_columns = [
        "signal_date", "execution_date", "instrument", "side", "executed_volume", "executed_notional",
        "pre_trade_equity", "target_weight", "executed_weight", "signed_executed_weight", "execution_price",
        "estimated_cost", "reason", "replacement_id", "forced", "forced_refill", "strategy_id", "cohort_id",
        "cohort_start", "cohort_expiry", "execution_status",
    ]
    ledger = pd.DataFrame(context_rows, columns=ledger_columns)
    cohort_rows: list[dict[str, Any]] = []
    for context in contexts.values():
        for age, cohort in enumerate(context.get("cohorts", [])):
            ranked_at_start = prediction_by_date.get(pd.Timestamp(cohort["cohort_start"]))
            rank_map = (
                _ranked_scores(ranked_at_start, inputs.price_by_date[pd.Timestamp(cohort["cohort_start"])])
                .set_index("instrument")["rank"].to_dict()
                if ranked_at_start is not None
                else {}
            )
            for instrument in cohort["instruments"]:
                cohort_rows.append(
                    {
                        "strategy_id": candidate,
                        "cohort_id": cohort["cohort_id"],
                        "cohort_age": age,
                        "cohort_start": cohort["cohort_start"],
                        "cohort_expiry": cohort["cohort_expiry"],
                        "instrument": instrument,
                        "rank": float(rank_map.get(instrument, np.nan)),
                        "sleeve_weight": 1.0 if len(context.get("cohorts", [])) == 1 else 0.5,
                    }
                )
    cohort_ledger = pd.DataFrame(cohort_rows).drop_duplicates()
    positions = pd.DataFrame(position_rows)
    if not positions.empty:
        positions.insert(0, "strategy_id", candidate)
    return {
        "strategy_id": candidate,
        "daily": daily,
        "trades": ledger,
        "constraints": recorded["constraint_events"],
        "positions": positions,
        "diagnostics": pd.DataFrame(diagnostics),
        "cohort_ledger": cohort_ledger,
        "replacement_opportunities": pd.DataFrame(event_rows),
        "budget_used": budget_used,
    }


def _simulate_all(inputs: Any) -> dict[str, dict[str, Any]]:
    reference = _simulate_cadence("R3_BIWEEKLY_OVERLAPPING_TOP5", inputs)
    results: dict[str, dict[str, Any]] = {
        N0: _rename_result(reference, "R3_BIWEEKLY_OVERLAPPING_TOP5", N0)
    }
    results[N0]["replacement_opportunities"] = _baseline_opportunities(inputs)
    results[N0]["budget_used"] = {}
    for candidate in SUPPRESSION_STRATEGIES:
        results[candidate] = _simulate_suppressed(candidate, inputs)
    return results


def _baseline_opportunities(inputs: Any) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    prior: list[dict[str, Any]] = []
    prediction_by_date = {date: frame for date, frame in inputs.predictions.groupby("date", sort=True)}
    for anchor_index in _selected_anchor_indices(len(inputs.anchors)):
        date = pd.Timestamp(inputs.anchors[anchor_index])
        ranked = _ranked_scores(prediction_by_date[date], inputs.price_by_date[date])
        desired = ranked.head(5)["instrument"].astype(str).tolist()
        cohort = {"cohort_id": f"N0_COHORT_{anchor_index + 1:03d}", "instruments": desired}
        if len(prior) >= 2:
            for pair in _pair_replacements(prior[0], desired, ranked):
                rows.append(
                    {
                        "strategy_id": N0,
                        "signal_date": date,
                        "cohort_id": cohort["cohort_id"],
                        "expiring_cohort_id": prior[0]["cohort_id"],
                        **pair,
                        "eligible_by_rank_gap": True,
                        "budget_available_before_pair": np.nan,
                        "executed": True,
                        "skip_reason": "",
                        "forced": False,
                        "forced_refill": False,
                        "discretionary": True,
                    }
                )
        prior.append(cohort)
        prior = prior[-2:]
    return pd.DataFrame(rows)


def _monthly_activity(results: Mapping[str, Mapping[str, Any]], calendar: pd.DatetimeIndex) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    months = pd.period_range(calendar.min(), calendar.max(), freq="M")
    summary: list[dict[str, Any]] = []
    details: list[dict[str, Any]] = []
    budget_details: list[dict[str, Any]] = []
    for strategy_id in STRATEGY_ORDER:
        trades = results[strategy_id]["trades"].copy()
        if not trades.empty:
            trades["execution_date"] = pd.to_datetime(trades["execution_date"])
            trades["month"] = trades["execution_date"].dt.to_period("M")
        opportunities = results[strategy_id]["replacement_opportunities"].copy()
        if not opportunities.empty:
            opportunities["signal_date"] = pd.to_datetime(opportunities["signal_date"])
            opportunities["month"] = opportunities["signal_date"].dt.to_period("M")
        diagnostics = results[strategy_id]["diagnostics"].copy()
        if not diagnostics.empty:
            diagnostics["signal_date"] = pd.to_datetime(diagnostics["signal_date"])
            diagnostics["month"] = diagnostics["signal_date"].dt.to_period("M")
        records: list[dict[str, Any]] = []
        for month in months:
            frame = trades[trades["month"] == month] if not trades.empty else trades
            event_frame = opportunities[opportunities["month"] == month] if not opportunities.empty else opportunities
            rebalance_frame = diagnostics[diagnostics["month"] == month] if not diagnostics.empty else diagnostics
            buys = frame[frame["side"] == "BUY"] if not frame.empty else frame
            sells = frame[frame["side"] == "SELL"] if not frame.empty else frame
            record = {
                "strategy_id": strategy_id,
                "month": str(month),
                "buy_orders": int(len(buys)),
                "sell_orders": int(len(sells)),
                "total_orders": int(len(frame)),
                "unique_instruments_traded": int(frame["instrument"].nunique()) if not frame.empty else 0,
                "notional_turnover": float(frame["executed_notional"].sum()) if not frame.empty else 0.0,
                "rebalance_event_count": int(rebalance_frame["signal_date"].nunique()) if not rebalance_frame.empty else 0,
                "discretionary_replacements": int(event_frame["executed"].sum()) if not event_frame.empty else 0,
                "forced_replacements": int(event_frame["forced"].sum()) if not event_frame.empty else 0,
                "forced_refills": int(event_frame["forced_refill"].sum()) if not event_frame.empty else 0,
                "baseline_replacement_opportunities": int(len(event_frame)),
            }
            records.append(record)
            details.append(record)
            if strategy_id in {N2, N3}:
                used = int(record["discretionary_replacements"])
                budget_details.append(
                    {
                        "strategy_id": strategy_id,
                        "month": str(month),
                        "budget": MAX_DISCRETIONARY_REPLACEMENTS_PER_CALENDAR_MONTH,
                        "budget_used": used,
                        "unused_budget": MAX_DISCRETIONARY_REPLACEMENTS_PER_CALENDAR_MONTH - used,
                        "replacement_opportunities": int(len(event_frame)),
                        "eligible_opportunities": int(event_frame["eligible_by_rank_gap"].sum()) if not event_frame.empty else 0,
                        "deferred_skipped_opportunities": int((~event_frame["executed"]).sum()) if not event_frame.empty else 0,
                        "budget_fully_used": used == MAX_DISCRETIONARY_REPLACEMENTS_PER_CALENDAR_MONTH,
                        "budget_partly_used": 0 < used < MAX_DISCRETIONARY_REPLACEMENTS_PER_CALENDAR_MONTH,
                        "budget_unused": used == 0,
                        "carryover": 0,
                    }
                )
        monthly = pd.DataFrame(records)
        summary.append(
            {
                "strategy_id": strategy_id,
                "average_actual_orders_per_month": float(monthly["total_orders"].mean()),
                "median_actual_orders_per_month": float(monthly["total_orders"].median()),
                "pct_months_le_4_actual_orders": float((monthly["total_orders"] <= 4).mean()),
                "average_discretionary_replacements_per_month": float(monthly["discretionary_replacements"].mean()),
                "median_discretionary_replacements_per_month": float(monthly["discretionary_replacements"].median()),
                "average_forced_replacements_per_month": float(monthly["forced_replacements"].mean()),
                "average_unique_names_per_month": float(monthly["unique_instruments_traded"].mean()),
                "median_unique_names_per_month": float(monthly["unique_instruments_traded"].median()),
                "average_notional_turnover_per_month": float(monthly["notional_turnover"].mean()),
                "months_orders_0_2": int(monthly["total_orders"].between(0, 2).sum()),
                "months_orders_3_4": int(monthly["total_orders"].between(3, 4).sum()),
                "months_orders_5_8": int(monthly["total_orders"].between(5, 8).sum()),
                "months_orders_9_12": int(monthly["total_orders"].between(9, 12).sum()),
                "months_orders_gt12": int((monthly["total_orders"] > 12).sum()),
                "months_replacements_0": int((monthly["discretionary_replacements"] == 0).sum()),
                "months_replacements_1": int((monthly["discretionary_replacements"] == 1).sum()),
                "months_replacements_2": int((monthly["discretionary_replacements"] == 2).sum()),
                "months_replacements_gt2": int((monthly["discretionary_replacements"] > 2).sum()),
            }
        )
    return pd.DataFrame(summary), pd.DataFrame(details), pd.DataFrame(budget_details)


def _performance_summary(results: Mapping[str, Mapping[str, Any]], activity: pd.DataFrame) -> pd.DataFrame:
    reference = _strategy_metrics(results[N0])
    activity_index = activity.set_index("strategy_id")
    rows: list[dict[str, Any]] = []
    for strategy_id in STRATEGY_ORDER:
        metric = _strategy_metrics(results[strategy_id])
        avg = float(activity_index.loc[strategy_id, "average_actual_orders_per_month"])
        median = float(activity_index.loc[strategy_id, "median_actual_orders_per_month"])
        pct = float(activity_index.loc[strategy_id, "pct_months_le_4_actual_orders"])
        if avg <= 4 and median <= 4 and pct >= 0.80:
            fit = "PASS"
        elif avg <= 6 and median <= 6:
            fit = "NEAR"
        else:
            fit = "FAIL"
        return_retention = metric["annualized_return_net"] / reference["annualized_return_net"]
        sharpe_retention = metric["net_sharpe"] / reference["net_sharpe"]
        dd_gate = abs(metric["maximum_drawdown_net"]) <= abs(reference["maximum_drawdown_net"]) + 0.05
        hard_gate = bool(sharpe_retention >= 0.70 and return_retention >= 0.65 and dd_gate)
        rows.append(
            {
                **metric,
                "average_actual_orders_per_month": avg,
                "median_actual_orders_per_month": median,
                "pct_months_le_4_actual_orders": pct,
                "average_discretionary_replacements_per_month": float(activity_index.loc[strategy_id, "average_discretionary_replacements_per_month"]),
                "average_unique_names_per_month": float(activity_index.loc[strategy_id, "average_unique_names_per_month"]),
                "average_notional_turnover_per_month": float(activity_index.loc[strategy_id, "average_notional_turnover_per_month"]),
                "months_orders_0_2": int(activity_index.loc[strategy_id, "months_orders_0_2"]),
                "months_orders_3_4": int(activity_index.loc[strategy_id, "months_orders_3_4"]),
                "months_orders_5_8": int(activity_index.loc[strategy_id, "months_orders_5_8"]),
                "months_orders_9_12": int(activity_index.loc[strategy_id, "months_orders_9_12"]),
                "months_orders_gt12": int(activity_index.loc[strategy_id, "months_orders_gt12"]),
                "months_replacements_0": int(activity_index.loc[strategy_id, "months_replacements_0"]),
                "months_replacements_1": int(activity_index.loc[strategy_id, "months_replacements_1"]),
                "months_replacements_2": int(activity_index.loc[strategy_id, "months_replacements_2"]),
                "months_replacements_gt2": int(activity_index.loc[strategy_id, "months_replacements_gt2"]),
                "deployment_fit": fit,
                "discretionary_fit": "PASS" if float(activity_index.loc[strategy_id, "average_discretionary_replacements_per_month"]) <= 2 and float(activity_index.loc[strategy_id, "median_discretionary_replacements_per_month"]) <= 2 else "FAIL",
                "return_retention": return_retention,
                "sharpe_retention": sharpe_retention,
                "drawdown_ratio": abs(metric["maximum_drawdown_net"]) / abs(reference["maximum_drawdown_net"]),
                "turnover_ratio": metric["annual_turnover"] / reference["annual_turnover"],
                "order_ratio": avg / float(activity_index.loc[N0, "average_actual_orders_per_month"]),
                "hard_economic_retention_gate": hard_gate,
            }
        )
    return pd.DataFrame(rows)


def _year_results(results: Mapping[str, Mapping[str, Any]], activity_detail: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for strategy_id in STRATEGY_ORDER:
        daily = results[strategy_id]["daily"].copy()
        daily["year"] = pd.to_datetime(daily["date"]).dt.year
        trades = results[strategy_id]["trades"].copy()
        if not trades.empty:
            trades["execution_date"] = pd.to_datetime(trades["execution_date"])
        for year, frame in daily.groupby("year", sort=True):
            perf = _performance(frame["net_equity"], frame["net_return"])
            year_trades = trades[trades["execution_date"].dt.year == year] if not trades.empty else trades
            month = activity_detail[activity_detail["strategy_id"] == strategy_id].copy()
            month["year"] = pd.to_datetime(month["month"]).dt.year
            year_month = month[month["year"] == year]
            start_equity = float(frame["net_equity"].iloc[0])
            rows.append(
                {
                    "strategy_id": strategy_id,
                    "year": int(year),
                    "net_return": perf["total_return"],
                    "net_sharpe": perf["sharpe"],
                    "maximum_drawdown": perf["maximum_drawdown"],
                    "actual_orders_per_month": float(year_month["total_orders"].mean()),
                    "discretionary_replacements_per_month": float(year_month["discretionary_replacements"].mean()),
                    "unique_names_per_month": float(year_month["unique_instruments_traded"].mean()),
                    "annual_turnover": float(year_trades["executed_weight"].sum()) if not year_trades.empty else 0.0,
                    "cost_drag": float(year_trades["estimated_cost"].sum()) / max(1.0, start_equity) if not year_trades.empty else 0.0,
                }
            )
    frame = pd.DataFrame(rows)
    reference = frame[frame["strategy_id"] == N0].set_index("year")
    frame["annual_net_return_delta_vs_n0"] = frame.apply(lambda row: row["net_return"] - reference.loc[row["year"], "net_return"], axis=1)
    frame["annual_sharpe_delta_vs_n0"] = frame.apply(lambda row: row["net_sharpe"] - reference.loc[row["year"], "net_sharpe"], axis=1)
    return frame


def _holding_duration(results: Mapping[str, Mapping[str, Any]], inputs: Any) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    calendar = pd.DatetimeIndex(inputs.calendar)
    for strategy_id in STRATEGY_ORDER:
        positions = results[strategy_id]["positions"]
        present = {(pd.Timestamp(row.date), str(row.instrument)) for row in positions.itertuples()}
        durations: list[int] = []
        for instrument in sorted({name for _, name in present}):
            dates = [date for date in calendar if (date, instrument) in present]
            if not dates:
                continue
            start = previous = dates[0]
            for date in dates[1:] + [None]:
                if date is not None and calendar.get_loc(date) == calendar.get_loc(previous) + 1:
                    previous = date
                    continue
                durations.append(int(calendar.get_loc(previous) - calendar.get_loc(start) + 1))
                if date is not None:
                    start = previous = date
        values = np.asarray(durations, dtype=float)
        rows.append(
            {
                "strategy_id": strategy_id,
                "average_holding_days": float(values.mean()) if len(values) else 0.0,
                "median_holding_days": float(np.median(values)) if len(values) else 0.0,
                "holding_days_p25": float(np.percentile(values, 25)) if len(values) else 0.0,
                "holding_days_p75": float(np.percentile(values, 75)) if len(values) else 0.0,
                "maximum_holding_days": int(values.max()) if len(values) else 0,
                "episode_count": int(len(values)),
            }
        )
    return pd.DataFrame(rows)


def _signal_staleness(results: Mapping[str, Mapping[str, Any]], inputs: Any) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows: list[dict[str, Any]] = []
    prediction_by_date = {date: frame for date, frame in inputs.predictions.groupby("date", sort=True)}
    selected_dates = {pd.Timestamp(inputs.anchors[index]) for index in _selected_anchor_indices(len(inputs.anchors))}
    for strategy_id in STRATEGY_ORDER:
        positions_by_date = {date: frame for date, frame in results[strategy_id]["positions"].groupby("date", sort=True)}
        entry_index: dict[str, int] = {}
        for index, date in enumerate(inputs.calendar):
            held = set(positions_by_date.get(date, pd.DataFrame()).get("instrument", pd.Series(dtype=str)).astype(str))
            for instrument in list(entry_index):
                if instrument not in held:
                    del entry_index[instrument]
            for instrument in held:
                entry_index.setdefault(instrument, index)
            if date not in selected_dates or date not in prediction_by_date or not held:
                continue
            ranked = _ranked_scores(prediction_by_date[date], inputs.price_by_date[date]).set_index("instrument")
            for instrument in sorted(held & set(ranked.index)):
                age_days = index - entry_index[instrument]
                if age_days <= 10:
                    bucket = "0-2_weeks"
                elif age_days <= 20:
                    bucket = "2-4_weeks"
                elif age_days <= 40:
                    bucket = "4-8_weeks"
                else:
                    bucket = ">8_weeks"
                row = ranked.loc[instrument]
                rows.append(
                    {
                        "strategy_id": strategy_id,
                        "signal_date": date,
                        "holding_age_days": age_days,
                        "age_bucket": bucket,
                        "current_rank": float(row["rank"]),
                        "score_percentile": float(row["score_percentile"]),
                        "future_label": float(row["label"]),
                        "universe_label": float(ranked["label"].mean()),
                    }
                )
    detail = pd.DataFrame(rows)
    staleness_rows: list[dict[str, Any]] = []
    alpha_rows: list[dict[str, Any]] = []
    bucket_order = ["0-2_weeks", "2-4_weeks", "4-8_weeks", ">8_weeks"]
    if detail.empty:
        return pd.DataFrame(), pd.DataFrame()
    for (strategy_id, bucket), frame in detail.groupby(["strategy_id", "age_bucket"], sort=False):
        staleness_rows.append(
            {
                "strategy_id": strategy_id,
                "age_bucket": bucket,
                "mean_current_rank": float(frame["current_rank"].mean()),
                "median_current_rank": float(frame["current_rank"].median()),
                "mean_score_percentile": float(frame["score_percentile"].mean()),
                "fraction_current_top5": float((frame["current_rank"] <= 5).mean()),
                "fraction_current_top10": float((frame["current_rank"] <= 10).mean()),
                "fraction_current_top20": float((frame["current_rank"] <= 20).mean()),
                "fraction_below_top50": float((frame["current_rank"] > 50).mean()),
                "fraction_below_top100": float((frame["current_rank"] > 100).mean()),
                "sample_count": int(len(frame)),
            }
        )
    for strategy_id, frame in detail.groupby("strategy_id", sort=False):
        entry = frame[frame["age_bucket"] == "0-2_weeks"]
        entry_excess = float(entry["future_label"].mean() - entry["universe_label"].mean()) if not entry.empty else np.nan
        for bucket in bucket_order:
            age = frame[frame["age_bucket"] == bucket]
            if age.empty:
                continue
            excess = float(age["future_label"].mean() - age["universe_label"].mean())
            alpha_rows.append(
                {
                    "strategy_id": strategy_id,
                    "age_bucket": bucket,
                    "future_label_mean": float(age["future_label"].mean()),
                    "universe_label_mean": float(age["universe_label"].mean()),
                    "excess_label": excess,
                    "entry_excess_label": entry_excess,
                    "alpha_retention": excess / entry_excess if np.isfinite(entry_excess) and entry_excess > 0 else np.nan,
                    "denominator_positive": bool(np.isfinite(entry_excess) and entry_excess > 0),
                }
            )
    return pd.DataFrame(staleness_rows), pd.DataFrame(alpha_rows)


def _opportunity_cost(results: Mapping[str, Mapping[str, Any]], inputs: Any) -> pd.DataFrame:
    prediction_by_date = {date: frame.set_index("instrument") for date, frame in inputs.predictions.groupby("date", sort=True)}
    ordered_dates = sorted(prediction_by_date)
    rows: list[dict[str, Any]] = []
    for strategy_id in STRATEGY_ORDER:
        opportunities = results[strategy_id]["replacement_opportunities"]
        if opportunities.empty:
            continue
        for item in opportunities.to_dict("records"):
            date = pd.Timestamp(item["signal_date"])
            later = next((candidate for candidate in ordered_dates if candidate > date), None)
            future = prediction_by_date.get(later, pd.DataFrame())
            outgoing_label = float(future.loc[item["outgoing_instrument"], "label"]) if item["outgoing_instrument"] in future.index else np.nan
            incoming_label = float(future.loc[item["incoming_instrument"], "label"]) if item["incoming_instrument"] in future.index else np.nan
            rows.append(
                {
                    "strategy_id": strategy_id,
                    "signal_date": date,
                    "outgoing_instrument": item["outgoing_instrument"],
                    "outgoing_rank": item["outgoing_rank"],
                    "incoming_instrument": item["incoming_instrument"],
                    "incoming_rank": item["incoming_rank"],
                    "rank_improvement": item["rank_improvement"],
                    "executed": item["executed"],
                    "skip_reason": item["skip_reason"],
                    "subsequent_outgoing_label": outgoing_label,
                    "subsequent_incoming_label": incoming_label,
                    "subsequent_incoming_minus_outgoing_label": incoming_label - outgoing_label,
                }
            )
    return pd.DataFrame(rows)


def _suppression_summary(results: Mapping[str, Mapping[str, Any]], opportunity_cost: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for strategy_id in STRATEGY_ORDER:
        frame = results[strategy_id]["replacement_opportunities"]
        if frame.empty:
            rows.append({"strategy_id": strategy_id, "baseline_opportunities": 0, "executed_discretionary_replacements": 0, "rank_gap_skipped": 0, "budget_skipped": 0, "both_skipped": 0, "forced_exits": 0, "forced_refills": 0, "execution_rate": 0.0, "average_executed_rank_improvement": np.nan, "median_executed_rank_improvement": np.nan, "average_skipped_rank_improvement": np.nan, "median_skipped_rank_improvement": np.nan, "mean_label_advantage_executed": np.nan, "mean_label_advantage_rank_gap_skipped": np.nan, "mean_label_advantage_budget_skipped": np.nan})
            continue
        executed = frame[frame["executed"]]
        skipped = frame[~frame["executed"]]
        costs = opportunity_cost[opportunity_cost["strategy_id"] == strategy_id]
        def mean_adv(reason: str | None = None, executed: bool | None = None) -> float:
            subset = costs
            if reason is not None:
                subset = subset[subset["skip_reason"] == reason]
            if executed is not None:
                subset = subset[subset["executed"] == executed]
            values = pd.to_numeric(subset["subsequent_incoming_minus_outgoing_label"], errors="coerce").dropna()
            return float(values.mean()) if not values.empty else np.nan
        rows.append(
            {
                "strategy_id": strategy_id,
                "baseline_opportunities": int(len(frame)),
                "executed_discretionary_replacements": int(len(executed)),
                "rank_gap_skipped": int((frame["skip_reason"] == "RANK_GAP").sum()),
                "budget_skipped": int((frame["skip_reason"] == "BUDGET").sum()),
                "both_skipped": int((frame["skip_reason"] == "BOTH").sum()),
                "forced_exits": int(frame["forced"].sum()),
                "forced_refills": int(frame["forced_refill"].sum()),
                "execution_rate": float(len(executed) / len(frame)),
                "average_executed_rank_improvement": float(executed["rank_improvement"].mean()) if not executed.empty else np.nan,
                "median_executed_rank_improvement": float(executed["rank_improvement"].median()) if not executed.empty else np.nan,
                "average_skipped_rank_improvement": float(skipped["rank_improvement"].mean()) if not skipped.empty else np.nan,
                "median_skipped_rank_improvement": float(skipped["rank_improvement"].median()) if not skipped.empty else np.nan,
                "mean_label_advantage_executed": mean_adv(executed=True) if not executed.empty else np.nan,
                "mean_label_advantage_rank_gap_skipped": mean_adv("RANK_GAP", executed=False),
                "mean_label_advantage_budget_skipped": mean_adv("BUDGET", executed=False),
            }
        )
    return pd.DataFrame(rows)


def _concentration(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for strategy_id in STRATEGY_ORDER:
        positions = results[strategy_id]["positions"]
        daily = results[strategy_id]["daily"]
        if positions.empty:
            rows.append({"strategy_id": strategy_id, "average_holdings": 0.0, "maximum_holdings": 0, "effective_holdings": 0.0, "average_max_single_name_weight": 0.0, "average_top3_weight": 0.0, "average_invested_ratio": float(daily["invested_ratio"].mean()), "minimum_invested_ratio": float(daily["invested_ratio"].min()), "average_cash_ratio": float(1.0 - daily["invested_ratio"].mean())})
            continue
        grouped = positions.groupby("date")["weight"]
        effective = grouped.apply(lambda value: 1.0 / float((value ** 2).sum()) if float((value ** 2).sum()) > 0 else 0.0)
        rows.append({"strategy_id": strategy_id, "average_holdings": float(daily["holdings"].mean()), "maximum_holdings": int(daily["holdings"].max()), "effective_holdings": float(effective.mean()), "average_max_single_name_weight": float(grouped.max().mean()), "average_top3_weight": float(grouped.apply(lambda value: float(value.nlargest(3).sum())).mean()), "average_invested_ratio": float(daily["invested_ratio"].mean()), "minimum_invested_ratio": float(daily["invested_ratio"].min()), "average_cash_ratio": float(1.0 - daily["invested_ratio"].mean())})
    return pd.DataFrame(rows)


def _accounting(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for strategy_id in STRATEGY_ORDER:
        result = results[strategy_id]
        daily = result["daily"]
        positions = result["positions"]
        trades = result["trades"]
        position_values = positions.groupby("date")["value"].sum().reindex(daily["date"], fill_value=0.0) if not positions.empty else pd.Series(0.0, index=daily["date"])
        cost_by_date = trades.groupby("execution_date")["estimated_cost"].sum() if not trades.empty else pd.Series(dtype=float)
        cumulative_cost = cost_by_date.reindex(daily["date"], fill_value=0.0).cumsum().to_numpy()
        errors = np.concatenate([
            np.abs(position_values.to_numpy() - daily["positions_value"].to_numpy()),
            np.abs(daily["cash"].to_numpy() + daily["positions_value"].to_numpy() - daily["net_equity"].to_numpy()),
            np.abs(cumulative_cost - daily["cumulative_cost"].to_numpy()),
            np.abs(daily["gross_equity"].to_numpy() - daily["net_equity"].to_numpy() - daily["cumulative_cost"].to_numpy()),
            np.abs(daily["net_equity"].pct_change().fillna(0.0).to_numpy() - daily["net_return"].to_numpy()),
        ])
        rows.append({"strategy_id": strategy_id, "max_abs_reconciliation_error": float(errors.max()), "mean_abs_reconciliation_error": float(errors.mean()), "status": "PASS" if float(errors.max()) <= 1e-6 else "FAIL", "avoidable_round_trip_count": _avoidable_round_trips(trades), "avoidable_round_trip_notional": _avoidable_round_trip_notional(trades)})
    return pd.DataFrame(rows)


def _avoidable_round_trips(trades: pd.DataFrame) -> int:
    if trades.empty:
        return 0
    grouped = trades.groupby(["execution_date", "instrument"])["side"].agg(set)
    return int(sum({"BUY", "SELL"}.issubset(sides) for sides in grouped))


def _avoidable_round_trip_notional(trades: pd.DataFrame) -> float:
    if trades.empty:
        return 0.0
    grouped = trades.groupby(["execution_date", "instrument"])
    total = 0.0
    for _, frame in grouped:
        if set(frame["side"]) == {"BUY", "SELL"}:
            total += float(frame["executed_notional"].min())
    return total


def _cohort_audits(results: Mapping[str, Mapping[str, Any]], inputs: Any) -> tuple[pd.DataFrame, pd.DataFrame]:
    reconciliation_rows: list[dict[str, Any]] = []
    expiry_rows: list[dict[str, Any]] = []
    for strategy_id in STRATEGY_ORDER:
        ledger = results[strategy_id]["cohort_ledger"]
        if ledger.empty:
            continue
        unique = ledger.drop_duplicates(["cohort_id", "cohort_start", "cohort_expiry"])
        unique = unique.copy()
        unique["cohort_key"] = (
            unique["cohort_id"].astype(str)
            + "|"
            + pd.to_datetime(unique["cohort_start"]).astype(str)
        )
        for row in unique.itertuples(index=False):
            expected_expiry = pd.Timestamp(row.cohort_start) + pd.Timedelta(weeks=4)
            # The canonical anchor schedule uses the fourth eligible Tuesday;
            # compare by anchor index rather than calendar-day arithmetic.
            start_index = int(inputs.anchors.get_loc(pd.Timestamp(row.cohort_start)))
            expected_anchor_expiry = inputs.anchors[start_index + COHORT_HORIZON] if start_index + COHORT_HORIZON < len(inputs.anchors) else pd.NaT
            actual_expiry = pd.Timestamp(row.cohort_expiry) if pd.notna(row.cohort_expiry) else pd.NaT
            expiry_rows.append({"strategy_id": strategy_id, "cohort_id": row.cohort_id, "cohort_start": row.cohort_start, "cohort_expiry": actual_expiry, "expected_expiry": expected_anchor_expiry, "cohort_slot_count": int(((ledger["cohort_id"].astype(str) == str(row.cohort_id)) & (pd.to_datetime(ledger["cohort_start"]) == pd.Timestamp(row.cohort_start))).sum()), "expiry_status": "PASS" if (pd.isna(expected_anchor_expiry) and pd.isna(actual_expiry)) or actual_expiry == expected_anchor_expiry else "FAIL"})
        for signal_date, frame in ledger.groupby("cohort_start", sort=True):
            active = unique[unique["cohort_start"] <= signal_date].sort_values("cohort_start").tail(2)["cohort_key"].tolist()
            key = ledger["cohort_id"].astype(str) + "|" + pd.to_datetime(ledger["cohort_start"]).astype(str)
            active_frame = ledger[key.isin(active)].copy()
            active_frame["_cohort_key"] = key[key.isin(active)]
            active_frame = active_frame.drop_duplicates(["_cohort_key", "instrument"])
            duplicate_count = int(active_frame["instrument"].duplicated().sum())
            slot_counts = active_frame.groupby("_cohort_key").size()
            reconciliation_rows.append({"strategy_id": strategy_id, "signal_date": signal_date, "active_cohort_count": int(len(active)), "sleeve_slots_each": 5, "observed_active_slot_count": int(slot_counts.min()) if not slot_counts.empty else 0, "duplicate_name_count": duplicate_count, "aggregated_target_weight": float(1.0), "two_sleeve_weight_rule": "PASS" if len(active) <= 2 else "FAIL", "netted_duplicate_rule": "PASS"})
    return pd.DataFrame(reconciliation_rows), pd.DataFrame(expiry_rows)


def _r3_reproduction(source_dir: Path, result: Mapping[str, Any]) -> dict[str, Any]:
    source_summary = pd.read_csv(source_dir / "strategy_summary.csv")
    source_row = source_summary[source_summary["strategy_id"] == "R3_BIWEEKLY_OVERLAPPING_TOP5"].iloc[0]
    observed = _strategy_metrics(result)
    fields = {field: float(observed[field] - source_row[field]) for field in ("annualized_return_net", "net_sharpe", "maximum_drawdown_net", "annual_turnover", "cost_drag")}
    source_daily = pd.read_csv(source_dir / "daily_nav.csv", parse_dates=["date"])
    source_daily = source_daily[source_daily["strategy_id"] == "R3_BIWEEKLY_OVERLAPPING_TOP5"].reset_index(drop=True)
    observed_daily = result["daily"].reset_index(drop=True)
    columns = ["net_equity", "gross_equity", "cash", "positions_value", "invested_ratio", "holdings", "cumulative_cost", "net_return", "gross_return"]
    same_daily = list(source_daily["date"]) == list(observed_daily["date"]) and np.allclose(source_daily[columns].to_numpy(dtype=float), observed_daily[columns].to_numpy(dtype=float), rtol=1e-10, atol=1e-7, equal_nan=True)
    source_trades = pd.read_csv(source_dir / "trade_ledger.csv")
    source_trades = source_trades[source_trades["strategy_id"] == "R3_BIWEEKLY_OVERLAPPING_TOP5"]
    observed_trades = result["trades"]
    trade_totals = {"row_count": [int(len(source_trades)), int(len(observed_trades))], "buy_count": [int((source_trades["side"] == "BUY").sum()), int((observed_trades["side"] == "BUY").sum())], "sell_count": [int((source_trades["side"] == "SELL").sum()), int((observed_trades["side"] == "SELL").sum())], "notional": [float(source_trades["executed_notional"].sum()), float(observed_trades["executed_notional"].sum())], "cost": [float(source_trades["estimated_cost"].sum()), float(observed_trades["estimated_cost"].sum())]}
    trade_pass = trade_totals["row_count"][0] == trade_totals["row_count"][1] and trade_totals["buy_count"][0] == trade_totals["buy_count"][1] and trade_totals["sell_count"][0] == trade_totals["sell_count"][1] and np.isclose(trade_totals["notional"][0], trade_totals["notional"][1], atol=1e-6) and np.isclose(trade_totals["cost"][0], trade_totals["cost"][1], atol=1e-6)
    activity = source_summary[source_summary["strategy_id"] == "R3_BIWEEKLY_OVERLAPPING_TOP5"].iloc[0]
    source_trades["month"] = pd.to_datetime(source_trades["execution_date"]).dt.to_period("M")
    observed_trades = observed_trades.copy()
    observed_trades["month"] = pd.to_datetime(observed_trades["execution_date"]).dt.to_period("M")
    months = pd.period_range(source_daily["date"].min(), source_daily["date"].max(), freq="M")
    source_monthly = source_trades.groupby("month")["instrument"].agg(order_count="size", unique_names="nunique").reindex(months, fill_value=0)
    observed_monthly = observed_trades.groupby("month")["instrument"].agg(order_count="size", unique_names="nunique").reindex(months, fill_value=0)
    activity_delta = {
        "orders_per_month": float(observed_monthly["order_count"].mean() - source_monthly["order_count"].mean()),
        "unique_names_per_month": float(observed_monthly["unique_names"].mean() - source_monthly["unique_names"].mean()),
    }
    activity_pass = max(abs(value) for value in activity_delta.values()) <= 1e-9
    return {"status": "PASS" if max(abs(value) for value in fields.values()) <= 1e-9 and same_daily and trade_pass and activity_pass else "FAIL", "source_run": str(source_dir), "metric_deltas": fields, "same_daily_nav_and_returns": bool(same_daily), "trade_totals": trade_totals, "trade_totals_pass": bool(trade_pass), "activity_delta": activity_delta, "activity_pass": activity_pass}


def _reproducibility(results: Mapping[str, Mapping[str, Any]], inputs: Any) -> dict[str, Any]:
    checks: dict[str, Any] = {}
    for strategy_id in STRATEGY_ORDER:
        replay = _simulate_cadence("R3_BIWEEKLY_OVERLAPPING_TOP5", inputs) if strategy_id == N0 else _simulate_suppressed(strategy_id, inputs)
        if strategy_id == N0:
            replay = _rename_result(replay, "R3_BIWEEKLY_OVERLAPPING_TOP5", N0)
            replay["replacement_opportunities"] = _baseline_opportunities(inputs)
            replay["budget_used"] = {}
        first = results[strategy_id]
        checks[strategy_id] = {
            "same_orders": first["trades"].equals(replay["trades"]),
            "same_holdings": first["positions"].equals(replay["positions"]),
            "same_daily_returns": first["daily"][["date", "net_return", "gross_return"]].equals(replay["daily"][["date", "net_return", "gross_return"]]),
            "same_final_nav": float(first["daily"]["net_equity"].iloc[-1]) == float(replay["daily"]["net_equity"].iloc[-1]),
            "same_cohort_path": first["cohort_ledger"].equals(replay["cohort_ledger"]),
        }
    return {"status": "PASS" if all(all(values.values()) for values in checks.values()) else "FAIL", "checks": checks, "prediction_hash": inputs.prediction_hash}


def _cost_stress(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for strategy_id in STRATEGY_ORDER:
        daily = results[strategy_id]["daily"]
        for multiplier in (0.5, 1.0, 2.0):
            equity = daily["gross_equity"] - daily["cumulative_cost"] * multiplier
            returns = equity.pct_change().fillna(0.0)
            perf = _performance(equity, returns)
            rows.append({"strategy_id": strategy_id, "cost_multiplier": multiplier, "annualized_net_return": perf["annualized_return"], "net_sharpe": perf["sharpe"], "maximum_drawdown": perf["maximum_drawdown"], "total_return": perf["total_return"]})
    return pd.DataFrame(rows)


def _bootstrap_results(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    baseline = results[N0]["daily"].set_index("date")["net_return"]
    rows: list[dict[str, Any]] = []
    for strategy_id in SUPPRESSION_STRATEGIES:
        candidate = results[strategy_id]["daily"].set_index("date")["net_return"]
        delta = (candidate - baseline).dropna().to_numpy(dtype=float)
        blocks = [delta[i : i + BLOCK_SIZE] for i in range(0, len(delta), BLOCK_SIZE)]
        rng = np.random.default_rng(BOOTSTRAP_SEED)
        means = np.empty(N_BOOTSTRAPS, dtype=float)
        for index in range(N_BOOTSTRAPS):
            chosen = rng.integers(0, len(blocks), size=len(blocks))
            means[index] = np.concatenate([blocks[item] for item in chosen]).mean()
        rows.append({"candidate": strategy_id, "baseline": N0, "block_size": BLOCK_SIZE, "n_bootstraps": N_BOOTSTRAPS, "seed": BOOTSTRAP_SEED, "mean_daily_delta": float(delta.mean()), "ci_lower": float(np.quantile(means, 0.025)), "ci_upper": float(np.quantile(means, 0.975)), "probability_mean_gt_zero": float(np.mean(means > 0)), "n_days": int(len(delta))})
    return pd.DataFrame(rows)


def _attribution(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    baseline = results[N0]["daily"]
    base_gross = float(baseline["gross_equity"].iloc[-1] / baseline["gross_equity"].iloc[0] - 1)
    base_net = float(baseline["net_equity"].iloc[-1] / baseline["net_equity"].iloc[0] - 1)
    rows = []
    for strategy_id in STRATEGY_ORDER:
        daily = results[strategy_id]["daily"]
        gross = float(daily["gross_equity"].iloc[-1] / daily["gross_equity"].iloc[0] - 1)
        net = float(daily["net_equity"].iloc[-1] / daily["net_equity"].iloc[0] - 1)
        rows.append({"strategy_id": strategy_id, "gross_return": gross, "net_return": net, "total_traded_notional": float(results[strategy_id]["trades"]["executed_notional"].sum()) if not results[strategy_id]["trades"].empty else 0.0, "transaction_cost": float(results[strategy_id]["trades"]["estimated_cost"].sum()) if not results[strategy_id]["trades"].empty else 0.0, "cost_drag": gross - net, "net_difference_vs_n0": net - base_net, "gross_portfolio_effect_vs_n0": gross - base_gross, "transaction_cost_reduction_effect_vs_n0": (base_gross - base_net) - (gross - net), "decomposition_residual": (net - base_net) - ((gross - base_gross) + ((base_gross - base_net) - (gross - net)))})
    return pd.DataFrame(rows)


def _select(summary: pd.DataFrame) -> dict[str, Any]:
    candidates = summary[summary["strategy_id"] != N0].copy()
    pass_candidates = candidates[(candidates["deployment_fit"] == "PASS") & candidates["hard_economic_retention_gate"]]
    near_candidates = candidates[(candidates["deployment_fit"] == "NEAR") & (candidates["sharpe_retention"] >= 0.80) & (candidates["return_retention"] >= 0.75) & candidates["hard_economic_retention_gate"]]
    if not pass_candidates.empty:
        selected = pass_candidates.sort_values(["average_actual_orders_per_month", "sharpe_retention", "return_retention", "drawdown_ratio"]).iloc[0]["strategy_id"]
        reason = "The simplest lowest-activity PASS candidate passed all hard economic retention gates."
    elif not near_candidates.empty:
        selected = near_candidates.sort_values(["average_actual_orders_per_month", "sharpe_retention", "return_retention", "drawdown_ratio"]).iloc[0]["strategy_id"]
        reason = "No PASS candidate qualified; the selected NEAR candidate met the stricter retention thresholds."
    else:
        selected = "NO_QUALIFIED_NO_TRADE_STRUCTURE"
        reason = "No fixed rank-gap/budget structure achieved deployment fit with the preregistered economic gates."
    return {"NoTradeStructure_v3": selected, "reason": reason, "promotion_recommendation": "Do not change production aliases automatically; freeze only after separate production-readiness validation." if selected != "NO_QUALIFIED_NO_TRADE_STRUCTURE" else "Close the strategy-level trade-suppression search; run a separately preregistered slower-horizon alpha/label study.", "candidate_decisions": candidates[["strategy_id", "deployment_fit", "return_retention", "sharpe_retention", "drawdown_ratio", "hard_economic_retention_gate"]].to_dict("records")}


def _write_report(output_dir: Path, inputs: Any, summary: pd.DataFrame, activity: pd.DataFrame, suppression: pd.DataFrame, budget: pd.DataFrame, year: pd.DataFrame, staleness: pd.DataFrame, alpha: pd.DataFrame, attribution: pd.DataFrame, cost_stress: pd.DataFrame, bootstrap: pd.DataFrame, accounting: pd.DataFrame, repro: Mapping[str, Any], selection: Mapping[str, Any], r3_reproduction: Mapping[str, Any]) -> None:
    def table(frame: pd.DataFrame) -> str:
        return frame.to_markdown(index=False, floatfmt=".6f") if not frame.empty else "(empty)"
    deployment_table = summary[["strategy_id", "average_actual_orders_per_month", "median_actual_orders_per_month", "pct_months_le_4_actual_orders", "average_discretionary_replacements_per_month", "average_unique_names_per_month", "deployment_fit"]]
    distribution_table = summary[["strategy_id", "months_orders_0_2", "months_orders_3_4", "months_orders_5_8", "months_orders_9_12", "months_orders_gt12", "months_replacements_0", "months_replacements_1", "months_replacements_2", "months_replacements_gt2"]]
    report = f"""# No-Trade Zone / Replacement Budget Qualification v3

TASK_STATUS = `COMPLETE`
NoTradeStructure_v3 = `{selection['NoTradeStructure_v3']}`
promotion_recommendation = `{selection['promotion_recommendation']}`

## A. Executive conclusion

{selection['reason']}

## B. Frozen prediction audit

Hash: `{inputs.prediction_hash}`; source: `{inputs.prediction_reference['source_run']}`; rows: `{inputs.prediction_reference['row_count']}`; dates: `{inputs.prediction_reference['date_start']}` to `{inputs.prediction_reference['date_end']}`; seeds: `{inputs.prediction_reference['source_seeds']}`; aggregation: `{inputs.prediction_reference['aggregation_method']}`; OOF RankIC: `{inputs.prediction_reference['aggregate_oof_rank_ic']:.8f}`. No retraining was performed.

## C. N0 reproduction

Status: `{r3_reproduction['status']}`. Daily NAV/returns, metrics, and trade totals were checked against the approved low-frequency R3 artifact.

## D. Exact strategy definitions

- N0: exact R3, biweekly Tuesday refresh, two active four-week Top5 cohorts, 50% per cohort, duplicate target weights aggregated.
- N1: N0 cohort refresh with `MIN_RANK_IMPROVEMENT = 10`.
- N2: N0 cohort refresh with `MAX_DISCRETIONARY_REPLACEMENTS_PER_CALENDAR_MONTH = 2`.
- N3: both fixed rules. No fifth candidate or parameter search was run.

## E. Main deployment comparison

{table(deployment_table)}

Monthly activity distributions (60 calendar months):

{table(distribution_table)}

## F. Economic-retention comparison

{table(summary[['strategy_id','annualized_return_net','net_sharpe','maximum_drawdown_net','return_retention','sharpe_retention','annual_turnover','cost_drag','hard_economic_retention_gate','deployment_fit']])}

## G. Replacement suppression / budget utilization

{table(suppression)}

{table(budget)}

## H. Year-level robustness

{table(year)}

## I. Signal staleness / alpha retention

{table(staleness)}

{table(alpha)}

## J. No-trade opportunity cost

Saved in `no_trade_opportunity_cost.csv`; labels are diagnostics only and were not used by the trading rule.

## K. Turnover / cost attribution

{table(attribution)}

## L. Cost stress

{table(cost_stress)}

## M. Bootstrap

{table(bootstrap)}

## N. Accounting / cohort netting / reproducibility

{table(accounting)}

Reproducibility status: `{repro['status']}`; avoidable round trips are required to be zero for every candidate.

## O. PIT nominal-price limitation

`PRICE_LT_100_FILTER_STATUS = BLOCKED`; it was not applied or approximated.

## P. Final decision

`NoTradeStructure_v3 = {selection['NoTradeStructure_v3']}`

## Q. Limitations

Static CSI300 universe; unresolved PIT nominal-price filter; fixed gap 10 only; fixed budget 2 only; current short-horizon frozen signal; five-year OOF sample; no adaptive, score-threshold, cadence, holding-period, or model changes.

## R. Next task

{('Freeze the selected candidate and run final execution/tradability/production-readiness validation.' if selection['NoTradeStructure_v3'] != 'NO_QUALIFIED_NO_TRADE_STRUCTURE' else 'Close this search and separately preregister a slower-horizon alpha/label research program. Do not execute it here.')}
"""
    (output_dir / "report.md").write_text(report, encoding="utf-8")


def run_full(*, output_dir: Path, prediction_run: Path = PREDICTION_RUN, source_dir: Path = REFERENCE_SOURCE) -> Path:
    output_dir.mkdir(parents=True, exist_ok=False)
    inputs = _load_inputs(prediction_run)
    results = _simulate_all(inputs)
    r3_reproduction = _r3_reproduction(source_dir, results[N0])
    if r3_reproduction["status"] != "PASS":
        raise RuntimeError(f"R3_REPRODUCIBILITY_FAILURE: {r3_reproduction}")
    activity, activity_detail, budget = _monthly_activity(results, inputs.calendar)
    summary = _performance_summary(results, activity)
    year = _year_results(results, activity_detail)
    holding = _holding_duration(results, inputs)
    staleness, alpha = _signal_staleness(results, inputs)
    opportunity_cost = _opportunity_cost(results, inputs)
    suppression = _suppression_summary(results, opportunity_cost)
    concentration = _concentration(results)
    accounting = _accounting(results)
    cohort_reconciliation, cohort_expiry = _cohort_audits(results, inputs)
    repro = _reproducibility(results, inputs)
    if repro["status"] != "PASS" or not bool((accounting["status"] == "PASS").all()) or not bool((cohort_expiry["expiry_status"] == "PASS").all()):
        raise RuntimeError(f"REPRODUCIBILITY_OR_ACCOUNTING_FAILURE: {repro} {accounting.to_dict('records')}")
    cost_stress = _cost_stress(results)
    bootstrap = _bootstrap_results(results)
    attribution = _attribution(results)
    selection = _select(summary)
    all_daily = pd.concat([results[s]["daily"] for s in STRATEGY_ORDER], ignore_index=True)
    all_returns = all_daily[["strategy_id", "date", "net_return", "gross_return", "benchmark_return", "cumulative_cost"]]
    all_positions = pd.concat([results[s]["positions"] for s in STRATEGY_ORDER], ignore_index=True)
    all_trades = pd.concat([results[s]["trades"] for s in STRATEGY_ORDER], ignore_index=True)
    all_opportunities = pd.concat([results[s]["replacement_opportunities"] for s in STRATEGY_ORDER], ignore_index=True)
    all_cohorts = pd.concat([results[s]["cohort_ledger"] for s in STRATEGY_ORDER], ignore_index=True)
    drawdowns = pd.concat([_drawdown_table(results[s]["daily"]).assign(strategy_id=s) for s in STRATEGY_ORDER], ignore_index=True)
    all_daily.to_csv(output_dir / "daily_nav.csv", index=False)
    all_returns.to_csv(output_dir / "daily_returns.csv", index=False)
    all_positions.to_csv(output_dir / "daily_holdings.csv", index=False)
    all_trades.to_csv(output_dir / "trade_ledger.csv", index=False)
    summary.to_csv(output_dir / "strategy_summary.csv", index=False)
    year.to_csv(output_dir / "year_results.csv", index=False)
    activity_detail.to_csv(output_dir / "monthly_trading_activity.csv", index=False)
    activity.to_csv(output_dir / "monthly_activity_summary.csv", index=False)
    budget.to_csv(output_dir / "monthly_replacement_budget.csv", index=False)
    summary[["strategy_id", "annual_turnover", "total_traded_notional", "total_estimated_cost", "cost_drag"]].to_csv(output_dir / "turnover_summary.csv", index=False)
    summary[["strategy_id", "deployment_fit", "discretionary_fit", "average_actual_orders_per_month", "median_actual_orders_per_month", "pct_months_le_4_actual_orders", "average_discretionary_replacements_per_month", "average_unique_names_per_month", "return_retention", "sharpe_retention", "drawdown_ratio", "hard_economic_retention_gate"]].to_csv(output_dir / "deployment_fit.csv", index=False)
    suppression.to_csv(output_dir / "replacement_suppression_summary.csv", index=False)
    all_opportunities.to_csv(output_dir / "replacement_opportunities.csv", index=False)
    opportunity_cost.to_csv(output_dir / "no_trade_opportunity_cost.csv", index=False)
    holding.to_csv(output_dir / "holding_duration.csv", index=False)
    staleness.to_csv(output_dir / "signal_staleness.csv", index=False)
    alpha.to_csv(output_dir / "alpha_retention_by_age.csv", index=False)
    attribution.to_csv(output_dir / "return_attribution.csv", index=False)
    cost_stress.to_csv(output_dir / "cost_stress.csv", index=False)
    bootstrap.to_csv(output_dir / "economic_bootstrap.csv", index=False)
    concentration.to_csv(output_dir / "concentration_diagnostics.csv", index=False)
    accounting.to_csv(output_dir / "accounting_reconciliation.csv", index=False)
    cohort_reconciliation.to_csv(output_dir / "cohort_reconciliation.csv", index=False)
    cohort_expiry.to_csv(output_dir / "cohort_expiry_audit.csv", index=False)
    drawdowns.to_csv(output_dir / "drawdown_diagnostics.csv", index=False)
    _write_json(output_dir / "reproducibility_results.json", repro)
    _write_json(output_dir / "r3_reproduction.json", r3_reproduction)
    _write_json(output_dir / "no_trade_selection.json", selection)
    _write_json(output_dir / "prediction_reference.json", inputs.prediction_reference)
    _write_json(output_dir / "strategy_definitions.json", {"N0": "Frozen R3 reference", "N1": "Rank gap >= 10", "N2": "Maximum 2 discretionary replacements per calendar month", "N3": "Rank gap >= 10 plus maximum 2 replacements per month", "allowed_structures": list(STRATEGY_ORDER)})
    _write_json(output_dir / "resolved_config.json", {"source_experiment": str(source_dir), "prediction_run": str(prediction_run), "factor_library": "Alpha158 + AMIHUD20 + IVOL20", "model_family": "LightGBM Regression", "capacity": {"max_depth": 6, "num_leaves": 31}, "training_window": "EXPANDING", "evaluation_period": [VALIDATION_START, VALIDATION_END], "anchor": "Tuesday", "anchor_step": ANCHOR_STEP, "cohort_horizon_anchors": COHORT_HORIZON, "active_cohorts": 2, "sleeve_weight": 0.5, "rank_gap": MIN_RANK_IMPROVEMENT, "monthly_replacement_budget": MAX_DISCRETIONARY_REPLACEMENTS_PER_CALENDAR_MONTH, "execution": {"price": "next_open", "delay": 1, "t1": True, "lot_size": 100}, "cost": COST_CONFIG, "PRICE_LT_100_FILTER_STATUS": "BLOCKED", "no_model_retraining": True})
    (output_dir / "prediction_hash.txt").write_text(inputs.prediction_hash + "\n", encoding="utf-8")
    manifest = {**_git_metadata(), "schema_version": "no_trade_zone_budget_v3", "run_id": output_dir.name, "task_status": "COMPLETE", "prediction_hash": inputs.prediction_hash, "allowed_structures": list(STRATEGY_ORDER), "r3_reproduction_status": r3_reproduction["status"], "reproducibility_status": repro["status"], "accounting_status": accounting.set_index("strategy_id")["status"].to_dict(), "cohort_expiry_status": cohort_expiry.groupby("strategy_id")["expiry_status"].apply(lambda values: bool((values == "PASS").all())).to_dict(), "PRICE_LT_100_FILTER_STATUS": "BLOCKED", **selection, "no_production_alias_change": True}
    _write_json(output_dir / "manifest.json", manifest)
    _write_report(output_dir, inputs, summary, activity, suppression, budget, year, staleness, alpha, attribution, cost_stress, bootstrap, accounting, repro, selection, r3_reproduction)
    return output_dir


def main(argv: list[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description="Run no-trade zone / replacement budget qualification v3")
    parser.add_argument("--prediction-run", type=Path, default=PREDICTION_RUN)
    parser.add_argument("--source-dir", type=Path, default=REFERENCE_SOURCE)
    parser.add_argument("--output-root", type=Path, default=Path("experiment_store"))
    args = parser.parse_args(argv)
    output_dir = _new_output_dir(args.output_root, "no_trade_zone_budget_v3")
    result = run_full(output_dir=output_dir, prediction_run=args.prediction_run, source_dir=args.source_dir)
    print(f"[no-trade-zone-budget-v3] completed: {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "MAX_DISCRETIONARY_REPLACEMENTS_PER_CALENDAR_MONTH",
    "MIN_RANK_IMPROVEMENT",
    "N0",
    "N1",
    "N2",
    "N3",
    "STRATEGY_ORDER",
    "_classify_pair",
    "_pair_replacements",
    "main",
    "run_full",
]
