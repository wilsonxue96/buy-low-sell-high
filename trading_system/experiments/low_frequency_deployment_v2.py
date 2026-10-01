"""Low-frequency deployment qualification for the frozen S3 predictions.

Exactly four fixed-cadence structures are evaluated.  The module is downstream
of the frozen prediction artifact and never changes factors, labels, models, or
prediction aggregation.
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
    RISK_FREE_RATE,
    VALIDATION_END,
    VALIDATION_START,
    _drawdown_table,
    _load_inputs,
    _performance,
    _positions_frame,
    _ranked_scores,
    _simulate_strategy,
)
from trading_system.experiments.strategy_s0_s3_confirmation_v1 import (
    _bootstrap,
    _cohort_expiry_audit,
    _s3_cohort_reconciliation,
    _strategy_metrics,
)


CONFIRMED_S3_SOURCE = Path("experiment_store/strategy_s0_s3_confirmation_v1_20260822_181754")
STRATEGY_ORDER = (
    "R0_WEEKLY_S3",
    "R1_BIWEEKLY_TOP5",
    "R2_FOUR_WEEK_TOP5",
    "R3_BIWEEKLY_OVERLAPPING_TOP5",
)
CADENCE_INDEX = {"R0_WEEKLY_S3": 1, "R1_BIWEEKLY_TOP5": 2, "R2_FOUR_WEEK_TOP5": 4, "R3_BIWEEKLY_OVERLAPPING_TOP5": 2}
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
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=_json_default), encoding="utf-8")


def _git_metadata() -> dict[str, Any]:
    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL).strip()
        status = subprocess.check_output(["git", "status", "--short"], text=True, stderr=subprocess.DEVNULL)
        return {"commit": commit, "dirty": bool(status.strip())}
    except (OSError, subprocess.CalledProcessError):
        return {"commit": None, "dirty": None}


def _selected_anchor_indices(strategy_id: str, n_anchors: int) -> list[int]:
    step = CADENCE_INDEX[strategy_id]
    return list(range(0, n_anchors, step))


def _rename_result(result: dict[str, Any], old: str, new: str) -> dict[str, Any]:
    result = dict(result)
    result["strategy_id"] = new
    for key in ("daily", "trades", "positions", "diagnostics", "cohort_ledger"):
        frame = result.get(key)
        if isinstance(frame, pd.DataFrame) and not frame.empty:
            frame = frame.copy()
            for column in frame.columns:
                if column.endswith("strategy_id") or column == "strategy_id":
                    frame[column] = frame[column].replace(old, new)
            result[key] = frame
    return result


def _target_names(ranked: pd.DataFrame, cohort_id: str | None = None) -> tuple[dict[str, float], dict[str, str], dict[str, str]]:
    names = ranked.head(5)["instrument"].astype(str).tolist()
    target = {name: 1.0 / len(names) for name in names}
    reason = {name: "NEW_ENTRY" for name in names}
    cohort_map = {name: cohort_id or "" for name in names}
    return target, reason, cohort_map


def _simulate_cadence(strategy_id: str, inputs: Any, *, cost_multiplier: float = 1.0) -> dict[str, Any]:
    selected_indices = _selected_anchor_indices(strategy_id, len(inputs.anchors))
    selected_dates = {pd.Timestamp(inputs.anchors[index]) for index in selected_indices}
    overlap = strategy_id == "R3_BIWEEKLY_OVERLAPPING_TOP5"
    cohort_horizon = 4 if overlap else 0
    cost = CostConfig(**{key: value * cost_multiplier for key, value in COST_CONFIG.items()})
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
    state: dict[str, Any] = {"previous_target": {}, "cohorts": []}
    contexts: dict[pd.Timestamp, dict[str, Any]] = {}
    diagnostics: list[dict[str, Any]] = []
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
            cohort_map: dict[str, str] = {}
            active_cohorts: list[dict[str, Any]] = []
            if overlap:
                anchor_index = int(inputs.anchors.get_loc(date))
                cohort_id = f"R3_COHORT_{len(state['cohorts']) + 1:03d}"
                expiry = inputs.anchors[anchor_index + cohort_horizon] if anchor_index + cohort_horizon < len(inputs.anchors) else pd.NaT
                new_cohort = {
                    "cohort_id": cohort_id,
                    "cohort_start": date,
                    "cohort_expiry": expiry,
                    "anchor_index": anchor_index,
                    "instruments": ranked.head(5)["instrument"].astype(str).tolist(),
                }
                state["cohorts"].append(new_cohort)
                state["cohorts"] = state["cohorts"][-2:]
                active_cohorts = list(reversed(state["cohorts"]))
                target: dict[str, float] = {}
                for age, cohort in enumerate(active_cohorts):
                    sleeve = 1.0 if len(active_cohorts) == 1 else 0.5
                    for instrument in cohort["instruments"]:
                        target[instrument] = target.get(instrument, 0.0) + sleeve / 5.0
                        cohort_map[instrument] = "+".join(
                            item["cohort_id"] for item in active_cohorts if instrument in item["instruments"]
                        )
                reason = {name: "NEW_ENTRY" for name in target}
            else:
                target, reason, cohort_map = _target_names(ranked)
            for name in previous - set(target):
                reason[name] = "COHORT_EXPIRE" if overlap else "REBALANCE_EXIT"
            for name in previous & set(target):
                if not np.isclose(float(state["previous_target"].get(name, 0.0)), float(target[name]), atol=1e-12):
                    reason[name] = "TARGET_REBALANCE"
            selected = ranked[ranked["instrument"].isin(target)]
            diagnostics.append(
                {
                    "strategy_id": strategy_id,
                    "signal_date": date,
                    "selected_count": len(target),
                    "mean_selected_score": float(selected["score"].mean()),
                    "mean_selected_score_percentile": float(selected["score_percentile"].mean()),
                    "mean_selected_rank": float(selected["rank"].mean()),
                    "worst_selected_rank": int(selected["rank"].max()),
                    "selected_label_mean": float(selected["label"].mean()),
                    "universe_label_mean": float(ranked["label"].mean()),
                    "previous_holdings": len(previous),
                    "target_holdings": len(target),
                    "changed_names": len(previous.symmetric_difference(set(target))),
                    "change_event": bool(previous.symmetric_difference(set(target))),
                    "active_cohort_count": len(active_cohorts),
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
                "strategy_id": strategy_id,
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
    raw_trades = recorded["trades"].copy()
    constraints = recorded["constraint_events"].copy()
    context_rows: list[dict[str, Any]] = []
    for row in raw_trades.to_dict("records"):
        execution_date = pd.Timestamp(row["date"])
        context = contexts.get(execution_date, {})
        instrument = str(row["instrument"])
        matching_cohorts = [cohort for cohort in context.get("cohorts", []) if instrument in cohort.get("instruments", [])]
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
                "strategy_id": strategy_id,
                "cohort_id": context.get("cohort_map", {}).get(instrument, ""),
                "cohort_start": "|".join(str(cohort["cohort_start"]) for cohort in matching_cohorts),
                "cohort_expiry": "|".join(str(cohort["cohort_expiry"]) for cohort in matching_cohorts),
                "execution_status": "EXECUTED",
            }
        )
    ledger_columns = [
        "signal_date", "execution_date", "instrument", "side", "executed_volume", "executed_notional",
        "pre_trade_equity", "target_weight", "executed_weight", "signed_executed_weight", "execution_price",
        "estimated_cost", "reason", "strategy_id", "cohort_id", "cohort_start", "cohort_expiry", "execution_status",
    ]
    ledger = pd.DataFrame(context_rows, columns=ledger_columns)
    cohort_rows: list[dict[str, Any]] = []
    if overlap:
        for context in contexts.values():
            for age, cohort in enumerate(context.get("cohorts", [])):
                for rank, instrument in enumerate(cohort["instruments"], start=1):
                    cohort_rows.append(
                        {
                            "strategy_id": strategy_id,
                            "cohort_id": cohort["cohort_id"],
                            "cohort_age": age,
                            "cohort_start": cohort["cohort_start"],
                            "cohort_expiry": cohort["cohort_expiry"],
                            "instrument": instrument,
                            "rank": rank,
                            "sleeve_weight": 1.0 if len(context.get("cohorts", [])) == 1 else 0.5,
                        }
                    )
    cohort_ledger = pd.DataFrame(cohort_rows).drop_duplicates() if cohort_rows else pd.DataFrame(columns=["strategy_id", "cohort_id", "cohort_age", "cohort_start", "cohort_expiry", "instrument", "rank", "sleeve_weight"])
    positions = pd.DataFrame(position_rows)
    if not positions.empty:
        positions.insert(0, "strategy_id", strategy_id)
    return {
        "strategy_id": strategy_id,
        "daily": daily,
        "trades": ledger,
        "constraints": constraints,
        "positions": positions,
        "diagnostics": pd.DataFrame(diagnostics),
        "cohort_ledger": cohort_ledger,
    }


def _simulate_all(inputs: Any) -> dict[str, dict[str, Any]]:
    weekly_s3 = _rename_result(_simulate_strategy("S3_OVERLAPPING_TOP5", inputs), "S3_OVERLAPPING_TOP5", "R0_WEEKLY_S3")
    results = {"R0_WEEKLY_S3": weekly_s3}
    for strategy_id in STRATEGY_ORDER[1:]:
        results[strategy_id] = _simulate_cadence(strategy_id, inputs)
    return results


def _monthly_activity(results: Mapping[str, Mapping[str, Any]], calendar: pd.DatetimeIndex) -> tuple[pd.DataFrame, pd.DataFrame]:
    months = pd.period_range(calendar.min(), calendar.max(), freq="M")
    summary_rows: list[dict[str, Any]] = []
    detail_rows: list[dict[str, Any]] = []
    for strategy_id in STRATEGY_ORDER:
        trades = results[strategy_id]["trades"].copy()
        if not trades.empty:
            trades["execution_date"] = pd.to_datetime(trades["execution_date"])
            trades["month"] = trades["execution_date"].dt.to_period("M")
        records: list[dict[str, Any]] = []
        for month in months:
            frame = trades[trades["month"] == month] if not trades.empty else trades
            buys = frame[frame["side"] == "BUY"] if not frame.empty else frame
            sells = frame[frame["side"] == "SELL"] if not frame.empty else frame
            orders = len(frame)
            unique = int(frame["instrument"].nunique()) if not frame.empty else 0
            full_events = 0
            if not frame.empty:
                full_events = int(frame.groupby("execution_date").apply(lambda day: bool((day["side"] == "BUY").any() and (day["side"] == "SELL").any()), include_groups=False).sum())
            record = {
                "strategy_id": strategy_id,
                "month": str(month),
                "buy_orders": int(len(buys)),
                "sell_orders": int(len(sells)),
                "total_orders": int(orders),
                "unique_instruments_bought": int(buys["instrument"].nunique()) if not buys.empty else 0,
                "unique_instruments_sold": int(sells["instrument"].nunique()) if not sells.empty else 0,
                "unique_instruments_traded": unique,
                "full_exit_entry_replacement_events": full_events,
                "notional_turnover": float(frame["executed_notional"].sum()) if not frame.empty else 0.0,
            }
            records.append(record)
            detail_rows.append(record)
        monthly = pd.DataFrame(records)
        summary_rows.append(
            {
                "strategy_id": strategy_id,
                "average_orders_per_month": float(monthly["total_orders"].mean()),
                "median_orders_per_month": float(monthly["total_orders"].median()),
                "months_le_4_orders": int((monthly["total_orders"] <= 4).sum()),
                "average_unique_names_per_month": float(monthly["unique_instruments_traded"].mean()),
                "median_unique_names_per_month": float(monthly["unique_instruments_traded"].median()),
                "average_notional_turnover_per_month": float(monthly["notional_turnover"].mean()),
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
    return pd.DataFrame(summary_rows), pd.DataFrame(detail_rows)


def _performance_metrics(results: Mapping[str, Mapping[str, Any]], activity: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    activity_index = activity.set_index("strategy_id")
    reference = _strategy_metrics(results["R0_WEEKLY_S3"])
    for strategy_id in STRATEGY_ORDER:
        metric = _strategy_metrics(results[strategy_id])
        avg_orders = float(activity_index.loc[strategy_id, "average_orders_per_month"])
        median_orders = float(activity_index.loc[strategy_id, "median_orders_per_month"])
        if avg_orders <= 4.0 and median_orders <= 4.0:
            fit = "PASS"
        elif avg_orders <= 8.0:
            fit = "NEAR"
        else:
            fit = "FAIL"
        rows.append(
            {
                **metric,
                "average_orders_per_month": avg_orders,
                "median_orders_per_month": median_orders,
                "average_unique_names_per_month": float(activity_index.loc[strategy_id, "average_unique_names_per_month"]),
                "median_unique_names_per_month": float(activity_index.loc[strategy_id, "median_unique_names_per_month"]),
                "deployment_fit": fit,
                "return_retention": metric["annualized_return_net"] / reference["annualized_return_net"],
                "sharpe_retention": metric["net_sharpe"] / reference["net_sharpe"],
                "drawdown_ratio": abs(metric["maximum_drawdown_net"]) / abs(reference["maximum_drawdown_net"]),
                "turnover_ratio": metric["annual_turnover"] / reference["annual_turnover"],
                "order_ratio": avg_orders / float(activity_index.loc["R0_WEEKLY_S3", "average_orders_per_month"]),
                "min_alpha_retention_gate": bool(
                    metric["net_sharpe"] / reference["net_sharpe"] >= 0.70
                    and metric["annualized_return_net"] / reference["annualized_return_net"] >= 0.65
                    and abs(metric["maximum_drawdown_net"]) <= abs(reference["maximum_drawdown_net"]) + 0.05
                ),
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
            trades["year"] = trades["execution_date"].dt.year
        for year, frame in daily.groupby("year", sort=True):
            perf = _performance(frame["net_equity"], frame["net_return"])
            year_trades = trades[trades["year"] == year] if not trades.empty else trades
            monthly = activity_detail[activity_detail["strategy_id"] == strategy_id].copy()
            monthly["year"] = pd.to_datetime(monthly["month"]).dt.year
            year_month = monthly[monthly["year"] == year]
            rows.append(
                {
                    "strategy_id": strategy_id,
                    "year": int(year),
                    "net_return": perf["total_return"],
                    "sharpe": perf["sharpe"],
                    "maximum_drawdown": perf["maximum_drawdown"],
                    "turnover": float(year_trades["executed_weight"].sum()) if not year_trades.empty else 0.0,
                    "orders_per_month": float(year_month["total_orders"].mean()),
                    "unique_names_per_month": float(year_month["unique_instruments_traded"].mean()),
                }
            )
    frame = pd.DataFrame(rows)
    reference = frame[frame["strategy_id"] == "R0_WEEKLY_S3"].set_index("year")
    frame["annual_net_return_delta_vs_r0"] = frame.apply(lambda row: row["net_return"] - reference.loc[row["year"], "net_return"], axis=1)
    frame["annual_sharpe_delta_vs_r0"] = frame.apply(lambda row: row["sharpe"] - reference.loc[row["year"], "sharpe"], axis=1)
    return frame


def _holding_duration(results: Mapping[str, Mapping[str, Any]], inputs: Any) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    calendar = pd.DatetimeIndex(inputs.calendar)
    for strategy_id in STRATEGY_ORDER:
        positions = results[strategy_id]["positions"]
        if positions.empty:
            continue
        present = {(pd.Timestamp(row.date), str(row.instrument)) for row in positions.itertuples()}
        durations: list[int] = []
        for instrument in sorted({item[1] for item in present}):
            dates = [date for date in calendar if (date, instrument) in present]
            if not dates:
                continue
            start = dates[0]
            previous = dates[0]
            for date in dates[1:] + [None]:
                if date is not None and calendar.get_loc(date) == calendar.get_loc(previous) + 1:
                    previous = date
                    continue
                durations.append(int(calendar.get_loc(previous) - calendar.get_loc(start) + 1))
                if date is not None:
                    start = date
                    previous = date
        values = np.asarray(durations, dtype=float)
        rows.append(
            {
                "strategy_id": strategy_id,
                "average_holding_days": float(values.mean()),
                "median_holding_days": float(np.median(values)),
                "holding_days_p25": float(np.percentile(values, 25)),
                "holding_days_p75": float(np.percentile(values, 75)),
                "maximum_holding_days": int(values.max()),
                "episode_count": int(len(values)),
            }
        )
    return pd.DataFrame(rows)


def _signal_staleness(results: Mapping[str, Mapping[str, Any]], inputs: Any) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows: list[dict[str, Any]] = []
    for strategy_id in STRATEGY_ORDER:
        result = results[strategy_id]
        positions_by_date = {date: frame for date, frame in result["positions"].groupby("date", sort=True)}
        ranking_by_date = {
            date: _ranked_scores(frame, inputs.price_by_date[date])
            for date, frame in inputs.predictions.groupby("date", sort=True)
            if date in inputs.anchors
        }
        entry_index: dict[str, int] = {}
        for index, date in enumerate(inputs.calendar):
            held = set(positions_by_date.get(date, pd.DataFrame()).get("instrument", pd.Series(dtype=str)).astype(str))
            for instrument in list(entry_index):
                if instrument not in held:
                    del entry_index[instrument]
            for instrument in held:
                entry_index.setdefault(instrument, index)
            if date not in ranking_by_date or not held:
                continue
            ranked = ranking_by_date[date].set_index("instrument")
            for instrument in sorted(held):
                if instrument not in ranked.index:
                    continue
                age_days = index - entry_index[instrument]
                if age_days <= 5:
                    bucket = "0-1_week"
                elif age_days <= 10:
                    bucket = "1-2_weeks"
                elif age_days <= 20:
                    bucket = "2-4_weeks"
                else:
                    bucket = ">4_weeks"
                row = ranked.loc[instrument]
                rows.append(
                    {
                        "strategy_id": strategy_id,
                        "signal_date": date,
                        "age_bucket": bucket,
                        "holding_age_days": age_days,
                        "current_rank": float(row["rank"]),
                        "score_percentile": float(row["score_percentile"]),
                        "future_label": float(row["label"]),
                        "universe_label": float(ranked["label"].mean()),
                    }
                )
    detail = pd.DataFrame(rows)
    summary_rows: list[dict[str, Any]] = []
    alpha_rows: list[dict[str, Any]] = []
    bucket_order = ["0-1_week", "1-2_weeks", "2-4_weeks", ">4_weeks"]
    for (strategy_id, bucket), frame in detail.groupby(["strategy_id", "age_bucket"], sort=False):
        summary_rows.append(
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
                "sample_count": int(len(frame)),
            }
        )
    summary = pd.DataFrame(summary_rows)
    for strategy_id, frame in detail.groupby("strategy_id", sort=False):
        entry = frame[frame["age_bucket"] == "0-1_week"]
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
    return summary, pd.DataFrame(alpha_rows)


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
        errors = {
            "position_value_error": np.abs(position_values.to_numpy() - daily["positions_value"].to_numpy()),
            "cash_equity_error": np.abs(daily["cash"].to_numpy() + daily["positions_value"].to_numpy() - daily["net_equity"].to_numpy()),
            "cost_cumulative_error": np.abs(cumulative_cost - daily["cumulative_cost"].to_numpy()),
            "gross_net_error": np.abs(daily["gross_equity"].to_numpy() - daily["net_equity"].to_numpy() - daily["cumulative_cost"].to_numpy()),
            "return_error": np.abs(daily["net_equity"].pct_change().fillna(0.0).to_numpy() - daily["net_return"].to_numpy()),
        }
        all_errors = np.concatenate(list(errors.values()))
        rows.append(
            {
                "strategy_id": strategy_id,
                "max_abs_nav_reconciliation_error": float(all_errors.max()),
                "mean_abs_nav_reconciliation_error": float(all_errors.mean()),
                "status": "PASS" if float(all_errors.max()) <= 1e-6 else "FAIL",
            }
        )
    return pd.DataFrame(rows)


def _cohort_duration(inputs: Any, cohort_ledger: pd.DataFrame) -> pd.DataFrame:
    if cohort_ledger.empty:
        return pd.DataFrame(columns=["strategy_id", "cohort_id", "cohort_start", "cohort_expiry", "cohort_holding_days"])
    rows: list[dict[str, Any]] = []
    for row in cohort_ledger.drop_duplicates(["cohort_id", "cohort_start", "cohort_expiry"]).itertuples(index=False):
        start = pd.Timestamp(row.cohort_start)
        expiry = pd.Timestamp(row.cohort_expiry) if pd.notna(row.cohort_expiry) else pd.NaT
        start_index = inputs.calendar.searchsorted(start, side="left")
        expiry_index = inputs.calendar.searchsorted(expiry, side="left") if pd.notna(expiry) else len(inputs.calendar) - 1
        rows.append({"strategy_id": "R3_BIWEEKLY_OVERLAPPING_TOP5", "cohort_id": row.cohort_id, "cohort_start": start, "cohort_expiry": expiry, "cohort_holding_days": int(max(1, expiry_index - start_index + 1))})
    return pd.DataFrame(rows)


def _concentration(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for strategy_id in STRATEGY_ORDER:
        positions = results[strategy_id]["positions"]
        daily = results[strategy_id]["daily"]
        if positions.empty:
            rows.append({"strategy_id": strategy_id, "average_holdings": 0.0, "maximum_holdings": 0, "effective_number_of_holdings": 0.0, "average_max_single_name_weight": 0.0, "average_top3_weight": 0.0, "average_invested_ratio": float(daily["invested_ratio"].mean()), "average_cash_ratio": float(1.0 - daily["invested_ratio"].mean())})
            continue
        grouped = positions.groupby("date")["weight"]
        effective = grouped.apply(lambda weights: 1.0 / float((weights ** 2).sum()) if float((weights ** 2).sum()) > 0 else 0.0)
        rows.append(
            {
                "strategy_id": strategy_id,
                "average_holdings": float(daily["holdings"].mean()),
                "maximum_holdings": int(daily["holdings"].max()),
                "effective_number_of_holdings": float(effective.mean()),
                "average_max_single_name_weight": float(grouped.max().mean()),
                "average_top3_weight": float(grouped.apply(lambda weights: float(weights.nlargest(3).sum())).mean()),
                "average_invested_ratio": float(daily["invested_ratio"].mean()),
                "average_cash_ratio": float(1.0 - daily["invested_ratio"].mean()),
            }
        )
    return pd.DataFrame(rows)


def _r0_source_reproduction(source_dir: Path, result: Mapping[str, Any]) -> dict[str, Any]:
    source_summary = pd.read_csv(source_dir / "strategy_summary.csv")
    source_row = source_summary[source_summary["strategy_id"] == "S3_OVERLAPPING_TOP5"].iloc[0]
    observed = _strategy_metrics(result)
    fields = {
        "annualized_return_net": float(observed["annualized_return_net"] - source_row["annualized_return_net"]),
        "net_sharpe": float(observed["net_sharpe"] - source_row["net_sharpe"]),
        "maximum_drawdown_net": float(observed["maximum_drawdown_net"] - source_row["maximum_drawdown_net"]),
        "annual_turnover": float(observed["annual_turnover"] - source_row["annual_turnover"]),
        "cost_drag": float(observed["cost_drag"] - source_row["cost_drag"]),
    }
    source_daily = pd.read_csv(source_dir / "daily_nav.csv", parse_dates=["date"])
    source_daily = source_daily[source_daily["strategy_id"] == "S3_OVERLAPPING_TOP5"].reset_index(drop=True)
    observed_daily = result["daily"].reset_index(drop=True)
    daily_columns = ["net_equity", "gross_equity", "cash", "positions_value", "invested_ratio", "holdings", "cumulative_cost", "net_return", "gross_return"]
    same_daily = list(source_daily["date"]) == list(observed_daily["date"]) and np.allclose(source_daily[daily_columns].to_numpy(dtype=float), observed_daily[daily_columns].to_numpy(dtype=float), rtol=1e-10, atol=1e-7, equal_nan=True)
    source_trades = pd.read_csv(source_dir / "trade_ledger.csv")
    source_trades = source_trades[source_trades["strategy_id"] == "S3_OVERLAPPING_TOP5"]
    observed_trades = result["trades"]
    trade_pass = len(source_trades) == len(observed_trades) and int((source_trades["side"] == "BUY").sum()) == int((observed_trades["side"] == "BUY").sum()) and int((source_trades["side"] == "SELL").sum()) == int((observed_trades["side"] == "SELL").sum()) and np.isclose(source_trades["estimated_cost"].sum(), observed_trades["estimated_cost"].sum(), atol=1e-6)
    return {"status": "PASS" if max(abs(value) for value in fields.values()) <= 1e-9 and same_daily and trade_pass else "FAIL", "source_run": str(source_dir), "metric_deltas": fields, "same_daily_nav_and_returns": bool(same_daily), "trade_totals_pass": bool(trade_pass)}


def _reproducibility(results: Mapping[str, Mapping[str, Any]], inputs: Any) -> dict[str, Any]:
    checks: dict[str, Any] = {}
    for strategy_id in STRATEGY_ORDER:
        replay = _simulate_strategy("S3_OVERLAPPING_TOP5", inputs) if strategy_id == "R0_WEEKLY_S3" else _simulate_cadence(strategy_id, inputs)
        if strategy_id == "R0_WEEKLY_S3":
            replay = _rename_result(replay, "S3_OVERLAPPING_TOP5", strategy_id)
        first = results[strategy_id]
        checks[strategy_id] = {
            "same_orders": first["trades"].equals(replay["trades"]),
            "same_holdings": first["positions"].equals(replay["positions"]),
            "same_daily_returns": first["daily"][["date", "net_return", "gross_return"]].equals(replay["daily"][["date", "net_return", "gross_return"]]),
            "same_final_nav": float(first["daily"]["net_equity"].iloc[-1]) == float(replay["daily"]["net_equity"].iloc[-1]),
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
            rows.append({"strategy_id": strategy_id, "cost_multiplier": multiplier, "annualized_net_return": perf["annualized_return"], "sharpe": perf["sharpe"], "maximum_drawdown": perf["maximum_drawdown"], "total_return": perf["total_return"]})
    return pd.DataFrame(rows)


def _bootstrap_results(results: Mapping[str, Mapping[str, Any]]) -> pd.DataFrame:
    baseline = results["R0_WEEKLY_S3"]["daily"].set_index("date")["net_return"]
    rows: list[dict[str, Any]] = []
    for strategy_id in STRATEGY_ORDER[1:]:
        candidate = results[strategy_id]["daily"].set_index("date")["net_return"]
        delta = (candidate - baseline).dropna().to_numpy(dtype=float)
        low, high, probability = _bootstrap(delta)
        rows.append({"candidate": strategy_id, "baseline": "R0_WEEKLY_S3", "block_size": BLOCK_SIZE, "n_bootstraps": N_BOOTSTRAPS, "seed": BOOTSTRAP_SEED, "mean_daily_delta": float(delta.mean()), "ci_lower": low, "ci_upper": high, "probability_mean_gt_zero": probability, "n_days": len(delta)})
    return pd.DataFrame(rows)


def _select(summary: pd.DataFrame) -> dict[str, Any]:
    candidates = summary[summary["strategy_id"] != "R0_WEEKLY_S3"].copy()
    pass_candidates = candidates[(candidates["deployment_fit"] == "PASS") & candidates["min_alpha_retention_gate"]]
    near_candidates = candidates[(candidates["deployment_fit"] == "NEAR") & (candidates["sharpe_retention"] >= 0.80) & (candidates["return_retention"] >= 0.75) & (candidates["drawdown_ratio"] <= 1.0 + 0.05 / abs(float(summary.loc[summary.strategy_id == "R0_WEEKLY_S3", "maximum_drawdown_net"].iloc[0])))]
    if not pass_candidates.empty:
        selected = pass_candidates.sort_values(["average_orders_per_month", "average_unique_names_per_month"]).iloc[0]["strategy_id"]
        outcome = selected
        reason = "A PASS deployment-fit candidate passed all minimum alpha-retention gates."
    elif not near_candidates.empty:
        selected = near_candidates.sort_values(["average_orders_per_month", "average_unique_names_per_month"]).iloc[0]["strategy_id"]
        outcome = selected
        reason = "No PASS candidate qualified; a NEAR candidate met the stricter retention thresholds."
    else:
        selected = "NO_QUALIFIED_LOW_FREQUENCY_STRUCTURE"
        outcome = selected
        reason = "No deployment-friendly cadence preserved the required economic retention."
    deployment_friendly = candidates[candidates["deployment_fit"].isin(["PASS", "NEAR"])]
    incompatible = bool(deployment_friendly.empty or not deployment_friendly["min_alpha_retention_gate"].any())
    return {"DeploymentStructure_v2": outcome, "LOW_FREQUENCY_TARGET_INCOMPATIBLE_WITH_CURRENT_SIGNAL_HORIZON": incompatible, "reason": reason, "promotion_recommendation": "Do not change production aliases; no cadence is promoted automatically.", "candidate_decisions": candidates[["strategy_id", "deployment_fit", "return_retention", "sharpe_retention", "drawdown_ratio", "min_alpha_retention_gate"]].to_dict("records")}


def _write_report(output_dir: Path, inputs: Any, summary: pd.DataFrame, activity: pd.DataFrame, year: pd.DataFrame, staleness: pd.DataFrame, alpha: pd.DataFrame, concentration: pd.DataFrame, cost_stress: pd.DataFrame, bootstrap: pd.DataFrame, accounting: pd.DataFrame, repro: Mapping[str, Any], selection: Mapping[str, Any]) -> None:
    def table(frame: pd.DataFrame) -> str:
        return frame.to_markdown(index=False, floatfmt=".6f") if not frame.empty else "(empty)"
    report = f"""# Low-Frequency Deployment Qualification v2

