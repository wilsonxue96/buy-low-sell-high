"""
Unified Factor Evaluator

Compute standard quantitative factor metrics for any factor DataFrame:
- IC (Pearson), RankIC (Spearman) — daily cross-sectional
- IC IR, RankIC IR — stability (mean / std)
- IC t-stat / p-value — significance testing
- IC Win Rate — % days with positive IC
- Long-Short Return — top/bottom quantile spread
- Long-Short Sharpe — risk-adjusted return
- Valid Ratio — non-NaN sample coverage

Usage:
    from trading_system.factors.evaluator import FactorEvaluator

    evaluator = FactorEvaluator(feature_df, label_series)
    metrics_df = evaluator.evaluate()
"""

import os
import numpy as np
import pandas as pd
from dataclasses import dataclass
from typing import Optional
from scipy.stats import pearsonr, spearmanr, ttest_1samp


@dataclass
class FactorEvaluator:
    """Evaluate factor quality via daily cross-sectional IC analysis."""

    feature_df: pd.DataFrame  # MultiIndex: (date, instrument) × factors
    label_series: pd.Series    # MultiIndex: (date, instrument)

    def evaluate(
        self,
        n_quantiles: int = 10,
        min_samples: int = 30,
    ) -> pd.DataFrame:
        """
        Compute full metrics for all factors.

        Returns DataFrame sorted by RankIC_IR descending with columns:
        factor_name, IC_mean, IC_std, IC_IR, IC_t_stat, IC_p_value,
        IC_win_rate, RankIC_mean, RankIC_std, RankIC_IR, RankIC_t_stat,
        RankIC_p_value, RankIC_win_rate,
        LS_return_mean, LS_return_std, LS_Sharpe, LS_t_stat, LS_win_rate,
        valid_ratio
        """
        daily_ic_df = self._daily_ic_matrix(method="pearson", min_samples=min_samples)
        daily_ric_df = self._daily_ic_matrix(method="spearman", min_samples=min_samples)
        daily_ls_df = self._daily_ls_matrix(n_quantiles, min_samples)

        rows = []
        for col in self.feature_df.columns:
            ic_s = daily_ic_df[col].dropna() if col in daily_ic_df.columns else pd.Series(dtype=float)
            ric_s = daily_ric_df[col].dropna() if col in daily_ric_df.columns else pd.Series(dtype=float)
            ls_s = daily_ls_df[col].dropna() if col in daily_ls_df.columns else pd.Series(dtype=float)

            ic = self._agg_stats(ic_s)
            ric = self._agg_stats(ric_s)
            ls = self._agg_stats(ls_s) if len(ls_s) >= 2 else dict(mean=0, std=0, ir=0, t=0, p=1, wr=0, pos=0, total=len(ls_s))

            valid = float(self.feature_df[col].notna().sum() / len(self.feature_df)) if len(self.feature_df) > 0 else 0.0

            rows.append({
                "factor_name": col,
                "IC_mean": ic["mean"], "IC_std": ic["std"], "IC_IR": ic["ir"],
                "IC_t_stat": ic["t"], "IC_p_value": ic["p"],
                "IC_win_rate": ic["wr"], "IC_positive_days": ic["pos"], "IC_total_days": ic["total"],
                "RankIC_mean": ric["mean"], "RankIC_std": ric["std"], "RankIC_IR": ric["ir"],
                "RankIC_t_stat": ric["t"], "RankIC_p_value": ric["p"],
                "RankIC_win_rate": ric["wr"], "RankIC_positive_days": ric["pos"],
                "LS_return_mean": ls["mean"], "LS_return_std": ls["std"],
                "LS_Sharpe": ls["ir"], "LS_t_stat": ls["t"], "LS_win_rate": ls["wr"],
                "valid_ratio": valid,
            })

        df = pd.DataFrame(rows)
        return df.sort_values("RankIC_IR", ascending=False).reset_index(drop=True)

    def _daily_ic_matrix(self, method: str = "pearson", min_samples: int = 30) -> pd.DataFrame:
        """Daily cross-sectional IC for ALL factors at once."""
        combined = self.feature_df.copy()
        combined["label"] = self.label_series
        factor_names = list(self.feature_df.columns)
        result_records: dict = {}

        for dt, group in combined.groupby(level=0):
            lbl = group["label"].values.astype(np.float64)
            mask = ~np.isnan(lbl)
            if mask.sum() < min_samples:
                continue

            for col in factor_names:
                fcol = group[col].values.astype(np.float64)
                valid_mask = mask & ~np.isnan(fcol)
                fv, lv = fcol[valid_mask], lbl[valid_mask]
                if len(fv) < min_samples:
                    continue

                try:
                    ic, _ = (pearsonr if method == "pearson" else spearmanr)(fv, lv)
                except Exception:
                    continue

                if not np.isnan(ic) and abs(ic) < 1.0:
                    result_records.setdefault(dt, {})[col] = ic

        return pd.DataFrame(result_records).T.sort_index()

    def _daily_ls_matrix(self, n_quantiles: int = 10, min_samples: int = 30) -> pd.DataFrame:
        """Daily long-short (top - bottom quantile) return for ALL factors."""
        combined = self.feature_df.copy()
        combined["label"] = self.label_series
        factor_names = list(self.feature_df.columns)
        result_records: dict = {}

        for dt, group in combined.groupby(level=0):
            lbl = group["label"].values.astype(np.float64)
            mask = ~np.isnan(lbl)

            for col in factor_names:
                fcol = group[col].values.astype(np.float64)
                valid_mask = mask & ~np.isnan(fcol)
                fv, lv = fcol[valid_mask], lbl[valid_mask]
                if len(fv) < min_samples:
                    continue

                try:
                    q = pd.qcut(fv, n_quantiles, labels=False, duplicates="drop")
                except Exception:
                    continue

                top_mean = lv[q == q.max()].mean()
                bot_mean = lv[q == q.min()].mean()
                if np.isnan(top_mean) or np.isnan(bot_mean):
                    continue

                result_records.setdefault(dt, {})[col] = top_mean - bot_mean

        return pd.DataFrame(result_records).T.sort_index()

    @staticmethod
    def _agg_stats(series: pd.Series) -> dict:
        """Aggregate mean/std/IR/t-stat/p-value/win_rate from daily IC series."""
        n = len(series)
        if n < 2:
            return dict(mean=0.0, std=0.0, ir=0.0, t=0.0, p=1.0, wr=0.0, pos=0, total=n)
        m = float(series.mean())
        s = float(series.std())
        ir = m / s if s > 1e-15 else 0.0
        t = m / (s / np.sqrt(n)) if s > 1e-15 else 0.0
        _, p = ttest_1samp(series, 0)
        return dict(mean=m, std=s, ir=ir, t=t, p=float(p), wr=float((series > 0).sum() / n),
                     pos=int((series > 0).sum()), total=n)


