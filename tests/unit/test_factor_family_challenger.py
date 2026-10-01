"""Acceptance tests for Factor Family Challenger v1 primitives."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pandas.testing as pdt

from trading_system.factors.challenger import (
    ChallengerFactorGenerator,
    FAMILY_FEATURES,
    residual_return,
)


def _panel(
    returns: dict[str, np.ndarray],
    *,
    amount: float | dict[str, np.ndarray] = 1_000_000.0,
    turnover: float | dict[str, np.ndarray] = 0.02,
) -> tuple[pd.DataFrame, pd.Series]:
    n = len(next(iter(returns.values())))
    dates = pd.date_range("2020-01-01", periods=n, freq="B")
    symbols = list(returns)
    index = pd.MultiIndex.from_product([dates, symbols], names=["date", "symbol"])
    close: list[float] = []
    amounts: list[float] = []
    turnovers: list[float] = []
    for i in range(n):
        for symbol in symbols:
            close_value = np.cumprod(1.0 + returns[symbol])[i]
            close.append(float(close_value))
            amounts.append(
                float(amount[symbol][i]) if isinstance(amount, dict) else float(amount)
            )
            turnovers.append(
                float(turnover[symbol][i])
                if isinstance(turnover, dict)
                else float(turnover)
            )
    frame = pd.DataFrame(
        {"close": close, "amount": amounts, "turnover": turnovers}, index=index
    )
    market_returns = np.linspace(-0.01, 0.01, n)
    market = pd.Series(market_returns, index=dates, name="market_return")
    return frame, market


def test_factor_names_and_order_are_deterministic() -> None:
    returns = {"AAA": np.full(80, 0.01), "BBB": np.full(80, -0.005)}
    frame, market = _panel(returns)
    first = ChallengerFactorGenerator(frame, market_return=market).compute_all()
    second = ChallengerFactorGenerator(frame, market_return=market).compute_all()
    expected = [name for names in FAMILY_FEATURES.values() for name in names]
    assert first.columns.tolist() == expected
    pdt.assert_frame_equal(first, second)


def test_pure_beta_stock_has_zero_residual_and_ivol() -> None:
    n = 100
    market = np.sin(np.arange(n) / 7.0) * 0.01
    stock_returns = 0.005 + 1.2 * market
    dates = pd.date_range("2020-01-01", periods=n, freq="B")
    index = pd.MultiIndex.from_product([dates, ["AAA"]], names=["date", "symbol"])
    close = np.cumprod(1.0 + stock_returns)
    frame = pd.DataFrame({"close": close, "amount": 1e6, "turnover": 0.02}, index=index)
    residual = residual_return(
        pd.Series(stock_returns, index=index),
        pd.Series(market, index=index),
        window=60,
        min_obs=40,
    )
    # The first 39 observations are intentionally unavailable.
    assert residual.iloc[39:].abs().max() < 1e-10
    features = ChallengerFactorGenerator(
        frame, market_return=pd.Series(market, index=dates)
    ).compute_all()
    assert features["IVOL20"].dropna().abs().max() < 1e-9


def test_path_quality_signs_and_zero_nan_policy() -> None:
    continuous = np.full(45, 0.01)
    discrete = np.r_[np.full(40, -0.001), np.full(5, 0.04)]
    frame, market = _panel({"CONT": continuous, "DISC": discrete})
    features = ChallengerFactorGenerator(frame, market_return=market).compute_all()
    last = features.xs(frame.index.get_level_values("date").unique()[-1], level="date")
    assert last.loc["CONT", "FIP_ID20"] < 0
    assert last.loc["DISC", "FIP_ID20"] > last.loc["CONT", "FIP_ID20"]

    zero = np.r_[np.full(34, 0.01), 0.0, np.full(10, 0.01)]
    frame_zero, market_zero = _panel({"AAA": zero})
    zero_features = ChallengerFactorGenerator(
        frame_zero, market_return=market_zero
    ).compute_all()
    assert zero_features["POS_RATIO20"].iloc[-1] < 1.0

    nan_returns = np.full(45, 0.01)
    nan_returns[22] = np.nan
    frame_nan, market_nan = _panel({"AAA": nan_returns})
    nan_features = ChallengerFactorGenerator(
        frame_nan, market_return=market_nan
    ).compute_all()
    assert nan_features["POS_RATIO20"].iloc[-1] != 1.0
    assert nan_features["VOL20"].iloc[-1] != np.inf


def test_vol_max_and_amihud_definitions() -> None:
    low = np.full(70, 0.01)
    high = np.full(70, 0.01)
    high[60] = -0.03
    amounts = {"LOW": np.full(70, 1e6), "HIGH": np.full(70, 1e6)}
    frame, market = _panel({"LOW": low, "HIGH": high}, amount=amounts)
    features = ChallengerFactorGenerator(frame, market_return=market).compute_all()
    last = features.xs(frame.index.get_level_values("date").unique()[-1], level="date")
    assert last.loc["HIGH", "VOL20"] > last.loc["LOW", "VOL20"]
    assert np.isclose(last.loc["HIGH", "MAX20"], 0.01, atol=1e-10)

    amounts_up = {"LOW": np.full(70, 1e6), "HIGH": np.full(70, 2e6)}
    frame_up, market_up = _panel({"LOW": low, "HIGH": low}, amount=amounts_up)
    amihud = ChallengerFactorGenerator(
        frame_up, market_return=market_up
    ).compute_all().xs(
        frame_up.index.get_level_values("date").unique()[-1], level="date"
    )
    assert amihud.loc["HIGH", "AMIHUD20"] < amihud.loc["LOW", "AMIHUD20"]


def test_turnover_persistence_and_missing_fields() -> None:
    rng = np.random.default_rng(17)
    n = 80
    persistent = np.cumsum(rng.normal(0, 0.001, n)) + 0.02
    independent = rng.uniform(0.005, 0.04, n)
    frame, market = _panel(
        {"PERSIST": np.full(n, 0.01), "NOISE": np.full(n, 0.01)},
        turnover={"PERSIST": persistent, "NOISE": independent},
    )
    features = ChallengerFactorGenerator(frame, market_return=market).compute_all()
    last = features.xs(frame.index.get_level_values("date").unique()[-1], level="date")
    assert last.loc["PERSIST", "TURN_PERSIST20"] > last.loc["NOISE", "TURN_PERSIST20"]

    missing = frame.drop(columns=["turnover"])
    missing_features = ChallengerFactorGenerator(
        missing, market_return=market
    ).compute_all()
    assert missing_features["TURN20"].isna().all()
    assert missing_features["TURN_PERSIST20"].isna().all()


def test_future_perturbation_and_cross_instrument_isolation() -> None:
    n = 100
    frame, market = _panel(
        {"AAA": np.full(n, 0.01), "BBB": np.full(n, -0.005)}
    )
    cutoff = frame.index.get_level_values("date").unique()[70]
    changed = frame.copy()
    future = changed.index.get_level_values("date") > cutoff
    changed.loc[future, "close"] *= 2.0
    changed.loc[future, "amount"] *= 3.0
    changed_market = market.copy()
    changed_market.loc[changed_market.index > cutoff] *= 4.0
    before = ChallengerFactorGenerator(frame, market_return=market).compute_all()
    after = ChallengerFactorGenerator(
        changed, market_return=changed_market
    ).compute_all()
    pdt.assert_frame_equal(before.loc[before.index.get_level_values("date") <= cutoff],
                           after.loc[after.index.get_level_values("date") <= cutoff])

    contaminated = frame.copy()
    contaminated.loc[contaminated.index.get_level_values("symbol") == "BBB", "close"] *= 10.0
    isolated = ChallengerFactorGenerator(frame, market_return=market).compute_all()
    changed_isolated = ChallengerFactorGenerator(
        contaminated, market_return=market
    ).compute_all()
    aaa = isolated.index.get_level_values("symbol") == "AAA"
    pdt.assert_frame_equal(isolated.loc[aaa], changed_isolated.loc[aaa])


def test_missing_market_never_falls_back_to_cross_sectional_mean() -> None:
    frame, _ = _panel({"AAA": np.full(80, 0.01), "BBB": np.full(80, -0.005)})
    features = ChallengerFactorGenerator(frame).compute_all()
    assert features[list(FAMILY_FEATURES["F1"])].isna().all().all()
    assert features[["IVOL20", "IVOL60"]].isna().all().all()
