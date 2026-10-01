"""Tests for stable factor-library to feature-matrix construction."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from trading_system.contracts.artifacts import FactorLibrarySpec, PreprocessSpec
from trading_system.contracts.ids import spec_hash
from trading_system.factors.library import (
    build_factor_library,
    factor_library_from_manifest,
)
from trading_system.factors.provider import (
    FeatureProvider,
    FeatureProviderDataset,
    FeatureProviderError,
    FeatureSelectionDataset,
    load_factor_matrix,
    persist_factor_matrix,
)
from trading_system.factors.registry import FactorRegistry
from trading_system.store import ArtifactStore


def _features() -> pd.DataFrame:
    index = pd.MultiIndex.from_tuples(
        [
            ("2024-01-03", "000002"),
            ("2024-01-02", "000001"),
            ("2024-01-02", "000002"),
        ],
        names=["date", "symbol"],
    )
    return pd.DataFrame(
        {
            "MOM10": [1, 2, np.inf],
            "MOM5": [3, np.nan, 5],
            "EXTRA": [7, 8, 9],
        },
        index=index,
    )


def test_provider_selects_declared_order_and_builds_stable_metadata() -> None:
    features = _features()
    registry = FactorRegistry()
    ids = registry.register_frame(
        features,
        source="pulse",
        formula_version="test_v1",
        required_fields=("close",),
    )
    library = build_factor_library(
        FactorLibrarySpec(name="ordered", factor_ids=(ids[1], ids[0])),
        registry,
    )

    provider = FeatureProvider()
    first = provider.build_matrix(features, library, data_snapshot_id="snapshot_test")
    second = provider.build_matrix(features, library, data_snapshot_id="snapshot_test")

    assert list(first.frame.columns) == ["MOM5", "MOM10"]
    assert first.frame.index.names == ["datetime", "instrument"]
    assert first.frame.dtypes.tolist() == [np.dtype("float32"), np.dtype("float32")]
    assert first.frame.loc[(pd.Timestamp("2024-01-02"), "000002"), "MOM5"] == 5
    assert pd.isna(first.frame.loc[(pd.Timestamp("2024-01-02"), "000002"), "MOM10"])
    assert first.artifact.matrix_id == second.artifact.matrix_id
    assert first.artifact.coverage == {"MOM5": 2 / 3, "MOM10": 2 / 3}
    assert first.artifact.spec.n_rows == 3
    assert first.artifact.spec.n_days == 2


def test_provider_rejects_missing_library_columns() -> None:
    registry = FactorRegistry()
    features = _features()[["MOM5"]]
    ids = registry.register_frame(
        features,
        source="pulse",
        formula_version="test_v1",
    )
    missing_id = registry.register_frame(
        features.rename(columns={"MOM5": "MISSING"}),
        source="pulse",
        formula_version="test_v1",
    )[0]
    missing_library = build_factor_library(
        FactorLibrarySpec(name="missing", factor_ids=(ids[0], missing_id)),
        registry,
    )

    with pytest.raises(FeatureProviderError, match="missing library columns"):
        FeatureProvider().build_matrix(
            features,
            missing_library,
            data_snapshot_id="snapshot_test",
        )


class _FakeDataset:
    def __init__(self) -> None:
        self.handler = object()

    def prepare(self, segment: str, col_set: object = "feature", **kwargs: object) -> object:
        frame = _features().rename(columns={"EXTRA": "OTHER"})
        if isinstance(col_set, list):
            return {"feature": frame, "label": pd.DataFrame({"LABEL0": [1, 2, 3]})}
        return frame


def test_feature_selection_dataset_filters_dataframe_and_preserves_delegate() -> None:
    view = FeatureSelectionDataset(_FakeDataset(), ("MOM5", "MOM10"))

    frame = view.prepare("train", col_set="feature")
    combined = view.prepare("train", col_set=["feature", "label"])

    assert isinstance(frame, pd.DataFrame)
    assert list(frame.columns) == ["MOM5", "MOM10"]
    assert list(combined["feature"].columns) == ["MOM5", "MOM10"]
    assert view.handler is not None


def test_provider_dataset_and_library_manifest_round_trip() -> None:
    features = _features()
    registry = FactorRegistry()
    ids = registry.register_frame(features, source="pulse", formula_version="test_v1")
    library = build_factor_library(
        FactorLibrarySpec(name="provider_view", factor_ids=tuple(ids[:2])),
        registry,
    )
    view = FeatureProviderDataset(
        _FakeDataset(),
        FeatureProvider(),
        library,
        data_snapshot_id="snapshot_test",
    )

    frame = view.prepare("train", col_set="feature")
    restored = factor_library_from_manifest(library.to_manifest())

    assert isinstance(frame, pd.DataFrame)
    assert list(frame.columns) == ["MOM10", "MOM5"]
    assert frame.dtypes.tolist() == [np.dtype("float32"), np.dtype("float32")]
    assert restored.library_id == library.library_id


def test_factor_matrix_artifact_round_trip(tmp_path) -> None:
    features = _features()
    registry = FactorRegistry()
    ids = registry.register_frame(features, source="pulse", formula_version="test_v1")
    library = build_factor_library(
        FactorLibrarySpec(name="persisted", factor_ids=tuple(ids[:2])),
        registry,
    )
    result = FeatureProvider().build_matrix(
        features,
        library,
        data_snapshot_id="snapshot_test",
    )
    store = ArtifactStore(tmp_path / "artifacts")
    artifact = persist_factor_matrix(result, store)
    loaded = load_factor_matrix(store, artifact.matrix_id)

    assert loaded.artifact.matrix_id == artifact.matrix_id
    assert loaded.frame.equals(result.frame)


def test_provider_dataset_rejects_preprocessing_contract_mismatch() -> None:
    features = _features()
    registry = FactorRegistry()
    ids = registry.register_frame(features, source="pulse", formula_version="test_v1")
    preprocessing = PreprocessSpec(zscore=True)
    library = build_factor_library(
        FactorLibrarySpec(
            name="preprocess_contract",
            factor_ids=tuple(ids[:2]),
            preprocessing=preprocessing,
        ),
        registry,
    )
    with pytest.raises(FeatureProviderError, match="preprocessing specification"):
        FeatureProviderDataset(
            _FakeDataset(),
            FeatureProvider(),
            library,
            data_snapshot_id="snapshot_test",
            expected_preprocessing_hash=spec_hash(PreprocessSpec(zscore=False)),
        )
