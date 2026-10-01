"""Pure risk overlays applied after stock selection and before execution."""

from __future__ import annotations

from typing import Iterable

import pandas as pd

from ..contracts.panel import TargetWeightPanel, normalize_panel, validate_panel


def apply_risk_overlay(
    targets: TargetWeightPanel | pd.DataFrame,
    *,
    max_gross_exposure: float = 1.0,
    cash_buffer: float = 0.0,
    single_name_cap: float | None = None,
    allowed_instruments: Iterable[str] | None = None,
    halted: bool = False,
) -> TargetWeightPanel:
    """Apply deterministic portfolio-level constraints to target weights."""
    if isinstance(targets, TargetWeightPanel):
        frame = targets.frame.copy()
    else:
        frame = normalize_panel(targets)
        validate_panel(frame, required_columns=("target_weight",))
        if frame["target_weight"].isna().any() or (frame["target_weight"] < 0).any():
            raise ValueError("target weights must be non-negative and non-null")
    if halted or frame.empty:
        frame["target_weight"] = 0.0
        return TargetWeightPanel(frame)
    if not 0 <= cash_buffer < 1:
        raise ValueError("cash_buffer must be in [0, 1)")
    if max_gross_exposure < 0:
        raise ValueError("max_gross_exposure cannot be negative")
    if single_name_cap is not None and single_name_cap < 0:
        raise ValueError("single_name_cap cannot be negative")
    allowed = None if allowed_instruments is None else {str(item) for item in allowed_instruments}
    if allowed is not None:
        frame = frame.loc[frame.index.get_level_values("instrument").isin(allowed)].copy()
    if single_name_cap is not None:
        frame["target_weight"] = frame["target_weight"].clip(upper=single_name_cap)
    maximum = min(float(max_gross_exposure), 1.0 - float(cash_buffer))
    for _, group in frame.groupby(level="datetime", sort=False):
        total = float(group["target_weight"].sum())
        if total > maximum and total > 0:
            frame.loc[group.index, "target_weight"] *= maximum / total
    return TargetWeightPanel(frame)


def apply_strategy_spec_overlay(
    targets: TargetWeightPanel,
    parameters: dict[str, object] | None,
) -> TargetWeightPanel:
    """Apply optional overlay keys carried by ``StrategySpec.parameters``."""
    values = dict(parameters or {})
    allowed = values.get("allowed_instruments")
    return apply_risk_overlay(
        targets,
        max_gross_exposure=float(values.get("max_gross_exposure", 1.0)),
        cash_buffer=float(values.get("cash_buffer", 0.0)),
        single_name_cap=(
            float(values["single_name_cap"])
            if values.get("single_name_cap") is not None
            else None
        ),
        allowed_instruments=allowed if isinstance(allowed, (list, tuple, set)) else None,
        halted=bool(values.get("halted", False)),
    )


__all__ = ["apply_risk_overlay", "apply_strategy_spec_overlay"]
