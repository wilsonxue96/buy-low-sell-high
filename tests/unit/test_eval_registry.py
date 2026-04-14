"""Unit tests for eval registry."""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import pandas as pd
import numpy as np
from trading_system.eval_registry import (
    register_eval, get_eval_for_task, compute_eval_details,
    mse_eval, ic_eval, rank_ic_eval, _eval_registry,
)


class TestEvalRegistry:
    def test_list_all(self):
        assert "mse" in _eval_registry
        assert "ic" in _eval_registry
        assert "rank_ic" in _eval_registry

    def test_get_registered(self):
        assert callable(_eval_registry.get("mse"))
        assert callable(_eval_registry.get("ic"))

    def test_get_unknown_raises(self):
        try:
            get_eval_for_task("single_stock", metric_name="unknown")
            assert False, "Should raise ValueError"
        except ValueError:
            pass


class TestGetEvalForTask:
    def test_single_stock(self):
        fn = get_eval_for_task("single_stock")
        assert fn is ic_eval

    def test_cross_sectional(self):
        fn = get_eval_for_task("cross_sectional")
        assert fn is rank_ic_eval

    def test_explicit_metric(self):
        fn = get_eval_for_task("single_stock", metric_name="mse")
        assert fn is mse_eval


class TestComputeEvalDetails:
    def test_ic_simple(self):
        pred = pd.Series([0.1, 0.2, 0.3], index=pd.MultiIndex.from_tuples([
            ("2024-01-01", "A"), ("2024-01-01", "B"), ("2024-01-01", "C")
        ], names=["datetime", "instrument"]))
        label = pred + 0.01
        result = compute_eval_details(pred, label, "ic")
        assert "score" in result
        assert result["metric"] == "ic"

    def test_mse_simple(self):
        pred = pd.Series([1.0, 2.0, 3.0])
        label = pd.Series([1.1, 2.1, 3.1])
        result = compute_eval_details(pred, label, "mse")
        assert "score" in result
        assert result["score"] < 0  # negative MSE
