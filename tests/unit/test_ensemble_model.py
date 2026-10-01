"""Tests for serializable weighted ensemble predictions."""

from __future__ import annotations

import pandas as pd

from trading_system.models.ensemble import WeightedEnsembleModel


class _Model:
    def __init__(self, values: list[float]) -> None:
        self.values = values

    def predict(self, dataset: object, segment: str = "test") -> pd.Series:
        return pd.Series(self.values, index=pd.Index(["A", "B"]))


def test_ensemble_predicts_after_serialization_shape() -> None:
    model = WeightedEnsembleModel(
        [("left", _Model([1.0, 3.0]), 1.0), ("right", _Model([3.0, 1.0]), 3.0)]
    )

    prediction = model.predict(object(), segment="valid")

    assert prediction.to_dict() == {"A": 2.5, "B": 1.5}
