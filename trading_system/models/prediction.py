"""Prediction artifact creation and persistence."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
import pandas as pd

from ..contracts.artifacts import PredictionArtifact, PredictionSpec
from ..contracts.hashes import dataframe_hash
from ..contracts.ids import canonical_json
from ..contracts.panel import ScorePanel
from ..store.artifact_store import ArtifactStore


@dataclass(frozen=True)
class PredictionResult:
    panel: ScorePanel
    artifact: PredictionArtifact


def build_prediction_result(
    predictions: pd.Series | pd.DataFrame,
    spec: PredictionSpec,
) -> PredictionResult:
    """Build a validated score panel and deterministic prediction metadata."""
    frame = _as_score_frame(predictions)
    frame = frame.copy()
    frame["rank"] = frame.groupby(level="datetime")["score"].rank(
        ascending=False, method="first"
    )
    counts = frame.groupby(level="datetime")["score"].transform("count")
    frame["percentile"] = 1.0 - (frame["rank"] - 1.0) / counts.clip(lower=1)
    frame["model_run_id"] = spec.model_run_id
    panel = ScorePanel(frame[["score", "rank", "percentile", "model_run_id"]])
    score = panel.frame["score"].astype(float)
    daily_unique = score.groupby(level="datetime").nunique()
    artifact = PredictionArtifact(
        spec=spec,
        index_hash=dataframe_hash(panel.frame.drop(columns=["model_run_id"]), include_index=True),
        score_hash=dataframe_hash(panel.frame[["score", "rank", "percentile"]]),
        coverage=float(score.notna().mean()) if len(score) else 0.0,
        score_std=float(score.std(ddof=1)) if len(score) > 1 else 0.0,
        mean_daily_unique=float(daily_unique.mean()) if len(daily_unique) else 0.0,
    )
    return PredictionResult(panel=panel, artifact=artifact)


def persist_prediction_result(
    result: PredictionResult,
    store: ArtifactStore,
    *,
    model_artifact_ids: tuple[str, ...] | None = None,
) -> PredictionArtifact:
    """Persist a prediction panel through the atomic artifact store."""
    artifact = result.artifact
    run_id = artifact.prediction_run_id
    try:
        existing = store.load_manifest(run_id)
        if existing.status.value == "completed" and store.verify(run_id):
            return artifact
    except FileNotFoundError:
        pass
    manifest = store.create_run(
        "prediction",
        asdict(artifact.spec),
        parent_artifact_ids=model_artifact_ids or (artifact.spec.model_run_id,),
        run_id=run_id,
    )
    try:
        store.write_json(run_id, "prediction_manifest.json", asdict(artifact))
        store.write_bytes(
            run_id,
            "scores.pkl",
            _pickle_bytes(result.panel.frame),
        )
        return _finalize_prediction(store, run_id, artifact)
    except Exception as exc:
        store.fail(run_id, str(exc))
        raise


def _finalize_prediction(
    store: ArtifactStore,
    run_id: str,
    artifact: PredictionArtifact,
) -> PredictionArtifact:
    manifest = store.finalize(run_id, metrics={
        "coverage": artifact.coverage,
        "score_std": artifact.score_std,
        "mean_daily_unique": artifact.mean_daily_unique,
    })
    outputs = {item["path"]: item["sha256"] for item in manifest.outputs}
    return PredictionArtifact(
        spec=artifact.spec,
        index_hash=artifact.index_hash,
        score_hash=artifact.score_hash,
        coverage=artifact.coverage,
        score_std=artifact.score_std,
        mean_daily_unique=artifact.mean_daily_unique,
        outputs=outputs,
    )


def load_prediction_panel(store: ArtifactStore, prediction_run_id: str) -> ScorePanel:
    """Load and validate a completed prediction panel."""
    manifest = store.load_manifest(prediction_run_id)
    if manifest.status.value != "completed" or not store.verify(prediction_run_id):
        raise RuntimeError(f"prediction run is not a verified completed artifact: {prediction_run_id}")
    run_dir = store.runs_root / prediction_run_id
    frame = pd.read_pickle(run_dir / "scores.pkl")
    return ScorePanel(frame)


def load_prediction_result(store: ArtifactStore, prediction_run_id: str) -> PredictionResult:
    """Load both the score panel and its persisted prediction metadata."""
    manifest = store.load_manifest(prediction_run_id)
    panel = load_prediction_panel(store, prediction_run_id)
    run_dir = store.runs_root / prediction_run_id
    import json

    payload = json.loads((run_dir / "prediction_manifest.json").read_text(encoding="utf-8"))
    spec_data = dict(payload["spec"])
    spec = PredictionSpec(**spec_data)
    artifact = PredictionArtifact(
        spec=spec,
        index_hash=str(payload["index_hash"]),
        score_hash=str(payload["score_hash"]),
        coverage=float(payload["coverage"]),
        score_std=float(payload["score_std"]),
        mean_daily_unique=float(payload["mean_daily_unique"]),
        outputs={item["path"]: item["sha256"] for item in manifest.outputs},
    )
    if artifact.prediction_run_id != prediction_run_id:
        raise RuntimeError("prediction manifest ID does not match its specification")
    if dataframe_hash(panel.frame[["score", "rank", "percentile"]]) != artifact.score_hash:
        raise RuntimeError("prediction score hash does not match its content")
    return PredictionResult(panel=panel, artifact=artifact)


def _as_score_frame(predictions: pd.Series | pd.DataFrame) -> pd.DataFrame:
    if isinstance(predictions, pd.Series):
        frame = predictions.to_frame("score")
    elif isinstance(predictions, pd.DataFrame):
        if "score" not in predictions.columns:
            if predictions.shape[1] != 1:
                raise ValueError("prediction frame must contain one score column")
            frame = predictions.rename(columns={predictions.columns[0]: "score"})
        else:
            frame = predictions[["score"]].copy()
    else:
        raise TypeError("predictions must be a Series or DataFrame")
    return ScorePanel(frame).frame


def _pickle_bytes(frame: pd.DataFrame) -> bytes:
    import io

    buffer = io.BytesIO()
    frame.to_pickle(buffer)
    return buffer.getvalue()


__all__ = [
    "PredictionResult",
    "build_prediction_result",
    "load_prediction_panel",
    "load_prediction_result",
    "persist_prediction_result",
]
