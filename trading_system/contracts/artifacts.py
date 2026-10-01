"""Versioned specifications and run manifests for the research pipeline."""

from __future__ import annotations

import os
import socket
from dataclasses import asdict, dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Mapping

from .ids import new_run_id, stable_id


class ArtifactStatus(str, Enum):
    """Lifecycle states for an artifact-producing run."""

    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class DataSnapshotSpec:
    source: str
    start: str
    end: str
    fields: tuple[str, ...]
    universe_id: str
    adjustment: str = "unadjusted"
    calendar: str = "cn_stock"

    @property
    def snapshot_id(self) -> str:
        return stable_id("snapshot", self)


@dataclass(frozen=True)
class DataSnapshotArtifact:
    """Auditable metadata for a materialized point-in-time data snapshot."""

    spec: DataSnapshotSpec
    n_rows: int
    n_days: int
    n_instruments: int
    schema: Mapping[str, str] = field(default_factory=dict)
    data_hash: str = ""
    universe_hash: str = ""
    coverage: Mapping[str, float] = field(default_factory=dict)
    outputs: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if min(self.n_rows, self.n_days, self.n_instruments) < 0:
            raise ValueError("snapshot dimensions cannot be negative")

    @property
    def data_snapshot_id(self) -> str:
        return self.spec.snapshot_id

    def to_manifest(self) -> dict[str, Any]:
        return {
            "schema_version": "1",
            "data_snapshot_id": self.data_snapshot_id,
            "spec": asdict(self.spec),
            "n_rows": self.n_rows,
            "n_days": self.n_days,
            "n_instruments": self.n_instruments,
            "schema": dict(self.schema),
            "data_hash": self.data_hash,
            "universe_hash": self.universe_hash,
            "coverage": dict(self.coverage),
            "outputs": dict(self.outputs),
        }


@dataclass(frozen=True)
class FactorDefinition:
    factor_id: str
    name: str
    family: str
    source: str
    formula_version: str
    parameters: Mapping[str, Any] = field(default_factory=dict)
    required_fields: tuple[str, ...] = ()
    lookback_days: int = 0
    min_periods: int = 0
    output_dtype: str = "float32"
    experimental: bool = False


@dataclass(frozen=True)
class PreprocessSpec:
    winsorize: bool = False
    zscore: bool = False
    neutralize_market_cap: bool = False
    neutralize_industry: bool = False
    missing_policy: str = "native_missing"
    version: str = "1"


@dataclass(frozen=True)
class FactorLibrarySpec:
    name: str
    factor_ids: tuple[str, ...]
    preprocessing: PreprocessSpec = field(default_factory=PreprocessSpec)
    direction_policy: str = "raw"
    description: str = ""

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("factor library name cannot be empty")
        if not self.factor_ids:
            raise ValueError("factor library must contain at least one factor")
        if len(set(self.factor_ids)) != len(self.factor_ids):
            raise ValueError("factor library contains duplicate factor IDs")

    @property
    def library_id(self) -> str:
        return stable_id("library", self)


@dataclass(frozen=True)
class FactorMatrixSpec:
    """Deterministic identity and shape metadata for a feature matrix."""

    data_snapshot_id: str
    factor_library_id: str
    factor_ids: tuple[str, ...]
    feature_names: tuple[str, ...]
    index_hash: str
    columns_hash: str
    n_rows: int
    n_days: int
    dtype: str = "float32"
    schema_version: str = "1"
    values_hash: str = ""

    def __post_init__(self) -> None:
        if not self.data_snapshot_id or not self.factor_library_id:
            raise ValueError("factor matrix must reference a snapshot and factor library")
        if not self.factor_ids or not self.feature_names:
            raise ValueError("factor matrix must contain at least one feature")
        if len(self.factor_ids) != len(self.feature_names):
            raise ValueError("factor IDs and feature names must have the same length")
        if len(set(self.factor_ids)) != len(self.factor_ids):
            raise ValueError("factor matrix contains duplicate factor IDs")
        if len(set(self.feature_names)) != len(self.feature_names):
            raise ValueError("factor matrix contains duplicate feature names")
        if self.n_rows < 0 or self.n_days < 0:
            raise ValueError("factor matrix dimensions cannot be negative")
        if not self.dtype:
            raise ValueError("factor matrix dtype cannot be empty")

    @property
    def matrix_id(self) -> str:
        return stable_id("matrix", self)


@dataclass(frozen=True)
class FactorMatrixArtifact:
    """Resolved matrix metadata and per-feature coverage statistics."""

    spec: FactorMatrixSpec
    coverage: Mapping[str, float] = field(default_factory=dict)

    @property
    def matrix_id(self) -> str:
        return self.spec.matrix_id

    def to_manifest(self) -> dict[str, Any]:
        return {
            "schema_version": self.spec.schema_version,
            "matrix_id": self.matrix_id,
            "spec": asdict(self.spec),
            "coverage": dict(self.coverage),
        }


