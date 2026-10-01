"""Contract tests for canonical panels and deterministic experiment specs."""

from __future__ import annotations

import pandas as pd
import pytest

from trading_system.contracts import (
    FactorLibrarySpec,
    LabelSpec,
    PanelSchemaError,
    ScorePanel,
    TargetWeightPanel,
    normalize_panel,
)
from trading_system.contracts.ids import canonical_json, stable_id


def _legacy_panel() -> pd.DataFrame:
    index = pd.MultiIndex.from_tuples(
        [("2024-01-02", "000001.SZ"), ("2024-01-02", "000002.SZ")],
        names=["date", "symbol"],
    )
    return pd.DataFrame({"score": [0.2, 0.1], "target_weight": [0.6, 0.4]}, index=index)


def test_canonical_json_and_ids_are_stable() -> None:
    assert canonical_json({"b": 2, "a": 1}) == canonical_json({"a": 1, "b": 2})
    assert stable_id("spec", {"a": 1}) == stable_id("spec", {"a": 1})
    assert stable_id("spec", {"a": 1}) != stable_id("spec", {"a": 2})


def test_normalize_panel_maps_legacy_names() -> None:
    result = normalize_panel(_legacy_panel())
    assert list(result.index.names) == ["datetime", "instrument"]
    assert result.index.get_level_values("datetime").dtype.kind == "M"
    assert result.index.is_monotonic_increasing


def test_score_and_target_panels_are_distinct_contracts() -> None:
    panel = _legacy_panel()
    score = ScorePanel(panel[["score"]])
    target = TargetWeightPanel(panel[["target_weight"]])
    assert list(score.frame.columns) == ["score"]
    assert list(target.frame.columns) == ["target_weight"]


def test_panel_rejects_duplicate_rows_and_negative_weights() -> None:
    duplicate = pd.concat([_legacy_panel(), _legacy_panel()])
    with pytest.raises(PanelSchemaError):
        ScorePanel(duplicate[["score"]])

    negative = _legacy_panel()[["target_weight"]].copy()
    negative.iloc[0, 0] = -0.1
    with pytest.raises(PanelSchemaError):
        TargetWeightPanel(negative)


def test_factor_library_id_changes_when_factor_order_changes() -> None:
    first = FactorLibrarySpec(name="demo", factor_ids=("a", "b"))
    second = FactorLibrarySpec(name="demo", factor_ids=("b", "a"))
    assert first.library_id != second.library_id
    assert LabelSpec(horizon=5).label_id == LabelSpec(horizon=5).label_id
