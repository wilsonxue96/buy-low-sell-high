"""P0 invariants for panel factor time-series calculations."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pandas.testing as pdt

from trading_system.factors.alpha_pulse import AlphaPulseGenerator
from trading_system.factors.quant_edge import QuantEdgeGenerator
from trading_system.factors.rsrs import RSRSFactorGenerator


def _panel(n_days: int = 80, symbols: tuple[str, ...] = ("A", "B", "C")) -> pd.DataFrame:
    dates = pd.date_range("2020-01-01", periods=n_days, freq="B")
    rows: list[dict[str, object]] = []
    for symbol_no, symbol in enumerate(symbols):
        day = np.arange(n_days, dtype=float)
        close = 100.0 + 20.0 * symbol_no + (symbol_no + 1.0) * day + 0.01 * day**2
        open_ = close * (1.0 + 0.001 * np.sin(day + symbol_no))
        high = np.maximum(open_, close) + 1.0 + symbol_no
        low = np.minimum(open_, close) - 1.0 - symbol_no
        volume = 1_000_000.0 * (symbol_no + 1.0) * (1.0 + day / 100.0)
        amount = close * volume
        for dt, values in zip(dates, zip(open_, close, high, low, volume, amount)):
            rows.append({
                "date": dt,
                "symbol": symbol,
                "open": values[0],
                "close": values[1],
                "high": values[2],
                "low": values[3],
                "volume": values[4],
                "amount": values[5],
            })
    return pd.DataFrame(rows).set_index(["date", "symbol"]).sort_index()


def _market_index(data: pd.DataFrame) -> pd.Series:
    return data["close"].groupby(level="date").mean()


def test_alpha_pulse_isolation_from_other_symbols() -> None:
    data = _panel()
    shuffled = data.sample(frac=1.0, random_state=7)

    all_factors = AlphaPulseGenerator(data).compute_all(flip_negative=False)
    shuffled_factors = AlphaPulseGenerator(shuffled).compute_all(flip_negative=False)
    expected = all_factors.xs("A", level="symbol").sort_index()
    actual = shuffled_factors.xs("A", level="symbol").sort_index()

    pdt.assert_frame_equal(expected, actual)


def test_quantedge_isolation_and_market_residuals() -> None:
    data = _panel()
    market = _market_index(data)
    shuffled = data.sample(frac=1.0, random_state=11)

    expected = QuantEdgeGenerator(data, market_index=market).compute_all()
    actual = QuantEdgeGenerator(shuffled, market_index=market).compute_all()
    pdt.assert_frame_equal(
        expected.xs("A", level="symbol").sort_index(),
        actual.xs("A", level="symbol").sort_index(),
    )
    assert "RES_MOM_20" in expected.columns
    shifted_market = market * (1.0 + np.linspace(0.0, 0.02, len(market)))
    changed = QuantEdgeGenerator(data, market_index=shifted_market).compute_all()
    assert not np.allclose(
        expected["RES_MOM_20"].to_numpy(dtype=float),
        changed["RES_MOM_20"].to_numpy(dtype=float),
        equal_nan=True,
    )


def test_rsrs_isolation_from_other_symbols() -> None:
    data = _panel()
    shuffled = data.sample(frac=1.0, random_state=13)
    expected = RSRSFactorGenerator(data).compute_all()
    actual = RSRSFactorGenerator(shuffled).compute_all()
    pdt.assert_frame_equal(
        expected.xs("A", level="symbol").sort_index(),
        actual.xs("A", level="symbol").sort_index(),
    )


def test_manual_single_stock_formulas_and_warmup() -> None:
    data = _panel()
    factors = AlphaPulseGenerator(data).compute_all(flip_negative=False)
    stock = data.xs("A", level="symbol").sort_index()
    stock_factors = factors.xs("A", level="symbol").sort_index()

    expected_mom5 = stock["close"].pct_change(5)
    expected_on = stock["open"] / stock["close"].shift(1) - 1.0
    expected_ma20 = stock["close"] / stock["close"].rolling(20, min_periods=20).mean() - 1.0
    expected_vol20 = stock["close"].pct_change().rolling(20, min_periods=20).std()
    expected_illiq20 = (
        stock["close"].pct_change().abs() / stock["amount"].replace(0, np.nan)
    ).rolling(20, min_periods=20).mean()

    pdt.assert_series_equal(stock_factors["MOM5"], expected_mom5, check_names=False)
    pdt.assert_series_equal(stock_factors["ON_RET"], expected_on, check_names=False)
    pdt.assert_series_equal(stock_factors["MADIST20"], expected_ma20, check_names=False)
    pdt.assert_series_equal(stock_factors["VOLAT20"], expected_vol20, check_names=False)
    # The production formula is a rolling correlation, not a correlation with
    # a pre-smoothed volume-change series.  Check one valid trailing window.
    daily_ret = stock["close"].pct_change()
    volume_change = stock["volume"].pct_change()
    expected_vpcorr = daily_ret.rolling(5, min_periods=5).corr(volume_change)
    pdt.assert_series_equal(stock_factors["VPCORR5"], expected_vpcorr, check_names=False)
    pdt.assert_series_equal(
        stock_factors["DAY_SPLIT"],
        (1 + stock["open"] / stock["close"].shift(1) - 1)
        * (1 + stock["close"] / stock["open"] - 1)
        - 1,
        check_names=False,
    )

    quant = QuantEdgeGenerator(data).compute_all()
    quant_stock = quant.xs("A", level="symbol").sort_index()
    pdt.assert_series_equal(quant_stock["AMIHUD_20"], expected_illiq20, check_names=False)
    assert not any(name.startswith(("RES_", "IVOL_", "BETA_", "RESID_VOL_")) for name in quant.columns)

    rsrs = RSRSFactorGenerator(data).compute_all().xs("A", level="symbol").sort_index()
    assert rsrs["RSRS_BETA_18"].iloc[:17].isna().all()
    assert stock_factors["MOM5"].iloc[:5].isna().all()
    assert stock_factors["VOLAT20"].iloc[:20].isna().all()
    assert quant_stock["STV_60"].iloc[:59].isna().all()
