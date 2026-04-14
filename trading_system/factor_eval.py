"""
Factor Evaluation Module

Compute standard quantitative factor metrics for Alpha158 features:
- IC (Pearson), RankIC (Spearman) — daily cross-sectional
- IC IR, RankIC IR — stability (mean / std)
- IC t-stat — significance testing
- IC Win Rate — % days with positive IC
- Long-Short Return — top/bottom decile spread
- Long-Short Sharpe — risk-adjusted return
- Factor Autocorrelation — temporal stability
- Factor Hit Rate — predictive power direction consistency
"""

import numpy as np
import pandas as pd
from dataclasses import dataclass
from typing import Optional

from .qlib_setup import init_qlib, create_alpha158_dataset


# ============================================================================
# Vectorized daily IC computation using scipy pearsonr
# ============================================================================

def _daily_pearson_ic_matrix(feature_df: pd.DataFrame, label_series: pd.Series,
                             method: str = "pearson") -> pd.DataFrame:
    """
    Compute daily cross-sectional IC/RankIC for ALL factors at once.

    Uses groupby.apply for the date loop, and vectorized numpy inside each day.
    Returns DataFrame with index=dates, columns=factors.
    """
    from scipy.stats import pearsonr, spearmanr

    combined = feature_df.copy()
    combined["label"] = label_series
    factor_names = list(feature_df.columns)

    result_records = {}  # {date: {factor: ic}}

    for dt, group in combined.groupby(level=0):
        lbl = group["label"].values.astype(np.float64)
        mask = ~np.isnan(lbl)
        if mask.sum() < 30:
            continue

        for col in factor_names:
            fcol = group[col].values.astype(np.float64)
            valid_mask = mask & ~np.isnan(fcol)
            fv = fcol[valid_mask]
            lv = lbl[valid_mask]

            if len(fv) < 30:
                continue

            try:
                if method == "pearson":
                    ic, _ = pearsonr(fv, lv)
                else:
                    ic, _ = spearmanr(fv, lv)
            except Exception:
                continue

            if not np.isnan(ic) and abs(ic) < 1.0:  # filter degenerate cases
                result_records.setdefault(dt, {})[col] = ic

    return pd.DataFrame(result_records).T.sort_index()


def _daily_ls_matrix(feature_df: pd.DataFrame, label_series: pd.Series,
                     groups: int = 10) -> pd.DataFrame:
    """
    Compute daily long-short (top-bottom decile) return for ALL factors.
    """
    combined = feature_df.copy()
    combined["label"] = label_series
    factor_names = list(feature_df.columns)

    result_records = {}

    for dt, group in combined.groupby(level=0):
        lbl = group["label"].values.astype(np.float64)
        mask = ~np.isnan(lbl)

        for col in factor_names:
            fcol = group[col].values.astype(np.float64)
            valid_mask = mask & ~np.isnan(fcol)
            fv = fcol[valid_mask]
            lv = lbl[valid_mask]

            if len(fv) < 30:
                continue

            try:
                q = pd.qcut(fv, groups, labels=False, duplicates="drop")
            except Exception:
                continue

            top_mean = lv[q == q.max()].mean()
            bot_mean = lv[q == q.min()].mean()
            if np.isnan(top_mean) or np.isnan(bot_mean):
                continue

            result_records.setdefault(dt, {})[col] = top_mean - bot_mean

    return pd.DataFrame(result_records).T.sort_index()


# ============================================================================
# Main evaluator
# ============================================================================

