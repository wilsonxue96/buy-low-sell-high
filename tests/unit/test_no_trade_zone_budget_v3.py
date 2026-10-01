"""Unit tests for the preregistered no-trade-zone experiment."""

from __future__ import annotations

import pandas as pd

from trading_system.experiments.no_trade_zone_budget_v3 import (
    MAX_DISCRETIONARY_REPLACEMENTS_PER_CALENDAR_MONTH,
    MIN_RANK_IMPROVEMENT,
    N0,
    N1,
    N2,
    N3,
    STRATEGY_ORDER,
    _classify_pair,
    _pair_replacements,
)


def test_exact_candidate_set_and_thresholds() -> None:
    assert STRATEGY_ORDER == (N0, N1, N2, N3)
    assert MIN_RANK_IMPROVEMENT == 10
    assert MAX_DISCRETIONARY_REPLACEMENTS_PER_CALENDAR_MONTH == 2


def test_replacement_pairing_is_worst_outgoing_and_best_incoming() -> None:
    ranked = pd.DataFrame(
        {
            "instrument": ["IN1", "IN2", "OLD2", "OLD1"],
            "rank": [2, 5, 18, 30],
        }
    )
    pairs = _pair_replacements(
        {"cohort_id": "C1", "instruments": ["OLD1", "OLD2", "KEEP"]},
        ["IN1", "IN2", "KEEP"],
        ranked,
    )
    assert [(row["outgoing_instrument"], row["incoming_instrument"]) for row in pairs] == [
        ("OLD1", "IN1"),
        ("OLD2", "IN2"),
    ]
    assert [row["rank_improvement"] for row in pairs] == [28, 13]


def test_rank_gap_and_budget_classification_are_deterministic() -> None:
    large_gap = {"rank_improvement": 12}
    small_gap = {"rank_improvement": 9}
    assert _classify_pair(N1, large_gap, 2) == (True, "EXECUTED")
    assert _classify_pair(N1, small_gap, 2) == (False, "RANK_GAP")
    assert _classify_pair(N2, large_gap, 0) == (False, "BUDGET")
    assert _classify_pair(N3, small_gap, 0) == (False, "BOTH")
    assert _classify_pair(N3, large_gap, 1) == (True, "EXECUTED")
