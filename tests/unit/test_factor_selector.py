"""Unit tests for FactorSelector."""

import pandas as pd
import pytest

from trading_system.factors.selector import FactorSelector, SelectionResult


def _make_metrics_df(n=20, seed=42):
    """Create fake metrics DataFrame with varied IC/RankIC values."""
    import numpy as np
    np.random.seed(seed)
    return pd.DataFrame({
        "factor_name": [f"FACTOR{i}" for i in range(n)],
        "IC_mean": np.random.randn(n) * 0.01,
        "IC_std": np.abs(np.random.randn(n) * 0.05) + 0.01,
        "IC_IR": np.random.randn(n) * 0.1,
        "RankIC_mean": np.random.randn(n) * 0.01,
        "RankIC_std": np.abs(np.random.randn(n) * 0.03) + 0.01,
        "RankIC_IR": np.random.randn(n) * 0.15,
        "IC_win_rate": np.random.uniform(0.3, 0.7, n),
        "RankIC_win_rate": np.random.uniform(0.3, 0.7, n),
        "valid_ratio": np.random.uniform(0.8, 1.0, n),
    })


class TestFactorSelector:
    def test_select_returns_result(self):
        df = _make_metrics_df()
        selector = FactorSelector(df)
        result = selector.select()
        assert isinstance(result, SelectionResult)
        assert isinstance(result.selected, pd.DataFrame)
        assert isinstance(result.dropped, pd.DataFrame)
        assert isinstance(result.summary, dict)

    def test_summary_is_consistent(self):
        df = _make_metrics_df()
        selector = FactorSelector(df)
        result = selector.select()
        s = result.summary
        assert s["total"] == len(df)
        assert s["selected"] + s["dropped"] == s["total"]

    def test_strong_positive_factor_is_selected(self):
        df = _make_metrics_df(n=10)
        # Inject a clearly good factor
        df.loc[0, "RankIC_IR"] = 0.10
        df.loc[0, "RankIC_mean"] = 0.02
        df.loc[0, "IC_mean"] = 0.02

        selector = FactorSelector(df)
        result = selector.select()
        assert "FACTOR0" in result.selected["factor_name"].values

    def test_double_negative_factor_is_dropped(self):
        df = _make_metrics_df(n=10)
        # Inject a clearly bad factor (both IC and RankIC negative)
        df.loc[0, "RankIC_IR"] = -0.10
        df.loc[0, "RankIC_mean"] = -0.02
        df.loc[0, "IC_mean"] = -0.02

        selector = FactorSelector(df)
        result = selector.select()
        assert "FACTOR0" in result.dropped["factor_name"].values

    def test_borderline_factor_is_kept(self):
        df = _make_metrics_df(n=10)
        df.loc[0, "RankIC_IR"] = 0.04  # > 0.03 weak threshold
        df.loc[0, "RankIC_mean"] = 0.006  # > 0.005
        df.loc[0, "IC_mean"] = 0.006

        selector = FactorSelector(df)
        result = selector.select()
        # Should be borderline but kept
        assert "FACTOR0" in result.selected["factor_name"].values

    def test_strict_thresholds(self):
        """Tighter thresholds should drop more factors."""
        df = _make_metrics_df(n=10)
        selector_default = FactorSelector(df)
        result_default = selector_default.select()

        selector_strict = FactorSelector(
            df, keep_ric_ir=0.10, keep_ric_mean=0.05,
            weak_drop_ric_ir=0.05, weak_drop_ric_mean=0.01,
        )
        result_strict = selector_strict.select()

        assert result_strict.summary["selected"] <= result_default.summary["selected"]

    def test_empty_dataframe(self):
        df = pd.DataFrame(columns=["factor_name", "IC_mean", "IC_std", "IC_IR",
                                    "RankIC_mean", "RankIC_std", "RankIC_IR",
                                    "IC_win_rate", "RankIC_win_rate"])
        selector = FactorSelector(df)
        result = selector.select()
        assert len(result.selected) == 0
        assert len(result.dropped) == 0
