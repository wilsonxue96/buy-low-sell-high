"""Behavioral tests for target-weight execution semantics."""

from __future__ import annotations

import pandas as pd

from trading_system.backtest.engine import BacktestConfig, BacktestEngine


def _prices() -> dict[str, pd.DataFrame]:
    return {
        "2024-01-02": pd.DataFrame(
            {"close": [100.0, 100.0], "open": [100.0, 100.0]},
            index=["A", "B"],
        ),
        "2024-01-03": pd.DataFrame(
            {"close": [100.0, 100.0], "open": [100.0, 100.0]},
            index=["A", "B"],
        ),
    }


def test_omitted_position_is_sold_on_next_rebalance() -> None:
    engine = BacktestEngine(
        BacktestConfig(initial_capital=100_000, min_trade_value=0, enable_t1=True)
    )
    signals = {
        "2024-01-02": pd.Series({"A": 1.0}),
        "2024-01-03": pd.Series({"B": 1.0}),
    }

    results = engine.run(signals, _prices())
    trades = results["trades"]

    assert ((trades["date"] == "2024-01-02") & (trades["action"] == "buy")).any()
    assert (
        (trades["date"] == "2024-01-03")
        & (trades["instrument"] == "A")
        & (trades["action"] == "sell")
    ).any()
    assert engine.positions.get("B", {}).get("volume", 0) > 0
    assert "A" not in engine.positions


def test_execution_delay_moves_signal_to_later_price_day() -> None:
    engine = BacktestEngine(
        BacktestConfig(
            initial_capital=100_000,
            min_trade_value=0,
            execution_delay_days=1,
            enable_t1=True,
        )
    )
    results = engine.run({"2024-01-02": pd.Series({"A": 1.0})}, _prices())
    trades = results["trades"]

    assert not ((trades["date"] == "2024-01-02") & (trades["action"] == "buy")).any()
    assert ((trades["date"] == "2024-01-03") & (trades["action"] == "buy")).any()
