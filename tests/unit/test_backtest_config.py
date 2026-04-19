"""Unit tests for BacktestConfig dataclass."""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import pytest
from trading_system.backtest_config import BacktestConfig


class TestBacktestConfig:
    def test_from_dict_complete(self):
        config = BacktestConfig.from_dict({
            "factor": {"type": "custom", "params": {}},
            "model": {"type": "lgbm", "params": {"n_estimators": 200}},
            "strategy": {"type": "weekly_top5", "top_n": 5},
            "backtest": {
                "train_start": "2021-01-01",
                "train_end": "2023-12-31",
                "test_start": "2024-01-01",
                "test_end": "2024-12-31",
                "initial_capital": 10000000,
                "commission_rate": 0.0003,
                "slippage": 0.0001,
            }
        })
        assert config.factor_type == "custom"
        assert config.model_type == "lgbm"
        assert config.model_params["n_estimators"] == 200
        assert config.strategy_type == "weekly_top5"
        assert config.top_n == 5
        assert config.initial_capital == 10000000

    def test_from_dict_missing_backtest(self):
        with pytest.raises(ValueError, match="Missing required section"):
            BacktestConfig.from_dict({})

    def test_to_dict(self):
        config = BacktestConfig(
            factor_type="custom",
            model_type="lgbm",
            top_n=5,
            train_start="2021-01-01",
            train_end="2023-12-31",
            test_start="2024-01-01",
            test_end="2024-12-31",
            initial_capital=10000000,
        )
        d = config.to_dict()
        assert d["factor"]["type"] == "custom"
        assert d["strategy"]["top_n"] == 5

    def test_defaults(self):
        config = BacktestConfig()
        assert config.factor_type == "custom"
        assert config.model_type == "lgbm"
        assert config.model_params["n_estimators"] == 100
        assert config.top_n == 5
        assert config.initial_capital == 10_000_000
        assert config.commission_rate == 0.0003

    def test_from_dict_partial(self):
        """Test creating config with partial dict (missing factor/model/strategy)."""
        config = BacktestConfig.from_dict({
            "backtest": {
                "train_start": "2020-01-01",
                "train_end": "2022-12-31",
                "test_start": "2023-01-01",
                "test_end": "2023-12-31",
            }
        })
        # Should use defaults for missing sections
        assert config.train_start == "2020-01-01"
        assert config.factor_type == "custom"

    def test_get_default_template(self):
        template = BacktestConfig.get_default_template()
        assert "factor" in template
        assert "model" in template
        assert "strategy" in template
        assert "backtest" in template
        assert template["factor"]["type"] == "custom"