TASK_STATUS = `COMPLETE`
DeploymentStructure_v2 = `{selection['DeploymentStructure_v2']}`
LOW_FREQUENCY_TARGET_INCOMPATIBLE_WITH_CURRENT_SIGNAL_HORIZON = `{str(selection['LOW_FREQUENCY_TARGET_INCOMPATIBLE_WITH_CURRENT_SIGNAL_HORIZON']).upper()}`
promotion_recommendation = `{selection['promotion_recommendation']}`

## A. Executive conclusion

{selection['reason']}

## B. Frozen prediction audit

Prediction hash: `{inputs.prediction_hash}`; source: `{inputs.prediction_reference['source_run']}`; rows: `{inputs.prediction_reference['row_count']}`; dates: `{inputs.prediction_reference['date_start']}` to `{inputs.prediction_reference['date_end']}`; RankIC: `{inputs.prediction_reference['aggregate_oof_rank_ic']:.8f}`; model training: `NO`.

## C. Exact strategy definitions

- R0: Weekly Tuesday S3, two 50% overlapping Top5 cohorts.
- R1: Every second Tuesday anchor, non-overlapping Top5.
- R2: Every fourth Tuesday anchor, non-overlapping Top5.
- R3: Every second Tuesday anchor, two 50% Top5 cohorts, each held four weeks.