@dataclass(frozen=True)
class EarlyStoppingSpec:
    """Model early-stopping settings included in the model identity."""

    rounds: int = 50
    metric: str = "rank_ic"

    def __post_init__(self) -> None:
        if self.rounds < 0:
            raise ValueError("early-stopping rounds cannot be negative")
        if not self.metric:
            raise ValueError("early-stopping metric cannot be empty")


@dataclass(frozen=True)
class LabelSpec:
    kind: str = "forward_close_return"
    horizon: int = 5
    price_field: str = "close"

    def __post_init__(self) -> None:
        if self.horizon < 1:
            raise ValueError("label horizon must be positive")

    @property
    def label_id(self) -> str:
        return stable_id("label", self)


@dataclass(frozen=True)
class SplitSpec:
    kind: str = "purged_walk_forward"
    train_start: str = "2016-01-01"
    validation_years: tuple[int, ...] = (2021, 2022, 2023, 2024, 2025)
    purge_days: int = 5
    min_train_days: int = 252

    def __post_init__(self) -> None:
        if self.purge_days < 0 or self.min_train_days < 1:
            raise ValueError("purge_days must be non-negative and min_train_days positive")
        if not self.validation_years:
            raise ValueError("validation_years cannot be empty")

    @property
    def split_id(self) -> str:
        return stable_id("split", self)

    def validate_for_label(self, label: LabelSpec) -> None:
        """Require a purge gap at least as long as the forward label horizon."""
        if self.purge_days < label.horizon:
            raise ValueError(
                f"purge_days ({self.purge_days}) must be >= label horizon ({label.horizon})"
            )


@dataclass(frozen=True)
class ModelSpec:
    model_type: str = "lgbm"
    objective: str = "regression"
    parameters: Mapping[str, Any] = field(default_factory=dict)
    seeds: tuple[int, ...] = (17, 42, 2026)
    max_estimators: int = 800
    early_stopping: EarlyStoppingSpec = field(default_factory=EarlyStoppingSpec)

    def __post_init__(self) -> None:
        if not self.model_type or not self.objective:
            raise ValueError("model_type and objective cannot be empty")
        if not self.seeds:
            raise ValueError("at least one model seed is required")
        if self.max_estimators < 1:
            raise ValueError("max_estimators must be positive")

    @property
    def model_spec_id(self) -> str:
        return stable_id("model_spec", self)


@dataclass(frozen=True)
class ModelRunSpec:
    """Immutable lineage for one model training run."""

    factor_matrix_id: str
    factor_library_id: str
    data_snapshot_id: str
    label_spec: LabelSpec
    split_spec: SplitSpec
    model_spec: ModelSpec
    feature_names: tuple[str, ...]
    feature_hash: str
    preprocessing_hash: str = "none"

    def __post_init__(self) -> None:
        if not self.factor_matrix_id or not self.factor_library_id or not self.data_snapshot_id:
            raise ValueError("model run must reference matrix, library and snapshot")
        if not self.feature_names or len(set(self.feature_names)) != len(self.feature_names):
            raise ValueError("model run must contain unique feature names")
        self.split_spec.validate_for_label(self.label_spec)

    @property
    def model_run_id(self) -> str:
        return stable_id("model_run", self)


@dataclass(frozen=True)
class StrategySpec:
    strategy_type: str = "weekly_top5"
    parameters: Mapping[str, Any] = field(default_factory=dict)

    @property
    def strategy_id(self) -> str:
        return stable_id("strategy", self)


@dataclass(frozen=True)
class ExecutionSpec:
    decision_time: str = "close"
    execution_delay_days: int = 1
    execution_price: str = "next_open"
    enable_t1: bool = True
    lot_size: int = 100
    limit_rule: str = "cn_equity"
    suspension_policy: str = "cannot_trade"
    missing_price_policy: str = "skip"
    max_participation_rate: float | None = None

    def __post_init__(self) -> None:
        if self.execution_delay_days < 0 or self.lot_size < 1:
            raise ValueError("execution_delay_days must be non-negative and lot_size positive")
        if self.max_participation_rate is not None and not 0 < self.max_participation_rate <= 1:
            raise ValueError("max_participation_rate must be in (0, 1]")


@dataclass(frozen=True)
class BacktestSpec:
    start: str
    end: str
    initial_capital: float = 10_000_000
    benchmark_id: str | None = None
    execution: ExecutionSpec = field(default_factory=ExecutionSpec)
    cost: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.initial_capital <= 0:
            raise ValueError("initial_capital must be positive")
        if self.start > self.end:
            raise ValueError("backtest start must not be after end")

    @property
    def backtest_spec_id(self) -> str:
        return stable_id("backtest_spec", self)


