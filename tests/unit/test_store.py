"""Unit tests for factor_store and model_store."""

import json
import tempfile
from pathlib import Path

import pandas as pd
import pytest

from trading_system.factor_store import save_factor_run, load_run, list_runs, FACTOR_STORE
from trading_system.model_store import save_model_run, load_run as load_model_run, list_runs as list_model_runs, MODEL_STORE


def _make_metrics(n=10, seed=42):
    import numpy as np
    np.random.seed(seed)
    return pd.DataFrame({
        "factor_name": [f"FACTOR{i}" for i in range(n)],
        "IC_mean": np.random.randn(n) * 0.01,
        "IC_std": np.abs(np.random.randn(n) * 0.03) + 0.01,
        "IC_IR": np.random.randn(n) * 0.08,
        "RankIC_mean": np.random.randn(n) * 0.008,
        "RankIC_std": np.abs(np.random.randn(n) * 0.02) + 0.01,
        "RankIC_IR": np.random.randn(n) * 0.12,
        "IC_win_rate": np.random.uniform(0.3, 0.7, n),
        "RankIC_win_rate": np.random.uniform(0.3, 0.7, n),
        "LS_return_mean": np.random.randn(n) * 0.002,
        "LS_Sharpe": np.random.randn(n) * 0.1,
    })


def _make_model_results(n=5, seed=42):
    import numpy as np
    np.random.seed(seed)
    return pd.DataFrame({
        "model": [f"MODEL{i}" for i in range(n)],
        "type": ["Tree"] * n,
        "score": np.random.randn(n) * 0.01 + 0.02,
        "ic": np.random.randn(n) * 0.01 + 0.01,
        "rank_ic": np.random.randn(n) * 0.008 + 0.008,
        "rank_ic_ir": np.random.randn(n) * 0.08 + 0.05,
    })


class TestFactorStore:
    def test_save_and_load(self):
        metrics = _make_metrics(10)
        run_dir = save_factor_run(
            metrics,
            metadata={"market": "csi300", "test": True},
            factor_list=metrics["factor_name"].tolist(),
        )

        data = load_run(run_dir)
        assert "metrics" in data
        assert "metadata" in data
        assert "factor_list" in data
        assert len(data["metrics"]) == 10
        assert data["metadata"]["market"] == "csi300"
        assert len(data["factor_list"]) == 10

    def test_save_with_selection(self):
        metrics = _make_metrics(10)
        selected = metrics.head(5)
        dropped = metrics.tail(5)
        run_dir = save_factor_run(
            metrics,
            selected_df=selected,
            dropped_df=dropped,
            metadata={"action": "select"},
            factor_list=selected["factor_name"].tolist(),
        )

        data = load_run(run_dir)
        assert data["selected"] is not None
        assert data["dropped"] is not None
        assert len(data["selected"]) == 5
        assert len(data["dropped"]) == 5

    def test_list_runs(self):
        metrics = _make_metrics(5)
        save_factor_run(metrics, metadata={"market": "csi300"},
                         factor_list=metrics["factor_name"].tolist())

        runs = list_runs()
        assert len(runs) >= 1
        assert runs[0]["market"] == "csi300"


class TestModelStore:
    def test_save_and_load(self):
        results = _make_model_results(5)
        run_dir = save_model_run(
            results,
            metadata={"market": "csi300", "label": 1},
            factor_source="alpha158_full",
        )

        data = load_model_run(run_dir)
        assert "results" in data
        assert "metadata" in data
        assert len(data["results"]) == 5
        assert data["metadata"]["market"] == "csi300"
        assert data["factor_source"] == "alpha158_full"

    def test_list_model_runs(self):
        results = _make_model_results(3)
        save_model_run(results, metadata={"market": "csi300"})

        runs = list_model_runs()
        assert len(runs) >= 1
        assert runs[0]["market"] == "csi300"
