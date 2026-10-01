from __future__ import annotations

import pandas as pd

from trading_system.contracts import ScorePanel, StrategySpec
from trading_system.strategies import create_strategy, generate_target_weight_panel


def test_two_strategies_reuse_one_score_panel() -> None:
    index = pd.MultiIndex.from_tuples(
        [("2024-01-02", "A"), ("2024-01-02", "B"), ("2024-01-02", "C")],
        names=["date", "symbol"],
    )
    scores = ScorePanel(pd.DataFrame({"score": [3.0, 2.0, 1.0]}, index=index))
    weekly = create_strategy(StrategySpec(strategy_type="weekly_top5", parameters={"target_n": 1}))
    top_n = create_strategy(StrategySpec(strategy_type="top_n", parameters={"target_n": 2}))

    weekly_targets = generate_target_weight_panel(weekly, scores)
    top_n_targets = generate_target_weight_panel(top_n, scores)

    assert weekly_targets.frame["target_weight"].sum() <= 1.0
    assert top_n_targets.frame["target_weight"].sum() == 1.0
    assert len(top_n_targets.frame) == 2
    assert not hasattr(weekly, "model")
    assert not hasattr(weekly, "factor_store")