## D. Main deployment comparison

{table(activity[['strategy_id','average_orders_per_month','median_orders_per_month','months_le_4_orders','average_unique_names_per_month','average_notional_turnover_per_month']])}

## E. Main economic comparison

{table(summary[['strategy_id','annualized_return_net','annualized_return_gross','net_sharpe','gross_sharpe','maximum_drawdown_net','calmar_net','annual_turnover','cost_drag','deployment_fit']])}

## F. Economic-retention analysis

{table(summary[['strategy_id','return_retention','sharpe_retention','drawdown_ratio','turnover_ratio','order_ratio','min_alpha_retention_gate']])}

## G. Year-level robustness

{table(year)}

## H. Trading-activity analysis

Orders, unique instruments, rebalance cadence and notional turnover are separated.  Rebalance events are not counted as trades.

## I. Holding duration

See `holding_duration.csv`; R3 cohort duration is in `cohort_expiry_audit.csv`.

Concentration diagnostics:

{table(concentration)}

## J. Signal staleness / alpha retention

{table(staleness)}

{table(alpha)}

## K. Turnover / costs

See `turnover_summary.csv`; notional turnover is distinct from order count.

## L. Cost stress

{table(cost_stress)}

## M. Bootstrap

{table(bootstrap)}

## N. Accounting / reproducibility

