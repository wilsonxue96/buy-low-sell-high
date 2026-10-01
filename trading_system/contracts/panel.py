"""Canonical panel and boundary contracts.

Internally the project uses a two-level MultiIndex named ``datetime`` and
``instrument``. Compatibility with the legacy ``date``/``symbol`` names is
handled only at this boundary.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import pandas as pd


class PanelSchemaError(ValueError):
    """Raised when a panel does not satisfy the canonical schema."""


CANONICAL_DATE = "datetime"
CANONICAL_INSTRUMENT = "instrument"


def normalize_panel(frame: pd.DataFrame) -> pd.DataFrame:
    """Return a canonical copy of a two-level panel.

    The function intentionally does not infer a panel from ordinary columns.
    Callers must provide a MultiIndex so accidental index loss cannot silently
    change the meaning of a research dataset.
    """
    if not isinstance(frame, pd.DataFrame):
        raise PanelSchemaError("panel must be a pandas DataFrame")
    if not isinstance(frame.index, pd.MultiIndex) or frame.index.nlevels != 2:
        raise PanelSchemaError("panel must use a two-level MultiIndex")

    result = frame.copy()
    names = list(result.index.names)
    date_name = _find_level(names, ("datetime", "date"), 0)
    instrument_name = _find_level(names, ("instrument", "symbol"), 1)
    if date_name == instrument_name:
        raise PanelSchemaError("date and instrument levels must be distinct")
    result.index = result.index.set_names(
        [CANONICAL_DATE if name == date_name else CANONICAL_INSTRUMENT for name in names]
    )
    date_values = pd.to_datetime(result.index.get_level_values(CANONICAL_DATE), errors="coerce")
    if date_values.isna().any():
        raise PanelSchemaError("datetime level contains invalid values")
    instruments = result.index.get_level_values(CANONICAL_INSTRUMENT)
    if instruments.isna().any():
        raise PanelSchemaError("instrument level contains null values")
    result.index = pd.MultiIndex.from_arrays(
        [date_values, instruments.astype(str)],
        names=[CANONICAL_DATE, CANONICAL_INSTRUMENT],
    )
    if result.index.has_duplicates:
        raise PanelSchemaError("panel index contains duplicate datetime/instrument rows")
    return result.sort_index()


def validate_panel(
    frame: pd.DataFrame,
    *,
    required_columns: Iterable[str] = (),
    require_sorted: bool = True,
) -> None:
    """Validate a canonical panel without changing it."""
    if not isinstance(frame, pd.DataFrame):
        raise PanelSchemaError("panel must be a pandas DataFrame")
    if not isinstance(frame.index, pd.MultiIndex) or frame.index.nlevels != 2:
        raise PanelSchemaError("panel must use a two-level MultiIndex")
    if list(frame.index.names) != [CANONICAL_DATE, CANONICAL_INSTRUMENT]:
        raise PanelSchemaError("panel levels must be named datetime and instrument")
    if not pd.api.types.is_datetime64_any_dtype(frame.index.get_level_values(CANONICAL_DATE)):
        raise PanelSchemaError("datetime level must contain pandas datetime values")
    if frame.index.has_duplicates:
        raise PanelSchemaError("panel index contains duplicate rows")
    if require_sorted and not frame.index.is_monotonic_increasing:
        raise PanelSchemaError("panel index must be sorted")
    missing = sorted(set(required_columns) - set(frame.columns))
    if missing:
        raise PanelSchemaError(f"panel is missing required columns: {missing}")


def _find_level(names: list[str | None], candidates: tuple[str, ...], fallback: int) -> str | None:
    for candidate in candidates:
        if candidate in names:
            return candidate
    if fallback >= len(names):
        return None
    return names[fallback]


@dataclass(frozen=True)
class ScorePanel:
    """Model scores consumed by a strategy."""

    frame: pd.DataFrame

    def __post_init__(self) -> None:
        copied = normalize_panel(self.frame)
        validate_panel(copied, required_columns=("score",))
        object.__setattr__(self, "frame", copied)


@dataclass(frozen=True)
class TargetWeightPanel:
    """Target portfolio weights produced by a strategy."""

    frame: pd.DataFrame

    def __post_init__(self) -> None:
        copied = normalize_panel(self.frame)
        validate_panel(copied, required_columns=("target_weight",))
        if copied["target_weight"].isna().any():
            raise PanelSchemaError("target_weight cannot contain null values")
        if (copied["target_weight"] < 0).any():
            raise PanelSchemaError("target_weight cannot be negative")
        totals = copied.groupby(level=CANONICAL_DATE)["target_weight"].sum()
        if (totals > 1.0 + 1e-8).any():
            raise PanelSchemaError("target weights cannot exceed 100% on a decision date")
        object.__setattr__(self, "frame", copied)


@dataclass(frozen=True)
class TradabilityPanel:
    """Point-in-time execution constraints consumed by the backtest engine."""

    frame: pd.DataFrame

    def __post_init__(self) -> None:
        copied = normalize_panel(self.frame)
        validate_panel(copied, required_columns=("can_buy", "can_sell", "price_available"))
        for column in ("can_buy", "can_sell", "price_available"):
            if copied[column].isna().any():
                raise PanelSchemaError(f"{column} cannot contain null values")
            if not pd.api.types.is_bool_dtype(copied[column]):
                raise PanelSchemaError(f"{column} must be boolean")
        object.__setattr__(self, "frame", copied)


__all__ = [
    "CANONICAL_DATE",
    "CANONICAL_INSTRUMENT",
    "PanelSchemaError",
    "ScorePanel",
    "TargetWeightPanel",
    "TradabilityPanel",
    "normalize_panel",
    "validate_panel",
]
