"""T3 live timing, cohort, risk and fill accounting checks."""

from __future__ import annotations

import pandas as pd
import pytest

from trading_system.t3_daily import (
    anchor_state_from_calendar, check_open, initial_state, plan_close,
    ranked_scores, reconcile, risk_orders,
)


def _fills(orders: list[dict], price: float = 10.0) -> pd.DataFrame:
    return pd.DataFrame([{
        "side": order["side"], "symbol": order["symbol"],
        "quantity": order["quantity"], "price": price,
        "reason": order["reason"], "status": "FILLED",
    } for order in orders])


def test_initialization_and_next_open_fill() -> None:
    state = initial_state(1_000_000, "2026-09-28")
    ranking = list("ABCDEFGHIJ")
    prices = {name: 10.0 for name in ranking}
    plan = plan_close(state, "2026-09-29", "2026-09-28", prices, ranking)
    assert len(plan["orders"]) == 5
    assert all(order["execution"] == "NEXT_TRADING_OPEN" for order in plan["orders"])
    assert state["cohorts"] == []
    with pytest.raises(ValueError, match="after signal"):
        reconcile(state, _fills(plan["orders"]), "2026-09-29")
    reconcile(state, _fills(plan["orders"]), "2026-09-30")
    assert len(state["cohorts"]) == 1
    assert sum(state["positions"].values()) == 50_000
    assert not state["pending"]
    assert state["cash"] < 500_000


def test_actual_broker_fee_overrides_estimate() -> None:
    state = initial_state(100_000.0, "2026-09-28")
    state["pending"] = [{"signal_date": "2026-09-29", "side": "BUY",
                         "symbol": "A", "quantity": 100, "reason": "INITIALIZATION_BUY",
                         "cohort_id": "C1"}]
    state["cohorts"] = [{"id": "C1", "start": "2026-09-29", "symbols": list("ABCDE"),
                         "quantities": {s: 0 for s in "ABCDE"}}]
    fills = pd.DataFrame([{"side": "BUY", "symbol": "A", "quantity": 100,
                           "price": 10.0, "fee": 2.0, "status": "FILLED",
                           "reason": "INITIALIZATION_BUY"}])
    reconcile(state, fills, "2026-09-30")
    assert state["cash"] == 98_998.0


def test_no_trade_day_and_second_cohort() -> None:
    state = initial_state(1_000_000, "2026-09-28")
    ranking = list("ABCDEFGHIJ")
    prices = {name: 10.0 for name in ranking}
    first = plan_close(state, "2026-09-29", "2026-09-28", prices, ranking)
    reconcile(state, _fills(first["orders"]), "2026-09-30")
    quiet = plan_close(state, "2026-09-30", "2026-09-29", prices)
    assert quiet["orders"] == []
    assert quiet["anchor"] is False
    second = plan_close(state, "2026-10-06", "2026-09-30", prices)
    assert second["anchor"] is True
    assert second["orders"] == []
    third = plan_close(state, "2026-10-13", "2026-10-06", prices, ranking)
    assert len(third["orders"]) == 5


def test_risk_trim_detected_at_close_for_next_open() -> None:
    state = initial_state(100.0, "2026-09-29")
    state["positions"] = {"A": 3_000}
    state["cohorts"] = [{"id": "C1", "start": "2026-09-01", "symbols": ["A", "B", "C", "D", "E"],
                         "quantities": {"A": 3_000, "B": 0, "C": 0, "D": 0, "E": 0}}]
    orders = risk_orders(state, {"A": 10.0}, "2026-09-30")
    assert orders[0]["reason"] == "RISK_TRIM_SINGLE_NAME"
    assert orders[0]["quantity"] == 2_300
    plan = plan_close(state, "2026-09-30", "2026-09-29", {"A": 10.0})
    assert plan["orders"][0]["execution"] == "NEXT_TRADING_OPEN"
    reconcile(state, _fills(plan["orders"]), "2026-10-01")
    assert state["positions"]["A"] == 700
    assert state["cohorts"][0]["quantities"]["A"] == 700


def test_pending_orders_block_new_plan_and_cancellation_requires_review() -> None:
    state = initial_state(1_000_000, "2026-09-28")
    prices = {name: 10.0 for name in "ABCDEFGHIJ"}
    plan = plan_close(state, "2026-09-29", "2026-09-28", prices, list(prices))
    with pytest.raises(RuntimeError, match="reconcile pending"):
        plan_close(state, "2026-09-30", "2026-09-29", prices)
    fills = _fills(plan["orders"])
    fills.loc[0, "status"] = "CANCELLED"
    reconcile(state, fills, "2026-09-30")
    assert state["needs_review"]
    with pytest.raises(RuntimeError, match="review"):
        plan_close(state, "2026-09-30", "2026-09-29", prices)


