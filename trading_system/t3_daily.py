"""Operational T3 decisions. All orders are instructions for a later session.

The historical C1 experiment used the detection close as its fill price. This
module never does that: close prices only size orders for the next open.
"""

from __future__ import annotations

import json
import math
import copy
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd


@dataclass(frozen=True)
class T3Policy:
    name: str = "T3_C1_BREACH_ONLY_CONCENTRATION_GUARD"
    lot_size: int = 100
    monthly_replacements: int = 2
    max_single: float = 0.25
    max_top3: float = 0.50
    initial_slot_weight: float = 0.10
    commission_rate: float = 0.0003
    stamp_tax_rate: float = 0.001
    slippage_rate: float = 0.001
    min_commission: float = 5.0


def initial_state(cash: float, date: str, policy: T3Policy = T3Policy()) -> Dict[str, Any]:
    if cash <= 0:
        raise ValueError("initial cash must be positive")
    return {
        "version": 1, "strategy": policy.name, "asof": date, "last_fill": "", "cash": float(cash),
        "positions": {}, "cohorts": [], "anchor_count": 0, "last_anchor_week": "",
        "replacement_month": "", "replacements_used": 0, "pending": [],
        "pending_transition": None, "needs_review": False,
    }


def load_state(path: Path, policy: T3Policy = T3Policy()) -> Dict[str, Any]:
    state = json.loads(path.read_text(encoding="utf-8"))
    if state.get("version") != 1 or state.get("strategy") != policy.name:
        raise ValueError("state version or strategy does not match T3")
    return state


