"""Versioned factor metadata used by the LGBM effectiveness experiments."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Iterable

import pandas as pd

from ..contracts.artifacts import FactorDefinition, FactorLibrarySpec
from ..contracts.ids import stable_id


class FactorRegistryError(ValueError):
    """Raised when factor definitions are missing or conflict."""


class FactorRegistry:
    """In-memory registry for versioned factor definitions.

    The registry deliberately stores definitions, not computed DataFrames.
    Matrix generation belongs to the future FeatureProvider and must reference
    a DataSnapshot explicitly.
    """

    def __init__(self, definitions: Iterable[FactorDefinition] = ()) -> None:
        self._definitions: dict[str, FactorDefinition] = {}
        self._names: dict[str, str] = {}
        for definition in definitions:
            self.register(definition)

    def register(self, definition: FactorDefinition, *, replace: bool = False) -> str:
        """Register one definition and return its factor ID."""
        if not definition.factor_id:
            raise FactorRegistryError("factor_id cannot be empty")
        existing = self._definitions.get(definition.factor_id)
        if existing is not None and existing != definition and not replace:
            raise FactorRegistryError(f"factor ID already registered: {definition.factor_id}")
        existing_name_id = self._names.get(definition.name)
        if existing_name_id and existing_name_id != definition.factor_id and not replace:
            raise FactorRegistryError(
                f"factor name has another version registered: {definition.name}"
            )
        self._definitions[definition.factor_id] = definition
        self._names[definition.name] = definition.factor_id
        return definition.factor_id

    def get(self, factor_id: str) -> FactorDefinition:
        """Return a definition or fail fast."""
        try:
            return self._definitions[factor_id]
        except KeyError as exc:
            raise FactorRegistryError(f"unknown factor ID: {factor_id}") from exc

    def list(self, *, family: str | None = None, source: str | None = None) -> list[FactorDefinition]:
        """List registered definitions in deterministic order."""
        definitions = self._definitions.values()
        if family is not None:
            definitions = [item for item in definitions if item.family == family]
        if source is not None:
            definitions = [item for item in definitions if item.source == source]
        return sorted(definitions, key=lambda item: (item.family, item.name, item.factor_id))

    def resolve_library(self, spec: FactorLibrarySpec) -> tuple[FactorDefinition, ...]:
        """Resolve and validate every factor referenced by a library spec."""
        definitions = tuple(self.get(factor_id) for factor_id in spec.factor_ids)
        if len({item.name for item in definitions}) != len(definitions):
            raise FactorRegistryError("a library cannot contain duplicate factor names")
        return definitions

    def register_legacy_manifest(self, manifest: pd.DataFrame) -> list[str]:
        """Register definitions from an existing factor manifest.

        This adapter lets existing evaluation output enter the new registry
        without pretending that the old manifest contains a formula factory.
        Computation still has to be wired separately.
        """
        required = {"factor_name", "source", "formula_version", "required_fields", "family"}
        missing = sorted(required - set(manifest.columns))
        if missing:
            raise FactorRegistryError(f"legacy manifest is missing columns: {missing}")
        factor_ids: list[str] = []
        for row in manifest.to_dict("records"):
            definition = FactorDefinition(
                factor_id=stable_id(
                    "factor",
                    {
                        "name": row["factor_name"],
                        "source": row["source"],
                        "formula_version": row["formula_version"],
                        "required_fields": row["required_fields"],
                    },
                ),
                name=str(row["factor_name"]),
                family=str(row["family"]),
                source=str(row["source"]),
                formula_version=str(row["formula_version"]),
                required_fields=tuple(
                    field for field in str(row["required_fields"]).split(",") if field
                ),
                lookback_days=_first_int(str(row.get("lookback", "0"))),
                min_periods=_first_int(str(row.get("min_periods", "0"))),
                experimental=bool(row.get("experimental", False)),
            )
            self.register(definition)
            factor_ids.append(definition.factor_id)
        return factor_ids

    def register_frame(
        self,
        features: pd.DataFrame,
        *,
        source: str,
        formula_version: str,
        required_fields: Iterable[str] = (),
        experimental: bool = False,
    ) -> list[str]:
        """Register one definition for every column in an existing feature frame.

        This is the compatibility bridge for the current factor generators. It
        records stable definitions without changing how formulas are computed.
        The frame's column order is retained in the returned ID list.
        """
        if not isinstance(features, pd.DataFrame):
            raise FactorRegistryError("features must be a pandas DataFrame")
        if not features.columns.is_unique:
            duplicates = features.columns[features.columns.duplicated()].tolist()
            raise FactorRegistryError(f"duplicate factor columns are not allowed: {duplicates}")
        names = [str(column) for column in features.columns]
        if len(set(names)) != len(names):
            raise FactorRegistryError("factor columns must have unique string names")
        required_fields_text = ",".join(str(item) for item in required_fields)
        manifest = build_factor_manifest(
            features,
            source=source,
            formula_version=formula_version,
            required_fields=required_fields_text,
            experimental=experimental,
        )
        return self.register_legacy_manifest(manifest)


@dataclass(frozen=True)
class FactorMetadata:
    """Auditable metadata for one generated feature."""

    factor_name: str
    source: str
    family: str
    formula_version: str
    lookback: str
    required_fields: str
    min_periods: str
    availability: float
    experimental: bool


def infer_family(name: str, source: str) -> str:
    """Map a factor name to a stable family used for grouped ablations."""
    if source == "alpha158":
        return "alpha158"
    upper = name.upper()
    if upper.startswith("GOLDEN"):
        return "experimental_unsupported"
    if upper in {"VOL20", "VOL60"}:
        return "challenger_low_risk_lottery"
    prefixes = (
        ("RESMOM", "challenger_residual_dynamics"),
        ("RESREV", "challenger_residual_dynamics"),
        ("FIP_ID", "challenger_path_quality"),
        ("POS_RATIO", "challenger_path_quality"),
        ("AMIHUD", "challenger_liquidity"),
        ("TURN_PERSIST", "challenger_liquidity"),
        ("TURN", "challenger_liquidity"),
        ("IVOL", "challenger_low_risk_lottery"),
        ("MAX20", "challenger_low_risk_lottery"),
        ("MOM", "pulse_momentum"),
        ("RS", "pulse_momentum"),
        ("MADIST", "pulse_ma_position"),
        ("MA", "pulse_ma_position"),
        ("CLOSE_ABOVE", "pulse_ma_position"),
        ("VOLAT", "pulse_volatility"),
        ("DOWNVOL", "pulse_volatility"),
        ("DOWNRATIO", "pulse_volatility"),
        ("AMPRANGE", "pulse_volatility"),
        ("VOL", "pulse_volume_price"),
        ("PV_", "pulse_volume_price"),
        ("VPCORR", "pulse_volume_price"),
        ("ON_", "pulse_overnight_intraday"),
        ("ID_", "pulse_overnight_intraday"),
        ("GOLDEN", "pulse_overnight_intraday"),
        ("DAY_SPLIT", "pulse_overnight_intraday"),
        ("PRICE_", "pulse_high_low"),
        ("DIST_", "pulse_high_low"),
        ("HL_", "pulse_high_low"),
        ("INTRADAY", "pulse_high_low"),
        ("RES_", "qe_residual"),
        ("IND_", "qe_residual"),
        ("AMIHUD", "qe_liquidity"),
        ("ILLIQ", "qe_liquidity"),
        ("AMT_", "qe_liquidity"),
        ("LOG_AMOUNT", "qe_liquidity"),
        ("DOLLAR_VOL", "qe_liquidity"),
        ("TURN", "qe_liquidity"),
        ("CV_TURN", "qe_liquidity"),
        ("BETA", "qe_idiosyncratic_risk"),
        ("IVOL", "qe_idiosyncratic_risk"),
        ("RESID_VOL", "qe_idiosyncratic_risk"),
        ("DOWNSIDE", "qe_idiosyncratic_risk"),
        ("SEMI_VOL", "qe_idiosyncratic_risk"),
        ("SKEW", "qe_behavioral"),
        ("COSKEW", "qe_behavioral"),
        ("MAXRET", "qe_behavioral"),
        ("STR_", "qe_behavioral"),
        ("STV_", "qe_behavioral"),
        ("LOTTERY", "qe_behavioral"),
        ("RET_SKEW", "qe_behavioral"),
    )
    for prefix, family in prefixes:
        if upper.startswith(prefix):
            return family
    return f"{source}_unclassified"


def _window_text(name: str) -> str:
    values = re.findall(r"\d+", name)
    return ",".join(values)


def build_factor_manifest(
    features: pd.DataFrame,
    *,
    source: str,
    formula_version: str,
    required_fields: str = "",
    experimental: bool = False,
) -> pd.DataFrame:
    """Create a deterministic manifest and fail on duplicate columns."""
    if not features.columns.is_unique:
        duplicates = features.columns[features.columns.duplicated()].tolist()
        raise ValueError(f"Duplicate factor names are not allowed: {duplicates}")
    rows = []
    for name in features.columns.astype(str):
        valid_ratio = float(features[name].notna().mean())
        is_experimental = experimental or name.upper().startswith("GOLDEN")
        rows.append(asdict(FactorMetadata(
            factor_name=name,
            source=source,
            family=infer_family(name, source),
            formula_version=formula_version,
            lookback=_window_text(name),
            required_fields=required_fields,
            min_periods=_window_text(name),
            availability=valid_ratio,
            experimental=is_experimental,
        )))
    return pd.DataFrame(rows, columns=list(FactorMetadata.__dataclass_fields__))


def validate_factor_manifest(features: pd.DataFrame, manifest: pd.DataFrame) -> None:
    """Fail fast when generated columns and their manifest disagree."""
    if not features.columns.is_unique:
        raise ValueError("Generated factor columns are not unique")
    if "factor_name" not in manifest.columns:
        raise ValueError("Factor manifest must contain factor_name")
    generated = set(map(str, features.columns))
    recorded = set(manifest["factor_name"].astype(str))
    if generated != recorded:
        missing = sorted(generated - recorded)
        extra = sorted(recorded - generated)
        raise ValueError(f"Factor manifest mismatch: missing={missing}, extra={extra}")
    if manifest["factor_name"].astype(str).duplicated().any():
        raise ValueError("Factor manifest contains duplicate factor names")


def _first_int(value: str) -> int:
    match = re.search(r"\d+", value)
    return int(match.group(0)) if match else 0


__all__ = [
    "FactorDefinition",
    "FactorMetadata",
    "FactorRegistry",
    "FactorRegistryError",
    "build_factor_manifest",
    "infer_family",
    "validate_factor_manifest",
]
