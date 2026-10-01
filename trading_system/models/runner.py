"""Model-run application services and shared OOF validation.

The legacy ``ModelArtifact`` remains the adapter used by Qlib pipelines.  This
module is the immutable, artifact-store-backed boundary used by new research
and comparison code.
"""

from __future__ import annotations

import io
import json
import pickle
from dataclasses import asdict, dataclass
from typing import Any

import pandas as pd

from ..contracts.artifacts import (
    EarlyStoppingSpec,
    LabelSpec,
    ModelRunArtifact,
    ModelRunSpec,
    ModelSpec,
    SplitSpec,
)
from ..contracts.hashes import dataframe_hash
from ..store.artifact_store import ArtifactStore


@dataclass(frozen=True)
class ModelRunResult:
    """A trained model object paired with its immutable run artifact."""

    model: Any
    artifact: ModelRunArtifact
    oof_predictions: pd.DataFrame | None = None


def validate_oof_frame(frame: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    """Validate an OOF table and return a canonical frame plus shared-index hash.

    A model comparison must compare the same ``fold/date/instrument`` rows.
    Prediction and label values are deliberately excluded from the returned
    index hash so paired candidates can be checked independently.
    """
    if not isinstance(frame, pd.DataFrame):
        raise TypeError("OOF predictions must be a DataFrame")
    result = frame.copy()
    if "instrument" not in result.columns and "symbol" in result.columns:
        result = result.rename(columns={"symbol": "instrument"})
    required = {"date", "instrument", "prediction", "label", "fold"}
    missing = sorted(required - set(result.columns))
    if missing:
        raise ValueError(f"OOF predictions are missing columns: {missing}")
    result["date"] = pd.to_datetime(result["date"], errors="coerce")
    if result["date"].isna().any():
        raise ValueError("OOF predictions contain invalid dates")
    result["instrument"] = result["instrument"].astype(str)
    key = ["fold", "date", "instrument"]
    if "seed" in result.columns:
        key.insert(1, "seed")
    if result.duplicated(key).any():
        raise ValueError(f"OOF predictions contain duplicate rows for {key}")
    if result["prediction"].isna().all():
        raise ValueError("OOF predictions contain no prediction values")
    if result["label"].isna().all():
        raise ValueError("OOF predictions contain no label values")
    result = result.sort_values(key).reset_index(drop=True)
    index_frame = result[key].copy()
    index_hash = dataframe_hash(index_frame, include_index=False)
    return result, index_hash


def build_model_run_result(
    model: Any,
    spec: ModelRunSpec,
    *,
    oof_predictions: pd.DataFrame | None = None,
    metrics: dict[str, Any] | None = None,
) -> ModelRunResult:
    """Build a model artifact and validate OOF rows before publication."""
    oof_hash: str | None = None
    canonical_oof = None
    if oof_predictions is not None:
        canonical_oof, oof_hash = validate_oof_frame(oof_predictions)
    artifact = ModelRunArtifact(
        spec=spec,
        metrics=dict(metrics or {}),
        oof_index_hash=oof_hash,
    )
    return ModelRunResult(model=model, artifact=artifact, oof_predictions=canonical_oof)


def persist_model_run(result: ModelRunResult, store: ArtifactStore) -> ModelRunArtifact:
    """Write model, manifest and optional OOF predictions atomically."""
    artifact = result.artifact
    run_id = artifact.model_run_id
    try:
        existing = store.load_manifest(run_id)
        if existing.status.value == "completed" and store.verify(run_id):
            return artifact
    except FileNotFoundError:
        pass
    parent_ids = (
        artifact.spec.factor_matrix_id,
        artifact.spec.factor_library_id,
        artifact.spec.data_snapshot_id,
    )
    store.create_run("model", asdict(artifact.spec), parent_artifact_ids=parent_ids, run_id=run_id)
    try:
        store.write_json(run_id, "model_manifest.json", asdict(artifact))
        store.write_bytes(run_id, "model.pkl", _pickle_bytes(result.model))
        if result.oof_predictions is not None:
            store.write_bytes(run_id, "oof_predictions.pkl", _pickle_bytes(result.oof_predictions))
        manifest = store.finalize(run_id, metrics=artifact.metrics)
        outputs = {item["path"]: item["sha256"] for item in manifest.outputs}
        return ModelRunArtifact(
            spec=artifact.spec,
            outputs=outputs,
            metrics=artifact.metrics,
            oof_index_hash=artifact.oof_index_hash,
        )
    except Exception as exc:
        store.fail(run_id, str(exc))
        raise


def load_model_run(store: ArtifactStore, model_run_id: str) -> ModelRunResult:
    """Load a verified model run and reject corrupted or incomplete output."""
    manifest = store.load_manifest(model_run_id)
    if manifest.status.value != "completed" or not store.verify(model_run_id):
        raise RuntimeError(f"model run is not a verified completed artifact: {model_run_id}")
    run_dir = store.runs_root / model_run_id
    payload = json.loads((run_dir / "model_manifest.json").read_text(encoding="utf-8"))
    spec_data = dict(payload["spec"])
    model_data = dict(spec_data["model_spec"])
    early_stopping = EarlyStoppingSpec(**model_data.get("early_stopping", {}))
    model_data["early_stopping"] = early_stopping
    spec = ModelRunSpec(
        factor_matrix_id=spec_data["factor_matrix_id"],
        factor_library_id=spec_data["factor_library_id"],
        data_snapshot_id=spec_data["data_snapshot_id"],
        label_spec=LabelSpec(**spec_data["label_spec"]),
        split_spec=SplitSpec(
            **{
                **spec_data["split_spec"],
                "validation_years": tuple(spec_data["split_spec"]["validation_years"]),
            }
        ),
        model_spec=ModelSpec(**model_data),
        feature_names=tuple(spec_data["feature_names"]),
        feature_hash=spec_data["feature_hash"],
        preprocessing_hash=spec_data.get("preprocessing_hash", "none"),
    )
    if spec.model_run_id != model_run_id:
        raise RuntimeError("model manifest ID does not match its specification")
    model = pickle.loads((run_dir / "model.pkl").read_bytes())
    oof_path = run_dir / "oof_predictions.pkl"
    oof = pd.read_pickle(oof_path) if oof_path.is_file() else None
    artifact = ModelRunArtifact(
        spec=spec,
        outputs={item["path"]: item["sha256"] for item in manifest.outputs},
        metrics=manifest.metrics,
        oof_index_hash=payload.get("oof_index_hash"),
    )
    if oof is not None:
        _, actual_hash = validate_oof_frame(oof)
        if artifact.oof_index_hash != actual_hash:
            raise RuntimeError("stored OOF index hash does not match its content")
    return ModelRunResult(model=model, artifact=artifact, oof_predictions=oof)


def _pickle_bytes(value: Any) -> bytes:
    buffer = io.BytesIO()
    pickle.dump(value, buffer)
    return buffer.getvalue()


__all__ = [
    "ModelRunResult",
    "build_model_run_result",
    "load_model_run",
    "persist_model_run",
    "validate_oof_frame",
]
