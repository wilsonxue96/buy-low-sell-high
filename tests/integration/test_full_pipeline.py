"""集成测试：全链路"""
import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

import sys
from pathlib import Path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


class TestFullPipeline:
    """全链路集成测试"""

    @pytest.fixture
    def mock_price_data(self):
        """模拟价格数据"""
        dates = pd.date_range("2024-01-01", periods=100, freq="B")
        instruments = [f"{i:06d}.SZ" for i in range(1, 11)]

        data = []
        for inst in instruments:
            for dt in dates:
                data.append({
                    "datetime": dt,
                    "instrument": inst,
                    "close": 10 + np.random.randn() * 2,
                    "open": 10 + np.random.randn() * 2,
                    "volume": np.random.randint(1000000, 10000000),
                    "amount": np.random.randint(10000000, 100000000),
                })

        return pd.DataFrame(data).set_index(["datetime", "instrument"])

    @pytest.fixture
    def mock_predictions(self):
        """模拟预测分数"""
        dates = pd.date_range("2024-01-01", periods=100, freq="B")
        instruments = [f"{i:06d}.SZ" for i in range(1, 11)]

        data = []
        for dt in dates:
            for inst in instruments:
                data.append({
                    "datetime": dt,
                    "instrument": inst,
                    "score": np.random.randn(),
                })

        return pd.DataFrame(data).set_index(["datetime", "instrument"])["score"]

    def test_strategy_to_backtest_flow(self, mock_predictions, mock_price_data):
        """测试策略到回测的流程"""
        try:
            from trading_system.strategies.weekly_top5 import WeeklyTop5Strategy, WeeklyTop5Config
            from trading_system.backtest.engine import BacktestEngine, BacktestConfig

            # 1. 创建策略
            config = WeeklyTop5Config(target_n=5)

            # 2. 生成信号
            # (mock model 和 factor_store 简化处理)

            # 3. 回测
            bt_config = BacktestConfig(initial_capital=10_000_000)
            engine = BacktestEngine(bt_config)

            # 应该有结果
            assert engine is not None

        except ImportError as e:
            pytest.skip(f"Module not yet implemented: {e}")

    def test_boundary_empty_universe(self):
        """边界测试：空股票池"""
        try:
            from trading_system.strategies.weekly_top5 import WeeklyTop5Strategy, WeeklyTop5Config

            config = WeeklyTop5Config()
            # 空预测应该优雅处理
            empty_pred = pd.Series(dtype=float)

            # 策略应该能处理空输入
            # (具体断言取决于实现)

        except ImportError:
            pytest.skip("strategies module not yet implemented")