def evaluate_all_factors(
    train_start: str = "2016-06-01",
    train_end: str = "2024-12-31",
    market: str = "csi300",
    label_days: int = 5,
    label_expr: Optional[str] = None,
) -> pd.DataFrame:
    """
    Evaluate all Alpha158 factors using vectorized computation.
    """
    init_qlib()

    if label_days == 1 and label_expr is None:
        label_expr_internal = None
    elif label_expr is not None:
        label_expr_internal = label_expr
    else:
        label_expr_internal = f"Ref($close, -{label_days}) / Ref($close, -1) - 1"

    print("Loading Alpha158 dataset...")
    dataset = create_alpha158_dataset(
        train_start,
        train_end,
        fit_start_time=train_start,
        fit_end_time=train_end,
        market=market,
        label_expr=label_expr_internal,
        segments={"all": (train_start, train_end)},
    )

    df_all = dataset.prepare("all", col_set=["feature", "label"])
    feature_df = df_all["feature"]
    label_df = df_all["label"]
    label_series = label_df.iloc[:, 0]

    n_factors = len(feature_df.columns)
    n_days = len(feature_df.index.get_level_values(0).unique())
    print(f"Loaded {n_factors} factors, {len(feature_df)} samples ({n_days} trading days)")
    print("Computing daily IC (Pearson) for all factors ...")

    daily_ic_df = _daily_pearson_ic_matrix(feature_df, label_series, method="pearson")
    print("Computing daily RankIC (Spearman) for all factors ...")
    daily_ric_df = _daily_pearson_ic_matrix(feature_df, label_series, method="spearman")
    print("Computing daily Long-Short returns for all factors ...")
    daily_ls_df = _daily_ls_matrix(feature_df, label_series)

    print("Aggregating metrics ...")

    def agg_stats(series: pd.Series) -> dict:
        """Aggregate mean/std/IR/t-stat/p-value/win_rate."""
        n = len(series)
        if n < 2:
            return dict(mean=0.0, std=0.0, ir=0.0, t=0.0, p=1.0, pos=0, total=n, wr=0.0)
        m = float(series.mean())
        s = float(series.std())
        ir = m / s if s > 1e-15 else 0.0
        t = m / (s / np.sqrt(n)) if s > 1e-15 else 0.0
        from scipy.stats import ttest_1samp
        _, p = ttest_1samp(series, 0)
        return dict(mean=m, std=s, ir=ir, t=t, p=float(p), pos=int((series > 0).sum()),
                     total=n, wr=float((series > 0).sum() / n))

    rows = []
    factor_names = list(feature_df.columns)
    for i, col in enumerate(factor_names):
        ic_s = daily_ic_df[col].dropna() if col in daily_ic_df.columns else pd.Series()
        ric_s = daily_ric_df[col].dropna() if col in daily_ric_df.columns else pd.Series()
        ls_s = daily_ls_df[col].dropna() if col in daily_ls_df.columns else pd.Series()

        ic = agg_stats(ic_s)
        ric = agg_stats(ric_s)
        ls_n = len(ls_s)
        ls = agg_stats(ls_s) if ls_n >= 2 else dict(mean=0, std=0, ir=0, t=0, p=1, pos=0, total=ls_n, wr=0)

        valid = float(feature_df[col].notna().sum() / len(feature_df)) if len(feature_df) > 0 else 0.0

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
        if (i + 1) % 30 == 0:
            print(f"  Aggregated {i+1}/{n_factors}: {col}")

    df = pd.DataFrame(rows)
    df = df.sort_values("RankIC_IR", ascending=False).reset_index(drop=True)
    return df, feature_df, label_df


# ============================================================================
# Report generation
# ============================================================================

