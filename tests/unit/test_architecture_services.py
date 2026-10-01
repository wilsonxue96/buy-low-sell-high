"""Acceptance tests for the artifact-oriented research boundaries."""

from __future__ import annotations

import pandas as pd
import pytest

from trading_system.contracts import (
    DataSnapshotSpec,
    LabelSpec,
    ModelRunSpec,
    ModelSpec,
    SplitSpec,
)
from trading_system.data_snapshot import (
    build_data_snapshot,
    load_data_snapshot,
    persist_data_snapshot,
)
from trading_system.models.runner import (
    build_model_run_result,
    load_model_run,
    persist_model_run,
    validate_oof_frame,
)
from trading_system.models.evaluator import compare_oof_predictions
from trading_system.store import ArtifactStore
from trading_system.strategies.overlays import apply_risk_overlay


def _model_spec() -> ModelRunSpec:
    return ModelRunSpec(
        factor_matrix_id="matrix_demo",
        factor_library_id="library_demo",
        data_snapshot_id="snapshot_demo",
        label_spec=LabelSpec(horizon=1),
        split_spec=SplitSpec(validation_years=(2024,), purge_days=1, min_train_days=1),
        model_spec=ModelSpec(max_estimators=1),
        feature_names=("factor_a",),
        feature_hash="columns_hash",
    )


def test_model_run_persists_model_and_oof_lineage(tmp_path) -> None:
    oof = pd.DataFrame(
        {
            "fold": ["2024", "2024"],
            "seed": [42, 42],
            "date": ["2024-01-02", "2024-01-02"],
            "instrument": ["A", "B"],
            "prediction": [0.2, 0.1],
            "label": [0.3, -0.1],
        }
    )
    result = build_model_run_result({"model": "demo"}, _model_spec(), oof_predictions=oof)
    store = ArtifactStore(tmp_path / "artifacts")
    artifact = persist_model_run(result, store)
    loaded = load_model_run(store, artifact.model_run_id)

    assert loaded.model == {"model": "demo"}
    assert loaded.artifact.oof_index_hash == artifact.oof_index_hash
    assert loaded.oof_predictions is not None
    assert store.verify(artifact.model_run_id)


def test_oof_duplicate_rows_are_rejected() -> None:
    frame = pd.DataFrame(
        {
            "fold": ["2024", "2024"],
            "date": ["2024-01-02", "2024-01-02"],
            "instrument": ["A", "A"],
            "prediction": [0.1, 0.2],
            "label": [0.1, 0.1],
        }
    )
    with pytest.raises(ValueError, match="duplicate"):
        validate_oof_frame(frame)


def test_model_comparison_requires_shared_oof_index() -> None:
    left = pd.DataFrame(
        {
            "fold": ["2024", "2024"],
            "date": ["2024-01-02", "2024-01-02"],
            "instrument": ["A", "B"],
            "prediction": [0.1, 0.2],
            "label": [0.3, -0.1],
        }
    )
    right = left.assign(prediction=[0.2, 0.1])
    result = compare_oof_predictions(left, right)
    assert result["n_rows"] == 2
    with pytest.raises(ValueError, match="incompatible"):
        compare_oof_predictions(left, right.iloc[:1])


def test_data_snapshot_roundtrip_and_overlay(tmp_path) -> None:
    dates = pd.date_range("2024-01-02", periods=2, freq="B")
    index = pd.MultiIndex.from_product([dates, ["A", "B"]], names=["date", "symbol"])
    frame = pd.DataFrame({"close": [10.0, 20.0, 11.0, 19.0]}, index=index)
    spec = DataSnapshotSpec(
        source="unit",
        start="2024-01-02",
        end="2024-01-03",
        fields=("close",),
        universe_id="demo",
    )
    snapshot = build_data_snapshot(frame, spec)
    store = ArtifactStore(tmp_path / "artifacts")
    persist_data_snapshot(snapshot, store)
    loaded = load_data_snapshot(store, spec.snapshot_id)
    assert loaded.artifact.data_hash == snapshot.artifact.data_hash
    assert loaded.frame.equals(snapshot.frame)

    targets = pd.DataFrame(
        {"target_weight": [0.8, 0.8]},
        index=pd.MultiIndex.from_tuples(
            [(dates[0], "A"), (dates[0], "B")], names=["datetime", "instrument"]
        ),
    )
    capped = apply_risk_overlay(
        targets,
        cash_buffer=0.2,
        single_name_cap=0.5,
    )
    assert capped.frame["target_weight"].sum() == pytest.approx(0.8)
    assert capped.frame["target_weight"].max() <= 0.5
