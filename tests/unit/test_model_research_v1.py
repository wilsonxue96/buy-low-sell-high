"""Regression and leakage tests for Model Research v1 primitives."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import Ridge

from trading_system.experiments.model_research_v1 import (
    GAM_LEVELS,
    MODEL_SEEDS,
    RIDGE_ALPHAS,
    _WeightedRidge,
    _fit_scaler,
    _group_sizes,
    _inner_dates,
    _relevance_labels,
    _transform_scaled,
)
from trading_system.validation import WalkForwardSplit


def _panel_index(n_dates: int = 2, symbols: tuple[str, ...] = ("A", "B", "C")) -> pd.MultiIndex:
    return pd.MultiIndex.from_product(
        [pd.date_range("2021-01-01", periods=n_dates, freq="D"), symbols],
        names=["date", "symbol"],
    )


def test_relevance_labels_are_fixed_five_datewise_bins() -> None:
    index = _panel_index(n_dates=1, symbols=tuple("ABCDEFGHIJ"))
    labels = pd.Series(np.arange(10, dtype=float), index=index)

    relevance = _relevance_labels(labels)

    assert relevance.dtype == np.int32
    assert relevance.tolist() == [0, 0, 1, 1, 2, 2, 3, 3, 4, 4]
    assert relevance.min() == 0
    assert relevance.max() == 4


def test_rank_query_groups_require_sorted_date_symbol_index() -> None:
    index = _panel_index(n_dates=2)
    assert _group_sizes(index) == [3, 3]

    with pytest.raises(ValueError, match="sorted by date and symbol"):
        _group_sizes(index[[1, 0, 2, 3, 4, 5]])


def test_inner_validation_is_time_ordered_and_purged() -> None:
    dates = pd.date_range("2016-01-01", periods=400, freq="D")
    split = WalkForwardSplit(
        fold="2021",
        train_dates=dates,
        purge_dates=dates[-5:],
        valid_dates=pd.date_range("2021-01-01", periods=10, freq="D"),
    )

    inner_train, inner_valid = _inner_dates(split)

    assert inner_train.is_monotonic_increasing
    assert inner_valid.is_monotonic_increasing
    assert inner_train[-1] < inner_valid[0]
    assert not set(inner_train[-5:]).intersection(set(inner_valid))


def test_weighted_ridge_matches_sklearn_weighted_solution() -> None:
    x = np.array([[0.0, 1.0], [1.0, 0.0], [2.0, 1.0], [3.0, 2.0]])
    y = np.array([0.1, 0.4, 0.9, 1.2])
    weights = np.array([1.0, 2.0, 1.0, 3.0])
    alpha = 10.0

    ours = _WeightedRidge.fit(x, y, weights, alpha)
    reference = Ridge(alpha=alpha, solver="cholesky").fit(x, y, sample_weight=weights)

    np.testing.assert_allclose(ours.coef_, reference.coef_, rtol=1e-9, atol=1e-10)
    np.testing.assert_allclose(ours.intercept_, reference.intercept_, rtol=1e-9, atol=1e-10)


def test_linear_transforms_are_fit_from_training_frame_only() -> None:
    train = pd.DataFrame({"x": [1.0, 2.0, np.nan], "y": [10.0, 20.0, 30.0]})
    train_with_unseen_validation_value = pd.concat(
        [train, pd.DataFrame({"x": [1000.0], "y": [-1000.0]})], ignore_index=True
    )

    train_params = _fit_scaler(train)
    changed_params = _fit_scaler(train_with_unseen_validation_value)

    assert train_params[0]["x"] == 1.5
    assert train_params[1]["x"] != changed_params[1]["x"]
    transformed = _transform_scaled(train, train_params)
    assert np.isfinite(transformed).all()


def test_model_research_grids_and_seed_contract_are_fixed() -> None:
    assert RIDGE_ALPHAS == (0.1, 1.0, 10.0, 100.0, 1000.0)
    assert tuple(GAM_LEVELS) == ("LOW", "MEDIUM", "HIGH")
    assert MODEL_SEEDS == (17, 42, 2026)
