"""Evaluate the custom factor library without model training or trading."""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import ttest_1samp

from run_backtest import load_factor_custom, prepare_data_for_factors
from trading_system.data import load_market_data
from trading_system.factors.evaluator import generate_eval_report
from trading_system.labels import forward_close_return


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Evaluate AlphaPulse + QuantEdge factors without an ML model or backtest.",
    )
    parser.add_argument("--start", default="2021-01-01", help="OOS evaluation start date")
    parser.add_argument("--end", default="2026-07-31", help="OOS evaluation end date")
    parser.add_argument("--horizon", type=int, default=5, help="Forward-return horizon in trading days")
    parser.add_argument("--quantiles", type=int, default=10, help="Number of long-short quantiles")
    return parser.parse_args()


def create_forward_return_label(data: pd.DataFrame, horizon: int) -> pd.Series:
    """Create conventional future returns: close[t + horizon] / close[t] - 1."""
    return forward_close_return(data, horizon=horizon).rename(f"forward_return_{horizon}d")


def _daily_correlation(values: np.ndarray, labels: np.ndarray) -> np.ndarray:
    """Calculate a pairwise-complete correlation between every factor and labels."""
    valid = np.isfinite(values)
    counts = valid.sum(axis=0)
    safe_counts = np.maximum(counts, 1)
    safe_values = np.where(valid, values, 0.0)
    factor_mean = safe_values.sum(axis=0) / safe_counts
    label_mean = (valid * labels[:, None]).sum(axis=0) / safe_counts
    factor_delta = np.where(valid, values - factor_mean, 0.0)
    label_delta = np.where(valid, labels[:, None] - label_mean, 0.0)
    denominator = np.sqrt((factor_delta ** 2).sum(axis=0) * (label_delta ** 2).sum(axis=0))
    corr = np.divide(
        (factor_delta * label_delta).sum(axis=0),
        denominator,
        out=np.full(values.shape[1], np.nan),
        where=(denominator > 0) & (counts >= 30),
    )
    corr[np.abs(corr) >= 1.0] = np.nan
    return corr


def _daily_long_short_return(
    ranks: np.ndarray,
    labels: np.ndarray,
    n_quantiles: int,
) -> np.ndarray:
    """Calculate top-minus-bottom quantile returns for all factors on one date."""
    valid = np.isfinite(ranks)
    counts = valid.sum(axis=0)
    top_start = np.ceil(counts * (n_quantiles - 1) / n_quantiles)
    bottom_end = np.floor(counts / n_quantiles)
    top_mask = valid & (ranks > top_start)
    bottom_mask = valid & (ranks <= bottom_end)
    top_count = top_mask.sum(axis=0)
    bottom_count = bottom_mask.sum(axis=0)
    top_mean = np.divide(
        (top_mask * labels[:, None]).sum(axis=0),
        top_count,
        out=np.full(ranks.shape[1], np.nan),
        where=top_count > 0,
    )
    bottom_mean = np.divide(
        (bottom_mask * labels[:, None]).sum(axis=0),
        bottom_count,
        out=np.full(ranks.shape[1], np.nan),
        where=bottom_count > 0,
    )
    return top_mean - bottom_mean


def _aggregate_metric(metric: np.ndarray) -> dict[str, np.ndarray]:
    """Aggregate daily metrics into mean, IR, t-statistic, p-value, and win rate."""
    count = np.isfinite(metric).sum(axis=0)
    mean = np.nanmean(metric, axis=0)
    std = np.nanstd(metric, axis=0, ddof=1)
    mean[count < 2] = 0.0
    std[count < 2] = 0.0
    ir = np.divide(mean, std, out=np.zeros_like(mean), where=std > 1e-15)
    t_stat = np.divide(
        mean,
        std / np.sqrt(np.maximum(count, 1)),
        out=np.zeros_like(mean),
        where=std > 1e-15,
    )
    p_value = ttest_1samp(metric, 0.0, axis=0, nan_policy="omit").pvalue
    p_value = np.where(np.isfinite(p_value), p_value, 1.0)
    win_rate = np.divide(
        (metric > 0).sum(axis=0),
        count,
        out=np.zeros_like(mean),
        where=count > 0,
    )
    return {
        "count": count,
        "mean": mean,
        "std": std,
        "ir": ir,
        "t_stat": t_stat,
        "p_value": p_value,
        "win_rate": win_rate,
    }


