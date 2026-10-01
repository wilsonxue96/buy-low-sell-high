"""Versioned factor-library artifacts built from the factor registry."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Iterable

import pandas as pd

from ..contracts.artifacts import FactorDefinition, FactorLibrarySpec, PreprocessSpec
from .registry import FactorRegistry
from ..store.artifact_store import ArtifactStore


@dataclass(frozen=True)
class FactorLibraryArtifact:
    """Resolved library spec plus the definitions it references."""

    spec: FactorLibrarySpec
    definitions: tuple[FactorDefinition, ...]
    schema_version: str = "1"

    @property
    def library_id(self) -> str:
        return self.spec.library_id

    def to_manifest(self) -> dict[str, Any]:
        """Return a JSON-serializable manifest for artifact storage."""
        return {
            "schema_version": self.schema_version,
            "library_id": self.library_id,
            "spec": asdict(self.spec),
            "definitions": [asdict(item) for item in self.definitions],
        }


def build_factor_library(
    spec: FactorLibrarySpec,
    registry: FactorRegistry,
) -> FactorLibraryArtifact:
    """Resolve a library spec and fail if any factor is unknown."""
    definitions = registry.resolve_library(spec)
    return FactorLibraryArtifact(spec=spec, definitions=definitions)


def build_library_from_frame(
    name: str,
    features: pd.DataFrame,
    registry: FactorRegistry,
    *,
    source: str,
    formula_version: str,
    required_fields: Iterable[str] = (),
    preprocessing: PreprocessSpec | None = None,
    direction_policy: str = "raw",
    description: str = "",
) -> FactorLibraryArtifact:
    """Build a library from already-computed factor columns.

    Existing generators remain the source of the values; this helper only
    gives those columns stable definitions and a deterministic library spec.
    """
    factor_ids = registry.register_frame(
        features,
        source=source,
        formula_version=formula_version,
        required_fields=required_fields,
    )
    spec = FactorLibrarySpec(
        name=name,
        factor_ids=tuple(factor_ids),
        preprocessing=preprocessing or PreprocessSpec(),
        direction_policy=direction_policy,
        description=description,
    )
    return build_factor_library(spec, registry)


def factor_library_from_manifest(manifest: dict[str, Any]) -> FactorLibraryArtifact:
    """Rehydrate a library artifact stored inside a model manifest."""
    try:
        spec_data = dict(manifest["spec"])
        definitions_data = manifest["definitions"]
        preprocessing_data = spec_data.get("preprocessing", {})
        spec_data["factor_ids"] = tuple(spec_data["factor_ids"])
        spec_data["preprocessing"] = PreprocessSpec(**preprocessing_data)
        definitions = tuple(
            FactorDefinition(
                **{
                    **dict(item),
                    "required_fields": tuple(item.get("required_fields", ())),
                }
            )
            for item in definitions_data
        )
        artifact = FactorLibraryArtifact(
            spec=FactorLibrarySpec(**spec_data),
            definitions=definitions,
            schema_version=str(manifest.get("schema_version", "1")),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"invalid factor library manifest: {exc}") from exc
    if artifact.library_id != manifest.get("library_id"):
        raise ValueError("factor library manifest ID does not match its specification")
    if tuple(item.factor_id for item in definitions) != artifact.spec.factor_ids:
        raise ValueError("factor library manifest definitions are out of order")
    return artifact


def persist_factor_library(
    artifact: FactorLibraryArtifact,
    store: ArtifactStore,
    *,
    data_snapshot_id: str | None = None,
) -> FactorLibraryArtifact:
    """Publish an immutable factor-library definition manifest."""
    run_id = artifact.library_id
    try:
        existing = store.load_manifest(run_id)
        if existing.status.value == "completed" and store.verify(run_id):
            return artifact
    except FileNotFoundError:
        pass
    parents = (data_snapshot_id,) if data_snapshot_id else ()
    store.create_run(
        "factor_library",
        artifact.to_manifest(),
        parent_artifact_ids=parents,
        run_id=run_id,
    )
    try:
        store.write_json(run_id, "library_manifest.json", artifact.to_manifest())
        store.finalize(run_id)
    except Exception as exc:
        store.fail(run_id, str(exc))
        raise
    return artifact


def load_factor_library(store: ArtifactStore, library_id: str) -> FactorLibraryArtifact:
    """Load a verified immutable factor-library definition."""
    manifest = store.load_manifest(library_id)
    if manifest.status.value != "completed" or not store.verify(library_id):
        raise RuntimeError(f"factor library is not verified: {library_id}")
    import json

    path = store.runs_root / library_id / "library_manifest.json"
    artifact = factor_library_from_manifest(json.loads(path.read_text(encoding="utf-8")))
    if artifact.library_id != library_id:
        raise RuntimeError("factor library manifest ID does not match its directory")
    return artifact


__all__ = [
    "FactorLibraryArtifact",
    "build_factor_library",
    "build_library_from_frame",
    "factor_library_from_manifest",
    "load_factor_library",
    "persist_factor_library",
]
