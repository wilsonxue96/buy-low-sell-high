"""
trading_system - A股量化信号系统的核心模块
"""

__version__ = "4.0.0"

# 因子存储 (函数式接口)
from .factor_store import (
    save_factor_run,
    load_latest as load_factors,
    list_runs as list_factor_runs,
    get_factor_names_from_latest,
)

# 模型存储 (函数式接口)
from .model_store import (
    save_model_run,
    load_latest as load_models,
    list_runs as list_model_runs,
)

# 策略注册
from .strategies.registry import STRATEGY_REGISTRY, get_strategy, register_strategy
from .strategies.base import StrategyBase, StrategyConfig

# 回测
from .backtest.cost import CostConfig, calculate_trade_cost
from .backtest.recorder import BacktestRecorder
from .backtest.engine import BacktestEngine, BacktestConfig
