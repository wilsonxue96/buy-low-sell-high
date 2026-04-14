"""Unit tests for config module."""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from trading_system.config import (
    TaskConfig, TaskType, EvalMetric,
    cross_sectional_config, resolve_time_config,
    data_config, time_config,
)


class TestDataConfig:
    def test_default_dirs(self):
        assert "qlib_data" in data_config.QLIB_DIR
        assert data_config.RAW_DIR == "./raw_stock_data"
        assert data_config.CSV_DIR == "./qlib_csv_data"


class TestTimeConfig:
    def test_data_starts_from_2016(self):
        assert time_config.DEFAULT_START == "20160101"

    def test_train_valid_test_order(self):
        tc = time_config
        assert tc.TRAIN_START < tc.TRAIN_END
        assert tc.TRAIN_END < tc.VALID_START
        assert tc.VALID_END < tc.TEST_START


class TestTaskType:
    def test_cross_sectional_value(self):
        assert TaskType.CROSS_SECTIONAL.value == "cross_sectional"


class TestEvalMetric:
    def test_values(self):
        assert EvalMetric.IC.value == "ic"
        assert EvalMetric.RANK_IC.value == "rank_ic"


class TestTaskConfig:
    def test_defaults(self):
        t = TaskConfig()
        assert t.task_type == TaskType.CROSS_SECTIONAL
        assert t.market == "csi300"
        assert t.eval_metric == EvalMetric.IC

    def test_custom(self):
        t = TaskConfig(task_type=TaskType.CROSS_SECTIONAL, market="all")
        assert t.task_type == TaskType.CROSS_SECTIONAL
        assert t.market == "all"


class TestCrossSectionalConfig:
    def test_defaults(self):
        t = cross_sectional_config()
        assert t.task_type == TaskType.CROSS_SECTIONAL
        assert t.market == "csi300"
        assert t.eval_metric == EvalMetric.IC

    def test_label_days_1(self):
        t = cross_sectional_config(label_days=1)
        assert t.label_expr is None  # Alpha158 default

    def test_label_days_5(self):
        t = cross_sectional_config(label_days=5)
        assert t.label_expr is not None
        assert "-5" in t.label_expr

    def test_label_days_10(self):
        t = cross_sectional_config(label_days=10)
        assert "-10" in t.label_expr

    def test_override(self):
        t = cross_sectional_config(use_gpu=True, eval_metric="rank_ic")
        assert t.use_gpu is True
        assert t.eval_metric == EvalMetric.RANK_IC


class TestResolveTimeConfig:
    def test_returns_segments(self):
        t = cross_sectional_config()
        segs = resolve_time_config(t)
        assert "train" in segs
        assert "valid" in segs
        assert "test" in segs
        assert segs["train"] == (t.train_start, t.train_end)
