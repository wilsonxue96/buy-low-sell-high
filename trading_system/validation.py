"""Leakage-safe expanding walk-forward split utilities."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import pandas as pd


@dataclass(frozen=True)
class WalkForwardSplit:
    """One outer validation fold represented by trading dates."""

    fold: str
    train_dates: pd.DatetimeIndex
    purge_dates: pd.DatetimeIndex
    valid_dates: pd.DatetimeIndex


def make_purged_walk_forward_splits(
    dates: Iterable[pd.Timestamp] | pd.DatetimeIndex,
    validation_years: Iterable[int] = (2021, 2022, 2023, 2024, 2025),
    *,
    train_start: str | pd.Timestamp | None = None,
    purge_days: int = 5,
    min_train_days: int = 252,
) -> list[WalkForwardSplit]:
    """Build expanding annual validation folds with a date purge.

    The last ``purge_days`` available dates before validation are excluded from
    training.  This prevents an h-day forward label near the train boundary
    from reaching into the validation period.
    """
    if purge_days < 0:
        raise ValueError("purge_days cannot be negative")
    unique_dates = pd.DatetimeIndex(pd.to_datetime(pd.Index(dates)).unique()).sort_values()
    if train_start is not None:
        unique_dates = unique_dates[unique_dates >= pd.Timestamp(train_start)]
    splits: list[WalkForwardSplit] = []

    for year in validation_years:
        valid_dates = unique_dates[unique_dates.year == int(year)]
        if len(valid_dates) == 0:
            continue
        valid_start = valid_dates[0]
        pre_valid = unique_dates[unique_dates < valid_start]
        if len(pre_valid) <= purge_days:
            continue
        purge_dates = pre_valid[-purge_days:] if purge_days else pre_valid[:0]
        train_dates = pre_valid[:-purge_days] if purge_days else pre_valid
        if len(train_dates) < min_train_days:
            continue
        splits.append(
            WalkForwardSplit(
                fold=f"{int(year)}",
                train_dates=train_dates,
                purge_dates=purge_dates,
                valid_dates=valid_dates,
            )
        )
    return splits


__all__ = ["WalkForwardSplit", "make_purged_walk_forward_splits"]
