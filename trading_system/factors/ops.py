"""Leakage-safe time-series operations for panel factor computation.

The factor generators use a long panel indexed by date and instrument.  A plain
``Series.rolling`` on a ``(date, instrument)`` sorted panel rolls through other
instruments when the instrument changes.  The helpers in this module always
apply operations inside one instrument and restore the caller's original index
order.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np
import pandas as pd


def _level_name(index: pd.MultiIndex, candidates: tuple[str, ...], position: int) -> str | int:
    """Return a level name, accepting both legacy and Qlib naming conventions."""
    for candidate in candidates:
        if candidate in index.names:
            return candidate
    return position


def date_level(index: pd.MultiIndex) -> str | int:
    """Return the date level (``date``/``datetime`` or level zero)."""
    return _level_name(index, ("date", "datetime"), 0)


def instrument_level(index: pd.MultiIndex) -> str | int:
    """Return the instrument level (``symbol``/``instrument`` or level one)."""
    return _level_name(index, ("symbol", "instrument"), 1)


def _ordered_series(series: pd.Series) -> tuple[pd.Series, pd.MultiIndex, str | int]:
    if not isinstance(series.index, pd.MultiIndex) or series.index.nlevels < 2:
        raise TypeError("Panel factor operations require a two-level MultiIndex")
    symbol = instrument_level(series.index)
    ordered = series.sort_index(level=[symbol, date_level(series.index)], sort_remaining=False)
    return ordered, series.index, symbol


def _apply_by_instrument(
    series: pd.Series,
    function: Callable[[pd.Series], Any],
) -> pd.Series:
    """Apply a unary function per instrument and restore the original index."""
    ordered, original_index, symbol = _ordered_series(series)
    parts: list[pd.Series] = []
    for _, group in ordered.groupby(level=symbol, sort=False):
        values = function(group)
        if isinstance(values, pd.Series):
            values = values.to_numpy()
        else:
            values = np.asarray(values)
        parts.append(pd.Series(values, index=group.index, name=series.name))
    if not parts:
        return series.copy()
    return pd.concat(parts).reindex(original_index)


def group_shift(series: pd.Series, periods: int = 1) -> pd.Series:
    """Shift within each instrument."""
    return _apply_by_instrument(series, lambda group: group.shift(periods))


def group_pct_change(series: pd.Series, periods: int = 1) -> pd.Series:
    """Calculate percentage change within each instrument without filling gaps."""
    return _apply_by_instrument(
        series,
        lambda group: group.pct_change(periods=periods, fill_method=None),
    )


def group_rolling(
    series: pd.Series,
    window: int,
    operation: str | Callable[[pd.core.window.Rolling], Any],
    *,
    min_periods: int | None = None,
) -> pd.Series:
    """Apply a rolling operation within each instrument.

    ``operation`` may be a rolling method name (``mean``, ``std``, ``sum``,
    ``max``, ``min``, ``skew``) or a callable receiving a pandas Rolling object.
    """
    minimum = window if min_periods is None else min_periods

    def _rolling(group: pd.Series) -> Any:
        rolling = group.rolling(window=window, min_periods=minimum)
        if isinstance(operation, str):
            return getattr(rolling, operation)()
        return operation(rolling)

    return _apply_by_instrument(series, _rolling)


def group_rolling_pair(
    left: pd.Series,
    right: pd.Series,
    window: int,
    operation: str,
    *,
    min_periods: int | None = None,
) -> pd.Series:
    """Apply a rolling pairwise covariance/correlation within each instrument."""
    if not left.index.equals(right.index):
        right = right.reindex(left.index)
    ordered_left, original_index, symbol = _ordered_series(left)
    ordered_right = right.reindex(ordered_left.index)
    minimum = window if min_periods is None else min_periods
    parts: list[pd.Series] = []
    for instrument, group_left in ordered_left.groupby(level=symbol, sort=False):
        group_right = ordered_right.loc[group_left.index]
        rolling = group_left.rolling(window=window, min_periods=minimum)
        values = getattr(rolling, operation)(group_right)
        parts.append(pd.Series(values.to_numpy(), index=group_left.index, name=left.name))
    if not parts:
        return left.copy()
    return pd.concat(parts).reindex(original_index)


def align_date_series(values: pd.Series, target_index: pd.MultiIndex) -> pd.Series:
    """Broadcast a date-indexed series to a panel index without cross-symbol rolling."""
    if not isinstance(target_index, pd.MultiIndex):
        raise TypeError("target_index must be a MultiIndex")
    target_dates = target_index.get_level_values(date_level(target_index))
    source = values
    if isinstance(source.index, pd.MultiIndex):
        source = source.groupby(level=date_level(source.index)).mean()
    aligned = pd.Series(target_dates, index=target_index).map(source)
    aligned.name = values.name
    return aligned


def cross_sectional_transform(
    series: pd.Series,
    function: str | Callable[[pd.Series], Any],
) -> pd.Series:
    """Apply a transform inside each date; unlike rolling, cross-sectional mixing is intended."""
    if not isinstance(series.index, pd.MultiIndex):
        raise TypeError("Cross-sectional operations require a MultiIndex")
    date = date_level(series.index)
    ordered = series.sort_index(level=[date, instrument_level(series.index)], sort_remaining=False)

    def _apply(group: pd.Series) -> Any:
        if isinstance(function, str):
            return getattr(group, function)()
        return function(group)

    result = ordered.groupby(level=date, sort=False, group_keys=False).transform(_apply)
    return result.reindex(series.index)


__all__ = [
    "align_date_series",
    "cross_sectional_transform",
    "date_level",
    "group_pct_change",
    "group_rolling",
    "group_rolling_pair",
    "group_shift",
    "instrument_level",
]
