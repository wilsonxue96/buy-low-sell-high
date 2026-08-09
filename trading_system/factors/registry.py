"""Versioned factor metadata used by the LGBM effectiveness experiments."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

import pandas as pd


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
    prefixes = (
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


__all__ = ["FactorMetadata", "build_factor_manifest", "infer_family", "validate_factor_manifest"]
