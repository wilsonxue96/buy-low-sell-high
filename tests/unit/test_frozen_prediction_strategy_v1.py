"""Acceptance tests for the four preregistered strategy structures."""

from __future__ import annotations

import pandas as pd
import numpy as np

from trading_system.experiments.frozen_prediction_strategy_v1 import (
    STRATEGY_ORDER,
    _target_context,
    _weekly_anchors,
)


def _ranked() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "instrument": ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J"],
            "score": list(reversed(range(10))),
            "label": [0.01] * 10,
            "rank": list(range(1, 11)),
            "score_percentile": [index / 10 for index in range(1, 11)],
        }
    )


def test_only_four_strategy_structures_are_registered() -> None:
    assert STRATEGY_ORDER == (
        "S0_WEEKLY_TOP5",
        "S1_WEEKLY_TOP10",
        "S2_BUFFERED_TOP5",
        "S3_OVERLAPPING_TOP5",
    )


def test_weekly_anchor_is_tuesday_and_shifts_forward_for_holiday() -> None:
    calendar = pd.DatetimeIndex(
        ["2025-01-06", "2025-01-08", "2025-01-09", "2025-01-14"]
    )
    assert _weekly_anchors(calendar).tolist() == [
        pd.Timestamp("2025-01-08"),
        pd.Timestamp("2025-01-14"),
    ]


def test_buffer_is_exactly_entry_top5_retain_top10() -> None:
    ranked = _ranked()
    target, _, diagnostics = _target_context(
        "S2_BUFFERED_TOP5",
        pd.Timestamp("2025-01-07"),
        ranked,
        {"F", "G", "Z"},
        {"previous_target": {}},
        0,
        pd.DatetimeIndex(["2025-01-07", "2025-01-14", "2025-01-21"]),
    )
    assert set(target) == {"A", "B", "C", "F", "G"}
    assert diagnostics["retained_rank_6_10_fraction"] == 1.0


def test_overlapping_top5_has_two_equal_sleeves_after_warmup() -> None:
    ranked = _ranked()
    state = {"previous_target": {}}
    anchors = pd.DatetimeIndex(["2025-01-07", "2025-01-14", "2025-01-21"])
    first, _, _ = _target_context(
        "S3_OVERLAPPING_TOP5", anchors[0], ranked, set(), state, 0, anchors
    )
    ranked_next = ranked.copy()
    ranked_next["instrument"] = ["F", "G", "H", "I", "J", "A", "B", "C", "D", "E"]
    second, _, diagnostics = _target_context(
        "S3_OVERLAPPING_TOP5", anchors[1], ranked_next, set(first), state, 1, anchors
    )
    assert sum(first.values()) == 1.0
    assert np.isclose(sum(second.values()), 1.0)
    assert diagnostics["active_cohort_count"] == 2
    assert second["A"] == 0.1