Reproducibility: `{repro['status']}`
R0 source reproduction: `{repro['r0_source_reproduction']['status']}`

{table(accounting)}

## O. Final deployment decision

DeploymentStructure_v2 = `{selection['DeploymentStructure_v2']}`
LOW_FREQUENCY_TARGET_INCOMPATIBLE_WITH_CURRENT_SIGNAL_HORIZON = `{str(selection['LOW_FREQUENCY_TARGET_INCOMPATIBLE_WITH_CURRENT_SIGNAL_HORIZON']).upper()}`

## P. Limitations

Static CSI300 universe, PIT nominal-price filter remains BLOCKED, fixed Tuesday anchor, exactly four preregistered cadences, short-horizon frozen predictions, five-year OOF sample, and no event-trigger/no-trade-zone logic tested.

## Q. Next task

Recommend one event-trigger / no-trade-zone research task using the frozen economic champion.  Do not execute it in this run.
"""
    (output_dir / "report.md").write_text(report, encoding="utf-8")


def run_full(*, output_dir: Path, prediction_run: Path = PREDICTION_RUN, source_dir: Path = CONFIRMED_S3_SOURCE) -> Path:
    output_dir.mkdir(parents=True, exist_ok=False)
    source_manifest = json.loads((source_dir / "manifest.json").read_text(encoding="utf-8"))
    inputs = _load_inputs(prediction_run)
    if inputs.prediction_hash != source_manifest["prediction_hash"]:
        raise RuntimeError("PREDICTION_REPRODUCIBILITY_FAILURE")
    results = _simulate_all(inputs)
    r0_reproduction = _r0_source_reproduction(source_dir, results["R0_WEEKLY_S3"])
    if r0_reproduction["status"] != "PASS":
        raise RuntimeError(f"R0_REPRODUCIBILITY_FAILURE: {r0_reproduction}")
    activity, activity_detail = _monthly_activity(results, inputs.calendar)
    summary = _performance_metrics(results, activity)
    year = _year_results(results, activity_detail)
    holding = _holding_duration(results, inputs)
    staleness, alpha = _signal_staleness(results, inputs)
    concentration = _concentration(results)
    accounting = _accounting(results)
    repro = _reproducibility(results, inputs)
    repro["r0_source_reproduction"] = r0_reproduction
    if repro["status"] != "PASS" or not bool((accounting["status"] == "PASS").all()):
        raise RuntimeError(f"REPRODUCIBILITY_OR_ACCOUNTING_FAILURE: {repro} {accounting.to_dict('records')}")
    cost_stress = _cost_stress(results)
    bootstrap = _bootstrap_results(results)
    r3_cohort_reconciliation, _, _ = _s3_cohort_reconciliation(inputs, results["R3_BIWEEKLY_OVERLAPPING_TOP5"])
    r3_expiry, r3_expiry_status = _cohort_expiry_audit(inputs, results["R3_BIWEEKLY_OVERLAPPING_TOP5"])
    if r3_expiry_status["status"] != "PASS":
        raise RuntimeError(f"ACCOUNTING_EXECUTION_BUG: {r3_expiry_status}")
    selection = _select(summary)
    all_daily = pd.concat([results[s]["daily"] for s in STRATEGY_ORDER], ignore_index=True)
    all_trades = pd.concat([results[s]["trades"] for s in STRATEGY_ORDER], ignore_index=True)
    all_positions = pd.concat([results[s]["positions"] for s in STRATEGY_ORDER], ignore_index=True)
    all_cohorts = results["R3_BIWEEKLY_OVERLAPPING_TOP5"]["cohort_ledger"]
    cohort_duration = _cohort_duration(inputs, all_cohorts)
    all_drawdowns = pd.concat([_drawdown_table(results[s]["daily"]).assign(strategy_id=s) for s in STRATEGY_ORDER], ignore_index=True)
    all_daily.to_csv(output_dir / "daily_nav.csv", index=False)
    all_daily[["strategy_id", "date", "net_return", "gross_return", "benchmark_return", "cumulative_cost"]].to_csv(output_dir / "daily_returns.csv", index=False)
    all_positions.to_csv(output_dir / "daily_holdings.csv", index=False)
    all_trades.to_csv(output_dir / "trade_ledger.csv", index=False)
    summary.to_csv(output_dir / "strategy_summary.csv", index=False)
    year.to_csv(output_dir / "year_results.csv", index=False)
    activity_detail.to_csv(output_dir / "monthly_unique_names_traded.csv", index=False)
    activity.to_csv(output_dir / "monthly_trading_activity.csv", index=False)
    summary[["strategy_id", "annual_turnover", "average_one_way_turnover_per_rebalance", "total_traded_notional", "average_traded_notional_per_rebalance", "total_estimated_cost", "cost_drag"]].to_csv(output_dir / "turnover_summary.csv", index=False)
    holding.to_csv(output_dir / "holding_duration.csv", index=False)
    cohort_duration.to_csv(output_dir / "cohort_duration.csv", index=False)
    concentration.to_csv(output_dir / "concentration_diagnostics.csv", index=False)
    staleness.to_csv(output_dir / "signal_staleness.csv", index=False)
    alpha.to_csv(output_dir / "alpha_retention_by_age.csv", index=False)
    cost_stress.to_csv(output_dir / "cost_stress.csv", index=False)
    bootstrap.to_csv(output_dir / "economic_bootstrap.csv", index=False)
    summary[["strategy_id", "deployment_fit", "average_orders_per_month", "median_orders_per_month", "average_unique_names_per_month", "return_retention", "sharpe_retention", "drawdown_ratio", "turnover_ratio", "order_ratio", "min_alpha_retention_gate"]].to_csv(output_dir / "deployment_fit.csv", index=False)
    pd.DataFrame([r3_expiry_status]).to_csv(output_dir / "cohort_expiry_audit.csv", index=False)
    all_cohorts.to_csv(output_dir / "cohort_ledger.csv", index=False)
    r3_cohort_reconciliation.to_csv(output_dir / "cohort_reconciliation.csv", index=False)
    all_drawdowns.to_csv(output_dir / "drawdown_diagnostics.csv", index=False)
    accounting.to_csv(output_dir / "accounting_reconciliation.csv", index=False)
    _write_json(output_dir / "reproducibility_results.json", repro)
    _write_json(output_dir / "r0_reproduction.json", r0_reproduction)
    _write_json(output_dir / "deployment_selection.json", selection)
    _write_json(output_dir / "prediction_reference.json", inputs.prediction_reference)
    (output_dir / "prediction_hash.txt").write_text(inputs.prediction_hash + "\n", encoding="utf-8")
    _write_json(output_dir / "strategy_definitions.json", {"R0": "Weekly S3 reference", "R1": "Biweekly Top5", "R2": "Four-week Top5", "R3": "Biweekly two-cohort overlapping Top5", "allowed_structures": list(STRATEGY_ORDER)})
    _write_json(output_dir / "resolved_config.json", {"source_experiment": str(source_dir), "prediction_run": str(prediction_run), "factor_library": "Alpha158 + AMIHUD20 + IVOL20", "model_family": "LightGBM Regression", "capacity": {"max_depth": 6, "num_leaves": 31}, "training_window": "EXPANDING", "evaluation_period": [VALIDATION_START, VALIDATION_END], "weekly_anchor": "Tuesday", "cadence_indices": CADENCE_INDEX, "execution": {"price": "next_open", "delay": 1, "t1": True, "lot_size": 100}, "cost": COST_CONFIG, "PRICE_LT_100_FILTER_STATUS": "BLOCKED", "no_model_retraining": True})
    manifest = {**_git_metadata(), "schema_version": "low_frequency_deployment_v2", "run_id": output_dir.name, "task_status": "COMPLETE", "prediction_hash": inputs.prediction_hash, "allowed_structures": list(STRATEGY_ORDER), "r0_reproduction_status": r0_reproduction["status"], "reproducibility_status": repro["status"], "accounting_status": accounting.set_index("strategy_id")["status"].to_dict(), "r3_expiry_status": r3_expiry_status, "PRICE_LT_100_FILTER_STATUS": "BLOCKED", **selection, "no_production_alias_change": True}
    _write_json(output_dir / "manifest.json", manifest)
    _write_report(output_dir, inputs, summary, activity, year, staleness, alpha, concentration, cost_stress, bootstrap, accounting, repro, selection)
    return output_dir


def main(argv: list[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description="Run low-frequency deployment qualification v2")
    parser.add_argument("--prediction-run", type=Path, default=PREDICTION_RUN)
    parser.add_argument("--source-dir", type=Path, default=CONFIRMED_S3_SOURCE)
    parser.add_argument("--output-root", type=Path, default=Path("experiment_store"))
    args = parser.parse_args(argv)
    output_dir = _new_output_dir(args.output_root, "low_frequency_deployment_v2")
    result = run_full(output_dir=output_dir, prediction_run=args.prediction_run, source_dir=args.source_dir)
    print(f"[low-frequency-v2] completed: {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["STRATEGY_ORDER", "main", "run_full"]
