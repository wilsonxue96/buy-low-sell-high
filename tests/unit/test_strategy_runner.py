"""Tests for the canonical score-to-target-weight boundary."""

from __future__ import annotations

import pandas as pd

from trading_system.contracts.panel import ScorePanel
from trading_system.strategies.runner import generate_target_weight_panel
from trading_system.strategies.weekly_top5 import WeeklyTop5Config, WeeklyTop5Strategy


def test_score_panel_is_converted_to_target_weight_panel() -> None:
    index = pd.MultiIndex.from_tuples(
        [
            ("2024-01-02", "A"),
            ("2024-01-02", "B"),
            ("2024-01-03", "A"),
            ("2024-01-03", "B"),
        ],
        names=["date", "symbol"],
    )
    scores = ScorePanel(pd.DataFrame({"score": [2.0, 1.0, 0.5, 3.0]}, index=index))
    strategy = WeeklyTop5Strategy(WeeklyTop5Config(target_n=1), model=None, factor_store=None)

    targets = generate_target_weight_panel(strategy, scores)

    assert targets.frame.index.names == ["datetime", "instrument"]
    assert list(targets.frame.columns) == ["target_weight"]
    assert targets.frame.loc[(pd.Timestamp("2024-01-02"), "A"), "target_weight"] > 0
    # Wednesday is not a rebalance day, so the target remains A.
    assert targets.frame.loc[(pd.Timestamp("2024-01-03"), "A"), "target_weight"] > 0