def save_state(path: Path, state: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def read_prices(path: Path, date: str) -> Dict[str, float]:
    frame = pd.read_csv(path, dtype={"symbol": str})
    if "date" in frame.columns:
        frame = frame[frame["date"].astype(str).str[:10] == date]
    if not {"symbol", "close"}.issubset(frame.columns) or frame.empty:
        raise ValueError("prices need symbol,close rows for the requested date")
    if frame["symbol"].duplicated().any():
        raise ValueError("duplicate price symbols")
    result = dict(zip(frame["symbol"], pd.to_numeric(frame["close"], errors="raise")))
    if any(not math.isfinite(value) or value <= 0 for value in result.values()):
        raise ValueError("close prices must be finite and positive")
    return result


def ranked_scores(path: Path, date: str) -> List[str]:
    frame = pd.read_csv(path, dtype={"symbol": str})
    if "date" in frame.columns:
        frame = frame[frame["date"].astype(str).str[:10] == date]
    if not {"symbol", "prediction"}.issubset(frame.columns) or len(frame) < 5:
        raise ValueError("scores need at least five symbol,prediction rows for the requested date")
    if "score_mode" in frame.columns and (frame["score_mode"] != "DAILY").any():
        raise ValueError("verification-only scores cannot be used for a trading plan")
    if frame["symbol"].duplicated().any():
        raise ValueError("duplicate score symbols")
    frame["prediction"] = pd.to_numeric(frame["prediction"], errors="raise")
    if not frame["prediction"].map(math.isfinite).all():
        raise ValueError("scores must be finite")
    return frame.sort_values(["prediction", "symbol"], ascending=[False, True])["symbol"].tolist()


def portfolio_value(state: Dict[str, Any], prices: Dict[str, float]) -> float:
    missing = set(state["positions"]) - set(prices)
    if missing:
        raise ValueError(f"missing close for held symbols: {sorted(missing)}")
    return float(state["cash"] + sum(int(q) * prices[s] for s, q in state["positions"].items()))


def _order(side: str, symbol: str, quantity: int, reason: str, date: str,
           reference_price: float, **extra: Any) -> Dict[str, Any]:
    return {
        "signal_date": date, "execution": "NEXT_TRADING_OPEN", "side": side,
        "symbol": symbol, "quantity": int(quantity), "reference_close": reference_price,
        "reason": reason, "status": "PENDING", **extra,
    }


def risk_orders(state: Dict[str, Any], prices: Dict[str, float], date: str,
                policy: T3Policy = T3Policy()) -> List[Dict[str, Any]]:
    """Size breach-only sales using known closes; reserve prior pending sales."""
    equity = portfolio_value(state, prices)
    quantities = {s: int(q) for s, q in state["positions"].items()}
    for order in state["pending"]:
        if order["side"] == "SELL":
            quantities[order["symbol"]] = max(0, quantities.get(order["symbol"], 0) - int(order["quantity"]))
    orders: List[Dict[str, Any]] = []

    def trim(symbol: str, excess: float, reason: str) -> None:
        quantity = min(quantities.get(symbol, 0),
                       math.ceil(max(0.0, excess) / (prices[symbol] * policy.lot_size)) * policy.lot_size)
        quantity = (quantity // policy.lot_size) * policy.lot_size
        if quantity > 0:
            quantities[symbol] -= quantity
            orders.append(_order("SELL", symbol, quantity, reason, date, prices[symbol]))

    # Match the research order: single-name breaches first, then top-three.
    for symbol in sorted(quantities, key=lambda s: (-quantities[s] * prices[s], s)):
        excess = quantities[symbol] * prices[symbol] - policy.max_single * equity
        if excess > 1e-8:
            trim(symbol, excess, "RISK_TRIM_SINGLE_NAME")
    for _ in range(len(quantities)):
        top = sorted(quantities, key=lambda s: (-quantities[s] * prices[s], s))[:3]
        excess = sum(quantities[s] * prices[s] for s in top) - policy.max_top3 * equity
        if excess <= 1e-8 or not top:
            break
        before = quantities[top[0]]
        trim(top[0], excess, "RISK_TRIM_TOP3")
        if quantities[top[0]] == before:
            break
    return orders


def is_anchor(date: str, previous_date: Optional[str]) -> bool:
    day = pd.Timestamp(date)
    if day.weekday() == 0:
        return False
    if previous_date is None:
        return day.weekday() == 1
    prior = pd.Timestamp(previous_date)
    week = day.to_period("W-SUN")
    return prior.to_period("W-SUN") != week or (prior.weekday() == 0 and day.weekday() >= 1)


def anchor_state_from_calendar(calendar_path: Path, asof: str) -> tuple[int, str]:
    """Preserve the frozen 2021-first-anchor cadence when opening an account."""
    if not calendar_path.is_file():
        raise FileNotFoundError(f"Qlib trading calendar missing: {calendar_path}")
    dates = pd.DatetimeIndex(pd.to_datetime(calendar_path.read_text().splitlines()))
    dates = dates[(dates >= pd.Timestamp("2021-01-01")) & (dates <= pd.Timestamp(asof))]
    if dates.empty or dates.max() != pd.Timestamp(asof):
        raise ValueError("initial state date must exist in the updated Qlib calendar")
    anchors: List[pd.Timestamp] = []
    for week, group in pd.Series(dates, index=dates).groupby(dates.to_period("W-SUN")):
        day_list = pd.DatetimeIndex(group.index).sort_values()
        after_monday = day_list[day_list.weekday >= 1]
        if len(after_monday):
            anchors.append(pd.Timestamp(after_monday[0]))
        elif week.end_time.normalize() <= pd.Timestamp(asof):
            anchors.append(pd.Timestamp(day_list[0]))
    return len(anchors), str(anchors[-1].to_period("W-SUN")) if anchors else ""


def plan_close(state: Dict[str, Any], date: str, previous_date: Optional[str],
               prices: Dict[str, float], ranking: Optional[List[str]] = None,
               policy: T3Policy = T3Policy(), *, force_anchor: bool = False) -> Dict[str, Any]:
    if date <= state["asof"]:
        raise ValueError("plan date must be later than the confirmed state date")
    if state.get("needs_review"):
        raise RuntimeError("an incomplete fill requires position and cohort review")
    if state["pending"]:
        raise RuntimeError("reconcile pending orders before planning another close")
    equity = portfolio_value(state, prices)
    orders: List[Dict[str, Any]] = []
    anchor = force_anchor or is_anchor(date, previous_date)
    if anchor and state["last_anchor_week"] != str(pd.Timestamp(date).to_period("W-SUN")):
        state["anchor_count"] += 1
        state["last_anchor_week"] = str(pd.Timestamp(date).to_period("W-SUN"))
        if state["anchor_count"] % 2 == 1:
            if ranking is None or len(ranking) < 5:
                raise ValueError("a refresh anchor requires at least five ranked symbols")
            desired = ranking[:5]
            old = state["cohorts"]
            cohort = {"id": f"T3_{date}", "start": date,
                      "symbols": desired.copy(), "quantities": {s: 0 for s in desired}}
            if len(old) < 2:
                for symbol in desired:
                    if symbol not in prices:
                        raise ValueError(f"missing close for candidate {symbol}")
                    quantity = math.floor(equity * policy.initial_slot_weight /
                                          prices[symbol] / policy.lot_size) * policy.lot_size
                    if quantity:
                        orders.append(_order("BUY", symbol, quantity, "INITIALIZATION_BUY", date,
                                             prices[symbol], cohort_id=cohort["id"]))
            else:
                expiring = old[0]
                cohort["symbols"] = list(expiring["symbols"])
                cohort["quantities"] = dict(expiring["quantities"])
                rank = {symbol: i + 1 for i, symbol in enumerate(ranking)}
                outgoing = sorted(set(expiring["symbols"]) - set(desired),
                                  key=lambda s: (-rank.get(s, float("inf")), s))
                incoming = sorted(set(desired) - set(expiring["symbols"]),
                                  key=lambda s: (rank.get(s, float("inf")), s))
                month = date[:7]
                if state["replacement_month"] != month:
                    state["replacement_month"] = month
                    state["replacements_used"] = 0
                pairs = sorted(zip(outgoing, incoming),
                               key=lambda pair: (-(rank.get(pair[0], float("inf")) -
                                                   rank.get(pair[1], float("inf"))), pair))
                for outgoing_symbol, incoming_symbol in pairs:
                    if state["replacements_used"] >= policy.monthly_replacements:
                        break
                    if incoming_symbol not in prices:
                        raise ValueError(f"missing close for candidate {incoming_symbol}")
                    old_quantity = int(expiring["quantities"].get(outgoing_symbol, 0))
                    old_quantity = old_quantity // policy.lot_size * policy.lot_size
                    if not old_quantity:
                        continue
                    pair_id = f"{cohort['id']}:{outgoing_symbol}:{incoming_symbol}"
                    orders.append(_order("SELL", outgoing_symbol, old_quantity,
                                         "DISCRETIONARY_REPLACEMENT_SELL", date,
                                         prices[outgoing_symbol], pair_id=pair_id))
                    orders.append(_order("BUY", incoming_symbol, 0,
                                         "DISCRETIONARY_REPLACEMENT_BUY", date,
                                         prices[incoming_symbol], pair_id=pair_id,
                                         sizing="SALE_PROCEEDS_AT_OPEN", cohort_id=cohort["id"]))
                    cohort["symbols"] = [incoming_symbol if s == outgoing_symbol else s
                                         for s in cohort["symbols"]]
                    cohort["quantities"].pop(outgoing_symbol, None)
                    cohort["quantities"][incoming_symbol] = 0
                    state["replacements_used"] += 1
                if len(cohort["symbols"]) != 5 or len(set(cohort["symbols"])) != 5:
                    raise RuntimeError("renewed cohort must have five unique slots")
            state["pending_transition"] = {"cohorts": (old + [cohort])[-2:]}
    # Risk orders use the close snapshot, but cannot be filled at that close.
    state["pending"] = orders.copy()
    state["pending"].extend(risk_orders(state, prices, date, policy))
    if not state["pending"]:
        if state.get("pending_transition"):
            state["cohorts"] = state["pending_transition"]["cohorts"]
            state["pending_transition"] = None
    state["asof"] = date
    return {"date": date, "equity_at_close": equity, "anchor": anchor,
            "orders": state["pending"], "execution": "NEXT_TRADING_OPEN"}


def check_open(state: Dict[str, Any], quotes: pd.DataFrame, date: str,
               policy: T3Policy = T3Policy()) -> pd.DataFrame:
    """Conservatively classify queued orders using next-session broker quotes."""
    if not state["pending"]:
        raise RuntimeError("no pending orders to check")
    if date <= state["pending"][0]["signal_date"]:
        raise ValueError("open checks require a later trading date")
    required = {"symbol", "open", "limit_up", "limit_down", "suspended", "sellable_quantity"}
    if not required.issubset(quotes.columns):
        raise ValueError(f"open quotes require columns: {sorted(required)}")
    if "date" in quotes.columns:
        quotes = quotes[quotes["date"].astype(str).str[:10] == date]
    if quotes["symbol"].duplicated().any():
        raise ValueError("duplicate quote symbols")
    by_symbol = quotes.set_index("symbol").to_dict("index")
    available = {s: int(q) for s, q in state["positions"].items()}
    cash = float(state["cash"])
    pair_proceeds: Dict[str, float] = {}
    rows: List[Dict[str, Any]] = []
    for order in state["pending"]:
        symbol = order["symbol"]
        quote = by_symbol.get(symbol)
        reason = ""
        quantity = int(order["quantity"])
        price = float(quote["open"]) if quote is not None else 0.0
        limit_up = float(quote["limit_up"]) if quote is not None else 0.0
        limit_down = float(quote["limit_down"]) if quote is not None else 0.0
        sellable = float(quote["sellable_quantity"]) if quote is not None else 0.0
        if quote is None:
            reason = "MISSING_QUOTE"
        elif str(quote["suspended"]).lower() in {"true", "1", "yes"}:
            reason = "SUSPENDED"
        elif (not all(math.isfinite(value) for value in (price, limit_up, limit_down, sellable))
              or price <= 0 or limit_down <= 0 or limit_up < limit_down or sellable < 0):
            reason = "INVALID_QUOTE"
        elif order["side"] == "BUY" and price >= limit_up - 1e-8:
            reason = "LIMIT_UP"
        elif order["side"] == "SELL" and price <= limit_down + 1e-8:
            reason = "LIMIT_DOWN"
        elif order["side"] == "SELL":
            available[symbol] = min(available.get(symbol, 0), int(sellable))
            if quantity > available[symbol]:
                reason = "T1_OR_INSUFFICIENT_SELLABLE"
            else:
                available[symbol] -= quantity
        elif order.get("sizing") == "SALE_PROCEEDS_AT_OPEN":
            pair_id = order.get("pair_id", "")
            proceeds = pair_proceeds.get(pair_id, 0.0)
            if proceeds <= 0:
                reason = "PAIR_SELL_BLOCKED"
            else:
                quantity = math.floor(proceeds / (price * (1 + policy.commission_rate +
                                                            policy.slippage_rate)) /
                                      policy.lot_size) * policy.lot_size
                if quantity <= 0:
                    reason = "LOT_TOO_SMALL"
        elif price * quantity * (1 + policy.commission_rate + policy.slippage_rate) > cash:
            reason = "INSUFFICIENT_CASH"
        if not reason:
            notional = price * quantity
            commission = max(policy.min_commission, notional * policy.commission_rate)
            cost = commission + notional * policy.slippage_rate
            if order["side"] == "SELL":
                proceeds = notional - cost - notional * policy.stamp_tax_rate
                cash += proceeds
                if order.get("pair_id"):
                    pair_proceeds[order["pair_id"]] = proceeds
            else:
                if notional + cost > cash + 1e-6:
                    reason = "INSUFFICIENT_CASH"
                else:
                    cash -= notional + cost
        rows.append({**order, "check_date": date, "open_price": price,
                     "check_quantity": quantity if not reason else 0,
                     "check_status": "ELIGIBLE" if not reason else "BLOCKED",
                     "block_reason": reason})
    return pd.DataFrame(rows)


def reconcile(state: Dict[str, Any], fills: pd.DataFrame, date: str,
              policy: T3Policy = T3Policy()) -> None:
    """Record actual fills. Every pending order needs FILLED or CANCELLED status."""
    required = {"side", "symbol", "quantity", "price", "status", "reason"}
    if not required.issubset(fills.columns) or len(fills) != len(state["pending"]):
        raise ValueError("fills must have one row per pending order with required columns")
    expected = [(o["side"], o["symbol"], o["reason"]) for o in state["pending"]]
    observed = list(zip(fills["side"], fills["symbol"], fills["reason"]))
    if expected != observed:
        raise ValueError("fills must match pending orders in order")
    if state["pending"] and date <= state["pending"][0]["signal_date"]:
        raise ValueError("fills must occur after signal date")
    positions = dict(state["positions"])
    cash = float(state["cash"])
    cancelled = False
    sale_proceeds: Dict[str, float] = {}
    next_cohorts = copy.deepcopy((state.get("pending_transition") or {}).get(
        "cohorts", state["cohorts"]))
    for order, row in zip(state["pending"], fills.to_dict("records")):
        if row["status"] == "CANCELLED":
            cancelled = True
            continue
        if row["status"] != "FILLED":
            raise ValueError("fill status must be FILLED or CANCELLED")
        quantity = int(row["quantity"])
        price = float(row["price"])
        if quantity <= 0 or quantity % policy.lot_size or not math.isfinite(price) or price <= 0:
            raise ValueError("fill quantity/price invalid")
        if order["quantity"] and quantity > int(order["quantity"]):
            raise ValueError("fill quantity exceeds planned quantity")
        if (order["reason"] == "DISCRETIONARY_REPLACEMENT_SELL" and
                quantity < int(order["quantity"])):
            cancelled = True
        notional = quantity * price
        commission = max(policy.min_commission, policy.commission_rate * notional)
        cost = commission + policy.slippage_rate * notional
        estimated_fee = cost + (policy.stamp_tax_rate * notional if row["side"] == "SELL" else 0.0)
        actual_fee = row.get("fee")
        fee = (float(actual_fee) if actual_fee is not None and pd.notna(actual_fee)
               else estimated_fee)
        if not math.isfinite(fee) or fee < 0:
            raise ValueError("fill fee must be finite and nonnegative")
        symbol = str(row["symbol"])
        if row["side"] == "SELL":
            if quantity > positions.get(symbol, 0):
                raise ValueError("sell exceeds holdings")
            cash += notional - fee
            positions[symbol] -= quantity
            if order.get("pair_id"):
                sale_proceeds[order["pair_id"]] = notional - fee
            if row["reason"].startswith("RISK_TRIM"):
                remaining = quantity
                for cohort in next_cohorts:
                    held = int(cohort.get("quantities", {}).get(symbol, 0))
                    allocated = min(remaining, held)
                    cohort["quantities"][symbol] = held - allocated
                    remaining -= allocated
                if remaining:
                    cancelled = True
        else:
            if order.get("sizing") == "SALE_PROCEEDS_AT_OPEN" and notional + fee > sale_proceeds.get(order.get("pair_id", ""), 0) + 1e-6:
                raise ValueError("replacement buy exceeds actual sale proceeds")
            if cash + 1e-6 < notional + fee:
                raise ValueError("buy exceeds available cash")
            cash -= notional + fee
            positions[symbol] = positions.get(symbol, 0) + quantity
            for cohort in next_cohorts:
                if cohort["id"] == order.get("cohort_id"):
                    cohort["quantities"][symbol] = cohort["quantities"].get(symbol, 0) + quantity
                    break
            else:
                cancelled = True
    state["positions"] = {s: q for s, q in positions.items() if q > 0}
    state["cash"] = cash
    state["last_fill"] = date
    if cancelled:
        state["needs_review"] = True
    else:
        state["cohorts"] = next_cohorts
        state["pending_transition"] = None
    state["pending"] = []
