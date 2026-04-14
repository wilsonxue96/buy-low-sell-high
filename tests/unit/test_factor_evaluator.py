"""Unit tests for FactorEvaluator."""

import numpy as np
import pandas as pd
import pytest

from trading_system.factors.evaluator import FactorEvaluator


def _make_fake_data(n_factors=5, n_days=30, n_stocks=50, seed=42):
    """Create fake MultiIndex factor data and label."""
    np.random.seed(seed)
    dates = pd.date_range("2023-01-01", periods=n_days, freq="D")
    stocks = [f"SH{i:06d}" for i in range(n_stocks)]
    idx = pd.MultiIndex.from_product([dates, stocks], names=["datetime", "instrument"])

    feature_data = {}
    for i in range(n_factors):
        # Generate factor with known signal
        signal = np.random.randn(len(idx)) * 0.1
        if i == 0:
            # First factor has clear positive signal
            noise = np.random.randn(len(idx)) * 0.05
            signal = noise + 0.01  # slightly positive
        elif i == 1:
            # Second factor has clear negative signal
            signal = np.random.randn(len(idx)) * 0.05 - 0.01
        feature_data[f"FACTOR{i}"] = signal

    feature_df = pd.DataFrame(feature_data, index=idx)
    label = np.random.randn(len(idx)) * 0.02 + 0.001 * feature_data["FACTOR0"]

    return feature_df, pd.Series(label, index=idx, name="label")


class TestFactorEvaluator:
    def test_evaluate_returns_dataframe(self):
        feature_df, label = _make_fake_data(n_factors=3)
        ev = FactorEvaluator(feature_df, label)
        result = ev.evaluate()
        assert isinstance(result, pd.DataFrame)
        assert "factor_name" in result.columns
        assert len(result) == 3

    def test_evaluate_has_required_columns(self):
        feature_df, label = _make_fake_data()
        ev = FactorEvaluator(feature_df, label)
        result = ev.evaluate()
        required = [
            "factor_name", "IC_mean", "IC_std", "IC_IR", "RankIC_mean",
            "RankIC_std", "RankIC_IR", "IC_win_rate", "RankIC_win_rate",
            "valid_ratio", "LS_return_mean", "LS_Sharpe",
        ]
        for col in required:
            assert col in result.columns, f"Missing column: {col}"

    def test_evaluate_sorted_by_ric_ir(self):
        feature_df, label = _make_fake_data(n_factors=5)
        ev = FactorEvaluator(feature_df, label)
        result = ev.evaluate()
        ric_ir_values = result["RankIC_IR"].values
        assert all(ric_ir_values[i] >= ric_ir_values[i + 1] for i in range(len(ric_ir_values) - 1))

    def test_evaluate_small_sample(self):
        """Should handle very small datasets gracefully."""
        feature_df, label = _make_fake_data(n_days=3, n_stocks=10)
        ev = FactorEvaluator(feature_df, label)
        result = ev.evaluate()
        assert len(result) == 5

    def test_factor_with_clear_signal_detected(self):
        """Factor with injected signal should have higher metrics."""
        np.random.seed(123)
        n_days, n_stocks = 50, 100
        dates = pd.date_range("2023-01-01", periods=n_days, freq="D")
        stocks = [f"SH{i:06d}" for i in range(n_stocks)]
        idx = pd.MultiIndex.from_product([dates, stocks], names=["datetime", "instrument"])

        # Signal factor
        signal_factor = np.random.randn(len(idx))
        label = signal_factor * 0.3 + np.random.randn(len(idx)) * 0.1

        feature_df = pd.DataFrame({
            "SIGNAL": signal_factor,
            "NOISE": np.random.randn(len(idx)),
            "MORE_NOISE": np.random.randn(len(idx)),
        }, index=idx)
        label_series = pd.Series(label, index=idx, name="label")

        ev = FactorEvaluator(feature_df, label_series)
        result = ev.evaluate()

        signal_row = result[result["factor_name"] == "SIGNAL"].iloc[0]
        noise_row = result[result["factor_name"] == "NOISE"].iloc[0]

        # Signal factor should have higher absolute correlation
        assert abs(signal_row["RankIC_mean"]) > abs(noise_row["RankIC_mean"])
