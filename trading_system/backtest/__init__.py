"""
回测层 - 回测引擎及相关组件
"""

from .cost import CostConfig, calculate_trade_cost
from .recorder import BacktestRecorder
from .engine import BacktestEngine, BacktestConfig
from .tradability import build_tradability_panel
from .runner import (
    BacktestResult,
    load_backtest_result,
    persist_backtest_result,
    replay_backtest_result,
    run_backtest_artifact,
)

__all__ = [
    "CostConfig",
    "calculate_trade_cost",
    "BacktestRecorder",
    "BacktestEngine",
    "BacktestConfig",
    "build_tradability_panel",
    "BacktestResult",
    "load_backtest_result",
    "persist_backtest_result",
    "replay_backtest_result",
    "run_backtest_artifact",
]
