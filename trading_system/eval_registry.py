"""
Evaluation Registry

Provides registered evaluation functions for model training and validation.
"""

import sys
from typing import Callable, Dict, Tuple

import pandas as pd

# Import eval functions from model_trainer
from .model_trainer import (
    mse_eval,
    ic_eval,
    rank_ic_eval,
    rank_ic_with_details,
    ic_with_details,
    ic_ir_eval,
    rank_ic_ir_eval,
)

EVAL_DESCRIPTIONS: Dict[str, str] = {
    "mse": "Negative Mean Squared Error (higher is better, 0 = perfect)",
    "ic": "Pearson Information Coefficient (mean daily cross-sectional correlation)",
    "ic_ir": "IC Information Ratio (mean IC / std IC — stability-adjusted)",
    "rank_ic": "Rank Information Coefficient (mean daily Spearman correlation)",
    "rank_ic_ir": "Rank IC Information Ratio (mean Rank IC / std — stability-adjusted)",
}


_eval_registry: Dict[str, Callable] = {}


def register_eval(name: str, func: Callable, description: str = "") -> None:
    """Register an evaluation function.

    Args:
        name: Metric name (e.g., "ic", "mse", "rank_ic").
        func: Callable(pred: pd.Series, label: pd.Series) -> float.
        description: Human-readable description of the metric.
    """
    _eval_registry[name] = func
    if description:
        EVAL_DESCRIPTIONS[name] = description


def get_eval_for_task(task_type: str, metric_name: str | None = None) -> Callable:
    """
    Get evaluation function for the given task type or explicit metric.

    Parameters:
    - task_type: string. "cross_sectional" -> rank_ic, otherwise ic.
    - metric_name: optional explicit metric name override.

    Returns:
    - Callable(pred, label) -> float
    """
    if metric_name:
        if metric_name not in _eval_registry:
            raise ValueError(f"Unknown eval: {metric_name}. Available: {list(_eval_registry.keys())}")
        return _eval_registry[metric_name]

    task_lower = task_type.lower()
    if "cross" in task_lower or "ranking" in task_lower:
        return rank_ic_eval
    return ic_eval


def compute_eval_details(pred: pd.Series, label: pd.Series, metric_name: str):
    """Compute evaluation with detailed results."""
    if metric_name == "rank_ic":
        details = rank_ic_with_details(pred, label)
        return {
            "score": details["mean_rank_ic"],
            "std": details["rank_ic_std"],
            "ir": details["rank_ic_ir"],
            "valid_days": details["valid_days"],
            "daily_ics": details["daily_ics"],
            "metric": "rank_ic",
        }
    if metric_name == "rank_ic_ir":
        details = rank_ic_with_details(pred, label)
        return {
            "score": details["rank_ic_ir"],
            "mean": details["mean_rank_ic"],
            "std": details["rank_ic_std"],
            "valid_days": details["valid_days"],
            "daily_ics": details["daily_ics"],
            "metric": "rank_ic_ir",
        }
    if metric_name == "ic":
        details = ic_with_details(pred, label)
        return {
            "score": details["mean_ic"],
            "std": details["ic_std"],
            "ir": details["ic_ir"],
            "valid_days": details["valid_days"],
            "daily_ics": details["daily_ics"],
            "metric": "ic",
        }
    if metric_name == "ic_ir":
        details = ic_with_details(pred, label)
        return {
            "score": details["ic_ir"],
            "mean": details["mean_ic"],
            "std": details["ic_std"],
            "valid_days": details["valid_days"],
            "daily_ics": details["daily_ics"],
            "metric": "ic_ir",
        }
    func = _eval_registry.get(metric_name, ic_eval)
    return {"score": func(pred, label), "metric": metric_name}


# Pre-register built-in evals
register_eval("mse", mse_eval, EVAL_DESCRIPTIONS["mse"])
register_eval("ic", ic_eval, EVAL_DESCRIPTIONS["ic"])
register_eval("ic_ir", ic_ir_eval, EVAL_DESCRIPTIONS["ic_ir"])
register_eval("rank_ic", rank_ic_eval, EVAL_DESCRIPTIONS["rank_ic"])
register_eval("rank_ic_ir", rank_ic_ir_eval, EVAL_DESCRIPTIONS["rank_ic_ir"])


__all__ = [
    "register_eval",
    "get_eval_for_task",
    "compute_eval_details",
    "mse_eval",
    "ic_eval",
    "rank_ic_eval",
    "rank_ic_with_details",
]
