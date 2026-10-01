"""Stable hashes for panel and series payloads."""

from __future__ import annotations

import pandas as pd

from .ids import canonical_json, sha256_bytes


def dataframe_hash(frame: pd.DataFrame, *, include_index: bool = True) -> str:
    """Hash columns, dtypes, values and optionally the index deterministically."""
    payload = canonical_json({
        "columns": [str(column) for column in frame.columns],
        "dtypes": [str(dtype) for dtype in frame.dtypes],
        "index_names": list(frame.index.names) if include_index else [],
    }).encode("utf-8")
    values = pd.util.hash_pandas_object(frame, index=include_index).to_numpy().tobytes()
    return sha256_bytes(payload + values)


def series_hash(series: pd.Series) -> str:
    """Hash a series including its index and name."""
    frame = series.to_frame(name=series.name or "value")
    return dataframe_hash(frame)


__all__ = ["dataframe_hash", "series_hash"]
