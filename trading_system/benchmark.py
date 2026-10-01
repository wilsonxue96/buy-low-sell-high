"""Point-in-time-safe market benchmark inputs backed by AkShare.

The research system deliberately consumes an explicit benchmark series.  It
never constructs a benchmark from the stock cross-section.  The default CSI300
loader uses AkShare's Tencent index endpoint because the AkShare Eastmoney
code-map endpoint is intermittently unavailable in this environment.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Iterable

import numpy as np
import pandas as pd

from .contracts.hashes import series_hash


@dataclass(frozen=True)
class MarketBenchmarkSpec:
    """Stable identity and source contract for one benchmark series."""

    benchmark_id: str = "CSI300"
    benchmark_name: str = "CSI 300 Index"
    source: str = "akshare.stock_zh_index_daily_tx"
    source_symbol: str = "sh000300"
    price_field: str = "close"
    adjustment: str = "as_supplied_qfq"
    calendar: str = "cn_stock"
    return_formula: str = "close[t] / close[t-1] - 1"


@dataclass(frozen=True)
class MarketBenchmarkResult:
    """Validated close/return series and immutable audit metadata."""

    close: pd.Series
    returns: pd.Series
    metadata: dict[str, object]


def _date_index(values: Iterable[object]) -> pd.DatetimeIndex:
    dates = pd.DatetimeIndex(pd.to_datetime(list(values), errors="coerce"))
    if dates.isna().any():
        raise ValueError("benchmark contains invalid dates")
    dates = dates.normalize()
    if dates.has_duplicates:
        raise ValueError("benchmark contains duplicate dates")
    return dates


def _extract_close(frame: pd.Series | pd.DataFrame, spec: MarketBenchmarkSpec) -> pd.Series:
    if isinstance(frame, pd.Series):
        close = frame.copy()
        if isinstance(close.index, pd.MultiIndex):
            raise ValueError("benchmark close must have a one-level date index")
        dates = _date_index(close.index)
    elif isinstance(frame, pd.DataFrame):
        date_column = next(
            (name for name in ("date", "datetime", "日期") if name in frame.columns),
            None,
        )
        if date_column is None:
            raise ValueError("benchmark data must contain date/datetime/日期")
        price_column = next(
            (name for name in (spec.price_field, "close", "收盘") if name in frame.columns),
            None,
        )
        if price_column is None:
            raise ValueError("benchmark data must contain the configured close field")
        dates = _date_index(frame[date_column])
        close = pd.Series(frame[price_column].to_numpy(), index=dates, name=spec.price_field)
    else:
        raise TypeError("benchmark data must be a pandas Series or DataFrame")

    close.index = dates
    close.name = spec.price_field
    close = pd.to_numeric(close, errors="coerce").sort_index()
    if close.isna().any():
        raise ValueError("benchmark close contains missing or non-numeric values")
    if (close <= 0).any():
        raise ValueError("benchmark close must be strictly positive")
    return close.astype(float)


def build_market_benchmark(
    data: pd.Series | pd.DataFrame,
    spec: MarketBenchmarkSpec | None = None,
    *,
    trading_calendar: Iterable[object] | None = None,
) -> MarketBenchmarkResult:
    """Validate a close series and compute causal close-to-close returns.

    When a calendar is supplied, the benchmark dates must match it exactly.
    This intentionally fails on missing dates instead of forward-filling or
    silently dropping observations.
    """
    resolved = spec or MarketBenchmarkSpec()
    close = _extract_close(data, resolved)
    calendar_dates: pd.DatetimeIndex | None = None
    if trading_calendar is not None:
        calendar_dates = _date_index(trading_calendar)
        expected = calendar_dates[(calendar_dates >= close.index.min()) & (calendar_dates <= close.index.max())]
        if not close.index.equals(expected):
            missing = expected.difference(close.index)
            extra = close.index.difference(expected)
            raise ValueError(
                "benchmark dates do not align to the trading calendar: "
                f"missing={len(missing)}, extra={len(extra)}"
            )

    returns = close.pct_change(fill_method=None).replace([np.inf, -np.inf], np.nan)
    index_frame = pd.DataFrame({"date": close.index, "close": close.to_numpy()})
    metadata: dict[str, object] = {
        **asdict(resolved),
        "benchmark_hash": series_hash(close),
        "benchmark_start": close.index.min().date().isoformat(),
        "benchmark_end": close.index.max().date().isoformat(),
        "benchmark_rows": int(len(close)),
        "benchmark_coverage": (
            float(len(close) / len(calendar_dates)) if calendar_dates is not None else 1.0
        ),
        "first_return_is_nan": bool(pd.isna(returns.iloc[0])),
        "missing_dates": int(
            len(calendar_dates.difference(close.index)) if calendar_dates is not None else 0
        ),
        "duplicate_dates": 0,
        "index_hash": series_hash(pd.Series(index_frame["date"].to_numpy(), index=close.index)),
    }
    return MarketBenchmarkResult(close, returns.rename("market_benchmark_return"), metadata)


def load_csi300_from_akshare(
    start: str,
    end: str,
    *,
    spec: MarketBenchmarkSpec | None = None,
    trading_calendar: Iterable[object] | None = None,
) -> MarketBenchmarkResult:
    """Fetch CSI300 daily closes through AkShare only.

    ``stock_zh_index_daily_tx`` accepts the explicit ``sh000300`` symbol and
    does not require the Eastmoney index-code discovery request used by
    ``index_zh_a_hist``.
    """
    resolved = spec or MarketBenchmarkSpec()
    if resolved.source != "akshare.stock_zh_index_daily_tx":
        raise ValueError(f"unsupported AkShare benchmark source: {resolved.source}")
    if resolved.source_symbol != "sh000300":
        raise ValueError(f"CSI300 loader requires sh000300, got {resolved.source_symbol}")
    try:
        import akshare as ak
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise RuntimeError("AkShare is required for the market benchmark") from exc

    raw = ak.stock_zh_index_daily_tx(
        symbol=resolved.source_symbol,
        start_date=pd.Timestamp(start).strftime("%Y%m%d"),
        end_date=pd.Timestamp(end).strftime("%Y%m%d"),
    )
    if raw is None or raw.empty:
        raise RuntimeError(
            f"AkShare returned no {resolved.benchmark_id} observations for {start}..{end}"
        )
    return build_market_benchmark(raw, resolved, trading_calendar=trading_calendar)


__all__ = [
    "MarketBenchmarkResult",
    "MarketBenchmarkSpec",
    "build_market_benchmark",
    "load_csi300_from_akshare",
]
