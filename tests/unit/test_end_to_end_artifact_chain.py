from __future__ import annotations

import pandas as pd

from trading_system.backtest.runner import load_backtest_result, replay_backtest_result, run_backtest_artifact
from trading_system.contracts import (
    BacktestRunSpec,
    BacktestSpec,
    DataSnapshotSpec,
    FactorLibrarySpec,
    LabelSpec,
    ModelRunSpec,
    ModelSpec,
    PredictionSpec,
    SplitSpec,
    StrategyRunSpec,
    StrategySpec,
)
from trading_system.contracts.hashes import dataframe_hash
from trading_system.data_snapshot import build_data_snapshot, persist_data_snapshot
from trading_system.factors.library import build_library_from_frame, persist_factor_library
from trading_system.factors.provider import FeatureProvider
from trading_system.factors.registry import FactorRegistry
from trading_system.models.prediction import build_prediction_result, persist_prediction_result
from trading_system.models.runner import build_model_run_result, persist_model_run
from trading_system.store import ArtifactStore
from trading_system.strategies import build_strategy_result, create_strategy, persist_strategy_result


def test_artifact_chain_round_trips_and_replays(tmp_path) -> None:
    dates = pd.date_range("2024-01-02", periods=3, freq="B")
    index = pd.MultiIndex.from_product([dates, ["A", "B"]], names=["date", "symbol"])
    prices = pd.DataFrame(
        {
            "open": [100.0, 90.0, 101.0, 91.0, 102.0, 92.0],
            "close": [100.0, 90.0, 101.0, 91.0, 102.0, 92.0],
        },
        index=index,
    )
    store = ArtifactStore(tmp_path / "artifacts")

    snapshot = build_data_snapshot(
        prices,
        DataSnapshotSpec(
            source="unit",
            start="2024-01-02",
            end="2024-01-04",
            fields=("open", "close"),
            universe_id="demo",
        ),
    )
    persist_data_snapshot(snapshot, store)

    features = pd.DataFrame({"MOM": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6]}, index=index)
    library = build_library_from_frame(
        "demo",
        features,
        FactorRegistry(),
        source="unit",
        formula_version="v1",
    )
    persist_factor_library(library, store, data_snapshot_id=snapshot.artifact.data_snapshot_id)
    matrix = FeatureProvider().build_matrix(
        features,
        library,
        data_snapshot_id=snapshot.artifact.data_snapshot_id,
    )
    model_spec = ModelRunSpec(
        factor_matrix_id=matrix.artifact.matrix_id,
        factor_library_id=library.library_id,
        data_snapshot_id=snapshot.artifact.data_snapshot_id,
        label_spec=LabelSpec(horizon=1),
        split_spec=SplitSpec(validation_years=(2024,), purge_days=1, min_train_days=1),
        model_spec=ModelSpec(model_type="unit", max_estimators=1),
        feature_names=matrix.artifact.spec.feature_names,
        feature_hash=matrix.artifact.spec.columns_hash,
    )
    model = build_model_run_result({"kind": "unit"}, model_spec)
    persist_model_run(model, store)

    score_spec = PredictionSpec(
        model_run_id=model.artifact.model_run_id,
        data_snapshot_id=snapshot.artifact.data_snapshot_id,
        segment="test",
        start="2024-01-02",
        end="2024-01-04",
        feature_hash=model_spec.feature_hash,
    )
    scores = build_prediction_result(
        pd.Series([0.9, 0.1, 0.8, 0.2, 0.7, 0.3], index=index),
        score_spec,
    )
    persist_prediction_result(scores, store)

    strategy_spec = StrategyRunSpec(
        prediction_run_id=scores.artifact.prediction_run_id,
        strategy_spec=StrategySpec(strategy_type="top_n", parameters={"target_n": 1}),
        data_snapshot_id=snapshot.artifact.data_snapshot_id,
    )
    strategy = create_strategy(strategy_spec.strategy_spec)
    strategy_result = build_strategy_result(strategy, scores.panel, strategy_spec)
    persist_strategy_result(strategy_result, store)
    second_strategy_spec = StrategyRunSpec(
        prediction_run_id=scores.artifact.prediction_run_id,
        strategy_spec=StrategySpec(strategy_type="weekly_top5", parameters={"target_n": 1}),
        data_snapshot_id=snapshot.artifact.data_snapshot_id,
    )
    second_strategy = create_strategy(second_strategy_spec.strategy_spec)
    second_strategy_result = build_strategy_result(second_strategy, scores.panel, second_strategy_spec)
    persist_strategy_result(second_strategy_result, store)

    backtest_spec = BacktestRunSpec(
        strategy_run_id=strategy_result.artifact.strategy_run_id,
        data_snapshot_id=snapshot.artifact.data_snapshot_id,
        backtest_spec=BacktestSpec(start="2024-01-02", end="2024-01-04"),
    )
    backtest = run_backtest_artifact(
        strategy_result.targets,
        prices,
        backtest_spec,
        store=store,
    )
    loaded = load_backtest_result(store, backtest.artifact.backtest_run_id)
    replayed = replay_backtest_result(store, backtest.artifact.backtest_run_id)

    assert loaded.artifact.spec.strategy_run_id == strategy_result.artifact.strategy_run_id
    assert second_strategy_result.artifact.spec.prediction_run_id == scores.artifact.prediction_run_id
    assert second_strategy_result.artifact.strategy_run_id != strategy_result.artifact.strategy_run_id
    assert loaded.artifact.target_weight_hash == dataframe_hash(strategy_result.targets.frame)
    assert replayed.artifact.target_weight_hash == loaded.artifact.target_weight_hash
    assert replayed.artifact.performance == loaded.artifact.performance
