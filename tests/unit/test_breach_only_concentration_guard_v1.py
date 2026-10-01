"""Unit checks for the frozen breach-only concentration guard contract."""

import pandas as pd

from trading_system.experiments.breach_only_concentration_guard_v1 import (
    C0,
    C1,
    EXECUTION_ORDER,
    MAX_SINGLE_NAME_WEIGHT,
    MAX_TOP3_WEIGHT,
    TAXONOMY,
    _lot_rounded_trim_notional,
)


def test_guard_scope_has_only_c0_and_c1() -> None:
    assert EXECUTION_ORDER == (C0, C1)
    assert MAX_SINGLE_NAME_WEIGHT == 0.25
    assert MAX_TOP3_WEIGHT == 0.50
    assert len(TAXONOMY) == len(set(TAXONOMY))
    assert "WEIGHT_REBALANCE_BUY" not in TAXONOMY


def test_trim_notional_rounds_up_to_canonical_lot() -> None:
    prices = pd.DataFrame({"close": [10.0]}, index=["SZ000001"])
    assert _lot_rounded_trim_notional(1.0, prices, "SZ000001") == 1_000.0
    assert _lot_rounded_trim_notional(1_001.0, prices, "SZ000001") == 2_000.0


def test_trim_notional_does_not_round_when_price_is_unavailable() -> None:
    prices = pd.DataFrame({"close": [0.0]}, index=["SZ000001"])
    assert _lot_rounded_trim_notional(1_001.0, prices, "SZ000001") == 1_001.0
