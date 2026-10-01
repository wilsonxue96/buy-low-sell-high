"""Point-in-time tradability panel construction."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..contracts.panel import TradabilityPanel, normalize_panel


def build_tradability_panel(
    prices: pd.DataFrame,
    *,
    limit_up_pct: float = 9.9,
    limit_down_pct: float = -9.9,
) -> TradabilityPanel:
    """Build buy/sell/price availability flags from a price panel.

    Missing prices are explicitly untradable. If pct_change is absent it is
    derived within instrument from close; the first observation is left
    without a limit flag rather than being treated as a zero return.
    """
    panel = normalize_panel(prices)
    if "close" not in panel.columns:
        raise ValueError("price panel must contain close")
    frame = panel.copy()
    close = pd.to_numeric(frame["close"], errors="coerce")
    price_available = close.notna() & np.isfinite(close) & (close > 0)
    if "pct_change" in frame.columns:
        pct = pd.to_numeric(frame["pct_change"], errors="coerce")
    else:
        pct = close.groupby(level="instrument", sort=False).pct_change() * 100
    suspended = pd.Series(False, index=frame.index)
    suspension_column = "suspended" if "suspended" in frame.columns else "paused"
    if suspension_column in frame.columns:
        suspended = frame[suspension_column].fillna(True).astype(bool)
    limit_up = (
        frame["limit_up"].fillna(False).astype(bool)
        if "limit_up" in frame.columns
        else pct >= limit_up_pct
    )
    limit_down = (
        frame["limit_down"].fillna(False).astype(bool)
        if "limit_down" in frame.columns
        else pct <= limit_down_pct
    )
    result = pd.DataFrame(index=frame.index)
    result["pct_change"] = pct.astype(float)
    result["price_available"] = price_available.astype(bool)
    result["can_buy"] = (price_available & ~suspended & ~limit_up).astype(bool)
    result["can_sell"] = (price_available & ~suspended & ~limit_down).astype(bool)
    result["reason"] = np.select(
        [~price_available, suspended, limit_up, limit_down],
        ["missing_price", "suspended", "limit_up", "limit_down"],
        default="tradable",
    )
    return TradabilityPanel(result)


__all__ = ["build_tradability_panel"]
