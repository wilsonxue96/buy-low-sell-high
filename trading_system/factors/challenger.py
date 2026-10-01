"""Factor Family Challenger v1 primitives.

This module is intentionally narrower than :mod:`quant_edge`.  It contains
only the four factor families specified by ``task.md`` and gives every
definition one stable meaning for the formal experiment:

* F1: market-model residual dynamics;
* F2: path quality / information discreteness;
* F3: low risk and lottery exposure;
* F4: liquidity.

All time-series operations are instrument-local and trailing.  Missing data is
represented by ``NaN``; the generator never fills with cross-sectional values
and never drops rows.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Mapping

import numpy as np
import pandas as pd

from .ops import (
    align_date_series,
    group_pct_change,
    group_rolling,
    group_rolling_pair,
    group_shift,
    rolling_market_residual,
)


FAMILY_FEATURES: dict[str, tuple[str, ...]] = {
    "F1": ("RESMOM20", "RESMOM40", "RESMOM60", "RESREV5", "RESREV10"),
    "F2": ("FIP_ID20", "FIP_ID40", "POS_RATIO20"),
    "F3": ("VOL20", "VOL60", "IVOL20", "IVOL60", "MAX20"),
    "F4": ("AMIHUD20", "TURN20", "TURN_PERSIST20"),
}


@dataclass(frozen=True)
class ChallengerConfig:
    """Frozen formula parameters recorded in the factor manifest."""

    residual_estimation_window: int = 60
    residual_min_obs: int = 40
    residual_include_intercept: bool = True
    rolling_min_periods_policy: str = "full_window"
    turnover_persistence_window: int = 20
    turnover_min_valid_pairs: int = 5
    volatility_ddof: int = 1
    return_price_field: str = "close"
    adjustment_type: str = "as_supplied_unverified"
    amount_unit: str = "yuan"
    amount_scale: float = 1.0
    missing_policy: str = "native_nan_no_row_drop"

    def __post_init__(self) -> None:
        if self.residual_min_obs > self.residual_estimation_window:
            raise ValueError("residual_min_obs cannot exceed residual_estimation_window")
        if self.volatility_ddof < 0:
            raise ValueError("volatility_ddof cannot be negative")
        if self.turnover_min_valid_pairs < 2:
            raise ValueError("turnover_min_valid_pairs must be at least two")


def all_challenger_features() -> tuple[str, ...]:
    """Return factor names in deterministic family/task order."""
    return tuple(name for family in FAMILY_FEATURES.values() for name in family)


def family_feature_names(family: str) -> tuple[str, ...]:
    """Return the requested family names or fail on a typo."""
    try:
        return FAMILY_FEATURES[family]
    except KeyError as exc:
        raise ValueError(f"unknown challenger family: {family}") from exc


def _empty_series(index: pd.MultiIndex, name: str) -> pd.Series:
    return pd.Series(np.nan, index=index, name=name, dtype=float)


def _required_series(frame: pd.DataFrame, name: str) -> pd.Series:
    if name in frame.columns:
        return frame[name].astype(float)
    return pd.Series(np.nan, index=frame.index, name=name, dtype=float)


def _market_close_series(
    market_index: pd.Series | pd.DataFrame | None,
) -> pd.Series | None:
    """Normalize a benchmark close series without inventing a benchmark."""
    if market_index is None:
        return None
    if isinstance(market_index, pd.DataFrame):
        if "close" not in market_index.columns:
            return None
        values = market_index["close"]
    else:
        values = market_index
    if not isinstance(values.index, pd.MultiIndex):
        result = values.copy()
        result.index = pd.to_datetime(result.index)
        return result.groupby(level=0).mean().sort_index()
    names = list(values.index.names)
    date_level = "date" if "date" in names else "datetime" if "datetime" in names else 0
    result = values.groupby(level=date_level).mean()
    result.index = pd.to_datetime(result.index)
    return result.sort_index()


def market_return_from_close(
    market_index: pd.Series | pd.DataFrame | None,
) -> pd.Series | None:
    """Convert an external benchmark close series to daily returns."""
    close = _market_close_series(market_index)
    if close is None:
        return None
    return close.pct_change(fill_method=None).replace([np.inf, -np.inf], np.nan)


def residual_return(
    returns: pd.Series,
    market_returns: pd.Series,
    *,
    window: int = 60,
    min_obs: int = 40,
    include_intercept: bool = True,
) -> pd.Series:
    """Public wrapper for the shared F1/F3 residual primitive."""
    if isinstance(returns.index, pd.MultiIndex):
        aligned_market = align_date_series(market_returns, returns.index)
    else:
        aligned_market = market_returns.reindex(returns.index)
    return rolling_market_residual(
        returns,
        aligned_market,
        window,
        min_obs=min_obs,
        include_intercept=include_intercept,
    )


class ChallengerFactorGenerator:
    """Generate the exactly specified F1--F4 factor families."""

    def __init__(
        self,
        price_panel: pd.DataFrame,
        *,
        market_index: pd.Series | pd.DataFrame | None = None,
        market_return: pd.Series | None = None,
        config: ChallengerConfig | None = None,
    ) -> None:
        if not isinstance(price_panel.index, pd.MultiIndex) or price_panel.index.nlevels < 2:
            raise TypeError("price_panel must use a two-level MultiIndex")
        if "close" not in price_panel.columns:
            raise KeyError("price_panel must contain close")
        if market_index is not None and market_return is not None:
            raise ValueError("provide market_index or market_return, not both")
        self.price_panel = price_panel
        self.config = config or ChallengerConfig()
        self.close = _required_series(price_panel, "close")
        self.amount = _required_series(price_panel, "amount")
        self.turnover = _required_series(price_panel, "turnover")
        if market_return is not None:
            self.market_return = market_return.copy()
        else:
            self.market_return = market_return_from_close(market_index)

    @property
    def daily_return(self) -> pd.Series:
        """The one shared daily return definition for all families."""
        return group_pct_change(self.close).replace([np.inf, -np.inf], np.nan)

    @property
    def residual(self) -> pd.Series:
        """Shared causal residual series used by F1 and F3."""
        if self.market_return is None:
            return _empty_series(self.close.index, "residual")
        return residual_return(
            self.daily_return,
            self.market_return,
            window=self.config.residual_estimation_window,
            min_obs=self.config.residual_min_obs,
            include_intercept=self.config.residual_include_intercept,
        ).rename("residual")

    def compute_family(self, family: str) -> pd.DataFrame:
        """Compute one family, retaining all requested columns in order."""
        if family == "F1":
            result = self._compute_f1()
        elif family == "F2":
            result = self._compute_f2()
        elif family == "F3":
            result = self._compute_f3()
        elif family == "F4":
            result = self._compute_f4()
        else:
            raise ValueError(f"unknown challenger family: {family}")
        return result.loc[:, list(FAMILY_FEATURES[family])].replace([np.inf, -np.inf], np.nan)

    def compute_all(self) -> pd.DataFrame:
        """Compute F1--F4 in deterministic column order."""
        frames = [self.compute_family(family) for family in FAMILY_FEATURES]
        return pd.concat(frames, axis=1).loc[:, list(all_challenger_features())]

    def coverage(self, frame: pd.DataFrame | None = None) -> pd.DataFrame:
        """Return deterministic row coverage and missing reason metadata."""
        values = self.compute_all() if frame is None else frame
        rows: list[dict[str, Any]] = []
        for family, names in FAMILY_FEATURES.items():
            for name in names:
                series = values[name]
                if series.notna().any():
                    reason = "available"
                elif family == "F1" or name.startswith("IVOL"):
                    reason = "market_benchmark_return_unavailable"
                elif name == "TURN20":
                    reason = "turnover_field_unavailable"
                elif name == "TURN_PERSIST20":
                    reason = "missing_or_constant_turnover_pairs"
                elif name.startswith("AMIHUD"):
                    reason = "amount_field_unavailable_or_nonpositive"
                else:
                    reason = "insufficient_history_or_missing_input"
                rows.append({
                    "family": family,
                    "factor_name": name,
                    "valid_ratio": float(series.notna().mean()),
                    "n_valid": int(series.notna().sum()),
                    "n_rows": int(len(series)),
                    "missing_reason": reason,
                })
        return pd.DataFrame(rows)

    def metadata(self) -> dict[str, Any]:
        """Return formula configuration for a machine-readable manifest."""
        return {
            "config": asdict(self.config),
            "factor_definitions": factor_definitions(self.config),
            "families": {family: list(names) for family, names in FAMILY_FEATURES.items()},
            "market_return_available": self.market_return is not None,
            "return_price_field": self.config.return_price_field,
            "adjustment_type": self.config.adjustment_type,
            "amount_unit": self.config.amount_unit,
        }

    def _rolling_sum(self, values: pd.Series, window: int) -> pd.Series:
        return group_rolling(values, window, "sum", min_periods=window)

    def _compute_f1(self) -> pd.DataFrame:
        residual = self.residual
        result: dict[str, pd.Series] = {}
        for window in (20, 40, 60):
            result[f"RESMOM{window}"] = self._rolling_sum(residual, window)
        result["RESREV5"] = -self._rolling_sum(residual, 5)
        result["RESREV10"] = -self._rolling_sum(residual, 10)
        return pd.DataFrame(result, index=self.close.index)

    def _compute_f2(self) -> pd.DataFrame:
        returns = self.daily_return
        valid = returns.notna().astype(float)
        positive = returns.where(returns > 0)
        negative = returns.where(returns < 0)
        result: dict[str, pd.Series] = {}
        for window in (20, 40):
            pret = group_rolling(
                (returns + 1.0),
                window,
                lambda rolling: rolling.apply(np.prod, raw=True),
                min_periods=window,
            ) - 1.0
            valid_count = group_rolling(valid, window, "sum", min_periods=window)
            p_pos = group_rolling(positive.notna().astype(float), window, "sum", min_periods=window)
            p_neg = group_rolling(negative.notna().astype(float), window, "sum", min_periods=window)
            # A zero return is valid in the denominator but belongs to neither
            # sign bucket, hence the explicit valid_count denominator.
            p_pos = p_pos / valid_count.replace(0, np.nan)
            p_neg = p_neg / valid_count.replace(0, np.nan)
            result[f"FIP_ID{window}"] = np.sign(pret) * (p_neg - p_pos)
        p_pos20 = group_rolling(
            positive.notna().astype(float), 20, "sum", min_periods=20
        )
        valid20 = group_rolling(valid, 20, "sum", min_periods=20)
        result["POS_RATIO20"] = p_pos20 / valid20.replace(0, np.nan)
        return pd.DataFrame(result, index=self.close.index)

    def _compute_f3(self) -> pd.DataFrame:
        returns = self.daily_return
        residual = self.residual
        result: dict[str, pd.Series] = {}
        for window in (20, 60):
            result[f"VOL{window}"] = group_rolling(
                returns, window, "std", min_periods=window
            )
            result[f"IVOL{window}"] = group_rolling(
                residual, window, "std", min_periods=window
            )
        result["MAX20"] = group_rolling(returns, 20, "max", min_periods=20)
        return pd.DataFrame(result, index=self.close.index)

    def _compute_f4(self) -> pd.DataFrame:
        returns = self.daily_return
        amount = self.amount.where(self.amount > 0)
        amihud_daily = (returns.abs() / (amount * self.config.amount_scale)).replace(
            [np.inf, -np.inf], np.nan
        )
        turn = self.turnover.where(self.turnover > 0)
        result = {
            "AMIHUD20": group_rolling(amihud_daily, 20, "mean", min_periods=20),
            "TURN20": group_rolling(turn, 20, "mean", min_periods=20),
            "TURN_PERSIST20": group_rolling_pair(
                turn,
                group_shift(turn, 1),
                self.config.turnover_persistence_window,
                "corr",
                min_periods=self.config.turnover_min_valid_pairs,
            ),
        }
        return pd.DataFrame(result, index=self.close.index)


def factor_definitions(config: ChallengerConfig | None = None) -> dict[str, dict[str, Any]]:
    """Return auditable formula definitions for all 18 primitives."""
    cfg = config or ChallengerConfig()
    base = {
        "input_fields": ["close"],
        "return_price_field": cfg.return_price_field,
        "adjustment_type": cfg.adjustment_type,
        "missing_policy": cfg.missing_policy,
        "expected_sign": "not hard-coded; raw primitive passed to LightGBM",
    }
    definitions: dict[str, dict[str, Any]] = {}
    for name in FAMILY_FEATURES["F1"]:
        window = int(name.replace("RESMOM", "").replace("RESREV", ""))
        definitions[name] = {
            **base,
            "family": "F1",
            "formula": (
                "sum(epsilon[t-window+1:t])" if name.startswith("RESMOM")
                else "-sum(epsilon[t-window+1:t])"
            ),
            "window": window,
            "min_periods": window,
            "data_dependencies": ["external_market_return"],
            "residual_specification": {
                "estimation_window": cfg.residual_estimation_window,
                "min_obs": cfg.residual_min_obs,
                "include_intercept": cfg.residual_include_intercept,
            },
        }
    for name in ("FIP_ID20", "FIP_ID40"):
        window = int(name[-2:])
        definitions[name] = {
            **base,
            "family": "F2",
            "formula": "sign(PRET_N) * (P_neg - P_pos)",
            "window": window,
            "min_periods": window,
            "data_dependencies": ["close"],
        }
    definitions["POS_RATIO20"] = {
        **base,
        "family": "F2",
        "formula": "sum(I(r>0)) / N_valid",
        "window": 20,
        "min_periods": 20,
        "data_dependencies": ["close"],
    }
    for name in ("VOL20", "VOL60"):
        window = int(name[-2:])
        definitions[name] = {
            **base,
            "family": "F3",
            "formula": "std(r[t-window+1:t])",
            "window": window,
            "min_periods": window,
            "ddof": cfg.volatility_ddof,
            "data_dependencies": ["close"],
        }
    for name in ("IVOL20", "IVOL60"):
        window = int(name[-2:])
        definitions[name] = {
            **base,
            "family": "F3",
            "formula": "std(epsilon[t-window+1:t])",
            "window": window,
            "min_periods": window,
            "ddof": cfg.volatility_ddof,
            "data_dependencies": ["close", "external_market_return"],
            "residual_specification": {
                "estimation_window": cfg.residual_estimation_window,
                "min_obs": cfg.residual_min_obs,
                "include_intercept": cfg.residual_include_intercept,
            },
        }
    definitions["MAX20"] = {
        **base,
        "family": "F3",
        "formula": "max(r[t-19:t])",
        "window": 20,
        "min_periods": 20,
        "data_dependencies": ["close"],
        "limit_adjusted_MAX": "not implemented",
    }
    definitions["AMIHUD20"] = {
        **base,
        "family": "F4",
        "formula": "mean(abs(r[t-19:t]) / Amount[t-19:t])",
        "window": 20,
        "min_periods": 20,
        "input_fields": ["close", "amount"],
        "amount_unit": cfg.amount_unit,
        "amount_scale": cfg.amount_scale,
        "data_dependencies": ["close", "amount"],
    }
    definitions["TURN20"] = {
        **base,
        "family": "F4",
        "formula": "mean(turnover[t-19:t])",
        "window": 20,
        "min_periods": 20,
        "input_fields": ["turnover"],
        "data_dependencies": ["point_in_time_turnover"],
    }
    definitions["TURN_PERSIST20"] = {
        **base,
        "family": "F4",
        "formula": "corr(turnover[t-19:t], turnover[t-20:t-1])",
        "window": cfg.turnover_persistence_window,
        "min_valid_pairs": cfg.turnover_min_valid_pairs,
        "input_fields": ["turnover"],
        "data_dependencies": ["point_in_time_turnover"],
    }
    return definitions


__all__ = [
    "ChallengerConfig",
    "ChallengerFactorGenerator",
    "FAMILY_FEATURES",
    "all_challenger_features",
    "factor_definitions",
    "family_feature_names",
    "market_return_from_close",
    "residual_return",
]
