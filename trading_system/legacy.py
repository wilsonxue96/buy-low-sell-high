"""Helpers for explicitly marking compatibility workflows."""

from __future__ import annotations

import sys


LEGACY_NOTICE = (
    "LEGACY WORKFLOW — results are compatibility/research-only and are not "
    "an official research or production baseline. Use `python -m cli` for "
    "artifact-backed workflows."
)


def print_legacy_notice() -> None:
    """Print the standard legacy boundary notice to stderr."""
    print(LEGACY_NOTICE, file=sys.stderr)


__all__ = ["LEGACY_NOTICE", "print_legacy_notice"]
