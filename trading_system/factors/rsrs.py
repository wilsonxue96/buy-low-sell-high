"""
RSRS (Resistance Support Relative Strength) Factor Family

Implements the RSRS factor family for A-share cross-sectional stock selection.
Originally a timing/market-regime factor, here adapted for cross-sectional use.

Factor Definitions:
    For each stock, on each date, regress past N days of high on low:
        high_t = alpha + beta * low_t + eps_t

    From this regression:
    - RSRS_BETA_N:   Raw slope beta = cov(high, low) / var(low)
    - RSRS_R2_N:     R² = beta² * var(low) / var(high)
    - RSRS_Z_N_M:    Beta z-score relative to past M days' distribution
    - RSRSN_N_M:     Corrected standard score = RSRS_Z * R²
    - RSRS_RIGHT_N_M: Right-skew corrected = RSRS_Z * beta * R²

Parameter Groups:
    - N=18, M=600 (primary)
    - N=16, M=300 (robustness)
    - N=20, M=500 (robustness)

All computations use vectorized pandas rolling operations for speed.

Usage:
    from trading_system.factors.rsrs import RSRSFactorGenerator

    rsrs_gen = RSRSFactorGenerator(price_df)
    rsrs_factors = rsrs_gen.compute_all()
"""

import numpy as np
import pandas as pd

from .ops import group_rolling, group_rolling_pair


