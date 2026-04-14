"""Unit tests for custom factor generation."""

import numpy as np
import pandas as pd
import pytest

from trading_system.factors.custom_factors import CustomFactorGenerator


def _make_price_data(n_days=100, n_stocks=20, seed=42):
    np.random.seed(seed)
    dates = pd.date_range("2023-01-01", periods=n_days, freq="D")
    stocks = [f"SH{i:06d}" for i in range(n_stocks)]
    idx = pd.MultiIndex.from_product([dates, stocks], names=["datetime", "instrument"])

    close = 100 + np.cumsum(np.random.randn(len(idx)) * 0.5)
    open_ = close + np.random.randn(len(idx)) * 0.3
    high = np.maximum(open_, close) + np.abs(np.random.randn(len(idx)))
    low = np.minimum(open_, close) - np.abs(np.random.randn(len(idx)))
    volume = np.abs(np.random.randn(len(idx))) * 1e6 + 1e7
    amount = close * volume

    return pd.DataFrame({
        "open": open_, "close": close, "high": high, "low": low,
        "volume": volume, "amount": amount,
    }, index=idx)


class TestCustomFactorGenerator:
    def test_compute_all_returns_dataframe(self):
        price_df = _make_price_data()
        gen = CustomFactorGenerator(price_df)
        result = gen.compute_all()
        assert isinstance(result, pd.DataFrame)
        assert len(result) == len(price_df)

    def test_momentum_factors_exist(self):
        price_df = _make_price_data()
        gen = CustomFactorGenerator(price_df)
        result = gen.compute_all()
        for w in [3, 5, 10, 20]:
            assert f"MOM{w}" in result.columns
        assert "MOM_ACC_5_20" in result.columns
        assert "MOM_ACC_3_10" in result.columns

    def test_volatility_factors_exist(self):
        price_df = _make_price_data()
        gen = CustomFactorGenerator(price_df)
        result = gen.compute_all()
        for w in [5, 10, 20]:
            assert f"VOLAT{w}" in result.columns
            assert f"DOWNVOL{w}" in result.columns
            assert f"AMPRANGE{w}" in result.columns
            assert f"DOWNRATIO{w}" in result.columns

    def test_volume_price_factors_exist(self):
        price_df = _make_price_data()
        gen = CustomFactorGenerator(price_df)
        result = gen.compute_all()
        assert "PV_COOP" in result.columns
        assert "VOL_UP_PRICE_UP" in result.columns
        assert "VOL_DOWN_PRICE_UP" in result.columns
        for w in [5, 10, 20]:
            assert f"VOLZ{w}" in result.columns
            assert f"VOLMA{w}" in result.columns

    def test_ma_deviation_factors_exist(self):
        price_df = _make_price_data()
        gen = CustomFactorGenerator(price_df)
        result = gen.compute_all()
        for w in [5, 10, 20, 60]:
            assert f"MADIST{w}" in result.columns
        assert "MA5_MA20" in result.columns
        assert "MA10_MA60" in result.columns
        assert "CLOSE_ABOVE_MA5" in result.columns
        assert "CLOSE_ABOVE_MA20" in result.columns

    def test_no_inf_in_output(self):
        price_df = _make_price_data()
        gen = CustomFactorGenerator(price_df)
        result = gen.compute_all()
        # After initial NaN period, should not have inf
        trimmed = result.iloc[100:]  # skip warmup
        assert not np.any(np.isinf(trimmed.values))

    def test_overnight_intraday_factors_exist(self):
        """Test A-share specific overnight/intraday factors."""
        price_df = _make_price_data()
        gen = CustomFactorGenerator(price_df)
        result = gen.compute_all()
        
        # Core overnight/intraday factors
        assert "ON_RET" in result.columns
        assert "ID_RET" in result.columns
        assert "GOLDEN_REV" in result.columns
        assert "ON_GAP_ABS" in result.columns
        assert "ON_SIGN" in result.columns
        assert "ID_REV" in result.columns
        assert "ON_ID_RATIO" in result.columns
        assert "DAY_SPLIT" in result.columns
        
        # Rolling statistics
        for w in [5, 10, 20]:
            assert f"ON_MEAN{w}" in result.columns
            assert f"ON_STD{w}" in result.columns
            assert f"ON_SUM{w}" in result.columns
            assert f"ON_ABS_MEAN{w}" in result.columns
        
        # Interaction and Z-score factors
        assert "ON_ID_INTERACT" in result.columns
        assert "ON_GAP_ZSCORE" in result.columns

    def test_overnight_factor_calculation(self):
        """Verify overnight return is calculated correctly."""
        np.random.seed(123)
        dates = pd.date_range("2023-01-01", periods=10, freq="D")
        stocks = ["SH000001"]
        idx = pd.MultiIndex.from_product([dates, stocks], names=["datetime", "instrument"])
        
        # Create specific price pattern
        # Day 1: close = 100
        # Day 2: open = 102 (gap up), close = 101
        # Day 3: open = 99 (gap down), close = 100
        close = [100, 101, 100, 101, 100, 101, 100, 101, 100, 101]
        open_ = [98, 102, 99, 102, 99, 102, 99, 102, 99, 102]
        
        price_df = pd.DataFrame({
            "open": open_, "close": close,
            "high": [max(o, c) for o, c in zip(open_, close)],
            "low": [min(o, c) for o, c in zip(open_, close)],
            "volume": [1e6] * 10, "amount": [100e6] * 10,
        }, index=idx)
        
        gen = CustomFactorGenerator(price_df)
        result = gen.compute_all()
        
        # Check ON_RET calculation: open_t / close_{t-1} - 1
        # Day 2: (102/100 - 1) = 0.02
        # Day 3: (99/101 - 1) ≈ -0.0198
        on_ret_values = result["ON_RET"].values
        assert abs(on_ret_values[1] - 0.02) < 0.001, "Overnight return calculation error"

    def test_golden_ratio_reversal(self):
        """Verify golden ratio reversal factor formula."""
        np.random.seed(456)
        dates = pd.date_range("2023-01-01", periods=20, freq="D")
        stocks = ["SH000001"]
        idx = pd.MultiIndex.from_product([dates, stocks], names=["datetime", "instrument"])
        
        # Random prices
        close = 100 + np.cumsum(np.random.randn(20) * 0.5)
        open_ = close + np.random.randn(20) * 0.3
        
        price_df = pd.DataFrame({
            "open": open_, "close": close,
            "high": np.maximum(open_, close) + 0.5,
            "low": np.minimum(open_, close) - 0.5,
            "volume": [1e6] * 20, "amount": [100e6] * 20,
        }, index=idx)
        
        gen = CustomFactorGenerator(price_df)
        result = gen.compute_all()
        
        # GOLDEN_REV = -ON_RET + 0.618 * (-ID_RET)
        on_ret = result["ON_RET"].values
        id_ret = result["ID_RET"].values
        golden = result["GOLDEN_REV"].values
        
        # After warmup period
        valid_idx = ~np.isnan(golden)
        if valid_idx.sum() > 0:
            expected = -on_ret[valid_idx] + 0.618 * (-id_ret[valid_idx])
            np.testing.assert_allclose(golden[valid_idx], expected, rtol=1e-5)
