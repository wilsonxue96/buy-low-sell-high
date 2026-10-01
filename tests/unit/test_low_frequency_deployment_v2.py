"""Unit tests for the fixed-cadence deployment qualification."""

from __future__ import annotations

from trading_system.experiments.low_frequency_deployment_v2 import (
    STRATEGY_ORDER,
    _selected_anchor_indices,
)


def test_only_four_preregistered_cadences_exist() -> None:
    assert STRATEGY_ORDER == (
        "R0_WEEKLY_S3",
        "R1_BIWEEKLY_TOP5",
        "R2_FOUR_WEEK_TOP5",
        "R3_BIWEEKLY_OVERLAPPING_TOP5",
    )


def test_fixed_cadence_indices_are_not_searched() -> None:
    assert _selected_anchor_indices("R1_BIWEEKLY_TOP5", 10) == [0, 2, 4, 6, 8]
    assert _selected_anchor_indices("R2_FOUR_WEEK_TOP5", 10) == [0, 4, 8]
    assert _selected_anchor_indices("R3_BIWEEKLY_OVERLAPPING_TOP5", 10) == [0, 2, 4, 6, 8]