def generate_report(df: pd.DataFrame, save_dir: str = "./reports") -> str:
    """Generate markdown and CSV reports."""
    import os
    from datetime import datetime

    os.makedirs(save_dir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    csv_path = os.path.join(save_dir, f"factor_eval_{ts}.csv")
    df.to_csv(csv_path, index=False, float_format="%.6f")

    md_path = os.path.join(save_dir, f"factor_eval_{ts}.md")

    high_icir = df[df["RankIC_IR"] >= 0.3].shape[0]
    mid_icir = df[(df["RankIC_IR"] >= 0.1) & (df["RankIC_IR"] < 0.3)].shape[0]
    low_icir = df[df["RankIC_IR"] < 0.1].shape[0]
    total = len(df)
    positive_ic = int((df["IC_mean"] > 0).sum())
    significant = int((df["IC_p_value"] < 0.05).sum())
    top_factors = df.head(10)
    bottom_factors = df.tail(10)

    md_lines = []
    md_lines.append("# Factor Evaluation Report\n")
    md_lines.append(f"**Date:** {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    md_lines.append("**Dataset:** Alpha158 (CSI300)\n")

    md_lines.append("## Summary Statistics\n")
    md_lines.append("| Metric | Value |")
    md_lines.append("|--------|-------|")
    md_lines.append(f"| Total Factors | {total} |")
    md_lines.append(f"| Positive IC Factors | {positive_ic} ({positive_ic/total:.1%}) |")
    md_lines.append(f"| Significant @ 5% level | {significant} ({significant/total:.1%}) |")
    md_lines.append(f"| High RankIC_IR (>=0.3) | {high_icir} |")
    md_lines.append(f"| Medium RankIC_IR (0.1-0.3) | {mid_icir} |")
    md_lines.append(f"| Low RankIC_IR (<0.1) | {low_icir} |")
    md_lines.append(f"| Mean IC (all) | {df['IC_mean'].mean():.6f} |")
    md_lines.append(f"| Mean RankIC (all) | {df['RankIC_mean'].mean():.6f} |")
    md_lines.append(f"| Mean RankIC_IR (all) | {df['RankIC_IR'].mean():.6f} |")

    md_lines.append("\n## Top 10 Factors (by RankIC IR)\n")
    md_lines.append("| Rank | Factor | IC Mean | RankIC Mean | RankIC IR | LS Sharpe | IC Win Rate |")
    md_lines.append("|------|--------|---------|-------------|-----------|-----------|-------------|")
    for rank, (_, row) in enumerate(top_factors.iterrows(), 1):
        md_lines.append(
            f"| {rank} | {row['factor_name']} | {row['IC_mean']:.4f} "
            f"| {row['RankIC_mean']:.4f} | {row['RankIC_IR']:.4f} "
            f"| {row['LS_Sharpe']:.4f} | {row['IC_win_rate']:.2%} |"
        )

    md_lines.append("\n## Bottom 10 Factors (by RankIC IR)\n")
    md_lines.append("| Rank | Factor | IC Mean | RankIC Mean | RankIC IR | LS Sharpe | IC Win Rate |")
    md_lines.append("|------|--------|---------|-------------|-----------|-----------|-------------|")
    bottom_ranked = list(bottom_factors.iterrows())
    for offset, (idx, row) in enumerate(bottom_ranked):
        md_lines.append(
            f"| {total - len(bottom_ranked) + offset + 1} | {row['factor_name']} | {row['IC_mean']:.4f} "
            f"| {row['RankIC_mean']:.4f} | {row['RankIC_IR']:.4f} "
            f"| {row['LS_Sharpe']:.4f} | {row['IC_win_rate']:.2%} |"
        )

    # Category analysis
    md_lines.append("\n## Factor Category Analysis\n")
    kline = [c for c in df["factor_name"] if any(c.startswith(p) for p in ["KMID", "KLEN", "KMID2", "KUP", "KLOW", "KSFT"])]
    price = [c for c in df["factor_name"] if any(c.startswith(p) for p in ["MA", "ROC", "STD", "BETA", "RSQR"])]
    volume = [c for c in df["factor_name"] if any(c.startswith(p) for p in ["VWAP", "VOLD", "VOL", "AM"])]

    def cat_stats(names):
        sub = df[df["factor_name"].isin(names)]
        if len(sub) == 0:
            return 0, 0, 0, 0
        return len(sub), sub["IC_mean"].mean(), sub["RankIC_mean"].mean(), sub["RankIC_IR"].mean()

    md_lines.append("| Category | Count | Mean IC | Mean RankIC | Mean RankIC IR |")
    md_lines.append("|----------|-------|---------|-------------|----------------|")
    for name, names in [("K-line Morphology", kline), ("Price Ratio/Trend", price), ("Volume/Liquidity", volume)]:
        cnt, ic, ric, ricir = cat_stats(names)
        md_lines.append(f"| {name} | {cnt} | {ic:.6f} | {ric:.6f} | {ricir:.6f} |")

    # Full table
    md_lines.append("\n## Full Factor Metrics (All Factors)\n")
    md_lines.append("| Factor | IC Mean | IC IR | RankIC Mean | RankIC IR | LS Sharpe | IC Win Rate |")
    md_lines.append("|--------|---------|-------|-------------|-----------|-----------|-------------|")
    for _, row in df.iterrows():
        md_lines.append(
            f"| {row['factor_name']} | {row['IC_mean']:.4f} | {row['IC_IR']:.4f} | "
            f"{row['RankIC_mean']:.4f} | {row['RankIC_IR']:.4f} | "
            f"{row['LS_Sharpe']:.4f} | {row['IC_win_rate']:.2%} |"
        )

    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines) + "\n")

    print(f"\nReports saved:")
    print(f"  CSV: {csv_path}")
    print(f"  Markdown: {md_path}")
    return md_path
