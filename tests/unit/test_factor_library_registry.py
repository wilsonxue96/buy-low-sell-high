"""Tests for versioned factor definitions and library resolution."""

from __future__ import annotations

import pandas as pd
import pytest

from trading_system.contracts.artifacts import FactorDefinition, FactorLibrarySpec
from trading_system.factors.library import build_factor_library
from trading_system.factors.registry import FactorRegistry, FactorRegistryError


def _definition(name: str, version: str = "v1") -> FactorDefinition:
    return FactorDefinition(
        factor_id=f"{name}_{version}",
        name=name,
        family="pulse_momentum",
        source="pulse",
        formula_version=version,
        required_fields=("close",),
        lookback_days=5,
        min_periods=5,
    )


def test_registry_resolves_library_in_declared_order() -> None:
    registry = FactorRegistry([_definition("MOM5"), _definition("MOM10")])
    spec = FactorLibrarySpec(name="pulse", factor_ids=("MOM10_v1", "MOM5_v1"))
    artifact = build_factor_library(spec, registry)

    assert artifact.library_id == spec.library_id
    assert [item.name for item in artifact.definitions] == ["MOM10", "MOM5"]
    assert artifact.to_manifest()["library_id"] == spec.library_id


def test_registry_rejects_unknown_or_duplicate_factor_names() -> None:
    registry = FactorRegistry([_definition("MOM5")])
    with pytest.raises((ValueError, FactorRegistryError)):
        build_factor_library(
            FactorLibrarySpec(name="bad", factor_ids=("missing",)),
            registry,
        )

    with pytest.raises((ValueError, FactorRegistryError)):
        registry.resolve_library(
            FactorLibrarySpec(name="duplicate", factor_ids=("MOM5_v1", "MOM5_v1"))
        )


def test_legacy_manifest_adapter_creates_stable_factor_ids() -> None:
    manifest = pd.DataFrame([
        {
            "factor_name": "MOM5",
            "source": "pulse",
            "formula_version": "corrected_v1",
            "required_fields": "close,volume",
            "family": "pulse_momentum",
            "lookback": "5",
            "min_periods": "5",
            "experimental": False,
        }
    ])
    registry = FactorRegistry()
    ids = registry.register_legacy_manifest(manifest)
    definition = registry.get(ids[0])

    assert definition.name == "MOM5"
    assert definition.required_fields == ("close", "volume")
