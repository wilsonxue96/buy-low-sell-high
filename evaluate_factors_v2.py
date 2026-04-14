"""
Unified Factor Optimization Runner

End-to-end pipeline: evaluate → select → flip → dedup → report

Usage:
    python evaluate_factors_v2.py                          # default: evaluate only
    python evaluate_factors_v2.py --select                 # + filtering
    python evaluate_factors_v2.py --flip                   # + flip negative factors
    python evaluate_factors_v2.py --dedup                  # + remove correlated
    python evaluate_factors_v2.py --all                    # full pipeline
    python evaluate_factors_v2.py --whitelist              # apply family whitelist
    python evaluate_factors_v2.py --report                 # generate markdown report
"""

import argparse
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def run_evaluation(args):
    """Phase 1: Evaluate all factors."""
    from trading_system.qlib_setup import init_qlib, create_alpha158_dataset
    from trading_system.factors.evaluator import FactorEvaluator

    init_qlib()
    print("Loading Alpha158 dataset...")
    dataset = create_alpha158_dataset(
        args.train_start,
        args.train_end,
        fit_start_time=args.train_start,
        fit_end_time=args.train_end,
        market=args.market,
        segments={"all": (args.train_start, args.train_end)},
    )

    df_all = dataset.prepare("all", col_set=["feature", "label"])
    feature_df = df_all["feature"]
    label_series = df_all["label"].iloc[:, 0]

    n_factors = len(feature_df.columns)
    n_days = len(feature_df.index.get_level_values(0).unique())
    print(f"Loaded {n_factors} factors, {len(feature_df)} samples ({n_days} days)")

    print("Computing factor metrics...")
    evaluator = FactorEvaluator(feature_df, label_series)
    metrics_df = evaluator.evaluate()

    print(f"\nTop 10 factors by RankIC_IR:")
    for i, (_, row) in enumerate(metrics_df.head(10).iterrows(), 1):
        print(f"  {i}. {row['factor_name']:15s}  RankIC_IR={row['RankIC_IR']:.4f}  "
              f"IC={row['IC_mean']:.4f}  RankIC={row['RankIC_mean']:.4f}")

    return metrics_df, feature_df, label_series


def run_selection(metrics_df, args):
    """Phase 1: Select factors by threshold rules."""
    from trading_system.factors.selector import FactorSelector, save_selection, print_selection_summary

    selector = FactorSelector(metrics_df)
    result = selector.select()
    print_selection_summary(result)

    paths = save_selection(result, save_dir=args.report_dir)
    print(f"\nSelection files saved to {args.report_dir}")
    for p in paths:
        print(f"  {p}")

    return result


def run_flip(metrics_df, args):
    """Phase 2: Flip stably negative factors."""
    from trading_system.factors.flipper import FactorFlipper

    flipper = FactorFlipper(metrics_df)
    candidates = flipper.get_flip_candidates()
    print(f"\nFlip candidates (RankIC_IR <= -0.05, RankIC_mean < 0): {len(candidates)}")
    for name in candidates[:10]:
        row = metrics_df[metrics_df["factor_name"] == name].iloc[0]
        print(f"  {name}: RankIC_IR={row['RankIC_IR']:.4f}, RankIC={row['RankIC_mean']:.4f}")

    flipped_df = flipper.create_flipped_metrics()
    return flipped_df


def run_dedup(feature_df, metrics_df, args):
    """Phase 3: Remove highly correlated factors."""
    from trading_system.factors.dedup import FactorDedup

    dedup = FactorDedup(feature_df, metrics_df)

    # Whitelist: keep top factors regardless of correlation
    whitelist = metrics_df.head(20)["factor_name"].tolist()

    result = dedup.deduplicate(threshold=0.85, whitelist=whitelist)

    print(f"\nDeduplication results:")
    print(f"  Kept: {len(result['kept_factors'])}/{len(metrics_df)}")
    print(f"  Dropped: {len(result['dropped_factors'])}")

    if len(result["correlation_clusters"]) > 0:
        print(f"\n  Top correlation clusters:")
        for _, row in result["correlation_clusters"].head(10).iterrows():
            print(f"    {row['survivor']} vs {row['dropped']}: corr={row['correlation']:.3f}")

    # Save correlation clusters
    if len(result["correlation_clusters"]) > 0:
        import pandas as pd
        cluster_path = os.path.join(args.report_dir, "correlation_clusters.csv")
        result["correlation_clusters"].to_csv(cluster_path, index=False)
        print(f"  Correlation clusters: {cluster_path}")

    return result


def run_whitelist(metrics_df, args):
    """Phase 4: Apply family whitelist/blacklist."""
    from trading_system.factors.family import FactorFamily

    family = FactorFamily()
    filtered = family.filter(metrics_df)
    summary = family.family_summary(metrics_df)

    print(f"\nFamily filtering:")
    print(f"  Before: {len(metrics_df)} factors")
    print(f"  After:  {len(filtered)} factors")
    print(f"  Removed: {len(metrics_df) - len(filtered)}")

    print(f"\nFamily summary:")
    print(summary.to_string())

    family.generate_whitelist_report(metrics_df, args.report_dir)
    return filtered


def generate_full_report(metrics_df, feature_df=None, save_dir="./reports"):
    """Generate comprehensive markdown report."""
    from trading_system.factors.evaluator import generate_eval_report

    os.makedirs(save_dir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    # CSV dump
    csv_path = os.path.join(save_dir, f"factor_metrics_{ts}.csv")
    metrics_df.to_csv(csv_path, index=False, float_format="%.6f")
    print(f"\nMetrics CSV: {csv_path}")

    # Markdown report
    if feature_df is not None:
        generate_eval_report(metrics_df, feature_df=feature_df, save_dir=save_dir)
    else:
        generate_eval_report(metrics_df, save_dir=save_dir)


def main():
    parser = argparse.ArgumentParser(description="Unified factor evaluation and selection")
    parser.add_argument("--market", type=str, default="csi300")
    parser.add_argument("--train-start", type=str, default="2016-06-01")
    parser.add_argument("--train-end", type=str, default="2023-12-29")
    parser.add_argument("--report-dir", type=str, default="./reports")

    # Pipeline steps
    parser.add_argument("--select", action="store_true", help="Run factor selection")
    parser.add_argument("--flip", action="store_true", help="Flip negative factors")
    parser.add_argument("--dedup", action="store_true", help="Remove correlated factors")
    parser.add_argument("--whitelist", action="store_true", help="Apply family whitelist")
    parser.add_argument("--all", action="store_true", help="Run full pipeline")
    args = parser.parse_args()

    # Always start with evaluation
    print("=" * 60)
    print("Factor Optimization Pipeline")
    print("=" * 60)

    metrics_df, feature_df, label_series = run_evaluation(args)

    if args.select or args.all:
        result = run_selection(metrics_df, args)
        metrics_df = pd.concat([result.selected, result.dropped]).reset_index(drop=True)

    if args.flip or args.all:
        metrics_df = run_flip(metrics_df, args)

    if args.dedup or args.all:
        dedup_result = run_dedup(feature_df, metrics_df, args)
        metrics_df = metrics_df[metrics_df["factor_name"].isin(dedup_result["kept_factors"])].reset_index(drop=True)

    if args.whitelist or args.all:
        metrics_df = run_whitelist(metrics_df, args)

    # Generate final report
    generate_full_report(metrics_df, feature_df=None, save_dir=args.report_dir)

    print(f"\n{'='*60}")
    print("Done.")


if __name__ == "__main__":
    import pandas as pd  # needed in main()
    main()
