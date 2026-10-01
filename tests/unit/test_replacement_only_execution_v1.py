"""Unit checks for the replacement-only execution qualification contract."""

import pandas as pd

from trading_system.experiments.replacement_only_execution_v1 import (
    E0,
    E1,
    EXECUTION_ORDER,
    TAXONOMY,
    _cohort_schedule,
    _decision_hash,
)


def test_execution_scope_has_exactly_e0_and_e1() -> None:
    assert EXECUTION_ORDER == (E0, E1)
    assert len(EXECUTION_ORDER) == 2
    assert "OTHER" in TAXONOMY
    assert len(TAXONOMY) == len(set(TAXONOMY))


def test_decision_hash_is_stable_and_sensitive_to_decision_changes() -> None:
    frame = pd.DataFrame(
        [
            {
                "signal_date": "2025-01-07",
                "replacement_id": "PAIR_01",
                "outgoing_instrument": "SZ000001",
                "incoming_instrument": "SH600000",
                "outgoing_rank": 20,
                "incoming_rank": 1,
                "rank_improvement": 19,
                "budget_available_before_pair": 2,
                "eligible_by_rank_gap": True,
                "executed": True,
                "skip_reason": "",
            }
        ]
    )
    first = _decision_hash(frame)
    assert first == _decision_hash(frame.copy())

    changed = frame.copy()
    changed.loc[0, "incoming_instrument"] = "SH600001"
    assert first != _decision_hash(changed)


def test_cohort_schedule_keeps_open_ended_final_cohorts() -> None:
    ledger = pd.DataFrame(
        [
            {
                "cohort_id": "C1",
                "cohort_start": pd.Timestamp("2025-01-07"),
                "cohort_expiry": pd.NaT,
                "instrument": f"SZ00000{index}",
                "rank": index,
            }
            for index in range(1, 6)
        ]
    )
    schedule = _cohort_schedule({"cohort_ledger": ledger})
    assert len(schedule) == 1
    assert schedule[0]["cohort_id"] == "C1"
    assert pd.isna(schedule[0]["cohort_expiry"])
    assert len(schedule[0]["instruments"]) == 5
