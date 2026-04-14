"""Regression tests — backward compatibility for model artifacts."""
import sys
import os
import tempfile
import pickle
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from trading_system.model_artifact import load_model_compat


class TestLegacyModelCompat:
    def test_bare_pickle(self):
        """Old model.pkl format (bare dict or model object)."""
        with tempfile.NamedTemporaryFile(suffix=".pkl", delete=False) as f:
            path = f.name
        try:
            with open(path, "wb") as f:
                pickle.dump({"mock_model": True}, f)
            model, artifact = load_model_compat(path)
            assert model == {"mock_model": True}
            assert artifact is None
        finally:
            os.unlink(path)
