"""Acceptance tests for the explicit AkShare benchmark contract."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from trading_system.benchmark import MarketBenchmarkSpec, build_market_benchmark


def test_deterministic_close_to_close_returns() -> None:
    dates = pd.date_range("2025-01-02", periods=3, freq="B")
    result = build_market_benchmark(
        pd.DataFrame({"date": dates, "close": [100.0, 101.0, 99.0]})
    )
    expected = np.array([np.nan, 0.01, 99.0 / 101.0 - 1.0])
    np.testing.assert_allclose(result.returns.to_numpy(), expected, equal_nan=True)
    assert result.metadata["first_return_is_nan"] is True


def test_future_values_do_not_change_past_returns() -> None:
    dates = pd.date_range("2025-01-02", periods=5, freq="B")
    base = pd.DataFrame({"date": dates, "close": [100, 101, 99, 102, 103]})
    changed = base.copy()
    changed.loc[4, "close"] = 10000
    before = build_market_benchmark(base)
    after = build_market_benchmark(changed)
    np.testing.assert_allclose(
        before.returns.iloc[:4].to_numpy(),
        after.returns.iloc[:4].to_numpy(),
        equal_nan=True,
    )


def test_duplicate_dates_fail_clearly() -> None:
    data = pd.DataFrame(
        {"date": ["2025-01-02", "2025-01-02"], "close": [100.0, 101.0]}
    )
    with pytest.raises(ValueError, match="duplicate dates"):
        build_market_benchmark(data)


def test_missing_calendar_date_fails_without_fill() -> None:
    calendar = pd.date_range("2025-01-02", periods=3, freq="B")
    data = pd.DataFrame({"date": calendar[[0, 2]], "close": [100.0, 102.0]})
    with pytest.raises(ValueError, match="do not align"):
        build_market_benchmark(data, trading_calendar=calendar)


def test_metadata_is_reproducible() -> None:
    dates = pd.date_range("2025-01-02", periods=3, freq="B")
    data = pd.DataFrame({"date": dates, "close": [100.0, 101.0, 99.0]})
    spec = MarketBenchmarkSpec()
    first = build_market_benchmark(data, spec, trading_calendar=dates)
    second = build_market_benchmark(data, spec, trading_calendar=dates)
    assert first.metadata == second.metadata
    assert first.close.equals(second.close)
    assert first.returns.equals(second.returns)

