"""Tests for canonical labels and purged walk-forward splits."""

from __future__ import annotations

import pandas as pd
import pytest

from trading_system.labels import forward_close_return
from trading_system.validation import make_purged_walk_forward_splits


def test_forward_close_return_has_expected_direction_and_warmup() -> None:
    dates = pd.date_range("2024-01-01", periods=6, freq="D")
    idx = pd.MultiIndex.from_product([dates, ["A"]], names=["date", "symbol"])
    data = pd.DataFrame({"close": [100.0, 110.0, 121.0, 133.1, 146.41, 161.051]}, index=idx)

    labels = forward_close_return(data, horizon=2)

    assert labels.loc[(dates[0], "A")] == pytest.approx(0.21)
    assert labels.loc[(dates[1], "A")] == pytest.approx(0.21)
    assert dates[-1] not in labels.index.get_level_values("date")
    assert dates[-2] not in labels.index.get_level_values("date")


def test_forward_close_return_supports_qlib_level_names() -> None:
    dates = pd.date_range("2024-01-01", periods=4, freq="D")
    idx = pd.MultiIndex.from_product([dates, ["SH000001"]], names=["datetime", "instrument"])
    data = pd.DataFrame({"close": [100.0, 101.0, 102.0, 103.0]}, index=idx)

    labels = forward_close_return(data, horizon=1)

    assert labels.index.names == ["datetime", "instrument"]
    assert labels.iloc[0] == pytest.approx(0.01)


def test_forward_close_return_shifts_each_symbol_through_missing_dates() -> None:
    dates = pd.date_range("2024-01-01", periods=4, freq="D")
    index = pd.MultiIndex.from_tuples(
        [
            (dates[0], "A"),
            (dates[0], "B"),
            (dates[1], "A"),
            (dates[2], "A"),
            (dates[2], "B"),
            (dates[3], "A"),
        ],
        names=["date", "symbol"],
    )
    data = pd.DataFrame(
        {"close": [100.0, 50.0, 110.0, 121.0, 55.0, 133.1]},
        index=index,
    )

    labels = forward_close_return(data, horizon=1)

    # B's next observation is dates[2], even though B is absent on dates[1].
    assert labels.loc[(dates[0], "B")] == pytest.approx(0.10)
    assert labels.loc[(dates[0], "A")] == pytest.approx(0.10)


def test_walk_forward_split_purges_before_validation() -> None:
    dates = pd.date_range("2018-01-01", "2025-12-31", freq="B")
    splits = make_purged_walk_forward_splits(
        dates,
        validation_years=[2021],
        purge_days=5,
        min_train_days=100,
    )

    assert len(splits) == 1
    split = splits[0]
    assert split.valid_dates[0].year == 2021
    assert len(split.purge_dates) == 5
    assert split.train_dates[-1] < split.purge_dates[0] < split.valid_dates[0]
    assert set(split.train_dates).isdisjoint(split.valid_dates)
    assert set(split.purge_dates).isdisjoint(split.valid_dates)


def test_walk_forward_skips_insufficient_history() -> None:
    dates = pd.date_range("2020-01-01", "2021-12-31", freq="B")
    splits = make_purged_walk_forward_splits(
        dates,
        validation_years=[2021],
        min_train_days=10_000,
    )
    assert splits == []
