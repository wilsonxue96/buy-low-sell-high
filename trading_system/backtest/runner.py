"""Artifact-producing backtest application service."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import pandas as pd

from ..contracts.artifacts import BacktestRunArtifact, BacktestRunSpec
from ..contracts.hashes import dataframe_hash
from ..contracts.panel import TargetWeightPanel, TradabilityPanel, normalize_panel
from ..store.artifact_store import ArtifactStore
from .engine import BacktestEngine, BacktestConfig
from .tradability import build_tradability_panel


@dataclass(frozen=True)
class BacktestResult:
    artifact: BacktestRunArtifact
    results: dict[str, pd.DataFrame]


def run_backtest_artifact(
    targets: TargetWeightPanel,
    prices: pd.DataFrame,
    spec: BacktestRunSpec,
    *,
    config: BacktestConfig | None = None,
    tradability: TradabilityPanel | None = None,
    store: ArtifactStore | None = None,
) -> BacktestResult:
    """Execute a target-weight panel and optionally publish its artifact."""
    target_panel = targets if isinstance(targets, TargetWeightPanel) else TargetWeightPanel(targets)
    price_frame = normalize_panel(prices)
    tradability_panel = tradability or build_tradability_panel(price_frame)
    engine_config = config or _config_from_spec(spec)
    engine = BacktestEngine(engine_config)
    signal_dict: dict[str, pd.Series] = {}
    for date, group in target_panel.frame.groupby(level="datetime", sort=True):
        weights = group["target_weight"].droplevel("datetime")
        signal_dict[str(pd.Timestamp(date))] = weights
    results = engine.run(signal_dict, price_frame, tradability=tradability_panel)
    results["target_weights"] = target_panel.frame.copy()
    results["prices"] = price_frame.copy()
    results["tradability"] = tradability_panel.frame.copy()
    performance = engine.get_performance()
    artifact = BacktestRunArtifact(
        spec=spec,
        target_weight_hash=dataframe_hash(target_panel.frame),
        performance=performance,
        outputs={},
    )
    if store is not None:
        artifact = persist_backtest_result(
            BacktestResult(artifact=artifact, results=results),
            store,
        ).artifact
    return BacktestResult(artifact=artifact, results=results)


def persist_backtest_result(result: BacktestResult, store: ArtifactStore) -> BacktestResult:
    """Persist all backtest tables and the final performance manifest."""
    artifact = result.artifact
    run_id = artifact.backtest_run_id
    try:
        existing = store.load_manifest(run_id)
        if existing.status.value == "completed" and store.verify(run_id):
            return result
    except FileNotFoundError:
        pass
    store.create_run(
        "backtest",
        asdict(artifact.spec),
        parent_artifact_ids=(artifact.spec.strategy_run_id,),
        run_id=run_id,
    )
    try:
        store.write_json(run_id, "backtest_manifest.json", asdict(artifact))
        for name, frame in result.results.items():
            store.write_bytes(run_id, f"{name}.pkl", _pickle_bytes(frame))
        manifest = store.finalize(run_id, metrics=artifact.performance)
        outputs = {item["path"]: item["sha256"] for item in manifest.outputs}
        completed = BacktestRunArtifact(
            spec=artifact.spec,
            target_weight_hash=artifact.target_weight_hash,
            performance=artifact.performance,
            outputs=outputs,
        )
        return BacktestResult(artifact=completed, results=result.results)
    except Exception as exc:
        store.fail(run_id, str(exc))
        raise


def load_backtest_result(store: ArtifactStore, backtest_run_id: str) -> BacktestResult:
    manifest = store.load_manifest(backtest_run_id)
    if manifest.status.value != "completed" or not store.verify(backtest_run_id):
        raise RuntimeError(f"backtest run is not verified: {backtest_run_id}")
    run_dir = store.runs_root / backtest_run_id
    results = {
        path.stem: pd.read_pickle(path)
        for path in run_dir.glob("*.pkl")
    }
    import json
    from ..contracts.artifacts import BacktestSpec, ExecutionSpec

    payload = json.loads((run_dir / "backtest_manifest.json").read_text(encoding="utf-8"))
    spec_data = payload["spec"]
    backtest_data = dict(spec_data["backtest_spec"])
    backtest_data["execution"] = ExecutionSpec(**backtest_data["execution"])
    spec = BacktestRunSpec(
        strategy_run_id=spec_data["strategy_run_id"],
        data_snapshot_id=spec_data["data_snapshot_id"],
        backtest_spec=BacktestSpec(**backtest_data),
    )
    artifact = BacktestRunArtifact(
        spec=spec,
        target_weight_hash=str(payload.get("target_weight_hash", "unknown")),
        performance=manifest.metrics,
        outputs={item["path"]: item["sha256"] for item in manifest.outputs},
    )
    return BacktestResult(artifact=artifact, results=results)


def replay_backtest_result(store: ArtifactStore, backtest_run_id: str) -> BacktestResult:
    """Re-execute a completed backtest from its stored inputs and spec."""
    original = load_backtest_result(store, backtest_run_id)
    targets = TargetWeightPanel(original.results.pop("target_weights"))
    prices = original.results.pop("prices")
    stored_tradability = original.results.pop("tradability", None)
    tradability = (
        TradabilityPanel(stored_tradability)
        if stored_tradability is not None
        else build_tradability_panel(prices)
    )
    replayed = run_backtest_artifact(
        targets,
        prices,
        original.artifact.spec,
        tradability=tradability,
    )
    original_equity = original.results.get("equity_curve", pd.DataFrame())
    replay_equity = replayed.results.get("equity_curve", pd.DataFrame())
    if dataframe_hash(original_equity) != dataframe_hash(replay_equity):
        raise RuntimeError(f"backtest replay mismatch: {backtest_run_id}")
    return replayed


def _config_from_spec(spec: BacktestRunSpec) -> BacktestConfig:
    execution = spec.backtest_spec.execution
    return BacktestConfig(
        initial_capital=spec.backtest_spec.initial_capital,
        enable_t1=execution.enable_t1,
        execution_delay_days=execution.execution_delay_days,
        execution_price=execution.execution_price.replace("next_", ""),
        min_trade_value=0.0,
        lot_size=execution.lot_size,
        missing_price_policy=execution.missing_price_policy,
        max_participation_rate=execution.max_participation_rate,
    )


def _pickle_bytes(frame: pd.DataFrame) -> bytes:
    import io

    buffer = io.BytesIO()
    frame.to_pickle(buffer)
    return buffer.getvalue()


__all__ = [
    "BacktestResult",
    "load_backtest_result",
    "persist_backtest_result",
    "replay_backtest_result",
    "run_backtest_artifact",
]
