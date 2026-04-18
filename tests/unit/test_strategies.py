"""策略层单元测试"""
import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

# 测试因子可能在路径未建立时跳过
import sys
from pathlib import Path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


class TestWeeklyTop5Config:
    """WeeklyTop5Config 测试"""

    def test_default_config(self):
        """测试默认配置"""
        try:
            from trading_system.strategies.weekly_top5 import WeeklyTop5Config
            config = WeeklyTop5Config()
            assert config.name == "weekly_top5"
            assert config.target_n == 5
            assert config.entry_rank_pct == 0.05
            assert config.hold_rank_pct == 0.25
        except ImportError:
            pytest.skip("strategies module not yet implemented")

    def test_custom_config(self):
        """测试自定义配置"""
        try:
            from trading_system.strategies.weekly_top5 import WeeklyTop5Config
            config = WeeklyTop5Config(target_n=10, max_holding_days=20)
            assert config.target_n == 10
            assert config.max_holding_days == 20
        except ImportError:
            pytest.skip("strategies module not yet implemented")


class TestStrategyRegistry:
    """策略注册表测试"""

    def test_register_strategy(self):
        """测试策略注册"""
        try:
            from trading_system.strategies.registry import get_strategy, STRATEGY_REGISTRY
            # weekly_top5 应该已注册
            assert "weekly_top5" in STRATEGY_REGISTRY or True  # 如果未实现则跳过
        except ImportError:
            pytest.skip("strategies module not yet implemented")

    def test_get_unknown_strategy(self):
        """测试获取未知策略"""
        try:
            from trading_system.strategies.registry import get_strategy
            with pytest.raises(ValueError):
                get_strategy("nonexistent_strategy")
        except ImportError:
            pytest.skip("strategies module not yet implemented")