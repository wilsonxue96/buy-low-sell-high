"""Predictable weighted model ensembles used by the training artifact."""

from __future__ import annotations

from typing import Any, Iterable

import pandas as pd


class WeightedEnsembleModel:
    """A serializable prediction wrapper for already-fitted child models."""

    def __init__(self, models: Iterable[tuple[str, Any, float]]) -> None:
        entries = tuple(models)
        if len(entries) < 2:
            raise ValueError("an ensemble requires at least two models")
        total = sum(float(weight) for _, _, weight in entries)
        if total <= 0:
            raise ValueError("ensemble weights must have a positive sum")
        self.models = tuple((name, model, float(weight) / total) for name, model, weight in entries)

    def predict(self, dataset: object, segment: str = "test") -> pd.Series:
        combined: pd.Series | None = None
        for _, model, weight in self.models:
            try:
                prediction = model.predict(dataset, segment=segment)
            except TypeError:
                prediction = model.predict(dataset)
            if not isinstance(prediction, pd.Series):
                prediction = pd.Series(prediction)
            weighted = prediction * weight
            combined = weighted if combined is None else combined.add(weighted, fill_value=0)
        if combined is None:
            raise RuntimeError("ensemble produced no predictions")
        return combined

    def get_feature_importance(self) -> pd.Series:
        """Return the weighted gain importance when child models expose it."""
        combined: pd.Series | None = None
        for _, model, weight in self.models:
            if not hasattr(model, "get_feature_importance"):
                continue
            importance = model.get_feature_importance() * weight
            combined = importance if combined is None else combined.add(importance, fill_value=0)
        return combined if combined is not None else pd.Series(dtype=float)


__all__ = ["WeightedEnsembleModel"]
