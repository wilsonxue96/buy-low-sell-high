"""
策略注册表 - 策略类的注册与获取
"""

from dataclasses import fields
from typing import Any, Dict, Type, Callable

from ..contracts.artifacts import StrategySpec
from .base import StrategyBase, StrategyConfig


# 全局策略注册表
STRATEGY_REGISTRY: Dict[str, Type[StrategyBase]] = {}


def register_strategy(name: str) -> Callable:
    """策略注册装饰器

    用于将策略类注册到全局注册表中，支持通过名称获取策略。

    Args:
        name: 策略名称，全局唯一

    Returns:
        装饰器函数

    Example:
        @register_strategy("dual_thresh")
        class DualThresholdStrategy(StrategyBase):
            ...
    """

    def decorator(cls: Type[StrategyBase]) -> Type[StrategyBase]:
        """注册装饰器的内部实现"""
        STRATEGY_REGISTRY[name] = cls
        return cls

    return decorator


def get_strategy(name: str) -> Type[StrategyBase]:
    """获取策略类

    Args:
        name: 策略名称

    Returns:
        策略类

    Raises:
        ValueError: 当策略名称不存在时
    """
    if name not in STRATEGY_REGISTRY:
        available = list(STRATEGY_REGISTRY.keys())
        raise ValueError(
            f"Unknown strategy: {name}. Available strategies: {available}"
        )
    return STRATEGY_REGISTRY[name]


def list_strategies() -> list:
    """列出所有已注册策略

    Returns:
        策略名称列表
    """
    return list(STRATEGY_REGISTRY.keys())


def create_strategy(
    spec: StrategySpec | str,
    *,
    config: StrategyConfig | None = None,
) -> StrategyBase:
    """Instantiate a registered strategy from an immutable ``StrategySpec``."""
    if isinstance(spec, str):
        spec = StrategySpec(strategy_type=spec)
    strategy_cls = get_strategy(spec.strategy_type)
    if config is not None:
        return strategy_cls(config)

    # Importing the concrete config here avoids a registry/config import cycle.
    try:
        from .weekly_top5 import WeeklyTop5Config
        from .top_n import TopNConfig

        config_cls: type[StrategyConfig] = {
            "weekly_top5": WeeklyTop5Config,
            "top_n": TopNConfig,
        }.get(spec.strategy_type, StrategyConfig)
    except ImportError:
        config_cls = StrategyConfig
    valid_fields = {item.name for item in fields(config_cls)}
    parameters: dict[str, Any] = dict(spec.parameters)
    overlay_keys = {
        "allowed_instruments",
        "max_gross_exposure",
        "cash_buffer",
        "single_name_cap",
        "halted",
    }
    unknown = sorted(set(parameters) - valid_fields - overlay_keys)
    if unknown:
        raise ValueError(f"unknown parameters for strategy {spec.strategy_type}: {unknown}")
    values = {key: value for key, value in parameters.items() if key in valid_fields}
    return strategy_cls(config_cls(**values))