@dataclass(frozen=True)
class PredictionSpec:
    """Immutable identity for one prediction materialization."""

    model_run_id: str
    data_snapshot_id: str
    segment: str
    start: str
    end: str
    feature_hash: str
    score_schema_version: str = "1"

    def __post_init__(self) -> None:
        if not self.model_run_id or not self.data_snapshot_id:
            raise ValueError("prediction must reference a model run and snapshot")
        if not self.segment or self.start > self.end:
            raise ValueError("prediction segment and date range are invalid")

    @property
    def prediction_run_id(self) -> str:
        return stable_id("prediction_run", self)


@dataclass(frozen=True)
class StrategyRunSpec:
    """Immutable identity for applying one strategy to one prediction run."""

    prediction_run_id: str
    strategy_spec: StrategySpec
    data_snapshot_id: str

    @property
    def strategy_run_id(self) -> str:
        return stable_id("strategy_run", self)


@dataclass(frozen=True)
class BacktestRunSpec:
    """Immutable identity for one target-weight execution run."""

    strategy_run_id: str
    data_snapshot_id: str
    backtest_spec: BacktestSpec

    @property
    def backtest_run_id(self) -> str:
        return stable_id("backtest_run", self)


@dataclass(frozen=True)
class ModelRunArtifact:
    spec: ModelRunSpec
    outputs: Mapping[str, str] = field(default_factory=dict)
    metrics: Mapping[str, Any] = field(default_factory=dict)
    oof_index_hash: str | None = None

    @property
    def model_run_id(self) -> str:
        return self.spec.model_run_id


@dataclass(frozen=True)
class PredictionArtifact:
    spec: PredictionSpec
    index_hash: str
    score_hash: str
    coverage: float
    score_std: float
    mean_daily_unique: float
    outputs: Mapping[str, str] = field(default_factory=dict)

    @property
    def prediction_run_id(self) -> str:
        return self.spec.prediction_run_id


@dataclass(frozen=True)
class StrategyRunArtifact:
    spec: StrategyRunSpec
    target_weight_hash: str
    outputs: Mapping[str, str] = field(default_factory=dict)
    metrics: Mapping[str, Any] = field(default_factory=dict)

    @property
    def strategy_run_id(self) -> str:
        return self.spec.strategy_run_id


@dataclass(frozen=True)
class BacktestRunArtifact:
    spec: BacktestRunSpec
    target_weight_hash: str
    performance: Mapping[str, Any] = field(default_factory=dict)
    outputs: Mapping[str, str] = field(default_factory=dict)

    @property
    def backtest_run_id(self) -> str:
        return self.spec.backtest_run_id


@dataclass
class RunManifest:
    """Serializable lifecycle record for one execution attempt."""

    run_id: str
    run_type: str
    config_hash: str
    status: ArtifactStatus = ArtifactStatus.RUNNING
    schema_version: str = "1"
    parent_artifact_ids: tuple[str, ...] = ()
    created_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    started_at: str | None = None
    completed_at: str | None = None
    heartbeat_at: str | None = None
    pid: int | None = None
    host: str = field(default_factory=socket.gethostname)
    git_commit: str = "unknown"
    git_dirty: bool = True
    outputs: tuple[dict[str, str], ...] = ()
    metrics: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    manifest_hash: str | None = None

    @classmethod
    def new(
        cls,
        run_type: str,
        config_hash: str,
        *,
        parent_artifact_ids: tuple[str, ...] = (),
        run_id: str | None = None,
        pid: int | None = None,
        git_commit: str = "unknown",
        git_dirty: bool = True,
    ) -> "RunManifest":
        now = datetime.now().isoformat(timespec="seconds")
        return cls(
            run_id=run_id or new_run_id(run_type),
            run_type=run_type,
            config_hash=config_hash,
            parent_artifact_ids=parent_artifact_ids,
            started_at=now,
            heartbeat_at=now,
            pid=pid if pid is not None else os.getpid(),
            git_commit=git_commit,
            git_dirty=git_dirty,
        )

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["status"] = self.status.value
        return data


__all__ = [
    "ArtifactStatus",
    "BacktestSpec",
    "BacktestRunArtifact",
    "BacktestRunSpec",
    "DataSnapshotArtifact",
    "DataSnapshotSpec",
    "EarlyStoppingSpec",
    "ExecutionSpec",
    "FactorDefinition",
    "FactorLibrarySpec",
    "FactorMatrixArtifact",
    "FactorMatrixSpec",
    "LabelSpec",
    "ModelSpec",
    "ModelRunArtifact",
    "ModelRunSpec",
    "PreprocessSpec",
    "PredictionArtifact",
    "PredictionSpec",
    "RunManifest",
    "SplitSpec",
    "StrategySpec",
    "StrategyRunArtifact",
    "StrategyRunSpec",
]
