"""Tests for the new immutable artifact store lifecycle."""

from __future__ import annotations

import json

import pytest

from trading_system.contracts.artifacts import ArtifactStatus
from trading_system.store import ArtifactStore, ArtifactStoreError


def test_completed_run_is_atomic_and_verifiable(tmp_path) -> None:
    store = ArtifactStore(tmp_path / "artifacts")
    manifest = store.create_run("model_train", {"model": "lgbm", "seed": 17})
    store.write_json(manifest.run_id, "config.json", {"seed": 17})
    store.write_bytes(manifest.run_id, "model.bin", b"model")

    completed = store.finalize(manifest.run_id, metrics={"rank_ic": 0.03})

    assert completed.status == ArtifactStatus.COMPLETED
    assert store.verify(manifest.run_id)
    assert (tmp_path / "artifacts" / "runs" / manifest.run_id / "manifest.json").is_file()
    assert not (tmp_path / "artifacts" / ".staging" / manifest.run_id).exists()
    assert store.catalog.get(manifest.run_id)["status"] == "completed"


def test_failed_run_is_preserved_but_cannot_be_promoted(tmp_path) -> None:
    store = ArtifactStore(tmp_path / "artifacts")
    manifest = store.create_run("factor_eval", {"library": "demo"})
    failed = store.fail(manifest.run_id, "synthetic failure")

    assert failed.status == ArtifactStatus.FAILED
    assert store.load_manifest(manifest.run_id).error == "synthetic failure"
    assert store.catalog.get(manifest.run_id)["status"] == "failed"
    with pytest.raises(ArtifactStoreError):
        store.promote_alias("production_default", manifest.run_id, "should fail")


def test_alias_requires_verified_completed_run(tmp_path) -> None:
    store = ArtifactStore(tmp_path / "artifacts")
    manifest = store.create_run("backtest", {"strategy": "demo"})
    store.write_json(manifest.run_id, "metrics.json", {"sharpe": 1.0})
    store.finalize(manifest.run_id)

    alias_path = store.promote_alias("research_candidate", manifest.run_id, "unit test")

    assert alias_path.is_file()
    assert store.resolve_alias("research_candidate") == manifest.run_id
    payload = json.loads(alias_path.read_text(encoding="utf-8"))
    assert payload["reason"] == "unit test"


def test_formal_reference_resolves_alias_but_rejects_latest(tmp_path) -> None:
    store = ArtifactStore(tmp_path / "artifacts")
    manifest = store.create_run("model", {"name": "demo"})
    store.write_json(manifest.run_id, "model.json", {"ok": True})
    store.finalize(manifest.run_id)
    store.promote_alias("research_default", manifest.run_id, "unit test")

    assert store.resolve_reference("research_default", expected_run_type="model") == manifest.run_id
    with pytest.raises(ValueError, match="concrete run ID"):
        store.resolve_reference("latest")
    with pytest.raises(ArtifactStoreError, match="expected backtest"):
        store.resolve_reference("research_default", expected_run_type="backtest")


def test_store_rejects_path_escape_and_mutation_after_finalize(tmp_path) -> None:
    store = ArtifactStore(tmp_path / "artifacts")
    manifest = store.create_run("demo", {"v": 1})
    with pytest.raises(ArtifactStoreError):
        store.write_json(manifest.run_id, "../escape.json", {"bad": True})

    store.write_json(manifest.run_id, "payload.json", {"ok": True})
    store.finalize(manifest.run_id)
    with pytest.raises(ArtifactStoreError):
        store.write_json(manifest.run_id, "late.json", {"bad": True})
