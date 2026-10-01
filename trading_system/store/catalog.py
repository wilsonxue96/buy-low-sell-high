"""Small SQLite index for querying immutable artifact manifests."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from ..contracts.artifacts import RunManifest


class ArtifactCatalog:
    """Index run metadata without storing large experiment files in SQLite."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def upsert(self, manifest: RunManifest, manifest_path: str | Path) -> None:
        """Insert or update one manifest index row."""
        payload = manifest.to_dict()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO runs (
                    run_id, run_type, status, config_hash, created_at,
                    started_at, completed_at, heartbeat_at, pid, host,
                    git_commit, git_dirty, parent_artifact_ids, metrics,
                    manifest_path
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id) DO UPDATE SET
                    status=excluded.status,
                    completed_at=excluded.completed_at,
                    heartbeat_at=excluded.heartbeat_at,
                    pid=excluded.pid,
                    metrics=excluded.metrics,
                    manifest_path=excluded.manifest_path
                """,
                (
                    manifest.run_id,
                    manifest.run_type,
                    manifest.status.value,
                    manifest.config_hash,
                    manifest.created_at,
                    manifest.started_at,
                    manifest.completed_at,
                    manifest.heartbeat_at,
                    manifest.pid,
                    manifest.host,
                    manifest.git_commit,
                    int(manifest.git_dirty),
                    json.dumps(payload["parent_artifact_ids"], ensure_ascii=False),
                    json.dumps(manifest.metrics, ensure_ascii=False),
                    str(manifest_path),
                ),
            )

    def get(self, run_id: str) -> dict[str, Any] | None:
        """Return one indexed row as a mapping."""
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()
        return dict(row) if row is not None else None

    def list(
        self,
        *,
        status: str | None = None,
        run_type: str | None = None,
        parent_artifact_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Query indexed runs by lifecycle or lineage fields."""
        clauses: list[str] = []
        values: list[str] = []
        if status is not None:
            clauses.append("status = ?")
            values.append(status)
        if run_type is not None:
            clauses.append("run_type = ?")
            values.append(run_type)
        if parent_artifact_id is not None:
            clauses.append("parent_artifact_ids LIKE ?")
            values.append(f"%{parent_artifact_id}%")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        query = f"SELECT * FROM runs {where} ORDER BY created_at DESC"
        with self._connect() as connection:
            rows = connection.execute(query, values).fetchall()
        return [dict(row) for row in rows]

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    run_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    config_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    started_at TEXT,
                    completed_at TEXT,
                    heartbeat_at TEXT,
                    pid INTEGER,
                    host TEXT NOT NULL,
                    git_commit TEXT NOT NULL,
                    git_dirty INTEGER NOT NULL,
                    parent_artifact_ids TEXT NOT NULL,
                    metrics TEXT NOT NULL,
                    manifest_path TEXT NOT NULL
                )
                """
            )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection


__all__ = ["ArtifactCatalog"]
