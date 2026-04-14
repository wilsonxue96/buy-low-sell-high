"""Unit tests for FactorFlipper."""

import numpy as np
import pandas as pd
import pytest

from trading_system.factors.flipper import FactorFlipper


def _make_metrics():
    return pd.DataFrame({
        "factor_name": ["POSITIVE", "STABLE_NEGATIVE", "WEAK_NEGATIVE", "NOISE"],
        "IC_mean": [0.01, -0.02, -0.001, 0.0],
        "RankIC_mean": [0.008, -0.015, -0.002, 0.0],
        "RankIC_IR": [0.10, -0.10, -0.03, 0.01],
        "IC_IR": [0.05, -0.08, -0.02, 0.005],
        "IC_win_rate": [0.55, 0.40, 0.48, 0.50],
        "RankIC_win_rate": [0.55, 0.40, 0.48, 0.50],
        "LS_return_mean": [0.01, -0.02, -0.001, 0.0],
        "LS_Sharpe": [0.08, -0.12, -0.03, 0.01],
    })


class TestFactorFlipper:
    def test_get_flip_candidates(self):
        df = _make_metrics()
        flipper = FactorFlipper(df)
        candidates = flipper.get_flip_candidates(threshold=-0.05)
        assert "STABLE_NEGATIVE" in candidates
        assert "WEAK_NEGATIVE" not in candidates  # IR only -0.03, threshold is -0.05
        assert "POSITIVE" not in candidates
        assert "NOISE" not in candidates

    def test_create_flipped_metrics(self):
        df = _make_metrics()
        flipper = FactorFlipper(df)
        result = flipper.create_flipped_metrics(threshold=-0.05)

        # Original + one flipped
        assert len(result) == len(df) + 1
        assert "STABLE_NEGATIVE_flipped" in result["factor_name"].values

        # Flipped row should have positive metrics
        flipped = result[result["factor_name"] == "STABLE_NEGATIVE_flipped"].iloc[0]
        assert flipped["RankIC_IR"] > 0
        assert flipped["RankIC_mean"] > 0
        assert flipped["IC_mean"] > 0
        assert flipped["IC_IR"] > 0
        assert flipped["IC_win_rate"] > 0.5  # 1 - 0.40 = 0.60
