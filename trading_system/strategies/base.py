"""
策略基类 - 所有量化策略的抽象基类
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional, Dict, Any

import pandas as pd


@dataclass
class StrategyConfig:
    """策略配置基类

    定义策略的基本参数，包括名称、股票池、调仓目标数量等。

    Attributes:
        name: 策略名称
        universe: 股票池标识符 (如 "csi300", "csi500", "全市场")
        target_n: 目标持仓数量
        rebalance_day: 重仓调仓日 (默认为周二)
        light_rebalance_day: 轻仓调仓日 (默认为周五)
    """

    name: str = "base"
    universe: str = "csi300"
    target_n: int = 5
    rebalance_day: str = "Tuesday"
    light_rebalance_day: str = "Friday"


class StrategyBase(ABC):
    """策略基类

    所有量化策略必须实现 ``generate_target_weights``。
    策略只负责将已经物化的模型分数转换为目标权重，不加载模型或因子。
    """

    def __init__(
        self,
        config: StrategyConfig,
        model: object | None = None,
        factor_store: object | None = None,
    ):
        """初始化策略

        Args:
            config: 策略配置对象
            model: 旧调用方兼容参数，不会被保存或使用。
            factor_store: 旧调用方兼容参数，不会被保存或使用。
        """
        self.config: StrategyConfig = config
        self.positions: Optional[pd.DataFrame] = None

    def generate_target_weights(
        self,
        date: str,
        predictions: pd.Series,
        price_data: Optional[pd.DataFrame] = None,
        industry_data: Optional[pd.Series] = None,
    ) -> pd.Series:
        """生成单个决策日的目标权重。

        根据模型预测分数，生成目标持仓权重。

        Args:
            date: 交易日期 (格式: YYYYMMDD)
            predictions: 已物化的模型预测分数 Series
                - index: instrument (股票代码)
                - value: 预测分数

        Returns:
            目标持仓权重 Series
                - index: instrument (股票代码)
                - value: 权重 (和为1)
        """
        # A migration-period third-party strategy may still override only the
        # old method name. Detect that override without making the formal
        # boundary abstract-incompatible for existing strategy plugins.
        legacy = type(self).generate_signals
        if legacy is not StrategyBase.generate_signals:
            return legacy(
                self,
                date,
                predictions,
                price_data=price_data,
                industry_data=industry_data,
            )
        raise NotImplementedError(
            f"{type(self).__name__} must implement generate_target_weights"
        )

    def generate_signals(
        self,
        date: str,
        predictions: pd.Series,
        price_data: Optional[pd.DataFrame] = None,
        industry_data: Optional[pd.Series] = None,
    ) -> pd.Series:
        """旧接口适配器；正式代码应调用 ``generate_target_weights``。"""
        return self.generate_target_weights(
            date,
            predictions,
            price_data=price_data,
            industry_data=industry_data,
        )

    def get_positions(self) -> Optional[pd.DataFrame]:
        """获取当前持仓

        Returns:
            持仓 DataFrame，包含 instrument、weight 等列
            如果无持仓则返回 None
        """
        return self.positions

    def generate_targets(
        self,
        scores: "ScorePanel",
        market_state: object | None = None,
        spec: object | None = None,
        price_panel: pd.DataFrame | None = None,
        industry_data: pd.Series | None = None,
    ) -> "TargetWeightPanel":
        """Canonical ``ScorePanel → TargetWeightPanel`` entry point."""
        from .runner import generate_target_weight_panel

        strategy_parameters = None
        if spec is not None:
            strategy_spec = getattr(spec, "strategy_spec", spec)
            strategy_parameters = getattr(strategy_spec, "parameters", None)
        return generate_target_weight_panel(
            self,
            scores,
            price_panel=price_panel,
            industry_data=industry_data,
            strategy_parameters=strategy_parameters,
        )

    def update_positions(self, positions: pd.DataFrame) -> None:
        """更新持仓

        Args:
            positions: 持仓 DataFrame
        """
        self.positions = positions
