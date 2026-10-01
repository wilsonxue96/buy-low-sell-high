"""Contract-level tests for prediction, strategy and backtest artifacts."""

from __future__ import annotations

import pandas as pd

from trading_system.backtest.runner import load_backtest_result, run_backtest_artifact
from trading_system.backtest.tradability import build_tradability_panel
from trading_system.contracts import (
    BacktestRunSpec,
    BacktestSpec,
    DataSnapshotSpec,
    FactorLibrarySpec,
    FactorMatrixSpec,
    LabelSpec,
    ModelRunSpec,
    ModelSpec,
    PredictionSpec,
    SplitSpec,
    StrategyRunSpec,
    StrategySpec,
    TargetWeightPanel,
)
from trading_system.contracts.hashes import dataframe_hash
from trading_system.models.prediction import (
    build_prediction_result,
    load_prediction_panel,
    persist_prediction_result,
)
from trading_system.store.artifact_store import ArtifactStore


def _lineage() -> tuple[ModelRunSpec, DataSnapshotSpec]:
    snapshot = DataSnapshotSpec(
        source="test",
        start="2024-01-01",
        end="2024-01-10",
        fields=("close",),
        universe_id="test",
    )
    matrix = FactorMatrixSpec(
        data_snapshot_id=snapshot.snapshot_id,
        factor_library_id="library_test",
        factor_ids=("factor_a",),
        feature_names=("A",),
        index_hash="index",
        columns_hash="columns",
        n_rows=2,
        n_days=2,
        values_hash="values",
    )
    model = ModelRunSpec(
        factor_matrix_id=matrix.matrix_id,
        factor_library_id="library_test",
        data_snapshot_id=snapshot.snapshot_id,
        label_spec=LabelSpec(horizon=1),
        split_spec=SplitSpec(validation_years=(2024,), purge_days=1, min_train_days=1),
        model_spec=ModelSpec(max_estimators=1),
        feature_names=("A",),
        feature_hash="features",
    )
    return model, snapshot


def test_prediction_artifact_round_trip(tmp_path) -> None:
    model, snapshot = _lineage()
    spec = PredictionSpec(
        model_run_id=model.model_run_id,
        data_snapshot_id=snapshot.snapshot_id,
        segment="test",
        start="2024-01-02",
        end="2024-01-03",
        feature_hash=model.feature_hash,
    )
    index = pd.MultiIndex.from_tuples(
        [("2024-01-02", "A"), ("2024-01-02", "B"), ("2024-01-03", "A")],
        names=["date", "symbol"],
    )
    result = build_prediction_result(pd.Series([0.3, 0.1, 0.2], index=index), spec)
    store = ArtifactStore(tmp_path / "store")
    artifact = persist_prediction_result(result, store)
    loaded = load_prediction_panel(store, artifact.prediction_run_id)

    assert artifact.prediction_run_id == spec.prediction_run_id
    assert loaded.frame.index.names == ["datetime", "instrument"]
    assert loaded.frame.loc[(pd.Timestamp("2024-01-02"), "A"), "rank"] == 1
    assert store.verify(artifact.prediction_run_id)


def test_tradability_panel_derives_limits_and_backtest_artifact(tmp_path) -> None:
    dates = pd.date_range("2024-01-02", periods=2, freq="B")
    index = pd.MultiIndex.from_product([dates, ["A"]], names=["datetime", "instrument"])
    prices = pd.DataFrame(
        {"close": [100.0, 110.0], "open": [100.0, 110.0]},
        index=index,
    )
    tradability = build_tradability_panel(prices)
    assert bool(tradability.frame.loc[(dates[1], "A"), "can_buy"]) is False

    strategy_run = StrategyRunSpec(
        prediction_run_id="prediction_test",
        strategy_spec=StrategySpec(),
        data_snapshot_id="snapshot_test",
    )
    backtest_spec = BacktestRunSpec(
        strategy_run_id=strategy_run.strategy_run_id,
        data_snapshot_id="snapshot_test",
        backtest_spec=BacktestSpec(
            start="2024-01-02",
            end="2024-01-03",
        ),
    )
    targets = TargetWeightPanel(
        pd.DataFrame(
            {"target_weight": [0.5]},
            index=pd.MultiIndex.from_tuples(
                [("2024-01-02", "A")], names=["date", "symbol"]
            ),
        )
    )
    result = run_backtest_artifact(
        targets,
        prices,
        backtest_spec,
        tradability=tradability,
        store=ArtifactStore(tmp_path / "store"),
    )

    assert result.artifact.backtest_run_id == backtest_spec.backtest_run_id
    assert "equity_curve" in result.results
    assert result.artifact.performance["final_equity"] > 0

