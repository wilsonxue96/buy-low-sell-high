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


def rolling_market_residual(
    returns: pd.Series,
    market_returns: pd.Series,
    window: int = 60,
    *,
    min_obs: int = 40,
    include_intercept: bool = True,
) -> pd.Series:
    """Estimate a causal trailing market-model residual per instrument.

    For each instrument and date ``t`` this fits ``r = alpha + beta * m`` on
    valid observations in ``[t-window+1, t]`` and returns the residual at
    ``t``.  The implementation uses trailing sufficient statistics instead of
    a global regression, so observations cannot cross instruments or leak
    from dates after ``t``.

    ``NaN`` is returned when the current pair is missing, fewer than
    ``min_obs`` valid pairs are available, or the regression is not
    identifiable.  With a constant market window, the intercept-only residual
    is used when an intercept is requested; this is the well-defined limiting
    case of the market model.
    """
    if window < 1 or min_obs < 1 or min_obs > window:
        raise ValueError("require 1 <= min_obs <= window")
    if not returns.index.equals(market_returns.index):
        market_returns = market_returns.reindex(returns.index)
    ordered, original_index, symbol = _ordered_series(returns)
    ordered_market = market_returns.reindex(ordered.index)
    parts: list[pd.Series] = []

    for _, group_returns in ordered.groupby(level=symbol, sort=False):
        group_market = ordered_market.loc[group_returns.index]
        y = group_returns.to_numpy(dtype=float)
        x = group_market.to_numpy(dtype=float)
        valid = np.isfinite(y) & np.isfinite(x)
        n = pd.Series(valid.astype(float), index=group_returns.index).rolling(
            window, min_periods=1
        ).sum().to_numpy()
        sx = pd.Series(np.where(valid, x, 0.0), index=group_returns.index).rolling(
            window, min_periods=1
        ).sum().to_numpy()
        sy = pd.Series(np.where(valid, y, 0.0), index=group_returns.index).rolling(
            window, min_periods=1
        ).sum().to_numpy()
        sxx = pd.Series(np.where(valid, x * x, 0.0), index=group_returns.index).rolling(
            window, min_periods=1
        ).sum().to_numpy()
        sxy = pd.Series(np.where(valid, x * y, 0.0), index=group_returns.index).rolling(
            window, min_periods=1
        ).sum().to_numpy()

        residual = np.full(len(group_returns), np.nan, dtype=float)
        eligible = valid & (n >= min_obs)
        if include_intercept:
            denominator = n * sxx - sx * sx
            estimable = eligible & (np.abs(denominator) > 1e-14)
            beta = np.zeros(len(y), dtype=float)
            beta[estimable] = (n[estimable] * sxy[estimable] - sx[estimable] * sy[estimable]) / denominator[estimable]
            alpha = np.full(len(y), np.nan, dtype=float)
            alpha[eligible] = (sy[eligible] - beta[eligible] * sx[eligible]) / n[eligible]
            # A constant market window has no identifiable beta.  The
            # intercept-only residual remains causal and numerically stable.
            constant_market = eligible & ~estimable
            alpha[constant_market] = sy[constant_market] / n[constant_market]
            residual[eligible] = y[eligible] - alpha[eligible] - beta[eligible] * x[eligible]
        else:
            denominator = sxx
            estimable = eligible & (np.abs(denominator) > 1e-14)
            beta = np.full(len(y), np.nan, dtype=float)
            beta[estimable] = sxy[estimable] / denominator[estimable]
            residual[estimable] = y[estimable] - beta[estimable] * x[estimable]

        parts.append(pd.Series(residual, index=group_returns.index, name=returns.name))

    if not parts:
        return returns.copy()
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
    "rolling_market_residual",
    "instrument_level",
]
