"""Unit tests for the frozen S0/S3 confirmation audit."""

from __future__ import annotations

import numpy as np

from trading_system.experiments.strategy_s0_s3_confirmation_v1 import (
    CONFIRMATION_ORDER,
    drawdown_gate,
)


def test_confirmation_allows_only_s0_and_s3() -> None:
    assert CONFIRMATION_ORDER == ("S0_WEEKLY_TOP5", "S3_OVERLAPPING_TOP5")


def test_drawdown_gate_uses_loss_magnitude() -> None:
    assert drawdown_gate(-0.40, -0.55) is True
    assert drawdown_gate(-0.60, -0.55) is False


def test_drawdown_gate_is_symmetric_for_signed_inputs() -> None:
    assert drawdown_gate(0.40, 0.55) is True
    assert drawdown_gate(-0.40, 0.55) is True
    assert np.isclose(abs(-0.40), 0.40)
