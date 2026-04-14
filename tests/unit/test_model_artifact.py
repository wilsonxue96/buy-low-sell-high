"""Unit tests for model artifact."""
import sys
import os
import tempfile
import pickle
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from trading_system.model_artifact import (
    ModelArtifact, save_artifact, load_artifact,
    load_model_compat, artifact_to_dict,
)

# Shared test fixture
def _make_artifact(**overrides):
    defaults = dict(
        model={"mock": True},
        model_name="LGBM",
        task_type="cross_sectional",
        market="csi300",
        label_expr="default",
        eval_metric="ic",
        train_start="2016-01-04",
        train_end="2024-12-30",
        valid_start="2025-01-02",
        valid_end="2025-06-30",
        test_start="2025-07-01",
        test_end="2025-12-31",
    )
    defaults.update(overrides)
    return ModelArtifact(**defaults)


class TestModelArtifact:
    def test_create(self):
        a = _make_artifact(model_name="LGBM")
        assert a.model_name == "LGBM"
        assert a.version == "3.0"


class TestSaveLoadArtifact:
    def test_roundtrip(self):
        a = _make_artifact(task_type="cross_sectional")
        with tempfile.NamedTemporaryFile(suffix=".pkl", delete=False) as f:
            path = f.name
        try:
            save_artifact(a, path)
            loaded = load_artifact(path)
            assert loaded.model_name == "LGBM"
            assert loaded.task_type == "cross_sectional"
        finally:
            os.unlink(path)

    def test_2016_data_range(self):
        """Verify model artifacts can reference 2016+ training data."""
        a = _make_artifact(train_start="2016-06-01", train_end="2024-12-31")
        assert a.train_start.startswith("2016")
        assert a.train_end.startswith("2024")

    def test_load_nonexistent(self):
        try:
            load_artifact("/nonexistent/path.pkl")
            assert False, "Should raise FileNotFoundError"
        except FileNotFoundError:
            pass


class TestLoadModelCompat:
    def test_legacy_bare_model(self):
        """Load a bare pickle (old format)."""
        with tempfile.NamedTemporaryFile(suffix=".pkl", delete=False) as f:
            path = f.name
        try:
            with open(path, "wb") as f:
                pickle.dump({"mock": "model"}, f)
            model, artifact = load_model_compat(path)
            assert model == {"mock": "model"}
            assert artifact is None
        finally:
            os.unlink(path)

    def test_new_artifact(self):
        """Load new ModelArtifact format."""
        a = _make_artifact(task_type="cross_sectional")
        with tempfile.NamedTemporaryFile(suffix=".pkl", delete=False) as f:
            path = f.name
        try:
            save_artifact(a, path)
            model, artifact = load_model_compat(path)
            assert model == {"mock": True}
            assert artifact is not None
            assert artifact.model_name == "LGBM"
        finally:
            os.unlink(path)

    def test_dict_format(self):
        """Load intermediate dict format."""
        d = {
            "model": {"mock": True},
            "model_name": "XGB",
            "task_type": "cross_sectional",
            "market": "csi300",
            "label_expr": "default",
            "eval_method": "ic",
            "train_start": "2016-06-01",
            "train_end": "2024-12-31",
            "valid_start": "2025-01-01",
            "valid_end": "2025-06-30",
            "test_start": "2025-07-01",
            "test_end": "2025-12-31",
        }
        with tempfile.NamedTemporaryFile(suffix=".pkl", delete=False) as f:
            path = f.name
        try:
            with open(path, "wb") as f:
                pickle.dump(d, f)
            model, artifact = load_model_compat(path)
            assert model == {"mock": True}
            assert artifact is not None
            assert artifact.model_name == "XGB"
        finally:
            os.unlink(path)


class TestArtifactToDict:
    def test_excludes_model(self):
        a = _make_artifact(model={"secret": True})
        d = artifact_to_dict(a)
        assert "model" not in d
        assert d["model_name"] == "LGBM"
