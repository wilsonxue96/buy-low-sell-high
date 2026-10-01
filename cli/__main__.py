"""Single artifact-aware CLI entry point.

The legacy domain CLIs remain available during migration, while this module
owns lifecycle, verification, comparison and replay of new artifacts.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from trading_system.backtest.runner import replay_backtest_result
from trading_system.backtest.runner import run_backtest_artifact
from trading_system.contracts import BacktestRunSpec, BacktestSpec, StrategyRunSpec, StrategySpec
from trading_system.experiments.compare import validate_comparable_runs
from trading_system.models.prediction import load_prediction_result
from trading_system.store.artifact_store import ArtifactStore
from trading_system.store.legacy import scan_legacy_stores, write_legacy_catalog
from trading_system.strategies import (
    build_strategy_result,
    create_strategy,
    load_strategy_result,
    persist_strategy_result,
)


def _store(args: argparse.Namespace) -> ArtifactStore:
    return ArtifactStore(Path(args.store))


def _run_list(args: argparse.Namespace) -> int:
    store = _store(args)
    rows = store.catalog.list(status=args.status, run_type=args.run_type)
    for row in rows:
        print(json.dumps(row, ensure_ascii=False, default=str))
    return 0


def _run_show(args: argparse.Namespace) -> int:
    store = _store(args)
    run_id = store.resolve_reference(args.run_id)
    manifest = store.load_manifest(run_id)
    print(json.dumps(manifest.to_dict(), ensure_ascii=False, indent=2, default=str))
    return 0


def _run_status(args: argparse.Namespace) -> int:
    store = _store(args)
    run_id = store.resolve_reference(args.run_id)
    manifest = store.load_manifest(run_id)
    print(manifest.status.value)
    return 0


def _run_cancel(args: argparse.Namespace) -> int:
    store = _store(args)
    run_id = store.resolve_reference(args.run_id)
    manifest = store.cancel(run_id, args.reason)
    print(manifest.run_id)
    return 0


def _run_logs(args: argparse.Namespace) -> int:
    store = _store(args)
    print(store.read_logs(store.resolve_reference(args.run_id)))
    return 0


def _run_recover(args: argparse.Namespace) -> int:
    recovered = _store(args).recover(stale_seconds=args.stale_seconds)
    for manifest in recovered:
        print(manifest.run_id)
    return 0


def _run_replay(args: argparse.Namespace) -> int:
    store = _store(args)
    run_id = store.resolve_reference(args.run_id, expected_run_type="backtest", require_completed=True)
    manifest = store.load_manifest(run_id)
    if manifest.run_type != "backtest":
        raise RuntimeError("real replay is currently implemented for backtest artifacts")
    result = replay_backtest_result(store, run_id)
    print(json.dumps(result.artifact.performance, ensure_ascii=False, indent=2, default=str))
    return 0


def _artifact_verify(args: argparse.Namespace) -> int:
    store = _store(args)
    run_id = store.resolve_reference(args.run_id)
    ok = store.verify(run_id)
    print("verified" if ok else "invalid")
    return 0 if ok else 2


def _artifact_promote(args: argparse.Namespace) -> int:
    store = _store(args)
    run_id = store.resolve_reference(args.run_id, require_completed=True)
    reason = Path(args.reason_file).read_text(encoding="utf-8")
    path = store.promote_alias(args.alias, run_id, reason)
    print(str(path))
    return 0


def _artifact_resolve(args: argparse.Namespace) -> int:
    store = _store(args)
    run_id = store.resolve_reference(args.reference, expected_run_type=args.run_type)
    print(run_id)
    return 0


def _compare(args: argparse.Namespace) -> int:
    store = _store(args)
    resolved_ids = [store.resolve_reference(run_id, require_completed=True) for run_id in args.run_ids]
    manifests = [store.load_manifest(run_id) for run_id in resolved_ids]
    if any(item.status.value != "completed" or not store.verify(item.run_id) for item in manifests):
        raise RuntimeError("compare only accepts verified completed runs")
    try:
        validate_comparable_runs(manifests, allow_incompatible=args.allow_incompatible)
    except ValueError as exc:
        raise RuntimeError(str(exc)) from exc
    print(json.dumps([
        {
            "run_id": item.run_id,
            "run_type": item.run_type,
            "config_hash": item.config_hash,
            "metrics": item.metrics,
        }
        for item in manifests
    ], ensure_ascii=False, indent=2, default=str))
    return 0


def _legacy_scan(args: argparse.Namespace) -> int:
    entries = scan_legacy_stores(args.root)
    output = write_legacy_catalog(args.store, entries)
    print(json.dumps({"entries": len(entries), "catalog": str(output)}, ensure_ascii=False))
    return 0


def _json_parameters(raw: str) -> dict[str, object]:
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"strategy parameters must be valid JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError("strategy parameters must be a JSON object")
    return value


def _pipeline_strategy(args: argparse.Namespace) -> int:
    """Materialize target weights from one verified prediction artifact."""
    store = _store(args)
    prediction_id = store.resolve_reference(
        args.prediction_run_id,
        expected_run_type="prediction",
        require_completed=True,
    )
    prediction = load_prediction_result(store, prediction_id)
    strategy_spec = StrategyRunSpec(
        prediction_run_id=prediction_id,
        strategy_spec=StrategySpec(
            strategy_type=args.strategy,
            parameters=_json_parameters(args.parameters),
        ),
        data_snapshot_id=prediction.artifact.spec.data_snapshot_id,
    )
    strategy = create_strategy(strategy_spec.strategy_spec)
    result = build_strategy_result(strategy, prediction.panel, strategy_spec)
    artifact = persist_strategy_result(result, store)
    print(artifact.strategy_run_id)
    return 0


def _load_prices(path: str) -> pd.DataFrame:
    price_path = Path(path)
    if not price_path.is_file():
        raise FileNotFoundError(f"price panel not found: {price_path}")
    if price_path.suffix.lower() in {".pkl", ".pickle"}:
        frame = pd.read_pickle(price_path)
    else:
        frame = pd.read_csv(price_path)
        candidates = (("datetime", "instrument"), ("date", "symbol"))
        for date_name, instrument_name in candidates:
            if date_name in frame.columns and instrument_name in frame.columns:
                frame = frame.set_index([date_name, instrument_name])
                break
    if not isinstance(frame.index, pd.MultiIndex) or frame.index.nlevels != 2:
        raise ValueError("prices must be a two-level panel (pickle preferred)")
    return frame


def _pipeline_backtest(args: argparse.Namespace) -> int:
    """Execute a target-weight artifact against an explicit price panel."""
    store = _store(args)
    strategy_id = store.resolve_reference(
        args.strategy_run_id,
        expected_run_type="strategy",
        require_completed=True,
    )
    strategy_result = load_strategy_result(store, strategy_id)
    prices = _load_prices(args.prices)
    dates = pd.to_datetime(prices.index.get_level_values(0))
    start = args.start or str(dates.min().date())
    end = args.end or str(dates.max().date())
    spec = BacktestRunSpec(
        strategy_run_id=strategy_id,
        data_snapshot_id=strategy_result.artifact.spec.data_snapshot_id,
        backtest_spec=BacktestSpec(
            start=start,
            end=end,
            initial_capital=args.initial_capital,
        ),
    )
    result = run_backtest_artifact(
        strategy_result.targets,
        prices,
        spec,
        store=store,
    )
    print(result.artifact.backtest_run_id)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Artifact-aware research pipeline CLI")
    parser.add_argument("--store", default="./artifact_store", help="new artifact store root")
    commands = parser.add_subparsers(dest="command", required=True)

    run = commands.add_parser("run", help="run lifecycle operations")
    run_commands = run.add_subparsers(dest="run_command", required=True)
    listing = run_commands.add_parser("list")
    listing.add_argument("--status")
    listing.add_argument("--run-type")
    listing.set_defaults(func=_run_list)
    for name, func in (("show", _run_show), ("status", _run_status)):
        command = run_commands.add_parser(name)
        command.add_argument("run_id")
        command.set_defaults(func=func)
    cancel = run_commands.add_parser("cancel")
    cancel.add_argument("run_id")
    cancel.add_argument("--reason", default="cancelled by operator")
    cancel.set_defaults(func=_run_cancel)
    logs = run_commands.add_parser("logs")
    logs.add_argument("run_id")
    logs.set_defaults(func=_run_logs)
    recover = run_commands.add_parser("recover")
    recover.add_argument("--stale-seconds", type=int, default=3600)
    recover.set_defaults(func=_run_recover)
    replay = run_commands.add_parser("replay")
    replay.add_argument("run_id")
    replay.set_defaults(func=_run_replay)

    artifact = commands.add_parser("artifact", help="artifact integrity operations")
    artifact_commands = artifact.add_subparsers(dest="artifact_command", required=True)
    verify = artifact_commands.add_parser("verify")
    verify.add_argument("run_id")
    verify.set_defaults(func=_artifact_verify)
    resolve = artifact_commands.add_parser("resolve")
    resolve.add_argument("reference", help="concrete run ID or explicit alias")
    resolve.add_argument("--run-type")
    resolve.set_defaults(func=_artifact_resolve)
    promote = artifact_commands.add_parser("promote")
    promote.add_argument("alias")
    promote.add_argument("run_id")
    promote.add_argument("--reason-file", required=True)
    promote.set_defaults(func=_artifact_promote)

    for name in ("compare",):
        compare = commands.add_parser(name, help="compare completed artifacts")
        compare.add_argument("run_ids", nargs="+")
        compare.add_argument("--allow-incompatible", action="store_true")
        compare.set_defaults(func=_compare)

    # Domain-scoped compare aliases keep the CLI compatible with the planned
    # vocabulary while sharing one compatibility validator and report format.
    for domain in ("library", "model", "strategy", "backtest"):
        domain_parser = commands.add_parser(domain, help=f"{domain} artifact operations")
        domain_commands = domain_parser.add_subparsers(dest="domain_command", required=True)
        domain_compare = domain_commands.add_parser("compare")
        domain_compare.add_argument("run_ids", nargs="+")
        domain_compare.add_argument("--allow-incompatible", action="store_true")
        domain_compare.set_defaults(func=_compare)

    pipeline = commands.add_parser(
        "pipeline",
        help="formal artifact pipeline stages (all references resolve to fixed IDs)",
    )
    pipeline_commands = pipeline.add_subparsers(dest="pipeline_command", required=True)
    strategy_stage = pipeline_commands.add_parser(
        "strategy",
        help="PredictionArtifact → StrategyRunArtifact",
    )
    strategy_stage.add_argument("--prediction-run-id", required=True)
    strategy_stage.add_argument("--strategy", default="weekly_top5")
    strategy_stage.add_argument("--parameters", default="{}", help="JSON strategy parameters")
    strategy_stage.set_defaults(func=_pipeline_strategy)
    backtest_stage = pipeline_commands.add_parser(
        "backtest",
        help="StrategyRunArtifact → BacktestRunArtifact",
    )
    backtest_stage.add_argument("--strategy-run-id", required=True)
    backtest_stage.add_argument("--prices", required=True, help="price panel pickle or CSV")
    backtest_stage.add_argument("--start")
    backtest_stage.add_argument("--end")
    backtest_stage.add_argument("--initial-capital", type=float, default=10_000_000)
    backtest_stage.set_defaults(func=_pipeline_backtest)
    replay_stage = pipeline_commands.add_parser(
        "replay",
        help="replay one completed BacktestRunArtifact",
    )
    replay_stage.add_argument("--backtest-run-id", required=True, dest="run_id")
    replay_stage.set_defaults(func=_run_replay)

    legacy = commands.add_parser("legacy", help="read-only legacy store inventory")
    legacy_commands = legacy.add_subparsers(dest="legacy_command", required=True)
    scan = legacy_commands.add_parser("scan")
    scan.add_argument("--root", default=".")
    scan.set_defaults(func=_legacy_scan)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
