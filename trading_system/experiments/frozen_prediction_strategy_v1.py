"""Strategy-structure research on the frozen expanding-window predictions.

This module is intentionally downstream-only.  It reads the approved W0 OOF
prediction artifact and market prices, then compares exactly four portfolio
construction rules.  No factor or model code is called from the strategy
simulation.
"""

from __future__ import annotations

import hashlib
import json
import math
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import numpy as np
import pandas as pd

from trading_system.benchmark import load_csi300_from_akshare
from trading_system.contracts.hashes import dataframe_hash
from trading_system.data import load_market_data
from trading_system.experiments.factor_family_challenger import (
    BLOCK_SIZE,
    BOOTSTRAP_SEED,
    N_BOOTSTRAPS,
    _bootstrap_ci,
    _prepare_raw,
)
from trading_system.experiments.factor_library_v2 import _new_output_dir
from trading_system.backtest.cost import CostConfig
from trading_system.backtest.engine import BacktestConfig, BacktestEngine
from trading_system.backtest.tradability import build_tradability_panel


PREDICTION_RUN = Path("experiment_store/training_window_concept_drift_v3_20260822_124946")
VALIDATION_START = "2021-01-01"
VALIDATION_END = "2025-12-31"
REFERENCE_RANK_IC = 0.0438049192079533
STRATEGY_ORDER = ("S0_WEEKLY_TOP5", "S1_WEEKLY_TOP10", "S2_BUFFERED_TOP5", "S3_OVERLAPPING_TOP5")
STRATEGY_LABELS = {
    "S0_WEEKLY_TOP5": "Weekly Top5",
    "S1_WEEKLY_TOP10": "Weekly Top10",
    "S2_BUFFERED_TOP5": "Buffered Top5 (entry 5 / retain 10)",
    "S3_OVERLAPPING_TOP5": "Overlapping Top5 (2 cohorts)",
}
INITIAL_CAPITAL = 10_000_000.0
RISK_FREE_RATE = 0.03
EXECUTION_CONFIG = {
    "decision_time": "close",
    "execution_delay_days": 1,
    "execution_price": "next_open",
    "enable_t1": True,
    "lot_size": 100,
    "limit_rule": "cn_equity",
    "suspension_policy": "cannot_trade",
    "missing_price_policy": "skip",
}
COST_CONFIG = {
    "commission_rate": 0.0003,
    "stamp_tax_rate": 0.001,
    "slippage_rate": 0.001,
    "min_commission": 5.0,
}


@dataclass
class FrozenInputs:
    predictions: pd.DataFrame
    prices: pd.DataFrame
    price_by_date: dict[pd.Timestamp, pd.DataFrame]
    tradability: Any
    benchmark_returns: pd.Series
    calendar: pd.DatetimeIndex
    anchors: pd.DatetimeIndex
    prediction_hash: str
    prediction_reference: dict[str, Any]
    price_reference: dict[str, Any]


def _json_default(value: object) -> object:
    if isinstance(value, (np.integer, np.floating)):
        return value.item()
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if isinstance(value, np.ndarray):
        return value.tolist()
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


