"""Tests for the unified LGBM factor-set research harness."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from trading_system.experiments.lgbm_factor_effectiveness import (
    build_custom_factor_sets,
    cross_sectional_correlation_deduplicate,
    deterministic_deduplicate,
    daily_rank_ic,
    evaluate_robustness,
    evaluate_factor_sets,
    normalize_panel,
    register_factor_library_sets,
    validate_oof_predictions,
)
from trading_system.factors.registry import build_factor_manifest, validate_factor_manifest
from trading_system.validation import WalkForwardSplit


def test_normalize_panel_accepts_qlib_level_names() -> None:
    dates = pd.date_range("2024-01-01", periods=2)
    index = pd.MultiIndex.from_product(
        [dates, ["SH600000"]], names=["datetime", "instrument"]
    )
    panel = normalize_panel(pd.DataFrame({"close": [1.0, 2.0]}, index=index))
    assert panel.index.names == ["date", "symbol"]
    assert panel.index.get_level_values("date")[0] == dates[0]


def test_daily_rank_ic_is_cross_sectional_and_paired() -> None:
    dates = pd.date_range("2024-01-01", periods=2)
    index = pd.MultiIndex.from_product([dates, ["A", "B", "C"]], names=["date", "symbol"])
    prediction = pd.Series([1, 2, 3, 3, 1, 2], index=index, dtype=float)
    label = pd.Series([10, 20, 30, 30, 10, 20], index=index, dtype=float)
    result = daily_rank_ic(prediction, label)
    assert result.tolist() == pytest.approx([1.0, 1.0])
    scaled = daily_rank_ic(prediction * 1000.0, label)
    assert scaled.tolist() == pytest.approx(result.tolist())


def test_factor_manifest_rejects_duplicate_columns() -> None:
    index = pd.MultiIndex.from_product(
        [pd.date_range("2024-01-01", periods=2), ["A"]], names=["date", "symbol"]
    )
    features = pd.DataFrame(np.ones((2, 2)), index=index, columns=["MOM5", "MOM5"])
    with pytest.raises(ValueError, match="Duplicate factor names"):
        build_factor_manifest(features, source="custom", formula_version="test")


def test_factor_manifest_detects_missing_record() -> None:
    index = pd.MultiIndex.from_product(
        [pd.date_range("2024-01-01", periods=2), ["A"]], names=["date", "symbol"]
    )
    features = pd.DataFrame({"MOM5": [1.0, 2.0]}, index=index)
    manifest = build_factor_manifest(features, source="custom", formula_version="test")
    manifest = manifest.iloc[0:0]
    with pytest.raises(ValueError, match="manifest mismatch"):
        validate_factor_manifest(features, manifest)


def test_custom_library_does_not_fabricate_market_residuals() -> None:
    dates = pd.bdate_range("2020-01-01", periods=80)
    index = pd.MultiIndex.from_product([dates, ["A", "B"]], names=["date", "symbol"])
    close = np.tile(np.linspace(10.0, 18.0, len(dates)), 2)
    panel = pd.DataFrame(
        {
            "open": close,
            "close": close,
            "high": close + 0.2,
            "low": close - 0.2,
            "volume": np.full(len(index), 1000.0),
            "amount": np.full(len(index), 10000.0),
        },
        index=index,
    )

    custom = build_custom_factor_sets(panel)

    assert not any(
        column.startswith(("RES_", "IVOL_", "BETA_", "RESID_VOL_", "IND_"))
        for column in custom["all_custom"].columns
    )


def test_evaluate_factor_sets_returns_oof_delta() -> None:
    rng = np.random.default_rng(7)
    dates = pd.bdate_range("2018-01-01", periods=420)
    index = pd.MultiIndex.from_product([dates, ["A", "B", "C", "D"]], names=["date", "symbol"])
    signal = rng.normal(size=len(index))
    labels = pd.Series(signal + rng.normal(scale=0.1, size=len(index)), index=index)
    baseline = pd.DataFrame({"BASE": rng.normal(size=len(index))}, index=index)
    candidate = pd.concat([baseline, pd.DataFrame({"SIGNAL": signal}, index=index)], axis=1)
    split = WalkForwardSplit(
        fold="test",
        train_dates=dates[:260],
        purge_dates=dates[260:265],
        valid_dates=dates[265:320],
    )

    fold, daily, summary, predictions = evaluate_factor_sets(
        {"alpha158": baseline, "alpha158_pulse": candidate},
        labels,
        [split],
        seeds=[17],
        max_estimators=8,
    )

    assert set(fold["factor_set"]) == {"alpha158", "alpha158_pulse"}
    assert set(daily["factor_set"]) == {"alpha158", "alpha158_pulse"}
    assert summary.loc[summary["factor_set"] == "alpha158", "delta_rank_ic"].iloc[0] == pytest.approx(0.0)
    assert len(predictions) > 0


def test_deterministic_dedup_uses_training_rows_and_records_relationships() -> None:
    dates = pd.bdate_range("2020-01-01", periods=8)
    index = pd.MultiIndex.from_product([dates, ["A", "B", "C"]], names=["date", "symbol"])
    base = np.arange(len(index), dtype=float)
    features = pd.DataFrame(
        {"MOM5": base, "MOM5_NEG": -2.0 * base, "CONST": 1.0, "OTHER": base[::-1]},
        index=index,
    )
    survivors, audit = deterministic_deduplicate(features, index)
    assert survivors == ["MOM5", "OTHER"]
    assert set(audit["dropped"]) == {"MOM5_NEG", "CONST"}
    assert "negative_multiple" in set(audit["relationship"])


def test_correlation_dedup_is_date_local_and_training_only() -> None:
    dates = pd.bdate_range("2020-01-01", periods=8)
    index = pd.MultiIndex.from_product([dates, ["A", "B", "C", "D"]], names=["date", "symbol"])
    base = np.arange(len(index), dtype=float).reshape(-1, 1)
    # Identical daily ordering, but not an exact global copy because the
    # date-specific affine transform changes the scale.
    date_number = np.repeat(np.arange(len(dates)), 4)
    features = pd.DataFrame(
        {"X": base[:, 0], "Y": base[:, 0] * (date_number + 1.0) + date_number},
        index=index,
    )
    survivors, audit = cross_sectional_correlation_deduplicate(features, index, max_rows=100)
    assert survivors == ["X"]
    assert audit.iloc[0]["relationship"].startswith("cross_sectional_rank_corr")


def test_robustness_ranking_inputs_are_grouped_and_reported() -> None:
    rng = np.random.default_rng(9)
    dates = pd.bdate_range("2018-01-01", periods=80)
    index = pd.MultiIndex.from_product([dates, ["A", "B", "C", "D"]], names=["date", "symbol"])
    features = pd.DataFrame({"X": rng.normal(size=len(index))}, index=index)
    labels = pd.Series(rng.normal(size=len(index)), index=index)
    split = WalkForwardSplit("test", dates[:45], dates[45:50], dates[50:70])
    folds, summary = evaluate_robustness(
        {"alpha158": features}, labels, [split], seeds=[17], max_estimators=2,
        modes=["raw"], objectives=["lambdarank", "rank_xendcg"],
        capacities={"small": {"num_leaves": 3, "max_depth": 2, "min_child_samples": 2}},
    )
    assert set(folds["status"]) == {"included"}
    assert set(summary["objective"]) == {"lambdarank", "rank_xendcg"}


def test_effectiveness_registers_factor_libraries_and_shared_oof_hash() -> None:
    dates = pd.bdate_range("2020-01-01", periods=3)
    index = pd.MultiIndex.from_product([dates, ["A", "B"]], names=["date", "symbol"])
    sets = {
        "alpha158": pd.DataFrame({"BASE": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]}, index=index),
        "pulse": pd.DataFrame({"MOM5": [2.0, 1.0, 4.0, 3.0, 6.0, 5.0]}, index=index),
    }
    libraries = register_factor_library_sets(sets, data_snapshot_id="snapshot_test")
    assert set(libraries) == set(sets)
    assert libraries["alpha158"].definitions[0].name == "BASE"

    rows = []
    for factor_set in sets:
        for symbol in ("A", "B"):
            rows.append({
                "factor_set": factor_set,
                "seed": 17,
                "fold": "2020",
                "date": dates[0],
                "symbol": symbol,
                "prediction": 1.0,
                "label": 0.5,
            })
    first_hash = validate_oof_predictions(pd.DataFrame(rows))
    second_hash = validate_oof_predictions(pd.DataFrame(rows))
    assert first_hash == second_hash