def evaluate_factor_library(
    feature_df: pd.DataFrame,
    label_series: pd.Series,
    n_quantiles: int,
) -> pd.DataFrame:
    """Compute daily IC, RankIC, and long-short returns efficiently for all factors."""
    factor_names = feature_df.columns.tolist()
    daily_ic: list[np.ndarray] = []
    daily_rank_ic: list[np.ndarray] = []
    daily_long_short: list[np.ndarray] = []

    for (_, factor_group), (_, label_group) in zip(
        feature_df.groupby(level="date", sort=False),
        label_series.groupby(level="date", sort=False),
    ):
        values = factor_group.to_numpy(dtype=float)
        labels = label_group.to_numpy(dtype=float)
        daily_ic.append(_daily_correlation(values, labels))

        rank_values = pd.DataFrame(values).rank(method="average").to_numpy(dtype=float)
        rank_labels = pd.Series(labels).rank(method="average").to_numpy(dtype=float)
        daily_rank_ic.append(_daily_correlation(rank_values, rank_labels))
        daily_long_short.append(_daily_long_short_return(rank_values, labels, n_quantiles))

    ic_stats = _aggregate_metric(np.vstack(daily_ic))
    rank_ic_stats = _aggregate_metric(np.vstack(daily_rank_ic))
    long_short_stats = _aggregate_metric(np.vstack(daily_long_short))
    valid_ratio = feature_df.notna().mean().to_numpy(dtype=float)

    return pd.DataFrame({
        "factor_name": factor_names,
        "IC_mean": ic_stats["mean"],
        "IC_std": ic_stats["std"],
        "IC_IR": ic_stats["ir"],
        "IC_t_stat": ic_stats["t_stat"],
        "IC_p_value": ic_stats["p_value"],
        "IC_win_rate": ic_stats["win_rate"],
        "IC_positive_days": (np.vstack(daily_ic) > 0).sum(axis=0),
        "RankIC_mean": rank_ic_stats["mean"],
        "RankIC_std": rank_ic_stats["std"],
        "RankIC_IR": rank_ic_stats["ir"],
        "RankIC_t_stat": rank_ic_stats["t_stat"],
        "RankIC_p_value": rank_ic_stats["p_value"],
        "RankIC_win_rate": rank_ic_stats["win_rate"],
        "RankIC_positive_days": (np.vstack(daily_rank_ic) > 0).sum(axis=0),
        "LS_return_mean": long_short_stats["mean"],
        "LS_return_std": long_short_stats["std"],
        "LS_Sharpe": long_short_stats["ir"],
        "LS_t_stat": long_short_stats["t_stat"],
        "LS_win_rate": long_short_stats["win_rate"],
        "valid_ratio": valid_ratio,
    }).sort_values("RankIC_IR", ascending=False, ignore_index=True)


def main() -> int:
    """Evaluate all available custom factors in the requested out-of-sample window."""
    args = parse_args()
    if args.horizon < 1:
        raise ValueError("--horizon must be at least 1")
    if args.quantiles < 2:
        raise ValueError("--quantiles must be at least 2")

    raw_data = load_market_data()
    if raw_data.empty:
        raise RuntimeError("No market data is available")

    data = prepare_data_for_factors(raw_data)
    factors = load_factor_custom(data)
    labels = create_forward_return_label(data, args.horizon)

    start = pd.Timestamp(args.start)
    end = pd.Timestamp(args.end)
    common_idx = factors.index.intersection(labels.index)
    evaluation_idx = common_idx[
        (common_idx.get_level_values("date") >= start)
        & (common_idx.get_level_values("date") <= end)
    ]
    feature_df = factors.loc[evaluation_idx]
    label_series = labels.loc[evaluation_idx]
    if feature_df.empty:
        raise RuntimeError("No factor samples are available in the requested evaluation period")

    metrics_df = evaluate_factor_library(feature_df, label_series, args.quantiles)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = PROJECT_ROOT / "experiment_store" / f"factor_eval_custom_oos_{timestamp}"
    output_dir.mkdir(parents=True, exist_ok=False)

    report_path = generate_eval_report(
        metrics_df,
        feature_df=feature_df,
        save_dir=str(output_dir),
        dataset_name=f"custom OOS {args.start} to {args.end}, {args.horizon}d forward return",
    )
    metadata = {
        "factor_set": "custom (AlphaPulse + QuantEdge)",
        "evaluation_start": args.start,
        "evaluation_end": args.end,
        "forward_return_horizon": args.horizon,
        "n_factors": int(feature_df.shape[1]),
        "n_samples": int(len(feature_df)),
        "n_trading_days": int(feature_df.index.get_level_values("date").nunique()),
        "label": "close[t+horizon] / close[t] - 1",
    }
    (output_dir / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"Evaluation directory: {output_dir}")
    print(f"Report: {report_path}")
    print(f"Factors: {len(metrics_df)}")
    print(f"Mean RankIC: {metrics_df['RankIC_mean'].mean():.6f}")
    print(f"Positive RankIC factors: {(metrics_df['RankIC_mean'] > 0).sum()}/{len(metrics_df)}")
    print(metrics_df.head(10)[
        ["factor_name", "RankIC_mean", "RankIC_IR", "LS_Sharpe", "IC_p_value"]
    ].to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
