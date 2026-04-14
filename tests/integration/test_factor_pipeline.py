"""
Integration tests for the factor pipeline.

These tests verify end-to-end factor evaluation, selection, and preprocessing
work together correctly. They use synthetic data rather than real Qlib data
to avoid network/disk dependencies.
"""

import numpy as np
import os
import pandas as pd
import pytest

from trading_system.factors.evaluator import FactorEvaluator
from trading_system.factors.selector import FactorSelector, save_selection
from trading_system.factors.flipper import FactorFlipper
from trading_system.factors.preprocess import FactorPreprocessor


def _make_integration_data(n_days=50, n_stocks=100, seed=42):
    """Create realistic fake factor data."""
    np.random.seed(seed)
    dates = pd.date_range("2023-01-01", periods=n_days, freq="D")
    stocks = [f"SH{i:06d}" for i in range(n_stocks)]
    idx = pd.MultiIndex.from_product([dates, stocks], names=["datetime", "instrument"])

    # Some factors with signal, some noise
    factors = {}
    # Good factor: slight positive correlation with label
    factors["GOOD_FACTOR"] = np.random.randn(len(idx)) * 0.5

    # Bad factor: slight negative correlation
    factors["BAD_FACTOR"] = np.random.randn(len(idx)) * 0.5

    # Pure noise
    for i in range(5):
        factors[f"NOISE_{i}"] = np.random.randn(len(idx))

    # Correlated pair
    base = np.random.randn(len(idx))
    factors["CORR_A"] = base
    factors["CORR_B"] = base + np.random.randn(len(idx)) * 1e-6

    feature_df = pd.DataFrame(factors, index=idx)

    # Label: positively correlated with GOOD_FACTOR, negatively with BAD_FACTOR
    label = (0.3 * factors["GOOD_FACTOR"] - 0.2 * factors["BAD_FACTOR"] +
             np.random.randn(len(idx)) * 0.5)

    return feature_df, pd.Series(label, index=idx, name="label")


class TestFactorEvaluationPipeline:
    """Test the full factor evaluation → selection pipeline."""

    def test_full_pipeline(self):
        feature_df, label = _make_integration_data(n_days=50)

        # Step 1: Evaluate
        evaluator = FactorEvaluator(feature_df, label)
        metrics = evaluator.evaluate()
        assert len(metrics) == len(feature_df.columns)

        # Step 2: Select
        selector = FactorSelector(metrics)
        selection = selector.select()
        assert selection.summary["total"] == len(metrics)
        assert selection.summary["selected"] + selection.summary["dropped"] == selection.summary["total"]

        # Step 3: Save
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            paths = save_selection(selection, save_dir=tmpdir)
            for p in paths:
                assert os.path.exists(p)
                assert os.path.getsize(p) > 0

    def test_good_factor_detected(self):
        """Good factor should rank higher than noise."""
        feature_df, label = _make_integration_data(n_days=100, n_stocks=200, seed=123)

        evaluator = FactorEvaluator(feature_df, label)
        metrics = evaluator.evaluate()

        good_row = metrics[metrics["factor_name"] == "GOOD_FACTOR"].iloc[0]
        noise_rows = metrics[metrics["factor_name"].str.startswith("NOISE")]

        # Good factor should generally rank higher
        assert good_row["RankIC_mean"] > noise_rows["RankIC_mean"].mean()

    def test_correlated_pair_detected(self):
        """Highly correlated pair should be deduplicated."""
        from trading_system.factors.dedup import FactorDedup

        feature_df, label = _make_integration_data(n_days=50, seed=999)
        evaluator = FactorEvaluator(feature_df, label)
        metrics = evaluator.evaluate()

        dedup = FactorDedup(feature_df, metrics)
        result = dedup.deduplicate(threshold=0.85)

        # CORR_A and CORR_B should not both be kept
        kept = result["kept_factors"]
        assert not ("CORR_A" in kept and "CORR_B" in kept)

    def test_preprocess_preserves_shape(self):
        """Preprocessing should not change DataFrame shape."""
        feature_df, label = _make_integration_data()

        processor = FactorPreprocessor(winsorize=True, zscore=True, median_fill=True)
        result = processor.fit_transform(feature_df)

        assert result.shape == feature_df.shape
        assert list(result.columns) == list(feature_df.columns)

    def test_selector_output_structure(self):
        """Selected factors CSV should have all required columns."""
        feature_df, label = _make_integration_data()

        evaluator = FactorEvaluator(feature_df, label)
        metrics = evaluator.evaluate()

        selector = FactorSelector(metrics)
        selection = selector.select()

        # Check required columns in selected
        required_cols = [
            "factor_name", "IC_mean", "IC_std", "IC_IR",
            "RankIC_mean", "RankIC_std", "RankIC_IR",
            "LS_Sharpe", "valid_ratio",
        ]
        for col in required_cols:
            assert col in selection.selected.columns, f"Missing: {col}"
