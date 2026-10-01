"""Deterministic identifiers and content hashes for experiment contracts."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
from datetime import date, datetime
from enum import Enum
from pathlib import Path
from typing import Any, Mapping
from uuid import uuid4


def _canonical_value(value: Any) -> Any:
    """Convert supported values into deterministic JSON-compatible values."""
    if dataclasses.is_dataclass(value):
        return _canonical_value(dataclasses.asdict(value))
    if isinstance(value, Enum):
        return _canonical_value(value.value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Path):
        return value.as_posix()
    if isinstance(value, Mapping):
        return {
            str(key): _canonical_value(item)
            for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))
        }
    if isinstance(value, (list, tuple)):
        return [_canonical_value(item) for item in value]
    if isinstance(value, set):
        return sorted(_canonical_value(item) for item in value)
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise TypeError(f"Unsupported value for canonical JSON: {type(value)!r}")


def canonical_json(value: Any) -> str:
    """Serialize a value with stable key ordering and separators."""
    return json.dumps(
        _canonical_value(value),
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def sha256_bytes(payload: bytes) -> str:
    """Return the SHA-256 hex digest for bytes."""
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: str | Path, chunk_size: int = 1024 * 1024) -> str:
    """Hash a file without loading the whole file into memory."""
    file_path = Path(path)
    digest = hashlib.sha256()
    with file_path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def spec_hash(value: Any) -> str:
    """Hash a dataclass or mapping representing a deterministic specification."""
    return sha256_bytes(canonical_json(value).encode("utf-8"))


def stable_id(prefix: str, value: Any, length: int = 16) -> str:
    """Create a readable deterministic ID such as ``library_abc123``."""
    if not prefix or not prefix.replace("_", "").isalnum():
        raise ValueError("prefix must contain only letters, digits and underscores")
    if length < 8:
        raise ValueError("length must be at least 8")
    return f"{prefix}_{spec_hash(value)[:length]}"


def new_run_id(prefix: str = "run") -> str:
    """Create a unique attempt ID for a non-deterministic execution."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{prefix}_{timestamp}_{uuid4().hex[:10]}"


def current_process_id() -> int:
    """Return the current process ID for run manifests."""
    return os.getpid()


__all__ = [
    "canonical_json",
    "current_process_id",
    "new_run_id",
    "sha256_bytes",
    "sha256_file",
    "spec_hash",
    "stable_id",
]
