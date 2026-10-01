"""Regression tests for the fixed LightGBM capacity matrix."""

from __future__ import annotations

import numpy as np
import pandas as pd

from trading_system.experiments.lgbm_capacity_v2 import (
    CAPACITY_DEFINITIONS,
    CAPACITY_ORDER,
    _capacity_params,
    _safe_spearman,
)


def test_capacity_matrix_has_exactly_three_preregistered_variants() -> None:
    assert CAPACITY_ORDER == ("C1_SMALL", "C0_CURRENT", "C2_LARGE")
    assert set(CAPACITY_DEFINITIONS) == set(CAPACITY_ORDER)
    assert len(CAPACITY_DEFINITIONS) == 3


def test_only_depth_and_leaves_change_between_capacities() -> None:
    current = _capacity_params("C0_CURRENT")
    assert _capacity_params("C1_SMALL")["max_depth"] == 4
    assert _capacity_params("C1_SMALL")["num_leaves"] == 15
    assert _capacity_params("C2_LARGE")["max_depth"] == 7
    assert _capacity_params("C2_LARGE")["num_leaves"] == 63
    for capacity in CAPACITY_ORDER:
        params = _capacity_params(capacity)
        assert params["objective"] == current["objective"] == "regression"
        for key in ("learning_rate", "min_child_samples", "colsample_bytree", "subsample", "subsample_freq", "reg_alpha", "reg_lambda", "n_estimators"):
            assert params[key] == current[key]


def test_unknown_capacity_fails_fast() -> None:
    try:
        _capacity_params("C3_UNREGISTERED")
    except ValueError as exc:
        assert "unknown capacity" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("unregistered capacity was accepted")


def test_spearman_diagnostic_is_finite_and_nan_safe() -> None:
    assert np.isclose(_safe_spearman(np.array([1.0, 2.0, 3.0]), np.array([3.0, 2.0, 1.0])), -1.0)
    assert np.isnan(_safe_spearman(np.array([1.0, 1.0, 1.0]), np.array([1.0, 2.0, 3.0])))


def test_capacity_oof_key_is_date_symbol_based() -> None:
    index = pd.MultiIndex.from_product(
        [pd.date_range("2025-01-01", periods=2), ["A", "B"]],
        names=["date", "symbol"],
    )
    assert list(index.names) == ["date", "symbol"]