def test_cli_init_plan_reconcile_status(tmp_path, capsys) -> None:
    from cli.t3 import main

    state = tmp_path / "state.json"
    prices = tmp_path / "prices.csv"
    scores = tmp_path / "scores.csv"
    plan_file = tmp_path / "plan.json"
    fills_file = tmp_path / "fills.csv"
    pd.DataFrame({"date": ["2026-09-29"] * 6, "symbol": list("ABCDEF"),
                  "close": [10.0] * 6}).to_csv(prices, index=False)
    pd.DataFrame({"date": ["2026-09-29"] * 6, "symbol": list("ABCDEF"),
                  "prediction": [6, 5, 4, 3, 2, 1]}).to_csv(scores, index=False)
    assert main(["init", "--date", "2026-09-28", "--cash", "1000000",
                 "--state", str(state), "--anchor-count", "0"]) == 0
    assert main(["plan", "--date", "2026-09-29", "--state", str(state),
                 "--prices", str(prices), "--scores", str(scores),
                 "--output", str(plan_file)]) == 0
    orders = pd.read_csv(plan_file.with_suffix(".csv"))
    assert len(orders) == 5
    orders["price"] = 10.0
    orders["status"] = "FILLED"
    orders.to_csv(fills_file, index=False)
    assert main(["reconcile", "--date", "2026-09-30", "--state", str(state),
                 "--fills", str(fills_file)]) == 0
    assert main(["status", "--state", str(state)]) == 0
    assert '"needs_review": false' in capsys.readouterr().out


def test_open_check_blocks_limit_and_t1() -> None:
    state = initial_state(100_000.0, "2026-09-29")
    state["positions"] = {"A": 1_000}
    state["pending"] = [
        {"signal_date": "2026-09-29", "side": "SELL", "symbol": "A",
         "quantity": 1_000, "reason": "RISK_TRIM_SINGLE_NAME"},
        {"signal_date": "2026-09-29", "side": "BUY", "symbol": "B",
         "quantity": 100, "reason": "INITIALIZATION_BUY"},
    ]
    quotes = pd.DataFrame([
        {"symbol": "A", "open": 9, "limit_up": 11, "limit_down": 9,
         "suspended": False, "sellable_quantity": 1_000},
        {"symbol": "B", "open": 11, "limit_up": 11, "limit_down": 9,
         "suspended": False, "sellable_quantity": 0},
    ])
    result = check_open(state, quotes, "2026-09-30")
    assert result["block_reason"].tolist() == ["LIMIT_DOWN", "LIMIT_UP"]
    quotes.loc[0, "open"] = 10
    quotes.loc[0, "sellable_quantity"] = 0
    assert check_open(state, quotes, "2026-09-30").iloc[0]["block_reason"] == \
        "T1_OR_INSUFFICIENT_SELLABLE"


def test_in_sample_verification_scores_cannot_enter_plan(tmp_path) -> None:
    path = tmp_path / "scores.csv"
    pd.DataFrame({"date": ["2025-12-31"] * 5, "symbol": list("ABCDE"),
                  "prediction": [5, 4, 3, 2, 1],
                  "score_mode": ["VERIFICATION_ONLY"] * 5}).to_csv(path, index=False)
    with pytest.raises(ValueError, match="verification-only"):
        ranked_scores(path, "2025-12-31")


def test_replacement_renews_only_expiring_cohort() -> None:
    state = initial_state(100_000.0, "2026-09-28")
    state["anchor_count"] = 4
    state["positions"] = {name: 1_000 for name in "ABCDEFGHIJ"}
    state["cohorts"] = [
        {"id": "OLD", "start": "2026-09-01", "symbols": list("ABCDE"),
         "quantities": {name: 1_000 for name in "ABCDE"}},
        {"id": "ACTIVE", "start": "2026-09-15", "symbols": list("FGHIJ"),
         "quantities": {name: 1_000 for name in "FGHIJ"}},
    ]
    prices = {name: 10.0 for name in "ABCDEFGHIJKLMNO"}
    ranking = list("KLMNOFGHIJABCDE")
    plan = plan_close(state, "2026-09-29", "2026-09-28", prices, ranking)
    assert [order["reason"] for order in plan["orders"]] == [
        "DISCRETIONARY_REPLACEMENT_SELL", "DISCRETIONARY_REPLACEMENT_BUY",
        "DISCRETIONARY_REPLACEMENT_SELL", "DISCRETIONARY_REPLACEMENT_BUY",
    ]
    assert state["replacements_used"] == 2
    fills = _fills(plan["orders"])
    fills.loc[fills["side"] == "BUY", "quantity"] = 900
    reconcile(state, fills, "2026-09-30")
    assert len(state["cohorts"]) == 2
    assert state["cohorts"][0]["id"] == "ACTIVE"
    assert len(state["cohorts"][1]["symbols"]) == 5
    allocated: dict[str, int] = {}
    for cohort in state["cohorts"]:
        for symbol, quantity in cohort["quantities"].items():
            allocated[symbol] = allocated.get(symbol, 0) + quantity
    assert {s: q for s, q in allocated.items() if q} == state["positions"]


def test_initial_anchor_phase_comes_from_qlib_calendar(tmp_path) -> None:
    calendar = tmp_path / "day.txt"
    calendar.write_text("2021-01-04\n2021-01-05\n2021-01-06\n"
                        "2021-01-11\n2021-01-12\n", encoding="utf-8")
    assert anchor_state_from_calendar(calendar, "2021-01-05") == (1, "2021-01-04/2021-01-10")
    assert anchor_state_from_calendar(calendar, "2021-01-12")[0] == 2
