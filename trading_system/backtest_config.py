"""
BacktestConfig 数据类

统一管理回测配置，支持从字典创建和序列化。
"""

from dataclasses import dataclass, field
from typing import Dict, Any, Optional


# 默认 LGBM 模型参数
DEFAULT_LGBM_PARAMS: Dict[str, Any] = {
    "n_estimators": 100,
    "learning_rate": 0.05,
    "max_depth": 6,
    "num_leaves": 31,
    "min_child_samples": 20,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "random_state": 42,
}


@dataclass
class BacktestConfig:
    """
    统一回测配置数据类

    Attributes:
        factor_type: 因子类型 (custom, alpha158, custom_combo)
        factor_params: 因子参数字典
        model_type: 模型类型 (lgbm, xgb, catboost)
        model_params: 模型参数字典
        strategy_type: 策略类型 (weekly_top5)
        top_n: 持仓数量
        train_start: 训练开始日期 (yyyy-mm-dd)
        train_end: 训练结束日期 (yyyy-mm-dd)
        test_start: 测试开始日期 (yyyy-mm-dd)
        test_end: 测试结束日期 (yyyy-mm-dd)
        initial_capital: 初始资金
        commission_rate: 手续费率
        slippage: 滑点
        enable_t1: 是否启用 T+1 交易
        enable_limit_up_filter: 是否过滤涨跌停
    """

    # 因子配置
    factor_type: str = "custom"
    factor_params: Dict[str, Any] = field(default_factory=dict)

    # 模型配置
    model_type: str = "lgbm"
    model_params: Dict[str, Any] = field(default_factory=lambda: DEFAULT_LGBM_PARAMS.copy())

    # 策略配置
    strategy_type: str = "weekly_top5"
    top_n: int = 5

    # 时间配置
    train_start: str = "2021-01-01"
    train_end: str = "2023-12-31"
    test_start: str = "2024-01-01"
    test_end: str = "2024-12-31"

    # 回测参数
    initial_capital: float = 10_000_000
    commission_rate: float = 0.0003
    slippage: float = 0.0001

    # 交易约束
    enable_t1: bool = True
    enable_limit_up_filter: bool = True

    @classmethod
    def from_dict(cls, config: Dict[str, Any]) -> "BacktestConfig":
        """
        从字典创建 BacktestConfig 实例

        Args:
            config: 配置字典，格式如下：
                {
                    "factor": {"type": "...", "params": {...}},
                    "model": {"type": "...", "params": {...}},
                    "strategy": {"type": "...", "top_n": ...},
                    "backtest": {
                        "train_start": "...",
                        "train_end": "...",
                        ...
                    }
                }

        Returns:
            BacktestConfig 实例

        Raises:
            ValueError: 当缺少必需的 backtest 部分时
        """
        # 检查必需的 backtest 部分
        if "backtest" not in config:
            raise ValueError("Missing required section: 'backtest'")

        backtest = config["backtest"]

        # 解析因子配置
        factor_type = "custom"
        factor_params: Dict[str, Any] = {}
        if "factor" in config:
            factor_type = config["factor"].get("type", "custom")
            factor_params = config["factor"].get("params", {})

        # 解析模型配置
        model_type = "lgbm"
        model_params: Dict[str, Any] = DEFAULT_LGBM_PARAMS.copy()
        if "model" in config:
            model_type = config["model"].get("type", "lgbm")
            if "params" in config["model"]:
                # 合并默认参数和用户参数
                model_params = DEFAULT_LGBM_PARAMS.copy()
                model_params.update(config["model"]["params"])

        # 解析策略配置
        strategy_type = "weekly_top5"
        top_n = 5
        if "strategy" in config:
            strategy_type = config["strategy"].get("type", "weekly_top5")
            top_n = config["strategy"].get("top_n", 5)

        # 解析回测配置
        initial_capital = backtest.get("initial_capital", 10_000_000)
        commission_rate = backtest.get("commission_rate", 0.0003)
        slippage = backtest.get("slippage", 0.0001)

        return cls(
            factor_type=factor_type,
            factor_params=factor_params,
            model_type=model_type,
            model_params=model_params,
            strategy_type=strategy_type,
            top_n=top_n,
            train_start=backtest.get("train_start", "2021-01-01"),
            train_end=backtest.get("train_end", "2023-12-31"),
            test_start=backtest.get("test_start", "2024-01-01"),
            test_end=backtest.get("test_end", "2024-12-31"),
            initial_capital=initial_capital,
            commission_rate=commission_rate,
            slippage=slippage,
        )

    def to_dict(self) -> Dict[str, Any]:
        """
        序列化为字典

        Returns:
            配置字典
        """
        return {
            "factor": {
                "type": self.factor_type,
                "params": self.factor_params,
            },
            "model": {
                "type": self.model_type,
                "params": self.model_params,
            },
            "strategy": {
                "type": self.strategy_type,
                "top_n": self.top_n,
            },
            "backtest": {
                "train_start": self.train_start,
                "train_end": self.train_end,
                "test_start": self.test_start,
                "test_end": self.test_end,
                "initial_capital": self.initial_capital,
                "commission_rate": self.commission_rate,
                "slippage": self.slippage,
                "enable_t1": self.enable_t1,
                "enable_limit_up_filter": self.enable_limit_up_filter,
            },
        }

    @staticmethod
    def get_default_template() -> Dict[str, Any]:
        """返回默认配置模板"""
        return BacktestConfig().to_dict()
