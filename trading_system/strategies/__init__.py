"""
策略层 - 量化策略实现与注册
"""

from .base import StrategyBase, StrategyConfig
from .registry import STRATEGY_REGISTRY, get_strategy, register_strategy

# 导入策略以触发注册
from . import weekly_top5  # noqa: F401

__all__ = [
    "StrategyBase",
    "StrategyConfig",
    "STRATEGY_REGISTRY",
    "get_strategy",
    "register_strategy",
    "weekly_top5",
]