def generate_eval_report(
    metrics_df: pd.DataFrame,
    feature_df: pd.DataFrame = None,
    save_dir: str = "./reports",
    dataset_name: str = "Alpha158",
) -> str:
    """Generate markdown and CSV reports for factor evaluation."""
    from datetime import datetime

    os.makedirs(save_dir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    csv_path = os.path.join(save_dir, f"factor_eval_{ts}.csv")
    metrics_df.to_csv(csv_path, index=False, float_format="%.6f")

    md_path = os.path.join(save_dir, f"factor_eval_{ts}.md")

    total = len(metrics_df)
    positive_ic = int((metrics_df["IC_mean"] > 0).sum())
    significant = int((metrics_df["IC_p_value"] < 0.05).sum()) if "IC_p_value" in metrics_df.columns else 0
    high_icir = int((metrics_df["RankIC_IR"] >= 0.3).sum())
    mid_icir = int(((metrics_df["RankIC_IR"] >= 0.1) & (metrics_df["RankIC_IR"] < 0.3)).sum())
    low_icir = int((metrics_df["RankIC_IR"] < 0.1).sum())

    has_selection = "selection" in metrics_df.columns

    md_lines = []
    md_lines.append("# Factor Evaluation Report\n")
    md_lines.append(f"**Date:** {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    md_lines.append(f"**Dataset:** {dataset_name}\n")

    # Summary table
    md_lines.append("## Summary Statistics\n")
    md_lines.append("| Metric | Value |")
    md_lines.append("|--------|-------|")
    md_lines.append(f"| Total Factors | {total} |")
    if has_selection:
        selected = int((metrics_df["selection"] == "selected").sum())
        md_lines.append(f"| Selected | {selected} ({selected/max(total,1):.1%}) |")
    md_lines.append(f"| Positive IC Factors | {positive_ic} ({positive_ic/max(total,1):.1%}) |")
    md_lines.append(f"| Significant @ 5% level | {significant} ({significant/max(total,1):.1%}) |")
    md_lines.append(f"| High RankIC_IR (>=0.3) | {high_icir} |")
    md_lines.append(f"| Medium RankIC_IR (0.1-0.3) | {mid_icir} |")
    md_lines.append(f"| Low RankIC_IR (<0.1) | {low_icir} |")
    md_lines.append(f"| Mean IC (all) | {metrics_df['IC_mean'].mean():.6f} |")
    md_lines.append(f"| Mean RankIC (all) | {metrics_df['RankIC_mean'].mean():.6f} |")
    md_lines.append(f"| Mean RankIC_IR (all) | {metrics_df['RankIC_IR'].mean():.6f} |")

    # Top 10
    sort_col = "RankIC_IR"
    top_10 = metrics_df.nlargest(10, sort_col)
    bottom_10 = metrics_df.nsmallest(10, sort_col)

    md_lines.append(f"\n## Top 10 Factors (by {sort_col})\n")
    md_lines.append("| Rank | Factor | IC Mean | RankIC Mean | RankIC IR | LS Sharpe | IC Win Rate |")
    md_lines.append("|------|--------|---------|-------------|-----------|-----------|-------------|")
    for rank, (_, row) in enumerate(top_10.iterrows(), 1):
        md_lines.append(
            f"| {rank} | {row['factor_name']} | {row['IC_mean']:.4f} "
            f"| {row['RankIC_mean']:.4f} | {row['RankIC_IR']:.4f} "
            f"| {row['LS_Sharpe']:.4f} | {row['IC_win_rate']:.2%} |"
        )

    md_lines.append(f"\n## Bottom 10 Factors (by {sort_col})\n")
    md_lines.append("| Rank | Factor | IC Mean | RankIC Mean | RankIC IR | LS Sharpe | IC Win Rate |")
    md_lines.append("|------|--------|---------|-------------|-----------|-----------|-------------|")
    for offset, (idx, row) in enumerate(bottom_10.iterrows()):
        md_lines.append(
            f"| {total - len(bottom_10) + offset + 1} | {row['factor_name']} | {row['IC_mean']:.4f} "
            f"| {row['RankIC_mean']:.4f} | {row['RankIC_IR']:.4f} "
            f"| {row['LS_Sharpe']:.4f} | {row['IC_win_rate']:.2%} |"
        )

    # Category analysis
    md_lines.append("\n## Factor Category Analysis\n")
    categories = {
        "K-line Morphology": ["KMID", "KLEN", "KMID2", "KUP", "KLOW", "KSFT"],
        "Price Ratio/Trend": ["MA", "ROC", "STD", "BETA", "RSQR"],
        "Volume/Liquidity": ["VWAP", "VOLD", "VOL", "AM"],
        "Quantile/Extremes": ["QTLD", "QTLU", "MIN", "MAX", "RANK"],
        "Momentum/Oscillator": ["RSV", "IMAX", "IMIN"],
        "Volume-Price": ["VSUMN", "VAMP"],
    }

    def _cat_stats(cat_prefixes):
        matched = [c for c in metrics_df["factor_name"] if any(c.startswith(p) for p in cat_prefixes)]
        sub = metrics_df[metrics_df["factor_name"].isin(matched)]
        if len(sub) == 0:
            return 0, 0.0, 0.0, 0.0
        return len(sub), sub["IC_mean"].mean(), sub["RankIC_mean"].mean(), sub["RankIC_IR"].mean()

    md_lines.append("| Category | Count | Mean IC | Mean RankIC | Mean RankIC IR |")
    md_lines.append("|----------|-------|---------|-------------|----------------|")
    for cat_name, prefixes in categories.items():
        cnt, ic, ric, ricir = _cat_stats(prefixes)
        md_lines.append(f"| {cat_name} | {cnt} | {ic:.6f} | {ric:.6f} | {ricir:.6f} |")

    # Distribution section
    md_lines.append("\n## RankIC IR Distribution\n")
    bins = [-np.inf, -0.1, -0.05, 0, 0.05, 0.1, np.inf]
    labels = ["<=-0.1", "(-0.1,-0.05]", "(-0.05,0]", "(0,0.05]", "(0.05,0.1]", ">0.1"]
    dist = pd.cut(metrics_df["RankIC_IR"], bins=bins, labels=labels)
    md_lines.append("| Range | Count | Percentage |")
    md_lines.append("|-------|-------|------------|")
    for label, count in dist.value_counts().sort_index().items():
        md_lines.append(f"| {label} | {count} | {count/total:.1%} |")

    # Full table
    md_lines.append("\n## Full Factor Metrics (All Factors)\n")
    md_lines.append("| Factor | IC Mean | IC IR | RankIC Mean | RankIC IR | LS Sharpe | IC Win Rate |")
    md_lines.append("|--------|---------|-------|-------------|-----------|-----------|-------------|")
    for _, row in metrics_df.iterrows():
        sel_flag = f" [{row['selection']}]" if has_selection and row.get("selection") else ""
        md_lines.append(
            f"| {row['factor_name']}{sel_flag} | {row['IC_mean']:.4f} | {row['IC_IR']:.4f} | "
            f"{row['RankIC_mean']:.4f} | {row['RankIC_IR']:.4f} | "
            f"{row['LS_Sharpe']:.4f} | {row['IC_win_rate']:.2%} |"
        )

    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines) + "\n")

    print(f"\nReports saved:")
    print(f"  CSV: {csv_path}")
    print(f"  Markdown: {md_path}")
    return md_path
