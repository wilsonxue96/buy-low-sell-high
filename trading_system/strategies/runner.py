"""Canonical strategy boundary from score panels to target weights."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import pandas as pd

from ..contracts.artifacts import StrategyRunArtifact, StrategyRunSpec
from ..contracts.hashes import dataframe_hash
from ..contracts.panel import ScorePanel, TargetWeightPanel, normalize_panel
from ..store.artifact_store import ArtifactStore
from .overlays import apply_strategy_spec_overlay


@dataclass(frozen=True)
class StrategyResult:
    targets: TargetWeightPanel
    artifact: StrategyRunArtifact


def generate_target_weight_panel(
    strategy: Any,
    scores: ScorePanel,
    *,
    price_panel: pd.DataFrame | None = None,
    industry_data: pd.Series | None = None,
    strategy_parameters: dict[str, object] | None = None,
) -> TargetWeightPanel:
    """Run a stateful strategy over a canonical score panel.

    The adapter owns panel/index conversion. Strategy implementations only
    decide target weights for one date and do not need to know how predictions
    were stored or loaded.
    """
    score_panel = scores if isinstance(scores, ScorePanel) else ScorePanel(scores)
    normalized_price = normalize_panel(price_panel) if price_panel is not None else None
    rows: list[dict[str, object]] = []

    for date, group in score_panel.frame.groupby(level="datetime", sort=True):
        predictions = group["score"].droplevel("datetime")
        date_price = None
        if normalized_price is not None:
            try:
                date_price = normalized_price.xs(date, level="datetime")
            except KeyError:
                date_price = None
        generate = getattr(strategy, "generate_target_weights", None)
        if generate is None:
            # Third-party strategies from the migration period may only expose
            # the old method name.
            generate = strategy.generate_signals
        weights = generate(
            str(pd.Timestamp(date)),
            predictions,
            price_data=date_price,
            industry_data=industry_data,
        )
        if weights is None or len(weights) == 0:
            continue
        for instrument, weight in weights.items():
            if pd.notna(weight) and float(weight) > 0:
                rows.append(
                    {
                        "datetime": pd.Timestamp(date),
                        "instrument": str(instrument),
                        "target_weight": float(weight),
                    }
                )

    if rows:
        frame = pd.DataFrame(rows).set_index(["datetime", "instrument"])
    else:
        empty_index = pd.MultiIndex.from_arrays(
            [pd.DatetimeIndex([]), pd.Index([], dtype=str)],
            names=["datetime", "instrument"],
        )
        frame = pd.DataFrame({"target_weight": pd.Series(dtype=float)}, index=empty_index)
    return apply_strategy_spec_overlay(TargetWeightPanel(frame), strategy_parameters)


def build_strategy_result(
    strategy: Any,
    scores: ScorePanel,
    spec: StrategyRunSpec,
    *,
    price_panel: pd.DataFrame | None = None,
    industry_data: pd.Series | None = None,
) -> StrategyResult:
    """Generate targets and attach strategy lineage/target hash."""
    targets = generate_target_weight_panel(
        strategy,
        scores,
        price_panel=price_panel,
        industry_data=industry_data,
        strategy_parameters=dict(spec.strategy_spec.parameters),
    )
    artifact = StrategyRunArtifact(
        spec=spec,
        target_weight_hash=dataframe_hash(targets.frame),
        metrics={
            "n_dates": int(targets.frame.index.get_level_values("datetime").nunique()),
            "n_instruments": int(targets.frame.index.get_level_values("instrument").nunique()),
            "n_rows": int(len(targets.frame)),
        },
    )
    return StrategyResult(targets=targets, artifact=artifact)


def persist_strategy_result(result: StrategyResult, store: ArtifactStore) -> StrategyRunArtifact:
    """Persist targets as a verified strategy artifact."""
    artifact = result.artifact
    run_id = artifact.strategy_run_id
    try:
        existing = store.load_manifest(run_id)
        if existing.status.value == "completed" and store.verify(run_id):
            return artifact
    except FileNotFoundError:
        pass
    store.create_run(
        "strategy",
        asdict(artifact.spec),
        parent_artifact_ids=(artifact.spec.prediction_run_id,),
        run_id=run_id,
    )
    try:
        store.write_json(run_id, "strategy_manifest.json", asdict(artifact))
        store.write_bytes(run_id, "target_weights.pkl", _pickle_bytes(result.targets.frame))
        manifest = store.finalize(run_id, metrics=artifact.metrics)
        outputs = {item["path"]: item["sha256"] for item in manifest.outputs}
        return StrategyRunArtifact(
            spec=artifact.spec,
            target_weight_hash=artifact.target_weight_hash,
            outputs=outputs,
            metrics=artifact.metrics,
        )
    except Exception as exc:
        store.fail(run_id, str(exc))
        raise


def load_target_weight_panel(store: ArtifactStore, strategy_run_id: str) -> TargetWeightPanel:
    manifest = store.load_manifest(strategy_run_id)
    if manifest.status.value != "completed" or not store.verify(strategy_run_id):
        raise RuntimeError(f"strategy run is not verified: {strategy_run_id}")
    frame = pd.read_pickle(store.runs_root / strategy_run_id / "target_weights.pkl")
    return TargetWeightPanel(frame)


def load_strategy_result(store: ArtifactStore, strategy_run_id: str) -> StrategyResult:
    """Load target weights and strategy metadata from a verified run."""
    manifest = store.load_manifest(strategy_run_id)
    targets = load_target_weight_panel(store, strategy_run_id)
    import json

    payload = json.loads(
        (store.runs_root / strategy_run_id / "strategy_manifest.json").read_text(encoding="utf-8")
    )
    spec_data = payload["spec"]
    from ..contracts.artifacts import StrategySpec

    spec = StrategyRunSpec(
        prediction_run_id=spec_data["prediction_run_id"],
        strategy_spec=StrategySpec(**spec_data["strategy_spec"]),
        data_snapshot_id=spec_data["data_snapshot_id"],
    )
    artifact = StrategyRunArtifact(
        spec=spec,
        target_weight_hash=str(payload["target_weight_hash"]),
        outputs={item["path"]: item["sha256"] for item in manifest.outputs},
        metrics=payload.get("metrics", manifest.metrics),
    )
    if artifact.strategy_run_id != strategy_run_id:
        raise RuntimeError("strategy manifest ID does not match its specification")
    if dataframe_hash(targets.frame) != artifact.target_weight_hash:
        raise RuntimeError("strategy target hash does not match its content")
    return StrategyResult(targets=targets, artifact=artifact)


def _pickle_bytes(frame: pd.DataFrame) -> bytes:
    import io

    buffer = io.BytesIO()
    frame.to_pickle(buffer)
    return buffer.getvalue()


__all__ = [
    "StrategyResult",
    "build_strategy_result",
    "generate_target_weight_panel",
    "load_target_weight_panel",
    "load_strategy_result",
    "persist_strategy_result",
]
