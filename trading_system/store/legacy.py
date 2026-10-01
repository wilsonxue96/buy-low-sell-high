"""Read-only inventory for legacy factor/model/experiment stores."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class LegacyEntry:
    store: str
    path: str
    run_id: str
    metadata: dict[str, Any]


def scan_legacy_stores(root: str | Path) -> list[LegacyEntry]:
    """Inventory legacy stores without modifying them."""
    root_path = Path(root)
    entries: list[LegacyEntry] = []
    for store_name in ("factor_store", "model_store", "experiment_store"):
        store_path = root_path / store_name
        if not store_path.is_dir():
            continue
        for run_dir in sorted(store_path.glob("run_*")):
            metadata: dict[str, Any] = {}
            for filename in ("metadata.json", "config.json"):
                path = run_dir / filename
                if path.is_file():
                    try:
                        metadata.update(json.loads(path.read_text(encoding="utf-8")))
                    except (OSError, json.JSONDecodeError):
                        metadata["metadata_error"] = filename
            entries.append(LegacyEntry(store_name, str(run_dir), run_dir.name, metadata))
    return entries


def write_legacy_catalog(root: str | Path, entries: list[LegacyEntry]) -> Path:
    """Write a new-store catalog snapshot; never writes to legacy paths."""
    output = Path(root) / "legacy_catalog.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps([asdict(entry) for entry in entries], ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    return output


__all__ = ["LegacyEntry", "scan_legacy_stores", "write_legacy_catalog"]
