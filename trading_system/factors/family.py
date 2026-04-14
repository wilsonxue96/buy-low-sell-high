"""
Family-based Factor Selection

Apply whitelist/blacklist rules to factor families rather than individual metrics.

Usage:
    from trading_system.factors.family import FactorFamily
    from trading_system.factors.selector import FactorSelector

    family = FactorFamily()
    selected = family.filter(metrics_df)  # removes blacklisted families
"""

import pandas as pd
from dataclasses import dataclass, field

# Default family prefixes
WHITELIST_FAMILIES = [
    # Strong performing families
    "MIN", "MAX",
    "QTLD", "QTLU",
    "ROC",
    "MA",
    "VSUMN",
    "OPEN0", "LOW0", "HIGH0", "CLOSE0",
    "VAMP",
]

BLACKLIST_FAMILIES = [
    # Consistently weak/underperforming
    "CORR",   # Cross-sectional correlation
    "CORD",   # Correlation with trend
    "BETA",   # Beta to benchmark
    "KLEN",   # K-line length
    "KMID",   # K-line midpoint
    "KMID2",
    "KUP",    # Upper shadow
    "KUP2",
    "KLOW",   # Lower shadow
    "KLOW2",
    "KSFT",   # K-line shift
    "KSFT2",
    "RSV",    # Relative strength value
    "RANK",   # Rank of returns
    "RSQR",   # R-squared
]

# Family metadata for reporting
FAMILY_CATEGORY_MAP = {
    "K-line Morphology": ["KMID", "KLEN", "KMID2", "KUP", "KUP2", "KLOW", "KLOW2", "KSFT", "KSFT2"],
    "Correlation/Trend": ["CORR", "CORD", "BETA", "RSQR"],
    "Volatility": ["STD", "BETA"],
    "Momentum": ["ROC", "RSV", "RANK"],
    "Price Level": ["MA", "OPEN0", "LOW0", "HIGH0", "CLOSE0"],
    "Quantile/Extreme": ["QTLD", "QTLU", "MIN", "MAX", "IMIN", "IMAX"],
    "Volume": ["VSUMN", "VAMP", "CORRV"],
    "RSRS": ["RSRS_BETA", "RSRS_R2", "RSRS_Z", "RSRSN", "RSRS_RIGHT"],
}


@dataclass
class FactorFamily:
    """Filter factors by family whitelist/blacklist rules."""

    whitelist: list[str] = field(default_factory=lambda: list(WHITELIST_FAMILIES))
    blacklist: list[str] = field(default_factory=lambda: list(BLACKLIST_FAMILIES))

    def filter(self, metrics_df: pd.DataFrame) -> pd.DataFrame:
        """Return DataFrame with only non-blacklisted factors."""
        mask = ~metrics_df["factor_name"].apply(
            lambda x: any(x.startswith(prefix) for prefix in self.blacklist)
        )
        return metrics_df[mask].reset_index(drop=True)

    def get_family(self, factor_name: str) -> str:
        """Return the family category for a factor name."""
        for family, prefixes in FAMILY_CATEGORY_MAP.items():
            if any(factor_name.startswith(p) for p in prefixes):
                return family
        return "Other"

    def family_summary(self, metrics_df: pd.DataFrame) -> pd.DataFrame:
        """Summarize metrics by family category."""
        df = metrics_df.copy()
        df["family"] = df["factor_name"].apply(self.get_family)

        agg = df.groupby("family").agg(
            count=("factor_name", "count"),
            mean_ic=("IC_mean", "mean"),
            mean_ric=("RankIC_mean", "mean"),
            mean_ric_ir=("RankIC_IR", "mean"),
            max_ric_ir=("RankIC_IR", "max"),
            positive_ic=("RankIC_IR", lambda x: (x > 0).sum()),
        ).sort_values("mean_ric_ir", ascending=False)

        return agg

    def generate_whitelist_report(self, metrics_df: pd.DataFrame, save_dir: str = "./reports") -> str:
        """Generate a markdown report of family-based selection."""
        import os
        from datetime import datetime

        os.makedirs(save_dir, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(save_dir, f"family_report_{ts}.md")

        filtered = self.filter(metrics_df)
        summary = self.family_summary(metrics_df)

        lines = []
        lines.append("# Factor Family Report\n")
        lines.append(f"**Date:** {datetime.now().strftime('%Y-%m-%d %H:%M')}\n")

        lines.append("## Whitelist Families (prioritized)\n")
        lines.append(f"{' | '.join(self.whitelist)}\n")

        lines.append("## Blacklist Families (removed)\n")
        lines.append(f"{' | '.join(self.blacklist)}\n")

        lines.append("## Family Summary\n")
        lines.append(str(summary.to_markdown()) + "\n")

        lines.append("## Factors Removed by Blacklist\n")
        all_names = set(metrics_df["factor_name"])
        kept_names = set(filtered["factor_name"])
        removed = all_names - kept_names
        removed_df = metrics_df[metrics_df["factor_name"].isin(removed)].sort_values("RankIC_IR")
        for _, row in removed_df.iterrows():
            lines.append(f"- `{row['factor_name']}`: RankIC_IR={row['RankIC_IR']:.4f}")

        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

        print(f"Family report saved: {path}")
        return path
