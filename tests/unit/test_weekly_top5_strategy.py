"""Behavioral tests for weekly target-weight generation."""

from __future__ import annotations

import pandas as pd

from trading_system.strategies.weekly_top5 import WeeklyTop5Config, WeeklyTop5Strategy


def test_non_rebalance_day_keeps_existing_target_weights() -> None:
    strategy = WeeklyTop5Strategy(WeeklyTop5Config(target_n=1), model=None, factor_store=None)
    first = strategy.generate_signals("2024-01-02", pd.Series({"A": 2.0, "B": 1.0}))
    second = strategy.generate_signals("2024-01-03", pd.Series({"B": 3.0, "A": 0.0}))

    assert list(first.index) == ["A"]
    assert second.to_dict() == first.to_dict()


def test_cash_buffer_is_preserved_in_absolute_target_weights() -> None:
    strategy = WeeklyTop5Strategy(WeeklyTop5Config(target_n=5), model=None, factor_store=None)
    weights = strategy.generate_signals(
        "2024-01-02",
        pd.Series({"A": 6.0, "B": 5.0, "C": 4.0, "D": 3.0, "E": 2.0, "F": 1.0}),
    )

    assert len(weights) == 5
    assert weights.sum() == 0.95
