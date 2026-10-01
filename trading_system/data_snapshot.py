"""Materialized data-snapshot contract and artifact-store adapter."""

from __future__ import annotations

import io
import json
from dataclasses import asdict, dataclass

import pandas as pd

from .contracts.artifacts import DataSnapshotArtifact, DataSnapshotSpec
from .contracts.hashes import dataframe_hash
from .contracts.panel import normalize_panel
from .store.artifact_store import ArtifactStore


@dataclass(frozen=True)
class DataSnapshotResult:
    frame: pd.DataFrame
    artifact: DataSnapshotArtifact


def build_data_snapshot(frame: pd.DataFrame, spec: DataSnapshotSpec) -> DataSnapshotResult:
    """Normalize a data panel and compute deterministic snapshot metadata."""
    panel = normalize_panel(frame)
    dates = panel.index.get_level_values("datetime")
    instruments = panel.index.get_level_values("instrument")
    schema = {str(column): str(dtype) for column, dtype in panel.dtypes.items()}
    coverage = {str(column): float(panel[column].notna().mean()) for column in panel.columns}
    universe_hash = dataframe_hash(
        pd.DataFrame({"instrument": sorted(set(instruments.astype(str)))})
    )
    artifact = DataSnapshotArtifact(
        spec=spec,
        n_rows=len(panel),
        n_days=int(dates.nunique()),
        n_instruments=int(instruments.nunique()),
        schema=schema,
        data_hash=dataframe_hash(panel),
        universe_hash=universe_hash,
        coverage=coverage,
    )
    return DataSnapshotResult(panel, artifact)


def persist_data_snapshot(result: DataSnapshotResult, store: ArtifactStore) -> DataSnapshotArtifact:
    """Persist a data snapshot as a verified immutable artifact."""
    artifact = result.artifact
    run_id = artifact.data_snapshot_id
    try:
        existing = store.load_manifest(run_id)
        if existing.status.value == "completed" and store.verify(run_id):
            return artifact
    except FileNotFoundError:
        pass
    store.create_run("snapshot", asdict(artifact.spec), run_id=run_id)
    try:
        store.write_json(run_id, "snapshot_manifest.json", artifact.to_manifest())
        store.write_bytes(run_id, "data.pkl", _pickle_bytes(result.frame))
        manifest = store.finalize(run_id)
        return DataSnapshotArtifact(
            spec=artifact.spec,
            n_rows=artifact.n_rows,
            n_days=artifact.n_days,
            n_instruments=artifact.n_instruments,
            schema=artifact.schema,
            data_hash=artifact.data_hash,
            universe_hash=artifact.universe_hash,
            coverage=artifact.coverage,
            outputs={item["path"]: item["sha256"] for item in manifest.outputs},
        )
    except Exception as exc:
        store.fail(run_id, str(exc))
        raise


def load_data_snapshot(store: ArtifactStore, snapshot_id: str) -> DataSnapshotResult:
    manifest = store.load_manifest(snapshot_id)
    if manifest.status.value != "completed" or not store.verify(snapshot_id):
        raise RuntimeError(f"snapshot is not verified: {snapshot_id}")
    run_dir = store.runs_root / snapshot_id
    payload = json.loads((run_dir / "snapshot_manifest.json").read_text(encoding="utf-8"))
    artifact = DataSnapshotArtifact(
        spec=DataSnapshotSpec(**payload["spec"]),
        n_rows=int(payload["n_rows"]),
        n_days=int(payload["n_days"]),
        n_instruments=int(payload["n_instruments"]),
        schema=payload.get("schema", {}),
        data_hash=payload.get("data_hash", ""),
        universe_hash=payload.get("universe_hash", ""),
        coverage=payload.get("coverage", {}),
        outputs={item["path"]: item["sha256"] for item in manifest.outputs},
    )
    frame = pd.read_pickle(run_dir / "data.pkl")
    if dataframe_hash(frame) != artifact.data_hash:
        raise RuntimeError("snapshot data hash does not match manifest")
    return DataSnapshotResult(frame, artifact)


def _pickle_bytes(frame: pd.DataFrame) -> bytes:
    buffer = io.BytesIO()
    frame.to_pickle(buffer)
    return buffer.getvalue()


__all__ = [
    "DataSnapshotResult",
    "build_data_snapshot",
    "load_data_snapshot",
    "persist_data_snapshot",
]
