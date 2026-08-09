"""Canonical forward-return labels for factor research."""

from __future__ import annotations

import pandas as pd

from .factors.ops import date_level, instrument_level


def forward_close_return(data: pd.DataFrame, horizon: int = 5) -> pd.Series:
    """Return ``close[t+horizon] / close[t] - 1`` for every instrument.

    The input may use either ``(date, symbol)`` or Qlib's
    ``(datetime, instrument)`` level names.  The output retains those names,
    is sorted by date/instrument, and excludes the final ``horizon`` rows for
    each instrument.
    """
    if horizon < 1:
        raise ValueError("horizon must be a positive integer")
    if "close" not in data.columns:
        raise KeyError("data must contain a close column")
    if not isinstance(data.index, pd.MultiIndex) or data.index.nlevels < 2:
        raise TypeError("data must use a two-level panel MultiIndex")

    date = date_level(data.index)
    instrument = instrument_level(data.index)
    close = data["close"].sort_index(level=[date, instrument], sort_remaining=False)
    # Shift by instrument rather than by rows in a wide calendar matrix.  This
    # handles suspended/missing observations without allowing one symbol's
    # calendar gaps to change another symbol's horizon.
    future_close = close.groupby(level=instrument, sort=False).shift(-horizon)
    labels = future_close.div(close.replace(0, float("nan"))).sub(1)
    labels.name = f"forward_close_return_{horizon}d"
    date_name = data.index.names[date] if isinstance(date, int) else date
    instrument_name = data.index.names[instrument] if isinstance(instrument, int) else instrument
    labels.index = labels.index.set_names([date_name, instrument_name])
    return labels.replace([float("inf"), float("-inf")], float("nan")).dropna().sort_index()


__all__ = ["forward_close_return"]
