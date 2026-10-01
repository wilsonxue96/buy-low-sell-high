"""Feature matrix construction from resolved factor-library definitions."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from ..contracts.artifacts import FactorMatrixArtifact, FactorMatrixSpec
from ..contracts.hashes import dataframe_hash
from ..contracts.ids import canonical_json, sha256_bytes, spec_hash
from ..contracts.panel import normalize_panel, validate_panel
from ..store.artifact_store import ArtifactStore
from .library import FactorLibraryArtifact


class FeatureProviderError(ValueError):
    """Raised when a feature frame cannot satisfy a factor-library contract."""


@dataclass(frozen=True)
class FactorMatrixResult:
    """A canonical feature frame paired with its auditable matrix metadata."""

    frame: pd.DataFrame
    artifact: FactorMatrixArtifact

    def __post_init__(self) -> None:
        normalized = normalize_panel(self.frame)
        validate_panel(normalized, required_columns=self.artifact.spec.feature_names)
        object.__setattr__(self, "frame", normalized)


class FeatureSelectionDataset:
    """Compatibility view that exposes only a library's feature columns.

    Qlib datasets are intentionally not mutated. The view intercepts
    ``prepare`` and filters the returned feature frame, while delegating all
    other attributes (including ``handler``) to the original dataset.
    """

    def __init__(self, dataset: object, feature_names: tuple[str, ...] | list[str]) -> None:
        names = tuple(str(name) for name in feature_names)
        if not names or len(set(names)) != len(names):
            raise FeatureProviderError("feature selection requires unique non-empty names")
        self._dataset = dataset
        self.feature_names = names

    def prepare(self, segment: str, col_set: object = "feature", **kwargs: object) -> object:
        prepared = self._dataset.prepare(segment, col_set=col_set, **kwargs)
        return self._filter_prepared(prepared)

    def _filter_prepared(self, prepared: object) -> object:
        if isinstance(prepared, dict):
            result = dict(prepared)
            if isinstance(result.get("feature"), pd.DataFrame):
                result["feature"] = self._select_frame(result["feature"])
            return result
        if isinstance(prepared, pd.DataFrame):
            return self._select_frame(prepared)
        # Qlib sequence datasets return samplers rather than DataFrames. They
        # are not filtered by this compatibility view and must use a matching
        # feature schema at dataset construction time.
        return prepared

    def _select_frame(self, frame: pd.DataFrame) -> pd.DataFrame:
        if not frame.columns.is_unique:
            raise FeatureProviderError("dataset returned duplicate feature columns")
        missing = [name for name in self.feature_names if name not in frame.columns]
        if missing:
            raise FeatureProviderError(
                f"dataset does not provide selected features: {missing}"
            )
        return frame.loc[:, list(self.feature_names)].copy()

    def __getattr__(self, name: str) -> object:
        return getattr(self._dataset, name)


class FeatureProviderDataset:
    """Dataset view that routes tabular feature frames through FeatureProvider."""

    def __init__(
        self,
        dataset: object,
        provider: "FeatureProvider",
        library: FactorLibraryArtifact,
        *,
        data_snapshot_id: str,
        expected_feature_hash: str | None = None,
        expected_preprocessing_hash: str | None = None,
        preprocessor: object | None = None,
    ) -> None:
        self._dataset = dataset
        self._provider = provider
        self._library = library
        self._data_snapshot_id = data_snapshot_id
        self._expected_feature_hash = expected_feature_hash
        self._expected_preprocessing_hash = expected_preprocessing_hash
        self._preprocessor = preprocessor
        if (
            expected_preprocessing_hash is not None
            and spec_hash(library.spec.preprocessing) != expected_preprocessing_hash
        ):
            raise FeatureProviderError(
                "preprocessing specification differs from the model training contract"
            )

    def prepare(self, segment: str, col_set: object = "feature", **kwargs: object) -> object:
        prepared = self._dataset.prepare(segment, col_set=col_set, **kwargs)
        if isinstance(prepared, dict):
            result = dict(prepared)
            if isinstance(result.get("feature"), pd.DataFrame):
                result["feature"] = self._build(result["feature"])
            return result
        if isinstance(prepared, pd.DataFrame) and _requests_features(col_set):
            return self._build(prepared)
        return prepared

    def _build(self, frame: pd.DataFrame) -> pd.DataFrame:
        result = self._provider.build_matrix(
            frame,
            self._library,
            data_snapshot_id=self._data_snapshot_id,
        )
        if (
            self._expected_feature_hash is not None
            and result.artifact.spec.columns_hash != self._expected_feature_hash
        ):
            raise FeatureProviderError(
                "feature column hash differs from the model training contract"
            )
        frame = result.frame
        if self._preprocessor is not None:
            transform = getattr(self._preprocessor, "transform", None)
            if transform is None:
                raise FeatureProviderError("preprocessor must expose transform")
            frame = transform(frame).astype(result.frame.dtypes.iloc[0])
        return frame

    def __getattr__(self, name: str) -> object:
        return getattr(self._dataset, name)


class FeatureProvider:
    """Turn computed factor columns into the exact model-input ordering."""

    def build_matrix(
        self,
        features: pd.DataFrame,
        library: FactorLibraryArtifact,
        *,
        data_snapshot_id: str,
        dtype: str = "float32",
    ) -> FactorMatrixResult:
        """Select, normalize and fingerprint the features referenced by a library.

        Missing values are preserved for the model's declared missing-value
        policy. Infinite values are converted to missing values, and rows are
        never silently dropped here.
        """
        if not isinstance(features, pd.DataFrame):
            raise FeatureProviderError("features must be a pandas DataFrame")
        if not features.columns.is_unique:
            raise FeatureProviderError("feature columns must be unique")

        normalized = normalize_panel(features)
        validate_panel(normalized)
        column_lookup: dict[str, object] = {}
        for column in normalized.columns:
            name = str(column)
            if name in column_lookup:
                raise FeatureProviderError(f"feature names collide after string conversion: {name}")
            column_lookup[name] = column

        definitions = library.definitions
        names = tuple(item.name for item in definitions)
        missing = [name for name in names if name not in column_lookup]
        if missing:
            raise FeatureProviderError(
                f"feature frame is missing library columns: {missing}"
            )

        selected = normalized.loc[:, [column_lookup[name] for name in names]].copy()
        selected.columns = list(names)
        for name in names:
            if not pd.api.types.is_numeric_dtype(selected[name]):
                raise FeatureProviderError(f"feature column is not numeric: {name}")
        try:
            selected = selected.replace([np.inf, -np.inf], np.nan).astype(dtype)
        except (TypeError, ValueError) as exc:
            raise FeatureProviderError(f"cannot cast feature matrix to {dtype}: {exc}") from exc

        factor_ids = tuple(item.factor_id for item in definitions)
        index_hash = _hash_index(selected.index)
        columns_hash = sha256_bytes(
            canonical_json({"factor_ids": factor_ids, "feature_names": names}).encode("utf-8")
        )
        spec = FactorMatrixSpec(
            data_snapshot_id=data_snapshot_id,
            factor_library_id=library.library_id,
            factor_ids=factor_ids,
            feature_names=names,
            index_hash=index_hash,
            columns_hash=columns_hash,
            n_rows=len(selected),
            n_days=selected.index.get_level_values("datetime").nunique(),
            dtype=str(selected.dtypes.iloc[0]),
            values_hash=dataframe_hash(selected),
        )
        coverage = {
            name: float(selected[name].notna().mean())
            for name in names
        }
        return FactorMatrixResult(
            frame=selected,
            artifact=FactorMatrixArtifact(spec=spec, coverage=coverage),
        )


@dataclass
class FeatureMatrixCache:
    """Small filesystem cache keyed by the deterministic matrix ID."""

    root: Path | str

    def __post_init__(self) -> None:
        self.root = Path(self.root)
        self.root.mkdir(parents=True, exist_ok=True)

    def put(self, result: FactorMatrixResult) -> Path:
        matrix_id = result.artifact.matrix_id
        frame_path = self.root / f"{matrix_id}.pkl"
        manifest_path = self.root / f"{matrix_id}.json"
        result.frame.to_pickle(frame_path)
        manifest_path.write_text(
            canonical_json(result.artifact.to_manifest()) + "\n",
            encoding="utf-8",
        )
        return frame_path

    def get(self, matrix_id: str) -> FactorMatrixResult | None:
        frame_path = self.root / f"{matrix_id}.pkl"
        manifest_path = self.root / f"{matrix_id}.json"
        if not frame_path.is_file() or not manifest_path.is_file():
            return None
        try:
            payload = __import__("json").loads(manifest_path.read_text(encoding="utf-8"))
            spec = FactorMatrixSpec(**payload["spec"])
            artifact = FactorMatrixArtifact(spec=spec, coverage=payload.get("coverage", {}))
            if artifact.matrix_id != matrix_id:
                raise FeatureProviderError("cached matrix ID does not match its specification")
            result = FactorMatrixResult(frame=pd.read_pickle(frame_path), artifact=artifact)
            if dataframe_hash(result.frame) != spec.values_hash:
                raise FeatureProviderError(f"cached factor matrix is corrupted: {matrix_id}")
            return result
        except (KeyError, TypeError, ValueError, OSError) as exc:
            raise FeatureProviderError(f"cannot load cached factor matrix {matrix_id}: {exc}") from exc


def persist_factor_matrix(
    result: FactorMatrixResult,
    store: ArtifactStore,
    *,
    parent_artifact_ids: tuple[str, ...] = (),
) -> FactorMatrixArtifact:
    """Publish a factor matrix as an immutable, verified artifact.

    Matrix IDs include the snapshot, ordered factor IDs, schema and values
    hash, so re-running the same computation is naturally idempotent.
    """
    artifact = result.artifact
    run_id = artifact.matrix_id
    try:
        existing = store.load_manifest(run_id)
        if existing.status.value == "completed" and store.verify(run_id):
            return artifact
    except FileNotFoundError:
        pass
    parents = parent_artifact_ids or (
        artifact.spec.factor_library_id,
        artifact.spec.data_snapshot_id,
    )
    store.create_run("factor_matrix", artifact.to_manifest(), parent_artifact_ids=parents, run_id=run_id)
    try:
        store.write_json(run_id, "matrix_manifest.json", artifact.to_manifest())
        store.write_bytes(run_id, "matrix.pkl", _pickle_bytes(result.frame))
        manifest = store.finalize(run_id)
        return FactorMatrixArtifact(spec=artifact.spec, coverage=artifact.coverage)
    except Exception as exc:
        store.fail(run_id, str(exc))
        raise


def load_factor_matrix(store: ArtifactStore, matrix_id: str) -> FactorMatrixResult:
    """Load and verify a persisted factor matrix."""
    manifest = store.load_manifest(matrix_id)
    if (
        manifest.run_type != "factor_matrix"
        or manifest.status.value != "completed"
        or not store.verify(matrix_id)
    ):
        raise RuntimeError(f"factor matrix is not a verified completed artifact: {matrix_id}")
    run_dir = store.runs_root / matrix_id
    import json

    payload = json.loads((run_dir / "matrix_manifest.json").read_text(encoding="utf-8"))
    spec = FactorMatrixSpec(**payload["spec"])
    artifact = FactorMatrixArtifact(spec=spec, coverage=payload.get("coverage", {}))
    if artifact.matrix_id != matrix_id:
        raise RuntimeError("factor matrix manifest ID does not match its specification")
    frame = pd.read_pickle(run_dir / "matrix.pkl")
    result = FactorMatrixResult(frame=frame, artifact=artifact)
    if dataframe_hash(result.frame) != spec.values_hash:
        raise RuntimeError("factor matrix values hash does not match its content")
    return result


def _pickle_bytes(frame: pd.DataFrame) -> bytes:
    import io

    buffer = io.BytesIO()
    frame.to_pickle(buffer)
    return buffer.getvalue()
def _hash_index(index: pd.MultiIndex) -> str:
    index_frame = index.to_frame(index=False)
    values = pd.util.hash_pandas_object(index_frame, index=False).to_numpy().tobytes()
    return sha256_bytes(values)


def _requests_features(col_set: object) -> bool:
    if col_set == "feature":
        return True
    if isinstance(col_set, (list, tuple, set)):
        return "feature" in col_set
    return False


__all__ = [
    "FactorMatrixArtifact",
    "FactorMatrixResult",
    "FeatureProvider",
    "FeatureProviderError",
    "FeatureMatrixCache",
    "FeatureProviderDataset",
    "FeatureSelectionDataset",
    "load_factor_matrix",
    "persist_factor_matrix",
]