class RSRSFactorGenerator:
    """Compute RSRS factor family from raw OHLCV data."""

    def __init__(self, price_df: pd.DataFrame):
        """
        Args:
            price_df: MultiIndex DataFrame (date, instrument) with columns
                      open, close, high, low, volume, amount, ...
                      Must have at least 'high' and 'low' columns.
        """
        self.price_df = price_df
        self.high = price_df["high"]
        self.low = price_df["low"]
        self.close = price_df["close"]

    def compute_all(self) -> pd.DataFrame:
        """Compute all RSRS factor variants.

        Returns:
            DataFrame with same MultiIndex as price_df, one column per factor.
        """
        results = {}

        # === Primary parameter group: N=18, M=600 ===
        beta_18 = self._compute_beta_r2(18)
        r2_18 = self._compute_beta_r2(18, stat="r2")
        results["RSRS_BETA_18"] = beta_18
        results["RSRS_R2_18"] = r2_18

        z_18_600 = self._compute_z_score(beta_18, 600)
        results["RSRS_Z_18_600"] = z_18_600
        results["RSRSN_18_600"] = z_18_600 * r2_18
        results["RSRS_RIGHT_18_600"] = z_18_600 * beta_18 * r2_18

        # === Robustness group: N=16, M=300 ===
        beta_16 = self._compute_beta_r2(16)
        r2_16 = self._compute_beta_r2(16, stat="r2")
        z_16_300 = self._compute_z_score(beta_16, 300)
        results["RSRSN_16_300"] = z_16_300 * r2_16
        results["RSRS_Z_16_300"] = z_16_300
        results["RSRS_RIGHT_16_300"] = z_16_300 * beta_16 * r2_16

        # === Robustness group: N=20, M=500 ===
        beta_20 = self._compute_beta_r2(20)
        r2_20 = self._compute_beta_r2(20, stat="r2")
        z_20_500 = self._compute_z_score(beta_20, 500)
        results["RSRSN_20_500"] = z_20_500 * r2_20
        results["RSRS_Z_20_500"] = z_20_500
        results["RSRS_RIGHT_20_500"] = z_20_500 * beta_20 * r2_20

        df = pd.DataFrame(results, index=self.high.index)
        return df.replace([np.inf, -np.inf], np.nan)

    def compute_interactions(self, other_factors: pd.DataFrame) -> pd.DataFrame:
        """Compute interaction factors between RSRS and existing factors.

        Args:
            other_factors: DataFrame with same MultiIndex, containing existing factors
                          like PRICE_POS_20, TURN_Z_20, DIST_HIGH_60, GOLDEN_REV.

        Returns:
            DataFrame with interaction factor columns.
        """
        results = {}

        # Get the primary RSRS factors (re-compute; cached in compute_all caller)
        beta_18 = self._compute_beta_r2(18)
        r2_18 = self._compute_beta_r2(18, stat="r2")
        z_18_600 = self._compute_z_score(beta_18, 600)
        rsrsn_18_600 = z_18_600 * r2_18
        rsrs_right_18_600 = z_18_600 * beta_18 * r2_18

        # RSRSN * PRICE_POS_20
        if "PRICE_POS_20" in other_factors.columns:
            results["RSRSN_18_600_X_PRICE_POS_20"] = rsrsn_18_600 * other_factors["PRICE_POS_20"]

        # RSRSN * TURN_Z_20
        if "TURN_Z_20" in other_factors.columns:
            results["RSRSN_18_600_X_TURN_Z_20"] = rsrsn_18_600 * other_factors["TURN_Z_20"]

        # RSRSN * DIST_HIGH_60
        if "DIST_HIGH_60" in other_factors.columns:
            results["RSRSN_18_600_X_DIST_HIGH_60"] = rsrsn_18_600 * other_factors["DIST_HIGH_60"]

        # RSRS_RIGHT * GOLDEN_REV
        if "GOLDEN_REV" in other_factors.columns:
            results["RSRS_RIGHT_18_600_X_GOLDEN_REV"] = rsrs_right_18_600 * other_factors["GOLDEN_REV"]

        if not results:
            return pd.DataFrame(index=self.high.index)

        return pd.DataFrame(results, index=self.high.index)

    # ========================================================================
    # Core Computation Methods (Vectorized)
    # ========================================================================

    def _compute_beta_r2(self, n: int, stat: str = "beta") -> pd.Series:
        """Compute rolling OLS beta or R² of high ~ low regression (window N).

        Uses vectorized rolling operations:
            beta = cov(high, low) / var(low)
            R²   = beta² * var(low) / var(high)

        Args:
            n: Rolling window size.
            stat: "beta" for slope, "r2" for R-squared.

        Returns:
            Series with same MultiIndex as input.
        """
        h = self.high.astype(np.float64)
        l = self.low.astype(np.float64)

        # All rolling statistics must be per instrument.  A plain rolling on
        # the (date, instrument) panel would mix adjacent stocks.
        h_var = group_rolling(h, n, "var")
        l_var = group_rolling(l, n, "var")
        cov_hl = group_rolling_pair(h, l, n, "cov")

        # Beta
        beta = cov_hl / l_var.replace(0, np.nan)

        if stat == "beta":
            return beta
        else:
            # R² = beta² * var(low) / var(high)
            r2 = (beta ** 2) * l_var / h_var.replace(0, np.nan)
            r2 = r2.clip(0.0, 1.0)
            return r2

    def _compute_z_score(self, beta_series: pd.Series, m: int) -> pd.Series:
        """Compute rolling z-score of beta relative to past M days' distribution.

        For each stock, computes:
            z = (beta_t - mean(beta_{t-M:t-1})) / std(beta_{t-M:t-1})

        Uses groupby + rolling for vectorized per-instrument computation.

        Args:
            beta_series: Beta values (from _compute_beta_r2).
            m: Lookback window for z-score distribution.

        Returns:
            Series with same MultiIndex as input.
        """
        # For per-instrument rolling z-score, we need groupby
        # pandas groupby.rolling is the vectorized approach
        b = beta_series.astype(np.float64)

        # A z-score with only half of its requested history creates an
        # apparently valid value immediately after the short beta warm-up.
        # Keep the full M-day warm-up auditable and consistent with the other
        # rolling factors.
        mean_hist = group_rolling(b, m, "mean", min_periods=m)
        std_hist = group_rolling(b, m, "std", min_periods=m)
        return (b - mean_hist) / std_hist.replace(0, np.nan)
