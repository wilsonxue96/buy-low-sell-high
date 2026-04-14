"""Unit tests for FactorPreprocessor."""

import numpy as np
import pandas as pd
import pytest

from trading_system.factors.preprocess import FactorPreprocessor


def _make_feature_data(n_days=20, n_stocks=50, n_factors=3, seed=42):
    np.random.seed(seed)
    dates = pd.date_range("2023-01-01", periods=n_days, freq="D")
    stocks = [f"SH{i:06d}" for i in range(n_stocks)]
    idx = pd.MultiIndex.from_product([dates, stocks], names=["datetime", "instrument"])

    data = {}
    for i in range(n_factors):
        vals = np.random.randn(len(idx)) * 10
        data[f"FACTOR{i}"] = vals

    df = pd.DataFrame(data, index=idx)
    # Inject some NaN values
    nan_mask = np.random.random(len(idx)) < 0.02
    for col in df.columns:
        df.loc[nan_mask, col] = np.nan

    return df


class TestFactorPreprocessor:
    def test_winsorize_clips_outliers(self):
        df = _make_feature_data()
        # Inject extreme outlier
        df.iloc[0, 0] = 9999.0

        processor = FactorPreprocessor(winsorize=True, zscore=False, median_fill=False)
        result = processor.fit_transform(df)

        # Outlier should be clipped
        assert result.iloc[0, 0] < 100

    def test_zscore_centers_values(self):
        df = _make_feature_data()
        processor = FactorPreprocessor(winsorize=False, zscore=True, median_fill=False)
        result = processor.fit_transform(df)

        # Each day's factor should have mean ~ 0
        for dt in result.index.get_level_values(0).unique()[:5]:
            dt_data = result.loc[dt].dropna()
            for col in dt_data.columns:
                assert abs(dt_data[col].mean()) < 0.01, f"Day {dt} col {col} not centered"

    def test_median_fill_handles_nans(self):
        df = _make_feature_data()
        n_na_before = df.isna().sum().sum()

        processor = FactorPreprocessor(winsorize=False, zscore=False, median_fill=True)
        result = processor.fit_transform(df)

        n_na_after = result.isna().sum().sum()
        assert n_na_after < n_na_before  # at least some NaNs filled

    def test_full_pipeline(self):
        df = _make_feature_data()
        processor = FactorPreprocessor(winsorize=True, zscore=True, median_fill=True)
        result = processor.fit_transform(df)

        # Should not have inf or extreme values
        assert not np.any(np.isinf(result.values))

    def test_empty_or_near_empty_day(self):
        """Should handle days with very few stocks gracefully."""
        dates = [pd.Timestamp("2023-01-01"), pd.Timestamp("2023-01-02")]
        stocks = [f"SH{i:06d}" for i in range(3)]  # Very few stocks
        idx = pd.MultiIndex.from_product([dates, stocks], names=["datetime", "instrument"])

        df = pd.DataFrame({"FACT0": np.random.randn(6)}, index=idx)
        processor = FactorPreprocessor(winsorize=True, zscore=True)
        result = processor.fit_transform(df)
        assert len(result) == 6
