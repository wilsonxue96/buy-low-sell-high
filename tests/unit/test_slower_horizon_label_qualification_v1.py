"""Tests for the preregistered slower-horizon label contract."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from trading_system.experiments.slower_horizon_label_qualification_v1 import (
    HORIZONS,
    _inner_dates,
    _purge_audit,
    build_label_set,
    execution_aligned_label,
)
from trading_system.validation import WalkForwardSplit, make_purged_walk_forward_splits


def _panel(periods: int = 40) -> pd.DataFrame:
    index = pd.MultiIndex.from_product(
        [pd.date_range("2021-01-01", periods=periods, freq="D"), ["A", "B"]],
        names=["date", "symbol"],
    )
    # Values are deliberately instrument-specific so a cross-instrument shift
    # would be visible in the expected formula.
    row = np.arange(len(index), dtype=float)
    return pd.DataFrame(
        {"open": 10.0 + row, "close": 11.0 + row * 1.5},
        index=index,
    )


def test_execution_aligned_labels_use_next_open_and_grouped_future_close() -> None:
    raw = _panel()

    labels, end_dates = execution_aligned_label(raw, 5)

    # A appears at rows 0, 2, ..., so t+1 uses row 2 and t+5 uses row 10.
    expected = (11.0 + 10.0 * 1.5) / (10.0 + 2.0) - 1.0
    assert labels.loc[(pd.Timestamp("2021-01-01"), "A")] == pytest.approx(expected)
    assert end_dates.loc[(pd.Timestamp("2021-01-01"), "A")] == pd.Timestamp("2021-01-06")


def test_only_three_registered_horizons_and_audits_are_deterministic() -> None:
    raw = _panel(periods=80)

    labels, end_dates, audit = build_label_set(raw, sample_size=20)

    assert HORIZONS == (5, 10, 20)
    assert set(labels) == set(HORIZONS)
    assert set(end_dates) == set(HORIZONS)
    assert len(audit) == 60
    assert audit["audit_pass"].all()
    with pytest.raises(ValueError, match="only horizons"):
        execution_aligned_label(raw, 7)


def test_inner_validation_purge_depends_on_horizon() -> None:
    dates = pd.date_range("2016-01-01", periods=500, freq="D")
    split = WalkForwardSplit(
        fold="2021",
        train_dates=dates,
        purge_dates=dates[-20:],
        valid_dates=pd.date_range("2021-01-01", periods=10, freq="D"),
    )

    train5, valid5 = _inner_dates(split, 5)
    train20, valid20 = _inner_dates(split, 20)

    assert valid5.equals(valid20)
    assert train5[-5] < valid5[0]
    assert train20[-20] < valid20[0]
    assert len(train5) > len(train20)


def test_purge_audit_uses_actual_label_end_dates_and_requires_h_days() -> None:
    raw = _panel(periods=900)
    labels = {}
    ends = {}
    for horizon in HORIZONS:
        labels[horizon], ends[horizon] = execution_aligned_label(raw, horizon)
    dates = raw.index.get_level_values("date").unique()
    splits = {
        horizon: make_purged_walk_forward_splits(
            dates,
            validation_years=(2022,),
            purge_days=horizon,
            min_train_days=252,
        )
        for horizon in HORIZONS
    }

    audit = _purge_audit(labels, ends, splits, raw.index)

    assert set(audit["purge_trading_days"]) == set(HORIZONS)
    assert (audit["overlap_check"] == "PASS").all()
    assert (audit["last_training_label_end_date"] < audit["first_validation_signal_date"]).all()
