"""Stateless top-N strategy used to validate strategy/prediction reuse."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import pandas as pd

from .base import StrategyBase, StrategyConfig
from .registry import register_strategy


@dataclass
class TopNConfig(StrategyConfig):
    name: str = "top_n"
    target_n: int = 5
    cash_buffer: float = 0.0


@register_strategy("top_n")
class TopNStrategy(StrategyBase):
    """Select the highest-scoring tradable instruments on every date."""

    def __init__(self, config: TopNConfig):
        super().__init__(config)
        self.config: TopNConfig = config

    def generate_target_weights(
        self,
        date: str,
        predictions: pd.Series,
        price_data: Optional[pd.DataFrame] = None,
        industry_data: Optional[pd.Series] = None,
    ) -> pd.Series:
        del date, price_data, industry_data
        scores = predictions.dropna().sort_values(ascending=False).head(self.config.target_n)
        if scores.empty:
            return pd.Series(dtype=float, name="weight")
        weight = (1.0 - self.config.cash_buffer) / len(scores)
        return pd.Series(weight, index=scores.index, name="weight", dtype=float)


__all__ = ["TopNConfig", "TopNStrategy"]
