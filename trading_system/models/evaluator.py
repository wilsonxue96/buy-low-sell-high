"""Paired OOF model comparison utilities."""

from __future__ import annotations

import pandas as pd

from .runner import validate_oof_frame


def compare_oof_predictions(left: pd.DataFrame, right: pd.DataFrame) -> dict[str, float | str | int]:
    """Compare two models only when their OOF index is exactly shared."""
    left_frame, left_hash = validate_oof_frame(left)
    right_frame, right_hash = validate_oof_frame(right)
    if left_hash != right_hash:
        raise ValueError("OOF index is incompatible; paired comparison is not valid")
    key = ["fold", "date", "instrument"]
    if "seed" in left_frame.columns and "seed" in right_frame.columns:
        key.insert(1, "seed")
    left_labels = left_frame[key + ["label"]].sort_values(key).reset_index(drop=True)
    right_labels = right_frame[key + ["label"]].sort_values(key).reset_index(drop=True)
    if not left_labels["label"].equals(right_labels["label"]):
        raise ValueError("OOF labels are incompatible; paired comparison is not valid")
    merged = left_frame[key + ["prediction", "label"]].merge(
        right_frame[key + ["prediction"]],
        on=key,
        suffixes=("_left", "_right"),
        validate="one_to_one",
    )
    daily: list[float] = []
    for _, group in merged.groupby("date", sort=True):
        valid = group.dropna(subset=["prediction_left", "prediction_right", "label"])
        if len(valid) < 2:
            continue
        left_rank = valid["prediction_left"].rank(method="average")
        right_rank = valid["prediction_right"].rank(method="average")
        label_rank = valid["label"].rank(method="average")
        left_ic = left_rank.corr(label_rank)
        right_ic = right_rank.corr(label_rank)
        if pd.notna(left_ic) and pd.notna(right_ic):
            daily.append(float(right_ic - left_ic))
    delta = merged["prediction_right"] - merged["prediction_left"]
    return {
        "oof_index_hash": left_hash,
        "n_rows": int(len(merged)),
        "prediction_delta_mean": float(delta.mean()),
        "prediction_delta_std": float(delta.std(ddof=1)) if len(delta) > 1 else 0.0,
        "daily_rank_ic_delta": float(sum(daily) / len(daily)) if daily else 0.0,
        "n_days": int(len(daily)),
    }


__all__ = ["compare_oof_predictions"]