def _stable_file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _weekly_anchors(calendar: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Use the canonical Tuesday anchor, shifting forward for Tuesday holidays."""
    dates = pd.DatetimeIndex(calendar).sort_values().unique()
    anchors: list[pd.Timestamp] = []
    for _, group in pd.Series(dates, index=dates).groupby(dates.to_period("W-SUN")):
        week = pd.DatetimeIndex(group.index).sort_values()
        after_monday = week[week.weekday >= 1]
        anchors.append(pd.Timestamp(after_monday[0] if len(after_monday) else week[0]))
    return pd.DatetimeIndex(sorted(set(anchors)))


def _safe_spearman(left: np.ndarray, right: np.ndarray) -> float:
    valid = np.isfinite(left) & np.isfinite(right)
    if valid.sum() < 3:
        return np.nan
    x = left[valid]
    y = right[valid]
    if np.unique(x).size < 2 or np.unique(y).size < 2:
        return np.nan
    return float(pd.Series(x).rank().corr(pd.Series(y).rank()))


def _load_frozen_predictions(prediction_run: Path) -> tuple[pd.DataFrame, dict[str, Any], str]:
    source = prediction_run / "prediction_artifacts" / "W0_EXPANDING.csv.gz"
    if not source.exists():
        raise FileNotFoundError(f"frozen expanding prediction artifact missing: {source}")
    raw = pd.read_csv(source, compression="gzip", parse_dates=["date"])
    required = {"date", "symbol", "prediction", "label", "fold", "seed", "window"}
    missing = sorted(required - set(raw.columns))
    if missing:
        raise RuntimeError(f"frozen prediction artifact missing columns: {missing}")
    if raw["window"].nunique() != 1 or raw["window"].iloc[0] != "W0_EXPANDING":
        raise RuntimeError("prediction artifact is not W0_EXPANDING")
    if set(raw["seed"].unique()) != {17, 42, 2026}:
        raise RuntimeError("frozen prediction artifact has an unexpected seed set")
    counts = raw.groupby(["date", "symbol"], sort=False)["seed"].nunique()
    if (counts != 3).any():
        raise RuntimeError("frozen prediction artifact is incomplete across seeds")
    grouped = (
        raw.groupby(["date", "symbol"], sort=True)
        .agg(
            score=("prediction", "mean"),
            label=("label", "first"),
            fold=("fold", "first"),
        )
        .reset_index()
    )
    grouped["instrument"] = grouped.pop("symbol").astype(str)
    grouped["prediction_source"] = "training_window_concept_drift_v3/W0_EXPANDING"
    grouped["source_seeds"] = "17,42,2026"
    grouped["aggregation_method"] = "arithmetic_mean_across_seeds"
    grouped = grouped[
        [
            "date",
            "instrument",
            "score",
            "label",
            "fold",
            "prediction_source",
            "source_seeds",
            "aggregation_method",
        ]
    ].sort_values(["date", "instrument"]).reset_index(drop=True)
    indexed = grouped.set_index(["date", "instrument"])
    prediction_hash = dataframe_hash(indexed)
    daily_ic = []
    for _, frame in grouped.groupby("date", sort=True):
        daily_ic.append(_safe_spearman(frame["score"].to_numpy(), frame["label"].to_numpy()))
    rank_ic = float(np.nanmean(daily_ic))
    if abs(rank_ic - REFERENCE_RANK_IC) > 0.001:
        raise RuntimeError(
            f"PREDICTION_REPRODUCIBILITY_FAILURE: aggregate RankIC={rank_ic:.8f}"
        )
    reference = {
        "source_run": str(prediction_run),
        "source_file": str(source),
        "source_file_sha256": _stable_file_hash(source),
        "prediction_hash": prediction_hash,
        "row_count": int(len(grouped)),
        "date_start": grouped["date"].min(),
        "date_end": grouped["date"].max(),
        "date_count": int(grouped["date"].nunique()),
        "instrument_count": int(grouped["instrument"].nunique()),
        "coverage": 1.0,
        "source_seeds": [17, 42, 2026],
        "aggregation_method": "arithmetic_mean_across_seeds",
        "aggregate_oof_rank_ic": rank_ic,
        "approved_oof_rank_ic": REFERENCE_RANK_IC,
        "rank_ic_difference": rank_ic - REFERENCE_RANK_IC,
    }
    return grouped, reference, prediction_hash


def _load_inputs(prediction_run: Path) -> FrozenInputs:
    predictions, prediction_reference, prediction_hash = _load_frozen_predictions(prediction_run)
    raw = _prepare_raw(load_market_data("csi300"))
    raw.index = raw.index.set_names(["date", "symbol"])
    raw.index = pd.MultiIndex.from_arrays(
        [
            pd.to_datetime(raw.index.get_level_values("date")),
            raw.index.get_level_values("symbol").astype(str),
        ],
        names=["date", "symbol"],
    )
    raw = raw[
        (raw.index.get_level_values("date") >= pd.Timestamp(VALIDATION_START))
        & (raw.index.get_level_values("date") <= pd.Timestamp(VALIDATION_END))
    ].sort_index()
    if raw.empty:
        raise RuntimeError("canonical csi300 price panel is empty")
    calendar = pd.DatetimeIndex(raw.index.get_level_values("date").unique()).sort_values()
    if not predictions["date"].isin(calendar).all():
        raise RuntimeError("prediction dates are not covered by the canonical price calendar")
    benchmark = load_csi300_from_akshare(
        VALIDATION_START,
        VALIDATION_END,
        trading_calendar=calendar,
    )
    price_panel = raw.copy()
    price_panel.index = price_panel.index.set_names(["datetime", "instrument"])
    tradability = build_tradability_panel(price_panel)
    price_by_date = {
        pd.Timestamp(date): frame.droplevel("datetime").copy()
        for date, frame in price_panel.groupby(level="datetime", sort=True)
    }
    price_reference = {
        "source": "qlib_market_data_csi300",
        "rows": int(len(raw)),
        "date_start": calendar.min(),
        "date_end": calendar.max(),
        "date_count": int(len(calendar)),
        "instrument_count": int(raw.index.get_level_values("symbol").nunique()),
        "columns": list(raw.columns),
        "data_hash": dataframe_hash(price_panel),
        "pit_nominal_price_filter_status": "BLOCKED",
    }
    return FrozenInputs(
        predictions=predictions,
        prices=raw,
        price_by_date=price_by_date,
        tradability=tradability,
        benchmark_returns=benchmark.returns.reindex(calendar),
        calendar=calendar,
        anchors=_weekly_anchors(calendar),
        prediction_hash=prediction_hash,
        prediction_reference=prediction_reference,
        price_reference=price_reference,
    )


def _ranked_scores(frame: pd.DataFrame, price_frame: pd.DataFrame) -> pd.DataFrame:
    scores = frame.copy()
    scores = scores[np.isfinite(scores["score"])]
    available = pd.to_numeric(price_frame.get("close"), errors="coerce")
    scores = scores[scores["instrument"].isin(available.index[available > 0])].copy()
    scores = scores.sort_values(["score", "instrument"], ascending=[False, True]).reset_index(drop=True)
    scores["rank"] = np.arange(1, len(scores) + 1)
    scores["score_percentile"] = scores["rank"] / max(1, len(scores))
    return scores


def _target_from_names(names: list[str], sleeve_weight: float = 1.0) -> dict[str, float]:
    if not names:
        return {}
    weight = sleeve_weight / len(names)
    return {str(name): float(weight) for name in names}


def _target_context(
    strategy_id: str,
    signal_date: pd.Timestamp,
    ranked: pd.DataFrame,
    actual_positions: set[str],
    state: dict[str, Any],
    anchor_index: int,
    anchors: pd.DatetimeIndex,
) -> tuple[dict[str, float], dict[str, Any], dict[str, Any]]:
    by_name = ranked.set_index("instrument")
    top5 = ranked.head(5)["instrument"].tolist()
    top10 = ranked.head(10)["instrument"].tolist()
    cohort_map: dict[str, str] = {}
    active_cohorts: list[dict[str, Any]] = []
    retained_count = 0
    if strategy_id == "S0_WEEKLY_TOP5":
        target = _target_from_names(top5)
        reason = {name: "NEW_ENTRY" for name in target}
    elif strategy_id == "S1_WEEKLY_TOP10":
        names = ranked.head(10)["instrument"].tolist()
        target = _target_from_names(names)
        reason = {name: "NEW_ENTRY" for name in target}
    elif strategy_id == "S2_BUFFERED_TOP5":
        retained = [name for name in actual_positions if name in by_name.index and int(by_name.loc[name, "rank"]) <= 10]
        retained = sorted(retained, key=lambda name: (int(by_name.loc[name, "rank"]), name))[:5]
        retained_count = len(retained)
        additions = [name for name in top10 if name not in retained and name not in actual_positions]
        names = retained + additions[: max(0, 5 - len(retained))]
        target = _target_from_names(names)
        reason = {name: ("BUFFER_RETAIN" if name in retained else "NEW_ENTRY") for name in target}
    else:
        cohort_id = f"S3_COHORT_{anchor_index + 1:03d}"
        expiry = anchors[anchor_index + 2] if anchor_index + 2 < len(anchors) else pd.NaT
        new_cohort = {
            "cohort_id": cohort_id,
            "cohort_start": signal_date,
            "cohort_expiry": expiry,
            "anchor_index": anchor_index,
            "instruments": top5,
        }
        state.setdefault("cohorts", []).append(new_cohort)
        state["cohorts"] = state["cohorts"][-2:]
        active_cohorts = list(reversed(state["cohorts"]))
        target = {}
        for age, cohort in enumerate(active_cohorts):
            sleeve = 1.0 if len(active_cohorts) == 1 else 0.5
            for name in cohort["instruments"]:
                target[name] = target.get(name, 0.0) + sleeve / len(cohort["instruments"])
                cohort_map[name] = "+".join(
                    item["cohort_id"] for item in active_cohorts if name in item["instruments"]
                )
        reason = {name: "NEW_ENTRY" for name in target}
    previous = set(actual_positions)
    current = set(target)
    for name in previous - current:
        if strategy_id == "S2_BUFFERED_TOP5":
            if name not in by_name.index:
                reason[name] = "INELIGIBLE_EXIT"
            else:
                reason[name] = "BUFFER_EXIT"
        elif strategy_id == "S3_OVERLAPPING_TOP5":
            reason[name] = "COHORT_EXPIRE"
        else:
            reason[name] = "REBALANCE_EXIT"
    for name in previous & current:
        if not math.isclose(float(state.get("previous_target", {}).get(name, 0.0)), float(target[name]), rel_tol=0.0, abs_tol=1e-12):
            reason[name] = "TARGET_REBALANCE"
    selected = ranked[ranked["instrument"].isin(current)].copy()
    retained_rank_6_10 = [name for name in current if name in actual_positions and name in by_name.index and 6 <= int(by_name.loc[name, "rank"]) <= 10]
    diagnostics = {
        "strategy_id": strategy_id,
        "signal_date": signal_date,
        "selected_count": len(current),
        "mean_selected_score": float(selected["score"].mean()) if len(selected) else np.nan,
        "mean_selected_score_percentile": float(selected["score_percentile"].mean()) if len(selected) else np.nan,
        "mean_selected_rank": float(selected["rank"].mean()) if len(selected) else np.nan,
        "worst_selected_rank": int(selected["rank"].max()) if len(selected) else np.nan,
        "selected_label_mean": float(selected["label"].mean()) if len(selected) else np.nan,
        "universe_label_mean": float(ranked["label"].mean()) if len(ranked) else np.nan,
        "retained_rank_6_10_fraction": float(len(retained_rank_6_10) / max(1, retained_count)) if strategy_id == "S2_BUFFERED_TOP5" else np.nan,
        "previous_holdings": len(previous),
        "target_holdings": len(current),
        "changed_names": len(previous.symmetric_difference(current)),
        "change_event": bool(previous.symmetric_difference(current)),
    }
    if strategy_id == "S3_OVERLAPPING_TOP5":
        diagnostics["cohort_age_0_mean_rank"] = float(ranked[ranked["instrument"].isin(active_cohorts[0]["instruments"])]["rank"].mean()) if active_cohorts else np.nan
        diagnostics["cohort_age_1_mean_rank"] = float(ranked[ranked["instrument"].isin(active_cohorts[1]["instruments"])]["rank"].mean()) if len(active_cohorts) > 1 else np.nan
        diagnostics["active_cohort_count"] = len(active_cohorts)
    else:
        diagnostics["cohort_age_0_mean_rank"] = np.nan
        diagnostics["cohort_age_1_mean_rank"] = np.nan
        diagnostics["active_cohort_count"] = np.nan
    state["previous_target"] = dict(target)
    context = {
        "signal_date": signal_date,
        "target": target,
        "reason": reason,
        "cohort_map": cohort_map,
        "cohorts": active_cohorts,
        "previous_positions": previous,
    }
    return target, context, diagnostics


def _positions_frame(engine: BacktestEngine, date: pd.Timestamp, price_frame: pd.DataFrame) -> list[dict[str, Any]]:
    total = engine._calculate_portfolio_value(price_frame)
    rows: list[dict[str, Any]] = []
    for instrument, position in engine.positions.items():
        price = engine._get_valuation_price(instrument, price_frame, position)
        value = position["volume"] * price
        rows.append(
            {
                "date": date,
                "instrument": instrument,
                "volume": position["volume"],
                "value": value,
                "weight": value / total if total > 0 else 0.0,
            }
        )
    return rows


def _simulate_strategy(
    strategy_id: str,
    inputs: FrozenInputs,
    *,
    cost_multiplier: float = 1.0,
) -> dict[str, Any]:
    cost = CostConfig(**{key: value * cost_multiplier if key != "min_commission" else value * cost_multiplier for key, value in COST_CONFIG.items()})
    config = BacktestConfig(
        initial_capital=INITIAL_CAPITAL,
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
    anchor_set = set(inputs.anchors)
    next_date = {inputs.calendar[i]: inputs.calendar[i + 1] for i in range(len(inputs.calendar) - 1)}
    pending: dict[pd.Timestamp, dict[str, Any]] = {}
    state: dict[str, Any] = {"previous_target": {}}
    diagnostics: list[dict[str, Any]] = []
    contexts: dict[pd.Timestamp, dict[str, Any]] = {}
    position_rows: list[dict[str, Any]] = []
    daily_rows: list[dict[str, Any]] = []

    for anchor_index, date in enumerate(inputs.calendar):
        date = pd.Timestamp(date)
        price_frame = inputs.price_by_date[date]
        if date in pending:
            context = pending.pop(date)
            pre_trade_equity = engine._calculate_portfolio_value(price_frame)
            context["execution_date"] = date
            context["pre_trade_equity"] = pre_trade_equity
            contexts[date] = context
            try:
                tradability_day = inputs.tradability.frame.xs(date, level="datetime")
            except KeyError:
                tradability_day = None
            engine.update_positions(context["target_series"], price_frame, str(date), tradability=tradability_day)
        if date in anchor_set and date in prediction_by_date:
            ranked = _ranked_scores(prediction_by_date[date], price_frame)
            target, context, diag = _target_context(
                strategy_id,
                date,
                ranked,
                set(engine.positions),
                state,
                int(inputs.anchors.get_loc(date)),
                inputs.anchors,
            )
            context["target_series"] = pd.Series(target, dtype=float)
            context["target"] = target
            diagnostics.append(diag)
            execution_date = next_date.get(date)
            if execution_date is not None:
                pending[execution_date] = context
        total = engine._calculate_portfolio_value(price_frame)
        positions_value = total - engine.cash
        position_rows.extend(_positions_frame(engine, date, price_frame))
        cumulative_cost = float(engine.recorder.to_dataframes()["trades"].get("cost", pd.Series(dtype=float)).sum())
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
    trades = engine.recorder.to_dataframes()["trades"].copy()
    constraints = engine.recorder.to_dataframes()["constraint_events"].copy()
    if not trades.empty:
        trades["date"] = pd.to_datetime(trades["date"])
        context_rows: list[dict[str, Any]] = []
        for row in trades.to_dict("records"):
            context = contexts.get(pd.Timestamp(row["date"]), {})
            instrument = str(row["instrument"])
            target = context.get("target", {})
            reason = context.get("reason", {}).get(instrument, "TARGET_REBALANCE")
            pre_equity = float(context.get("pre_trade_equity", INITIAL_CAPITAL))
            target_weight = float(target.get(instrument, 0.0))
            signed = float(row["amount"]) / max(pre_equity, 1.0)
            if row["action"] == "sell":
                signed *= -1.0
            matching_cohorts = [
                cohort for cohort in context.get("cohorts", [])
                if instrument in cohort.get("instruments", [])
            ]
            context_rows.append(
                {
                    "signal_date": context.get("signal_date", pd.NaT),
                    "execution_date": pd.Timestamp(row["date"]),
                    "instrument": instrument,
                    "side": "BUY" if row["action"] == "buy" else "SELL",
                    "executed_volume": int(row["volume"]),
                    "executed_notional": float(row["amount"]),
                    "pre_trade_equity": pre_equity,
                    "target_weight": target_weight,
                    "executed_weight": abs(signed),
                    "signed_executed_weight": signed,
                    "execution_price": float(row["price"]),
                    "estimated_cost": float(row["cost"]),
                    "reason": reason,
                    "strategy_id": strategy_id,
                    "cohort_id": context.get("cohort_map", {}).get(instrument, ""),
                    "cohort_start": "|".join(str(cohort["cohort_start"]) for cohort in matching_cohorts),
                    "cohort_expiry": "|".join(str(cohort["cohort_expiry"]) for cohort in matching_cohorts),
                    "execution_status": "EXECUTED",
                }
            )
        ledger = pd.DataFrame(context_rows)
    else:
        ledger = pd.DataFrame(
            columns=[
                "signal_date", "execution_date", "instrument", "side", "target_weight",
                "executed_weight", "signed_executed_weight", "execution_price", "estimated_cost",
                "executed_volume", "executed_notional", "pre_trade_equity", "reason", "strategy_id",
                "cohort_id", "cohort_start", "cohort_expiry", "execution_status",
            ]
        )
    if strategy_id == "S3_OVERLAPPING_TOP5":
        cohort_rows: list[dict[str, Any]] = []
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
        cohort_ledger = pd.DataFrame(cohort_rows).drop_duplicates()
    else:
        cohort_ledger = pd.DataFrame(
            columns=["strategy_id", "cohort_id", "cohort_age", "cohort_start", "cohort_expiry", "instrument", "rank", "sleeve_weight"]
        )
    positions_frame = pd.DataFrame(position_rows)
    if not positions_frame.empty:
        positions_frame.insert(0, "strategy_id", strategy_id)
    return {
        "strategy_id": strategy_id,
        "daily": daily,
        "trades": ledger,
        "constraints": constraints,
        "positions": positions_frame,
        "diagnostics": pd.DataFrame(diagnostics),
        "cohort_ledger": cohort_ledger,
    }


def _performance(equity: pd.Series, returns: pd.Series) -> dict[str, float]:
    equity = pd.to_numeric(equity, errors="coerce").dropna()
    returns = pd.to_numeric(returns, errors="coerce").fillna(0.0)
    n = max(1, int((returns != 0).sum()))
    total = float(equity.iloc[-1] / equity.iloc[0] - 1.0)
    annual_return = float((1.0 + total) ** (252.0 / n) - 1.0) if 1.0 + total > 0 else -1.0
    annual_vol = float(returns.std(ddof=1) * np.sqrt(252)) if len(returns) > 1 else 0.0
    sharpe = float((annual_return - RISK_FREE_RATE) / annual_vol) if annual_vol > 0 else 0.0
    drawdown = equity / equity.cummax() - 1.0
    max_dd = float(drawdown.min())
    calmar = float(annual_return / abs(max_dd)) if max_dd < 0 else np.nan
    return {
        "annualized_return": annual_return,
        "annualized_volatility": annual_vol,
        "sharpe": sharpe,
        "maximum_drawdown": max_dd,
        "calmar": calmar,
        "total_return": total,
    }


def _holding_durations(positions: pd.DataFrame, calendar: pd.DatetimeIndex) -> pd.DataFrame:
    if positions.empty:
        return pd.DataFrame(columns=["instrument", "start_date", "end_date", "holding_days"])
    presence = positions.assign(present=True).drop_duplicates(["date", "instrument"])
    present_map = {(pd.Timestamp(row.date), str(row.instrument)) for row in presence.itertuples()}
    rows: list[dict[str, Any]] = []
    for instrument in sorted({item[1] for item in present_map}):
        dates = [date for date in calendar if (date, instrument) in present_map]
        if not dates:
            continue
        start = dates[0]
        previous = dates[0]
        for date in dates[1:] + [None]:
            contiguous = date is not None and calendar.get_loc(date) == calendar.get_loc(previous) + 1
            if contiguous:
                previous = date
                continue
            rows.append(
                {
                    "instrument": instrument,
                    "start_date": start,
                    "end_date": previous,
                    "holding_days": int(calendar.get_loc(previous) - calendar.get_loc(start) + 1),
                }
            )
            if date is not None:
                start = date
                previous = date
    return pd.DataFrame(rows)


def _drawdown_table(daily: pd.DataFrame) -> pd.DataFrame:
    equity = daily.set_index("date")["net_equity"].sort_index()
    drawdown = equity / equity.cummax() - 1.0
    rows: list[dict[str, Any]] = []
    in_dd = False
    start = None
    trough = None
    trough_value = 0.0
    for date, value in drawdown.items():
        if value < 0 and not in_dd:
            in_dd = True
            start = date
            trough = date
            trough_value = float(value)
        elif value < 0 and in_dd and value < trough_value:
            trough = date
            trough_value = float(value)
        elif value >= 0 and in_dd:
            rows.append({"record_type": "drawdown", "start": start, "trough": trough, "recovery": date, "duration_days": int((date - start).days), "drawdown": trough_value})
            in_dd = False
    if in_dd:
        rows.append({"record_type": "drawdown", "start": start, "trough": trough, "recovery": pd.NaT, "duration_days": int((daily["date"].iloc[-1] - start).days), "drawdown": trough_value})
    result = pd.DataFrame(rows)
    if result.empty:
        return pd.DataFrame(columns=["strategy_id", "record_type", "rank", "start", "trough", "recovery", "duration_days", "drawdown"])
    result = result.sort_values("drawdown").head(5).reset_index(drop=True)
    result["rank"] = np.arange(1, len(result) + 1)
    return result


def _summary_tables(
    results: Mapping[str, dict[str, Any]],
    inputs: FrozenInputs,
) -> dict[str, pd.DataFrame]:
    summary_rows: list[dict[str, Any]] = []
    year_rows: list[dict[str, Any]] = []
    turnover_rows: list[dict[str, Any]] = []
    holding_rows: list[dict[str, Any]] = []
    concentration_rows: list[dict[str, Any]] = []
    score_rows: list[dict[str, Any]] = []
    benchmark_rows: list[dict[str, Any]] = []
    activity_rows: list[dict[str, Any]] = []
    drawdown_frames: list[pd.DataFrame] = []
    holding_frames: list[pd.DataFrame] = []
    for strategy_id in STRATEGY_ORDER:
        result = results[strategy_id]
        daily = result["daily"].copy()
        trades = result["trades"].copy()
        positions = result["positions"].copy()
        net = _performance(daily["net_equity"], daily["net_return"])
        gross = _performance(daily["gross_equity"], daily["gross_return"])
        event_frame = result["diagnostics"].copy()
        if not trades.empty:
            trade_days = trades.groupby("execution_date", as_index=False).agg(one_way_turnover=("executed_weight", "sum"), estimated_cost=("estimated_cost", "sum"))
            equity_lookup = daily.set_index("date")["net_equity"]
            trade_days["one_way_amount"] = trade_days["one_way_turnover"] * trade_days["execution_date"].map(equity_lookup).fillna(INITIAL_CAPITAL)
        else:
            trade_days = pd.DataFrame(columns=["execution_date", "one_way_turnover", "one_way_amount", "estimated_cost"])
        avg_holdings = float(daily["holdings"].mean())
        weights = positions.groupby("date")["weight"].apply(lambda x: x.sort_values(ascending=False).to_numpy()) if not positions.empty else pd.Series(dtype=object)
        max_single = float(positions.groupby("date")["weight"].max().mean()) if not positions.empty else 0.0
        top3 = float(positions.groupby("date")["weight"].apply(lambda x: x.nlargest(3).sum()).mean()) if not positions.empty else 0.0
        effective = float(positions.groupby("date")["weight"].apply(lambda x: 1.0 / (x.pow(2).sum()) if x.pow(2).sum() > 0 else 0.0).mean()) if not positions.empty else 0.0
        durations = _holding_durations(positions, inputs.calendar)
        if not durations.empty:
            duration_values = durations["holding_days"].to_numpy(dtype=float)
            holding_row = {
                "strategy_id": strategy_id,
                "average_holding_days": float(np.mean(duration_values)),
                "median_holding_days": float(np.median(duration_values)),
                "holding_days_p25": float(np.percentile(duration_values, 25)),
                "holding_days_p75": float(np.percentile(duration_values, 75)),
                "episode_count": int(len(duration_values)),
            }
        else:
            holding_row = {"strategy_id": strategy_id, "average_holding_days": 0.0, "median_holding_days": 0.0, "holding_days_p25": 0.0, "holding_days_p75": 0.0, "episode_count": 0}
        holding_rows.append(holding_row)
        durations.insert(0, "strategy_id", strategy_id)
        holding_frames.append(durations)
        total_cost = float(trades["estimated_cost"].sum()) if not trades.empty else 0.0
        annual_turnover_values = (
            trades.assign(year=trades["execution_date"].dt.year)
            .groupby("year")["executed_weight"]
            .sum()
            if not trades.empty
            else pd.Series(dtype=float)
        )
        annual_turnover = float(annual_turnover_values.mean()) if len(annual_turnover_values) else 0.0
        changed = event_frame[event_frame["change_event"]]
        monthly = event_frame.assign(month=pd.to_datetime(event_frame["signal_date"]).dt.to_period("M")).groupby("month")["change_event"].sum() if not event_frame.empty else pd.Series(dtype=float)
        months = pd.period_range(daily["date"].min(), daily["date"].max(), freq="M")
        monthly = monthly.reindex(months, fill_value=0)
        activity_rows.append({
            "strategy_id": strategy_id,
            "average_change_events_per_month": float(monthly.mean()),
            "median_change_events_per_month": float(monthly.median()),
            "months_with_0_changes": int((monthly == 0).sum()),
            "months_with_1_2_changes": int(monthly.between(1, 2).sum()),
            "months_with_3_4_changes": int(monthly.between(3, 4).sum()),
            "months_with_gt4_changes": int((monthly > 4).sum()),
        })
        turnover_rows.append({
            "strategy_id": strategy_id,
            "average_one_way_turnover_per_rebalance": float(trade_days["one_way_turnover"].mean()) if not trade_days.empty else 0.0,
            "annual_turnover": annual_turnover,
            "rebalance_event_count": int(len(event_frame)),
            "portfolio_change_event_count": int(len(changed)),
            "buy_order_count": int((trades["side"] == "BUY").sum()) if not trades.empty else 0,
            "sell_order_count": int((trades["side"] == "SELL").sum()) if not trades.empty else 0,
            "average_names_changed_per_rebalance": float(event_frame["changed_names"].mean()) if not event_frame.empty else 0.0,
            "median_names_changed_per_rebalance": float(event_frame["changed_names"].median()) if not event_frame.empty else 0.0,
            "total_estimated_cost": total_cost,
            "cost_drag_total_return": gross["total_return"] - net["total_return"],
        })
        summary_rows.append({
            "strategy_id": strategy_id,
            "strategy": STRATEGY_LABELS[strategy_id],
            "annualized_return_net": net["annualized_return"],
            "annualized_return_gross": gross["annualized_return"],
            "net_sharpe": net["sharpe"],
            "gross_sharpe": gross["sharpe"],
            "maximum_drawdown_net": net["maximum_drawdown"],
            "maximum_drawdown_gross": gross["maximum_drawdown"],
            "calmar_net": net["calmar"],
            "total_return_net": net["total_return"],
            "total_return_gross": gross["total_return"],
            "annual_turnover": annual_turnover,
            "cost_drag": gross["total_return"] - net["total_return"],
            "average_holdings": avg_holdings,
            "maximum_holdings": int(daily["holdings"].max()),
            "average_holding_days": holding_row["average_holding_days"],
            "average_invested_ratio": float(daily["invested_ratio"].mean()),
            "minimum_invested_ratio": float(daily["invested_ratio"].min()),
            "average_cash_ratio": float(1.0 - daily["invested_ratio"].mean()),
            "decision": "REFERENCE" if strategy_id == "S0_WEEKLY_TOP5" else "RESEARCH_CANDIDATE",
        })
        for year, year_frame in daily.assign(year=daily["date"].dt.year).groupby("year"):
            year_net = _performance(year_frame["net_equity"], year_frame["net_return"])
            year_trades = trades[trades["execution_date"].dt.year == year] if not trades.empty else trades
            year_cost = float(year_trades["estimated_cost"].sum()) if not year_trades.empty else 0.0
            year_gross = _performance(year_frame["gross_equity"], year_frame["gross_return"])
            year_rows.append({"strategy_id": strategy_id, "metric": "net_return", "year": year, "value": year_net["total_return"]})
            year_rows.append({"strategy_id": strategy_id, "metric": "sharpe", "year": year, "value": year_net["sharpe"]})
            year_rows.append({"strategy_id": strategy_id, "metric": "maximum_drawdown", "year": year, "value": year_net["maximum_drawdown"]})
            year_start_equity = float(year_frame["net_equity"].iloc[0])
            year_rows.append({"strategy_id": strategy_id, "metric": "turnover", "year": year, "value": float(year_trades["executed_weight"].sum()) if not year_trades.empty else 0.0})
            year_rows.append({"strategy_id": strategy_id, "metric": "cost_drag", "year": year, "value": year_cost / max(1.0, year_start_equity)})
        concentration_rows.append({
            "strategy_id": strategy_id,
            "average_holdings": avg_holdings,
            "maximum_holdings": int(daily["holdings"].max()),
            "effective_number_of_holdings": effective,
            "average_max_single_name_weight": max_single,
            "average_top3_portfolio_weight": top3,
            "average_invested_ratio": float(daily["invested_ratio"].mean()),
            "minimum_invested_ratio": float(daily["invested_ratio"].min()),
        })
        score_frame = event_frame.copy()
        score_frame["strategy_id"] = strategy_id
        score_rows.extend(score_frame.to_dict("records"))
        strategy_returns = daily["net_return"].to_numpy(dtype=float)
        benchmark = daily["benchmark_return"].to_numpy(dtype=float)
        active = strategy_returns - benchmark
        beta = float(np.cov(strategy_returns, benchmark, ddof=1)[0, 1] / np.var(benchmark, ddof=1)) if np.var(benchmark, ddof=1) > 0 else np.nan
        tracking_error = float(np.std(active, ddof=1) * np.sqrt(252)) if len(active) > 1 else 0.0
        benchmark_perf = _performance(pd.Series((1 + benchmark).cumprod()), pd.Series(benchmark))
        alpha = float(np.mean(strategy_returns - (beta if np.isfinite(beta) else 0.0) * benchmark) * 252)
        benchmark_rows.append({
            "strategy_id": strategy_id,
            "benchmark": "CSI300",
            "benchmark_annualized_return": benchmark_perf["annualized_return"],
            "annualized_active_return": net["annualized_return"] - benchmark_perf["annualized_return"],
            "tracking_error": tracking_error,
            "information_ratio": float(np.mean(active) / np.std(active, ddof=1) * np.sqrt(252)) if np.std(active, ddof=1) > 0 else np.nan,
            "beta": beta,
            "alpha_annualized": alpha,
        })
        dd = _drawdown_table(daily)
        dd.insert(0, "strategy_id", strategy_id)
        drawdown_frames.append(dd)
    cohort_duration_rows: list[dict[str, Any]] = []
    s3_cohorts = results["S3_OVERLAPPING_TOP5"]["cohort_ledger"]
    if not s3_cohorts.empty:
        unique_cohorts = s3_cohorts.drop_duplicates(["cohort_id", "cohort_start", "cohort_expiry"])
        for row in unique_cohorts.itertuples(index=False):
            start = pd.Timestamp(row.cohort_start)
            expiry = pd.Timestamp(row.cohort_expiry) if pd.notna(row.cohort_expiry) else pd.NaT
            start_index = inputs.calendar.searchsorted(start, side="left")
            expiry_index = inputs.calendar.searchsorted(expiry, side="left") if pd.notna(expiry) else len(inputs.calendar) - 1
            cohort_duration_rows.append({
                "strategy_id": "S3_OVERLAPPING_TOP5",
                "cohort_id": row.cohort_id,
                "cohort_start": start,
                "cohort_expiry": expiry,
                "cohort_holding_days": int(max(1, expiry_index - start_index + 1)),
            })
    year_table = pd.DataFrame(year_rows)
    if not year_table.empty:
        year_table = year_table.pivot_table(index=["strategy_id", "metric"], columns="year", values="value").reset_index()
        year_table.columns = [str(column) for column in year_table.columns]
    return {
        "strategy_summary": pd.DataFrame(summary_rows),
        "year_results": year_table,
        "turnover_summary": pd.DataFrame(turnover_rows),
        "holding_duration": pd.DataFrame(holding_rows),
        "holding_episodes": pd.concat(holding_frames, ignore_index=True) if holding_frames else pd.DataFrame(),
        "cohort_holding_duration": pd.DataFrame(cohort_duration_rows),
        "monthly_activity": pd.DataFrame(activity_rows),
        "concentration_diagnostics": pd.DataFrame(concentration_rows),
        "score_exposure_diagnostics": pd.DataFrame(score_rows),
        "benchmark_relative": pd.DataFrame(benchmark_rows),
        "drawdown_diagnostics": pd.concat(drawdown_frames, ignore_index=True) if drawdown_frames else pd.DataFrame(),
    }


def _economic_bootstrap(results: Mapping[str, dict[str, Any]]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    baseline = results["S0_WEEKLY_TOP5"]["daily"].set_index("date")["net_return"]
    for strategy_id in STRATEGY_ORDER[1:]:
        candidate = results[strategy_id]["daily"].set_index("date")["net_return"]
        delta = (candidate - baseline).dropna().to_numpy(dtype=float)
        low, high = _bootstrap_ci(delta, seed=BOOTSTRAP_SEED, block_size=BLOCK_SIZE, n_bootstraps=N_BOOTSTRAPS)
        rows.append({
            "candidate": strategy_id,
            "baseline": "S0_WEEKLY_TOP5",
            "block_size": BLOCK_SIZE,
            "n_bootstraps": N_BOOTSTRAPS,
            "seed": BOOTSTRAP_SEED,
            "mean_daily_net_return_delta": float(delta.mean()),
            "ci_lower": low,
            "ci_upper": high,
            "n_days": int(len(delta)),
        })
    return pd.DataFrame(rows)


def _cost_stress(results: Mapping[str, dict[str, Any]]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for strategy_id in STRATEGY_ORDER:
        result = results[strategy_id]["daily"]
        for multiplier in (0.5, 1.0, 2.0):
            equity = result["gross_equity"] - result["cumulative_cost"] * multiplier
            returns = equity.pct_change().fillna(0.0)
            perf = _performance(equity, returns)
            rows.append({
                "strategy_id": strategy_id,
                "cost_multiplier": multiplier,
                "total_return": perf["total_return"],
                "annualized_return": perf["annualized_return"],
                "sharpe": perf["sharpe"],
                "maximum_drawdown": perf["maximum_drawdown"],
                "cost_drag": float(result["gross_equity"].iloc[-1] / result["gross_equity"].iloc[0] - equity.iloc[-1] / equity.iloc[0]),
                "method": "same executed quantities; diagnostic cost-only stress",
            })
    return pd.DataFrame(rows)


def _select_strategy(summary: pd.DataFrame) -> dict[str, Any]:
    base = summary.loc[summary["strategy_id"] == "S0_WEEKLY_TOP5"].iloc[0]
    year_results = summary.attrs.get("year_results", pd.DataFrame())
    gates: dict[str, Any] = {}
    for strategy_id in STRATEGY_ORDER[1:]:
        row = summary.loc[summary["strategy_id"] == strategy_id].iloc[0]
        if not year_results.empty:
            candidate_year = year_results[(year_results["strategy_id"] == strategy_id) & (year_results["metric"] == "net_return")].iloc[0]
            base_year = year_results[(year_results["strategy_id"] == "S0_WEEKLY_TOP5") & (year_results["metric"] == "net_return")].iloc[0]
            years = [year for year in ("2021", "2022", "2023", "2024", "2025") if year in candidate_year.index and year in base_year.index]
            positive_years = int(sum(float(candidate_year[year]) >= float(base_year[year]) for year in years))
            deltas = np.asarray(
                [float(candidate_year[year]) - float(base_year[year]) for year in years],
                dtype=float,
            )
            positive_deltas = np.clip(deltas, 0.0, None)
            positive_concentration = float(positive_deltas.max() / positive_deltas.sum()) if positive_deltas.sum() > 0 else np.nan
        else:
            positive_years = 0
            positive_concentration = np.nan
        gates[strategy_id] = {
            "net_sharpe_ge_s0": bool(row["net_sharpe"] >= base["net_sharpe"]),
            "at_least_3_of_5_years_net_return_ge_s0": positive_years >= 3,
            "max_drawdown_within_2pp": bool(abs(row["maximum_drawdown_net"]) <= abs(base["maximum_drawdown_net"]) + 0.02),
            "no_single_year_explains_most_advantage": bool(np.isfinite(positive_concentration) and positive_concentration <= 0.5),
            "positive_year_advantage_concentration": positive_concentration,
            "positive_years": positive_years,
        }
        gates[strategy_id]["qualifies"] = all(gates[strategy_id][key] for key in ("net_sharpe_ge_s0", "at_least_3_of_5_years_net_return_ge_s0", "max_drawdown_within_2pp", "no_single_year_explains_most_advantage"))
    eligible = [strategy_id for strategy_id in STRATEGY_ORDER[1:] if gates[strategy_id]["qualifies"]]
    if eligible:
        selected = sorted(
            eligible,
            key=lambda strategy_id: (
                -float(summary.loc[summary["strategy_id"] == strategy_id, "net_sharpe"].iloc[0]),
                float(summary.loc[summary["strategy_id"] == strategy_id, "annual_turnover"].iloc[0]),
            ),
        )[0]
        reason = "A challenger passed all preregistered economic gates and had the strongest net risk-adjusted result among qualifiers."
    else:
        selected = "S0_WEEKLY_TOP5"
        reason = "No challenger passed all preregistered net Sharpe, cross-year and drawdown gates; retain the simplest reference structure."
    return {
        "TASK_STATUS": "COMPLETE",
        "StrategyStructure_v1": selected,
        "gates": gates,
        "reason": reason,
        "promotion_recommendation": f"Do not auto-promote; freeze `{selected}` only after governance review.",
        "no_production_alias_change": True,
        "next_task": "run one controlled rebalance-frequency / execution-cost sensitivity task" if selected == "S0_WEEKLY_TOP5" else "run one confirmation/reproduction task with selected structure frozen",
    }


def _hash_frame(frame: pd.DataFrame) -> str:
    return dataframe_hash(frame.reset_index(drop=True))


def _write_report(
    output_dir: Path,
    inputs: FrozenInputs,
    summary: pd.DataFrame,
    year_results: pd.DataFrame,
    turnover: pd.DataFrame,
    holding: pd.DataFrame,
    cohort_duration: pd.DataFrame,
    monthly: pd.DataFrame,
    concentration: pd.DataFrame,
    score_exposure: pd.DataFrame,
    benchmark: pd.DataFrame,
    drawdowns: pd.DataFrame,
    bootstrap: pd.DataFrame,
    cost_stress: pd.DataFrame,
    selection: Mapping[str, Any],
    reproducibility: Mapping[str, Any],
) -> None:
    def md(frame: pd.DataFrame) -> str:
        return frame.to_markdown(index=False) if not frame.empty else "(empty)"
    selected = selection["StrategyStructure_v1"]
    s0 = summary.loc[summary["strategy_id"] == "S0_WEEKLY_TOP5"].iloc[0]
    s1 = summary.loc[summary["strategy_id"] == "S1_WEEKLY_TOP10"].iloc[0]
    s2 = summary.loc[summary["strategy_id"] == "S2_BUFFERED_TOP5"].iloc[0]
    s3 = summary.loc[summary["strategy_id"] == "S3_OVERLAPPING_TOP5"].iloc[0]
    lines = [
        "# Strategy Research v1 — Frozen-Prediction Structure Selection",
        "",
        f"run: `{output_dir.name}`",
        "TASK_STATUS = `COMPLETE`",
        f"StrategyStructure_v1 = `{selected}`",
        f"promotion_recommendation = {selection['promotion_recommendation']}",
        "FactorLibrary_v2: `Alpha158 + AMIHUD20 + IVOL20`",
        "ModelFamily: `LightGBM Regression`",
        "ModelCapacity: `max_depth=6 / num_leaves=31`",
        "TrainingWindow: `EXPANDING`",
        "",
        "## Executive conclusion",
        "",
        selection["reason"],
        f"The formal reference is S0 Weekly Top5. Net Sharpe: S0={s0['net_sharpe']:.4f}, S1={s1['net_sharpe']:.4f}, S2={s2['net_sharpe']:.4f}, S3={s3['net_sharpe']:.4f}.",
        "",
        "## Frozen prediction audit",
        "",
        json.dumps(inputs.prediction_reference, indent=2, ensure_ascii=False, default=_json_default),
        f"Reproducibility: `{reproducibility['status']}`.",
        "",
        "## Exact strategy definitions",
        "",
        "- S0: Tuesday-anchor weekly Top5, equal weight, hold until next anchor.",
        "- S1: identical to S0 with Top10.",
        "- S2: Top5 entry; retain existing holdings through rank 10; fill vacancies by highest-ranked non-held names.",
        "- S3: two overlapping Top5 cohorts, 50% current and 50% previous after warm-up; duplicate names aggregate weights.",
        "",
        "## Main economic comparison",
        "",
        md(summary[["strategy_id", "annualized_return_net", "net_sharpe", "maximum_drawdown_net", "calmar_net", "annual_turnover", "cost_drag", "average_holdings", "average_holding_days", "decision"]]),
        "",
        "## Year-level results",
        "",
        md(year_results),
        "",
        "## Turnover and costs",
        "",
        md(turnover),
        "",
        f"Gross-to-net efficiency: S0 cost drag={s0['cost_drag']:.4%}; S1={s1['cost_drag']:.4%}; S2={s2['cost_drag']:.4%}; S3={s3['cost_drag']:.4%}. The selected structure is evaluated on net risk-adjusted return, not gross return alone.",
        "",
        "## Holding duration and monthly activity",
        "",
        md(holding),
        "",
        "S3 cohort holding duration:",
        "",
        md(cohort_duration),
        "",
        md(monthly),
        "",
        "## Concentration",
        "",
        md(concentration),
        "",
        "## Drawdowns",
        "",
        md(drawdowns),
        "",
        "## Signal dilution and score exposure",
        "",
        md(score_exposure.groupby("strategy_id", as_index=False).agg(mean_selected_score=("mean_selected_score", "mean"), mean_selected_score_percentile=("mean_selected_score_percentile", "mean"), mean_selected_rank=("mean_selected_rank", "mean"), worst_selected_rank=("worst_selected_rank", "max"), selected_label_mean=("selected_label_mean", "mean"), universe_label_mean=("universe_label_mean", "mean"), retained_rank_6_10_fraction=("retained_rank_6_10_fraction", "mean"))),
        "",
        f"Top10 dilution: compare mean selected rank and score percentile in `score_exposure_diagnostics.csv`; S1 uses {s1['average_holdings']:.2f} actual holdings on average versus S0's {s0['average_holdings']:.2f}.",
        "The Top5/Top10 buffer and two-cohort overlap are evaluated without using future labels; labels in the diagnostic table are not portfolio inputs.",
        "",
        "## Benchmark relative",
        "",
        md(benchmark),
        "",
        "## Economic bootstrap",
        "",
        md(bootstrap),
        "",
        "## Cost stress",
        "",
        md(cost_stress),
        "",
        "## Strategy decision",
        "",
        f"StrategyStructure_v1 = `{selected}`",
        selection["reason"],
        "No production/default strategy alias was changed.",
        "",
        "## Limitations",
        "",
        "Static CSI300 research universe, PIT nominal-price `<100 CNY` filter remains BLOCKED and was not applied, one fixed Tuesday weekly anchor, exactly four preregistered structures, no parameter search, and five-year OOF economic sample remains limited.",
        "",
        "## Next task",
        "",
        selection["next_task"],
    ]
    (output_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_full(*, output_dir: Path, prediction_run: Path = PREDICTION_RUN) -> Path:
    output_dir.mkdir(parents=False, exist_ok=False)
    inputs = _load_inputs(prediction_run)
    _write_json(output_dir / "prediction_reference.json", inputs.prediction_reference)
    (output_dir / "prediction_hash.txt").write_text(inputs.prediction_hash + "\n", encoding="utf-8")
    frozen_frame = inputs.predictions.set_index(["date", "instrument"])
    frozen_frame.to_csv(output_dir / "frozen_predictions.csv.gz", compression="gzip")
    _write_json(output_dir / "price_snapshot_manifest.json", inputs.price_reference)
    _write_json(output_dir / "strategy_definitions.json", {
        "strategy_order": list(STRATEGY_ORDER),
        "S0_WEEKLY_TOP5": {"anchor": "Tuesday", "target_n": 5, "weighting": "equal", "buffer": None, "cohorts": 1},
        "S1_WEEKLY_TOP10": {"anchor": "Tuesday", "target_n": 10, "weighting": "equal", "buffer": None, "cohorts": 1},
        "S2_BUFFERED_TOP5": {"anchor": "Tuesday", "entry_rank": 5, "retention_rank": 10, "target_n": 5, "weighting": "equal", "cohorts": 1},
        "S3_OVERLAPPING_TOP5": {"anchor": "Tuesday", "target_n": 5, "weighting": "equal", "cohorts": 2, "cohort_weights": [0.5, 0.5], "warmup": "first cohort 100%"},
        "no_fifth_structure": True,
    })
    _write_json(output_dir / "resolved_config.json", {
        "factor_library": "Alpha158 + AMIHUD20 + IVOL20",
        "model_family": "LightGBM Regression",
        "capacity": {"max_depth": 6, "num_leaves": 31},
        "training_window": "EXPANDING",
        "evaluation_period": [VALIDATION_START, VALIDATION_END],
        "universe": "csi300_static_equity_union",
        "PRICE_LT_100_FILTER_STATUS": "BLOCKED",
        "nominal_price_lt_100_filter_status": "BLOCKED",
        "execution": EXECUTION_CONFIG,
        "cost": COST_CONFIG,
        "weekly_anchor": "Tuesday; holiday shifts forward to first available date after Monday",
        "bootstrap": {"block_size": BLOCK_SIZE, "n_bootstraps": N_BOOTSTRAPS, "seed": BOOTSTRAP_SEED},
        "no_strategy_retraining": True,
    })
    results: dict[str, dict[str, Any]] = {}
    for strategy_id in STRATEGY_ORDER:
        print(f"[strategy-v1] running {strategy_id}")
        results[strategy_id] = _simulate_strategy(strategy_id, inputs)
    tables = _summary_tables(results, inputs)
    tables["strategy_summary"].attrs["year_results"] = tables["year_results"]
    selection = _select_strategy(tables["strategy_summary"])
    bootstrap = _economic_bootstrap(results)
    stress = _cost_stress(results)

    # Deterministic replay checks orders, holdings and daily NAV hashes.
    replay_checks: dict[str, Any] = {}
    for strategy_id in STRATEGY_ORDER:
        replay = _simulate_strategy(strategy_id, inputs)
        first = results[strategy_id]
        replay_checks[strategy_id] = {
            "same_orders": _hash_frame(first["trades"]) == _hash_frame(replay["trades"]),
            "same_holdings": _hash_frame(first["positions"]) == _hash_frame(replay["positions"]),
            "same_daily_returns": _hash_frame(first["daily"][["date", "net_return", "gross_return"]]) == _hash_frame(replay["daily"][["date", "net_return", "gross_return"]]),
            "same_final_nav": float(first["daily"]["net_equity"].iloc[-1]) == float(replay["daily"]["net_equity"].iloc[-1]),
        }
    reproducibility = {"status": "PASS" if all(all(check.values()) for check in replay_checks.values()) else "FAIL", "checks": replay_checks}
    if reproducibility["status"] != "PASS":
        raise RuntimeError(f"STRATEGY_REPRODUCIBILITY_FAILURE: {reproducibility}")

    all_daily = pd.concat([results[s]["daily"] for s in STRATEGY_ORDER], ignore_index=True)
    all_trades = pd.concat([results[s]["trades"] for s in STRATEGY_ORDER], ignore_index=True)
    all_positions = pd.concat([results[s]["positions"] for s in STRATEGY_ORDER], ignore_index=True)
    all_diagnostics = pd.concat([results[s]["diagnostics"] for s in STRATEGY_ORDER], ignore_index=True)
    all_cohorts = pd.concat([results[s]["cohort_ledger"] for s in STRATEGY_ORDER], ignore_index=True)
    all_constraints = pd.concat([results[s]["constraints"] for s in STRATEGY_ORDER], ignore_index=True)
    all_daily.to_csv(output_dir / "daily_nav.csv", index=False)
    all_daily[["strategy_id", "date", "net_return", "gross_return", "benchmark_return", "cumulative_cost"]].to_csv(output_dir / "daily_returns.csv", index=False)
    all_trades.to_csv(output_dir / "trade_ledger.csv", index=False)
    all_positions.to_csv(output_dir / "holding_ledger.csv", index=False)
    all_diagnostics.to_csv(output_dir / "score_exposure_diagnostics.csv", index=False)
    all_cohorts.to_csv(output_dir / "cohort_ledger.csv", index=False)
    all_constraints.to_csv(output_dir / "execution_constraints.csv", index=False)
    for name, frame in tables.items():
        frame.to_csv(output_dir / f"{name}.csv", index=False)
    bootstrap.to_csv(output_dir / "economic_bootstrap.csv", index=False)
    stress.to_csv(output_dir / "cost_stress.csv", index=False)
    _write_json(output_dir / "strategy_selection.json", selection)
    manifest = {
        **_git_metadata(),
        "schema_version": "frozen_prediction_strategy_v1",
        "run_id": output_dir.name,
        "task_status": "COMPLETE",
        "prediction_reference": inputs.prediction_reference,
        "prediction_hash": inputs.prediction_hash,
        "price_reference": inputs.price_reference,
        "PRICE_LT_100_FILTER_STATUS": "BLOCKED",
        "strategy_order": list(STRATEGY_ORDER),
        "evaluation_period": [VALIDATION_START, VALIDATION_END],
        "weekly_anchor": "Tuesday",
        "execution": EXECUTION_CONFIG,
        "cost": COST_CONFIG,
        "reproducibility": reproducibility,
        "selected_strategy": selection["StrategyStructure_v1"],
        "no_model_retraining": True,
        "no_factor_change": True,
        "no_capacity_change": True,
        "no_training_window_change": True,
        "no_production_promotion": True,
    }
    _write_json(output_dir / "manifest.json", manifest)
    _write_report(
        output_dir,
        inputs,
        tables["strategy_summary"],
        tables["year_results"],
        tables["turnover_summary"],
        tables["holding_duration"],
        tables["cohort_holding_duration"],
        tables["monthly_activity"],
        tables["concentration_diagnostics"],
        tables["score_exposure_diagnostics"],
        tables["benchmark_relative"],
        tables["drawdown_diagnostics"],
        bootstrap,
        stress,
        selection,
        reproducibility,
    )
    return output_dir


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Run frozen-prediction strategy research v1")
    parser.add_argument("--prediction-run", type=Path, default=PREDICTION_RUN)
    parser.add_argument("--output-root", type=Path, default=Path("experiment_store"))
    args = parser.parse_args(argv)
    output_dir = _new_output_dir(args.output_root, "frozen_prediction_strategy_v1")
    result = run_full(output_dir=output_dir, prediction_run=args.prediction_run)
    print(f"[strategy-v1] completed: {result}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())


__all__ = ["main", "run_full"]
