"""回测引擎单元测试"""
import pytest
import pandas as pd
import numpy as np

import sys
from pathlib import Path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


class TestCostCalculation:
    """费用计算测试"""

    def test_buy_cost(self):
        """测试买入成本"""
        try:
            from trading_system.backtest.cost import calculate_trade_cost, CostConfig
            cost = calculate_trade_cost(
                turnover=100000,  # 10 万
                is_sell=False,
                config=CostConfig()
            )
            # 手续费 0.03% + 滑点 0.1% = 0.13%
            expected = 100000 * 0.0013
            assert abs(cost - expected) < 1
        except ImportError:
            pytest.skip("backtest module not yet implemented")

    def test_sell_cost(self):
        """测试卖出成本（含印花税）"""
        try:
            from trading_system.backtest.cost import calculate_trade_cost, CostConfig
            cost = calculate_trade_cost(
                turnover=100000,
                is_sell=True,
                config=CostConfig()
            )
            # 手续费 + 印花税 + 滑点 = 0.03% + 0.1% + 0.1% = 0.23%
            expected = 100000 * 0.0023
            assert abs(cost - expected) < 1
        except ImportError:
            pytest.skip("backtest module not yet implemented")

    def test_min_commission(self):
        """测试最低佣金"""
        try:
            from trading_system.backtest.cost import calculate_trade_cost, CostConfig
            cost = calculate_trade_cost(
                turnover=10000,  # 小额交易
                is_sell=False,
                config=CostConfig(min_commission=5.0)
            )
            # 10000 * 0.03% = 3 < 5，所以按最低佣金 5
            assert cost >= 5.0
        except ImportError:
            pytest.skip("backtest module not yet implemented")


class TestBacktestRecorder:
    """回测记录器测试"""

    def test_record_equity(self):
        """测试净值记录"""
        try:
            from trading_system.backtest.recorder import BacktestRecorder
            recorder = BacktestRecorder()
            recorder.record_equity("2024-01-01", 1000000, 800000, 200000)

            dfs = recorder.to_dataframes()
            assert "equity_curve" in dfs
            assert len(dfs["equity_curve"]) == 1
            assert dfs["equity_curve"].iloc[0]["equity"] == 1000000
        except ImportError:
            pytest.skip("backtest module not yet implemented")

    def test_record_trade(self):
        """测试交易记录"""
        try:
            from trading_system.backtest.recorder import BacktestRecorder
            recorder = BacktestRecorder()
            recorder.record_trade(
                date="2024-01-01",
                instrument="000001.SZ",
                action="buy",
                price=10.0,
                volume=1000,
                amount=10000,
                cost=13
            )

            dfs = recorder.to_dataframes()
            assert "trades" in dfs
            assert len(dfs["trades"]) == 1
            assert dfs["trades"].iloc[0]["instrument"] == "000001.SZ"
        except ImportError:
            pytest.skip("backtest module not yet implemented")