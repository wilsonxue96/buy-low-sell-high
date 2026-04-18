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

    所有量化策略必须继承此类并实现 generate_signals 方法。
    策略负责根据模型预测分数生成交易信号和目标持仓权重。

    Attributes:
        config: 策略配置
        model: 预测模型实例
        factor_store: 因子存储实例
        positions: 当前持仓 DataFrame
    """

    def __init__(self, config: StrategyConfig, model, factor_store):
        """初始化策略

        Args:
            config: 策略配置对象
            model: 已训练的预测模型
            factor_store: 因子存储实例
        """
        self.config: StrategyConfig = config
        self.model = model
        self.factor_store = factor_store
        self.positions: Optional[pd.DataFrame] = None

    @abstractmethod
    def generate_signals(
        self, date: str, predictions: pd.Series
    ) -> pd.Series:
        """生成调仓信号

        根据模型预测分数，生成目标持仓权重。

        Args:
            date: 交易日期 (格式: YYYYMMDD)
            predictions: 模型预测分数 Series
                - index: instrument (股票代码)
                - value: 预测分数

        Returns:
            目标持仓权重 Series
                - index: instrument (股票代码)
                - value: 权重 (和为1)
        """
        pass

    def get_positions(self) -> Optional[pd.DataFrame]:
        """获取当前持仓

        Returns:
            持仓 DataFrame，包含 instrument、weight 等列
            如果无持仓则返回 None
        """
        return self.positions

    def update_positions(self, positions: pd.DataFrame) -> None:
        """更新持仓

        Args:
            positions: 持仓 DataFrame
        """
        self.positions = positions
