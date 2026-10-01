"""Filesystem artifact store with atomic publication and run lifecycle.

The store is intentionally independent from the legacy factor/model stores.
During migration callers should write new artifacts here and keep legacy
``latest`` directories read-only.
"""

from __future__ import annotations

import json
import os
import socket
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Mapping

from ..common import PROJECT_ROOT
from ..contracts.artifacts import ArtifactStatus, RunManifest
from ..contracts.ids import canonical_json, sha256_file, spec_hash
from .catalog import ArtifactCatalog


class ArtifactStoreError(RuntimeError):
    """Raised when an artifact lifecycle operation is invalid."""


class ArtifactStore:
    """Store immutable run directories and explicit aliases."""

    def __init__(self, root: str | Path | None = None) -> None:
        self.root = Path(root) if root is not None else PROJECT_ROOT / "artifact_store"
        self.staging_root = self.root / ".staging"
        self.runs_root = self.root / "runs"
        self.alias_root = self.root / "aliases"
        self.catalog = ArtifactCatalog(self.root / "catalog.sqlite")

    def create_run(
        self,
        run_type: str,
        spec: Any,
        *,
        parent_artifact_ids: Iterable[str] = (),
        run_id: str | None = None,
        pid: int | None = None,
        git_commit: str = "unknown",
        git_dirty: bool = True,
    ) -> RunManifest:
        """Create a staging run and persist its initial manifest."""
        if not run_type or "/" in run_type or "\\" in run_type:
            raise ValueError("run_type must be a non-empty path-safe value")
        manifest = RunManifest.new(
            run_type,
            spec_hash(spec),
            parent_artifact_ids=tuple(parent_artifact_ids),
            run_id=run_id,
            pid=pid,
            git_commit=git_commit,
            git_dirty=git_dirty,
        )
        staging_dir = self._staging_dir(manifest.run_id)
        if staging_dir.exists() or self._run_dir(manifest.run_id).exists():
            raise ArtifactStoreError(f"run already exists: {manifest.run_id}")
        staging_dir.mkdir(parents=True, exist_ok=False)
        self._write_manifest(staging_dir, manifest)
        self.catalog.upsert(manifest, staging_dir / "manifest.json")
        return manifest

    def write_json(self, run_id: str, relative_path: str, value: Any) -> Path:
        """Write JSON into a running staging directory."""
        path = self._write_path(run_id, relative_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(canonical_json(value) + "\n", encoding="utf-8")
        return path

    def write_bytes(self, run_id: str, relative_path: str, payload: bytes) -> Path:
        """Write bytes into a running staging directory."""
        path = self._write_path(run_id, relative_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        return path

    def heartbeat(self, run_id: str) -> RunManifest:
        """Update the heartbeat of a running job."""
        directory, manifest = self._load_for_update(run_id)
        self._require_status(manifest, ArtifactStatus.RUNNING)
        manifest.heartbeat_at = datetime.now().isoformat(timespec="seconds")
        self._write_manifest(directory, manifest)
        self.catalog.upsert(manifest, directory / "manifest.json")
        return manifest

    def finalize(
        self,
        run_id: str,
        *,
        metrics: Mapping[str, Any] | None = None,
    ) -> RunManifest:
        """Verify and atomically publish a successful staging run."""
        staging_dir, manifest = self._load_for_update(run_id)
        self._require_status(manifest, ArtifactStatus.RUNNING)
        outputs = self._collect_outputs(staging_dir)
        manifest.outputs = tuple(outputs)
        manifest.metrics = dict(metrics or {})
        manifest.status = ArtifactStatus.COMPLETED
        manifest.completed_at = datetime.now().isoformat(timespec="seconds")
        manifest.heartbeat_at = manifest.completed_at
        manifest.manifest_hash = self._manifest_hash(manifest)
        self._write_manifest(staging_dir, manifest)
        final_dir = self._run_dir(run_id)
        final_dir.parent.mkdir(parents=True, exist_ok=True)
        if final_dir.exists():
            raise ArtifactStoreError(f"published run already exists: {run_id}")
        staging_dir.rename(final_dir)
        self.catalog.upsert(manifest, final_dir / "manifest.json")
        return manifest

    def fail(self, run_id: str, error: str) -> RunManifest:
        """Persist a failed run without publishing it as completed."""
        if not error:
            raise ValueError("error cannot be empty")
        directory, manifest = self._load_for_update(run_id)
        self._require_status(manifest, ArtifactStatus.RUNNING)
        manifest.status = ArtifactStatus.FAILED
        manifest.error = error
        manifest.completed_at = datetime.now().isoformat(timespec="seconds")
        manifest.heartbeat_at = manifest.completed_at
        self._write_manifest(directory, manifest)
        final_dir = self._run_dir(run_id)
        final_dir.parent.mkdir(parents=True, exist_ok=True)
        directory.rename(final_dir)
        self.catalog.upsert(manifest, final_dir / "manifest.json")
        return manifest

    def cancel(self, run_id: str, reason: str = "cancelled by operator") -> RunManifest:
        """Mark and publish a cancelled run."""
        directory, manifest = self._load_for_update(run_id)
        self._require_status(manifest, ArtifactStatus.RUNNING)
        manifest.status = ArtifactStatus.CANCELLED
        manifest.error = reason
        manifest.completed_at = datetime.now().isoformat(timespec="seconds")
        manifest.heartbeat_at = manifest.completed_at
        self._write_manifest(directory, manifest)
        final_dir = self._run_dir(run_id)
        final_dir.parent.mkdir(parents=True, exist_ok=True)
        directory.rename(final_dir)
        self.catalog.upsert(manifest, final_dir / "manifest.json")
        return manifest

    def load_manifest(self, run_id: str) -> RunManifest:
        """Load a manifest from staging or published runs."""
        directory = self._staging_dir(run_id)
        if not directory.exists():
            directory = self._run_dir(run_id)
        if not directory.exists():
            raise FileNotFoundError(f"run not found: {run_id}")
        return self._read_manifest(directory)

    def verify(self, run_id: str) -> bool:
        """Verify all output hashes recorded by a completed run."""
        directory = self._run_dir(run_id)
        manifest = self.load_manifest(run_id)
        if manifest.status != ArtifactStatus.COMPLETED:
            return False
        if manifest.manifest_hash is not None and self._manifest_hash(manifest) != manifest.manifest_hash:
            return False
        for output in manifest.outputs:
            path = directory / output["path"]
            if not path.is_file() or sha256_file(path) != output["sha256"]:
                return False
        return True

    def list_runs(
        self,
        *,
        status: ArtifactStatus | str | None = None,
        run_type: str | None = None,
    ) -> list[RunManifest]:
        """List staging and published runs in newest-first order."""
        manifests: list[RunManifest] = []
        directories: set[Path] = set()
        if self.staging_root.exists():
            directories.update(path for path in self.staging_root.iterdir() if path.is_dir())
        if self.runs_root.exists():
            directories.update(path for path in self.runs_root.iterdir() if path.is_dir())
        for directory in directories:
            manifest_path = directory / "manifest.json"
            if not manifest_path.exists():
                continue
            manifest = self._read_manifest(directory)
            requested_status = status.value if isinstance(status, ArtifactStatus) else str(status)
            if status is not None and manifest.status.value != requested_status:
                continue
            if run_type is not None and manifest.run_type != run_type:
                continue
            manifests.append(manifest)
        return sorted(manifests, key=lambda item: item.created_at, reverse=True)

    def recover(self, *, stale_seconds: int = 3600) -> list[RunManifest]:
        """Mark stale local running stages as failed without killing processes.

        Recovery only acts on runs whose recorded host is this host, whose PID
        is no longer alive, and whose heartbeat exceeds ``stale_seconds``.
        This deliberately never sends a signal to another process.
        """
        if stale_seconds < 0:
            raise ValueError("stale_seconds cannot be negative")
        now = datetime.now()
        recovered: list[RunManifest] = []
        for manifest in self.list_runs(status=ArtifactStatus.RUNNING):
            if manifest.host != socket.gethostname():
                continue
            heartbeat = manifest.heartbeat_at or manifest.started_at or manifest.created_at
            try:
                age = (now - datetime.fromisoformat(heartbeat)).total_seconds()
            except ValueError:
                age = float("inf")
            if age < stale_seconds or _pid_is_alive(manifest.pid):
                continue
            recovered.append(self.fail(manifest.run_id, "orphaned run recovered after heartbeat timeout"))
        return recovered

    def read_logs(self, run_id: str) -> str:
        """Read text logs written inside a run directory, if present."""
        manifest = self.load_manifest(run_id)
        directory = self._staging_dir(run_id) if manifest.status == ArtifactStatus.RUNNING else self._run_dir(run_id)
        chunks: list[str] = []
        for path in sorted(directory.rglob("*.log")):
            chunks.append(f"[{path.relative_to(directory)}]\n{path.read_text(encoding='utf-8')}")
        return "\n".join(chunks)

    def promote_alias(self, alias: str, run_id: str, reason: str) -> Path:
        """Point an explicit alias at a verified completed run."""
        if not alias or "/" in alias or "\\" in alias:
            raise ValueError("alias must be a non-empty path-safe value")
        if not reason.strip():
            raise ValueError("promotion reason cannot be empty")
        manifest = self.load_manifest(run_id)
        if manifest.status != ArtifactStatus.COMPLETED or not self.verify(run_id):
            raise ArtifactStoreError("only verified completed runs can be promoted")
        self.alias_root.mkdir(parents=True, exist_ok=True)
        path = self.alias_root / f"{alias}.json"
        payload = {
            "alias": alias,
            "run_id": run_id,
            "run_type": manifest.run_type,
            "promoted_at": datetime.now().isoformat(timespec="seconds"),
            "reason": reason,
        }
        self._atomic_write(path, canonical_json(payload) + "\n")
        return path

    def resolve_alias(self, alias: str) -> str:
        """Resolve an explicit alias to a run ID."""
        path = self.alias_root / f"{alias}.json"
        if not path.is_file():
            raise FileNotFoundError(f"alias not found: {alias}")
        payload = json.loads(path.read_text(encoding="utf-8"))
        run_id = payload.get("run_id")
        if not isinstance(run_id, str) or not run_id:
            raise ArtifactStoreError(f"invalid alias payload: {path}")
        return run_id

    def resolve_reference(
        self,
        reference: str,
        *,
        expected_run_type: str | None = None,
        require_completed: bool = False,
    ) -> str:
        """Resolve a run ID or explicit alias once at a CLI/application boundary.

        ``latest`` is intentionally rejected here.  Legacy stores may still
        expose a latest directory, but formal artifact workflows must record
        the concrete ID selected at startup so replay remains deterministic.
        """
        if not reference or reference == "latest":
            raise ValueError("formal artifact workflows require a concrete run ID or named alias, not latest")
        try:
            manifest = self.load_manifest(reference)
            run_id = reference
        except FileNotFoundError:
            run_id = self.resolve_alias(reference)
            manifest = self.load_manifest(run_id)
        if expected_run_type is not None and manifest.run_type != expected_run_type:
            raise ArtifactStoreError(
                f"artifact {run_id} has type {manifest.run_type}, expected {expected_run_type}"
            )
        if require_completed and (
            manifest.status != ArtifactStatus.COMPLETED or not self.verify(run_id)
        ):
            raise ArtifactStoreError(f"artifact is not a verified completed run: {run_id}")
        return run_id

    def _staging_dir(self, run_id: str) -> Path:
        return self.staging_root / self._safe_component(run_id)

    def _run_dir(self, run_id: str) -> Path:
        return self.runs_root / self._safe_component(run_id)

    def _write_path(self, run_id: str, relative_path: str) -> Path:
        directory = self._staging_dir(run_id)
        if not directory.is_dir():
            raise ArtifactStoreError(f"run is not writable or does not exist: {run_id}")
        path = (directory / relative_path).resolve()
        if directory.resolve() not in path.parents:
            raise ArtifactStoreError("artifact path escapes run directory")
        if path.name == "manifest.json":
            raise ArtifactStoreError("manifest.json is managed by ArtifactStore")
        return path

    def _load_for_update(self, run_id: str) -> tuple[Path, RunManifest]:
        directory = self._staging_dir(run_id)
        if not directory.is_dir():
            raise ArtifactStoreError(f"staging run not found: {run_id}")
        return directory, self._read_manifest(directory)

    @staticmethod
    def _require_status(manifest: RunManifest, expected: ArtifactStatus) -> None:
        if manifest.status != expected:
            raise ArtifactStoreError(
                f"run {manifest.run_id} has status {manifest.status.value}, expected {expected.value}"
            )

    @staticmethod
    def _safe_component(value: str) -> str:
        if not value or value in {".", ".."} or "/" in value or "\\" in value:
            raise ValueError("run ID contains an unsafe path component")
        return value

    @staticmethod
    def _write_manifest(directory: Path, manifest: RunManifest) -> None:
        ArtifactStore._atomic_write(
            directory / "manifest.json",
            canonical_json(manifest.to_dict()) + "\n",
        )

    @staticmethod
    def _read_manifest(directory: Path) -> RunManifest:
        path = directory / "manifest.json"
        if not path.is_file():
            raise ArtifactStoreError(f"manifest missing: {path}")
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["status"] = ArtifactStatus(payload["status"])
        payload["parent_artifact_ids"] = tuple(payload.get("parent_artifact_ids", ()))
        payload["outputs"] = tuple(payload.get("outputs", ()))
        return RunManifest(**payload)

    @staticmethod
    def _manifest_hash(manifest: RunManifest) -> str:
        payload = manifest.to_dict()
        payload.pop("manifest_hash", None)
        return spec_hash(payload)

    @staticmethod
    def _collect_outputs(directory: Path) -> list[dict[str, str]]:
        outputs: list[dict[str, str]] = []
        for path in sorted(directory.rglob("*")):
            if not path.is_file() or path.name == "manifest.json":
                continue
            outputs.append({
                "path": path.relative_to(directory).as_posix(),
                "sha256": sha256_file(path),
            })
        return outputs

    @staticmethod
    def _atomic_write(path: Path, content: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
        temporary.write_text(content, encoding="utf-8")
        os.replace(temporary, path)


__all__ = ["ArtifactStore", "ArtifactStoreError"]


def _pid_is_alive(pid: int | None) -> bool:
    if pid is None or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True
