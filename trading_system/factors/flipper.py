"""
Factor Flipping

For factors that are stable but negative (inverted signal), create flipped versions:
  factor_flipped = -factor

Distinguishes between:
  - Random noise (drop)
  - Stable inverted signal (flip and keep)

Usage:
    from trading_system.factors.flipper import FactorFlipper

    flipper = FactorFlipper(metrics_df)
    flipped_names = flipper.get_flip_candidates(threshold=-0.05)
"""

import pandas as pd
from dataclasses import dataclass


@dataclass
class FactorFlipper:
    """Identify and flip stably negative factors."""

    metrics_df: pd.DataFrame  # output from FactorEvaluator.evaluate()

    def get_flip_candidates(self, threshold: float = -0.05) -> list[str]:
        """Return names of factors that should be flipped (stably negative)."""
        mask = (self.metrics_df["RankIC_IR"] <= threshold) & (self.metrics_df["RankIC_mean"] < 0)
        return self.metrics_df.loc[mask, "factor_name"].tolist()

    def create_flipped_metrics(self, threshold: float = -0.05) -> pd.DataFrame:
        """
        Return original metrics DataFrame with flipped factor rows appended.

        Args:
            threshold: RankIC_IR below this triggers flip consideration.
        Returns:
            DataFrame with '_flipped' rows for qualifying factors.
        """
        rows = list(self.metrics_df.to_dict("records"))
        candidates = self.get_flip_candidates(threshold)

        for _, row in self.metrics_df.iterrows():
            if row["factor_name"] not in candidates:
                continue

            flipped = dict(row)
            flipped["factor_name"] = f"{row['factor_name']}_flipped"

            # Flip directional metrics: mean sign flips, std unchanged
            flipped["IC_mean"] = -row["IC_mean"]
            flipped["RankIC_mean"] = -row["RankIC_mean"]
            flipped["RankIC_IR"] = -row["RankIC_IR"]
            flipped["IC_IR"] = -row["IC_IR"]
            flipped["IC_win_rate"] = 1.0 - row.get("IC_win_rate", 0.5)
            flipped["RankIC_win_rate"] = 1.0 - row.get("RankIC_win_rate", 0.5)
            flipped["LS_return_mean"] = -row.get("LS_return_mean", 0)
            flipped["LS_Sharpe"] = -row.get("LS_Sharpe", 0)

            rows.append(flipped)

        result = pd.DataFrame(rows)
        return result.sort_values("RankIC_IR", ascending=False).reset_index(drop=True)
