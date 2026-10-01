"""Compatibility checks for artifact-level experiment comparisons."""

from __future__ import annotations

from collections.abc import Iterable

from ..contracts.artifacts import ArtifactStatus, RunManifest


def validate_comparable_runs(
    manifests: Iterable[RunManifest],
    *,
    allow_incompatible: bool = False,
) -> None:
    """Reject incomplete, mixed-type or unrelated runs by default."""
    rows = list(manifests)
    if not rows:
        raise ValueError("at least one run is required")
    if any(row.status != ArtifactStatus.COMPLETED for row in rows):
        raise ValueError("only completed runs can be compared")
    if not allow_incompatible and len({row.run_type for row in rows}) > 1:
        raise ValueError("runs have incompatible run types")
    parent_sets = {tuple(sorted(row.parent_artifact_ids)) for row in rows}
    if not allow_incompatible and len(parent_sets) > 1:
        raise ValueError("runs have incompatible parent artifacts")


__all__ = ["validate_comparable_runs"]
