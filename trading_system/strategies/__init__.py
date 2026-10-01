"""
策略层 - 量化策略实现与注册
"""

from .base import StrategyBase, StrategyConfig
from .registry import STRATEGY_REGISTRY, create_strategy, get_strategy, register_strategy
from .runner import (
    StrategyResult,
    build_strategy_result,
    generate_target_weight_panel,
    load_target_weight_panel,
    load_strategy_result,
    persist_strategy_result,
)
from .overlays import apply_risk_overlay, apply_strategy_spec_overlay

# 导入策略以触发注册
from . import weekly_top5  # noqa: F401
from . import top_n  # noqa: F401

__all__ = [
    "StrategyBase",
    "StrategyConfig",
    "STRATEGY_REGISTRY",
    "get_strategy",
    "create_strategy",
    "register_strategy",
    "generate_target_weight_panel",
    "StrategyResult",
    "build_strategy_result",
    "load_target_weight_panel",
    "load_strategy_result",
    "persist_strategy_result",
    "apply_risk_overlay",
    "apply_strategy_spec_overlay",
    "weekly_top5",
    "top_n",
]
