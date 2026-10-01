"""Small application runner for atomic experiment lifecycle management."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Mapping

from ..store.artifact_store import ArtifactStore


@dataclass(frozen=True)
class ExperimentExecution:
    """Outputs returned by an experiment callback."""

    files: Mapping[str, bytes | str | Mapping[str, Any]] = field(default_factory=dict)
    metrics: Mapping[str, Any] = field(default_factory=dict)


class ExperimentRunner:
    """Execute one callback under the common running/completed/failed contract."""

    def __init__(self, store: ArtifactStore) -> None:
        self.store = store

    def run(
        self,
        run_type: str,
        spec: Any,
        callback: Callable[[ArtifactStore, str], ExperimentExecution],
        *,
        parent_artifact_ids: tuple[str, ...] = (),
        run_id: str | None = None,
    ) -> str:
        manifest = self.store.create_run(
            run_type,
            spec,
            parent_artifact_ids=parent_artifact_ids,
            run_id=run_id,
        )
        try:
            execution = callback(self.store, manifest.run_id)
            for path, value in execution.files.items():
                if isinstance(value, bytes):
                    self.store.write_bytes(manifest.run_id, path, value)
                elif isinstance(value, str):
                    self.store.write_bytes(manifest.run_id, path, value.encode("utf-8"))
                else:
                    self.store.write_json(manifest.run_id, path, value)
            self.store.heartbeat(manifest.run_id)
            self.store.finalize(manifest.run_id, metrics=execution.metrics)
            return manifest.run_id
        except Exception as exc:
            self.store.fail(manifest.run_id, str(exc))
            raise


__all__ = ["ExperimentExecution", "ExperimentRunner"]
