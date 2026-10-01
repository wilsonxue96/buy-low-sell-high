"""Contract tests for the pre-registered FactorLibrary v2 matrices."""

from __future__ import annotations

import numpy as np

from trading_system.experiments.factor_library_v2 import (
    LOWRISK_MATRIX,
    RESIDUAL_MATRIX,
    _final_matrix,
    _fast_daily_spearman,
)


def test_residual_matrix_is_exactly_r0_to_r8() -> None:
    assert list(RESIDUAL_MATRIX) == [
        "R0_Alpha158",
        "R1_RESMOM20",
        "R2_RESMOM40",
        "R3_RESMOM60",
        "R4_RESREV5",
        "R5_RESREV10",
        "R6_RESMOM_FULL",
        "R7_RESREV_FULL",
        "R8_RESIDUAL_FULL",
    ]
    assert RESIDUAL_MATRIX["R8_RESIDUAL_FULL"] == (
        "RESMOM20",
        "RESMOM40",
        "RESMOM60",
        "RESREV5",
        "RESREV10",
    )


def test_lowrisk_matrix_is_exactly_l0_to_l9() -> None:
    assert list(LOWRISK_MATRIX) == [
        "L0_Alpha158",
        "L1_VOL20",
        "L2_VOL60",
        "L3_IVOL20",
        "L4_IVOL60",
        "L5_MAX20",
        "L6_VOL_FULL",
        "L7_IVOL_FULL",
        "L8_VOL_IVOL_FULL",
        "L9_LOWRISK_FULL",
    ]
    assert LOWRISK_MATRIX["L9_LOWRISK_FULL"] == (
        "VOL20",
        "VOL60",
        "IVOL20",
        "IVOL60",
        "MAX20",
    )


def test_final_matrix_is_mechanically_generated_from_frozen_decisions() -> None:
    assert _final_matrix(None, None) == {
        "C0_Alpha158": (),
        "C1_Alpha158_AMIHUD20": ("AMIHUD20",),
    }
    assert list(_final_matrix(None, "L3_IVOL20")) == [
        "C0_Alpha158",
        "C1_Alpha158_AMIHUD20",
        "C4_Alpha158_LOWRISK",
        "C5_Alpha158_AMIHUD20_LOWRISK",
    ]
    assert _final_matrix("R8_RESIDUAL_FULL", "L3_IVOL20")[
        "C7_Alpha158_AMIHUD20_RESIDUAL_LOWRISK"
    ] == (
        "AMIHUD20",
        "RESMOM20",
        "RESMOM40",
        "RESMOM60",
        "RESREV5",
        "RESREV10",
        "IVOL20",
    )


def test_fast_daily_spearman_handles_missing_values() -> None:
    left = np.array([1.0, 2.0, np.nan, 4.0])
    right = np.array([4.0, 5.0, 6.0, 7.0])
    assert np.isclose(_fast_daily_spearman(left, right), 1.0)
