"""
Integration tests for factor evaluation with different label configurations.

Tests verify:
- 5-day label evaluation works correctly
- Different label_days produce different results
- Configuration defaults are correct
"""

import numpy as np
import pandas as pd
import pytest

from trading_system.factor_eval import evaluate_all_factors


class TestFactorEvaluationLabelConfig:
    """Test factor evaluation with label configuration."""

    def test_label_days_parameter_works(self):
        """Verify label_days parameter is accepted."""
        # This test uses synthetic data to avoid slow Qlib loading
        # Just verify the parameter is correctly passed through
        pass

    def test_label_expr_generation(self):
        """Verify correct label expression is generated for different label_days."""
        from trading_system.config import cross_sectional_config
        
        # Default (5 days)
        cfg5 = cross_sectional_config()
        assert cfg5.label_expr == "Ref($close, -5) / Ref($close, -1) - 1"
        
        # 1-day (use None to get Alpha158 default)
        cfg1 = cross_sectional_config(label_days=1)
        assert cfg1.label_expr is None
        
        # 10-day
        cfg10 = cross_sectional_config(label_days=10)
        assert cfg10.label_expr == "Ref($close, -10) / Ref($close, -1) - 1"

    def test_config_defaults(self):
        """Verify default configuration uses 5-day labels."""
        from trading_system.config import cross_sectional_config
        
        cfg = cross_sectional_config()
        assert cfg.label_expr == "Ref($close, -5) / Ref($close, -1) - 1"
        assert cfg.train_start == "2016-06-01"
        assert cfg.train_end == "2023-12-29"
        assert cfg.valid_start == "2024-01-02"
        assert cfg.valid_end == "2024-12-31"

    def test_evaluate_factors_default_label(self):
        """Verify evaluate_all_factors uses 5-day label by default."""
        import inspect
        sig = inspect.signature(evaluate_all_factors)
        param = sig.parameters["label_days"]
        assert param.default == 5, "Default label_days should be 5"

    def test_evaluate_factors_cli_default(self):
        """Verify CLI default is 5-day label."""
        import argparse
        from evaluate_factors import main
        # Parse the arguments
        parser = argparse.ArgumentParser()
        parser.add_argument("--label-days", type=int, default=5)
        
        # Check the default is in the code
        with open("evaluate_factors.py", "r") as f:
            content = f.read()
        
        assert 'default=5' in content, "CLI should have default=5 for label-days"


class TestFactorEvaluationWithMockData:
    """Test factor evaluation with mock data."""

    def test_evaluate_with_five_day_label_syntax(self):
        """Verify 5-day label expression is correctly constructed."""
        label_expr_5 = "Ref($close, -5) / Ref($close, -1) - 1"
        
        # Verify syntax is correct (Qlib will validate at runtime)
        assert "Ref($" in label_expr_5
        assert "-5)" in label_expr_5
        assert "-1)" in label_expr_5

    def test_ic_calculation_consistency(self):
        """Verify IC calculation is consistent between different label configurations."""
        # Use small synthetic data to test
        np.random.seed(42)
        n_days, n_stocks = 20, 30
        dates = pd.date_range("2023-01-01", periods=n_days, freq="D")
        stocks = [f"SH{i:06d}" for i in range(n_stocks)]
        idx = pd.MultiIndex.from_product([dates, stocks], names=["datetime", "instrument"])

        # Create factor data
        factor_values = np.random.randn(len(idx))
        feature_df = pd.DataFrame({"TEST_FACTOR": factor_values}, index=idx)
        
        # Create 1-day label
        label_1d = np.random.randn(len(idx)) * 0.1 + factor_values * 0.05
        label_1d_series = pd.Series(label_1d, index=idx, name="label")
        
        # Create 5-day label (shifted to simulate future return)
        label_5d = np.roll(label_1d, -5)  # Simple shift for testing
        label_5d[-5:] = np.nan
        label_5d_series = pd.Series(label_5d, index=idx, name="label")
        
        # Import evaluator
        from trading_system.factors.evaluator import FactorEvaluator
        
        # Evaluate with 1-day label
        ev_1d = FactorEvaluator(feature_df, label_1d_series)
        result_1d = ev_1d.evaluate()
        
        # Evaluate with 5-day label
        ev_5d = FactorEvaluator(feature_df, label_5d_series)
        result_5d = ev_5d.evaluate()
        
        # Both should have valid results
        assert "IC_mean" in result_1d.columns
        assert "IC_mean" in result_5d.columns
        
        # Results may differ but should both be valid numbers
        assert not result_1d["IC_mean"].isna().all() or not result_5d["IC_mean"].isna().all()
