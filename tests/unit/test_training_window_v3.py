"""Acceptance tests for the preregistered training-window matrix."""

from __future__ import annotations

import numpy as np
import pandas as pd

from trading_system.experiments.factor_family_challenger import MAX_ESTIMATORS
from trading_system.experiments.training_window_v3 import (
    MODEL_PARAMS,
    WINDOW_ORDER,
    _inner_window_dates,
    _window_dates,
)


def test_training_window_matrix_is_exactly_preregistered() -> None:
    assert WINDOW_ORDER == ("W0_EXPANDING", "W1_ROLLING_5Y", "W2_ROLLING_3Y")
    assert MODEL_PARAMS["max_depth"] == 6
    assert MODEL_PARAMS["num_leaves"] == 31
    assert MODEL_PARAMS["n_estimators"] == MAX_ESTIMATORS


def test_window_boundaries_are_causal_calendar_year_windows() -> None:
    dates = pd.date_range("2015-01-01", "2025-12-31", freq="D")
    expanding = _window_dates(dates, "W0_EXPANDING")
    rolling_5y = _window_dates(dates, "W1_ROLLING_5Y")
    rolling_3y = _window_dates(dates, "W2_ROLLING_3Y")

    assert expanding[0] == dates[0]
    assert expanding[-1] == dates[-1]
    assert rolling_5y[0] == pd.Timestamp("2020-12-31")
    assert rolling_3y[0] == pd.Timestamp("2022-12-31")
    assert rolling_5y[-1] == dates[-1]
    assert rolling_3y[-1] == dates[-1]
    assert set(rolling_5y).issubset(set(expanding))
    assert set(rolling_3y).issubset(set(rolling_5y))


def test_inner_split_is_time_ordered_and_purged() -> None:
    dates = pd.date_range("2020-01-01", periods=300, freq="B")
    inner_train, inner_valid = _inner_window_dates(dates)

    assert len(inner_train) > 0
    assert len(inner_valid) > 0
    assert inner_train[-1] < inner_valid[0]
    assert (inner_valid[0] - inner_train[-1]).days >= 5
    assert np.all(inner_train < inner_valid[0])
