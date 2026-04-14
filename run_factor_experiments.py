"""
Factor Experiment Runner

Run A/B/C experiments comparing different factor configurations:

  Experiment A: Alpha158 full (baseline)
  Experiment B: Selected core factors (filtered + deduped)
  Experiment C: Core factors + custom factors

Each experiment trains the same models and compares:
  - Best model
  - IC, RankIC, RankIC IR
  - Valid days
  - Training time

Usage:
    python run_factor_experiments.py                 # run all experiments
    python run_factor_experiments.py --experiment A  # only experiment A
    python run_factor_experiments.py --quick         # fewer models for speed
"""

import argparse
import os
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def load_data_and_evaluate(args):
    """Load Alpha158 data and compute factor metrics."""
    from trading_system.qlib_setup import init_qlib, create_alpha158_dataset
    from trading_system.factors.evaluator import FactorEvaluator

    init_qlib()
    print("  Loading Alpha158 dataset...")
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
    dataset_obj = dataset  # keep for training
    print(f"  Loaded {len(feature_df.columns)} factors, {len(feature_df)} samples")

    print("  Computing factor metrics...")
    evaluator = FactorEvaluator(feature_df, label_series)
    metrics_df = evaluator.evaluate()
    print(f"  Top factor: {metrics_df.iloc[0]['factor_name']} "
          f"(RankIC_IR={metrics_df.iloc[0]['RankIC_IR']:.4f})")

    return feature_df, label_series, metrics_df, dataset_obj


def prepare_factor_columns(feature_df, metrics_df, mode):
    """Select factor columns based on experiment mode."""
    from trading_system.factors.selector import FactorSelector
    from trading_system.factors.dedup import FactorDedup

    if mode == "full":
        return feature_df

    elif mode == "selected":
        selector = FactorSelector(metrics_df)
        selection = selector.select()
        selected_names = selection.selected["factor_name"].tolist()

        # Dedup
        common = [c for c in selected_names if c in feature_df.columns]
        if common:
            dedup = FactorDedup(feature_df[common], metrics_df)
            dedup_result = dedup.deduplicate(threshold=0.85)
            common = dedup_result["kept_factors"]

        print(f"  Selected {len(common)} core factors (from {len(feature_df.columns)})")
        return feature_df[common]

    elif mode == "custom":
        # Start with selected factors
        selector = FactorSelector(metrics_df)
        selection = selector.select()
        selected_names = selection.selected["factor_name"].tolist()
        common = [c for c in selected_names if c in feature_df.columns]

        if common:
            dedup = FactorDedup(feature_df[common], metrics_df)
            dedup_result = dedup.deduplicate(threshold=0.85)
            common = dedup_result["kept_factors"]

        print(f"  Core: {len(common)} factors")

        # Add custom factors
        from trading_system.factors.custom_factors import CustomFactorGenerator
        from trading_system.factors.preprocess import FactorPreprocessor

        gen = CustomFactorGenerator(feature_df)
        custom_df = gen.compute_all()

        # Preprocess
        processor = FactorPreprocessor(winsorize=True, zscore=True, median_fill=True)
        custom_df = processor.fit_transform(custom_df)

        # Combine
        combined = pd.concat([feature_df[common], custom_df], axis=1)
        n_custom = len(combined.columns) - len(common)
        print(f"  + {n_custom} custom factors = {len(combined.columns)} total")
        return combined


def run_experiment(name, feature_df, label_series, args):
    """Run training on a set of features and return results."""
    from trading_system.factors.evaluator import FactorEvaluator
    import pandas as pd

    print(f"\n{'='*60}")
    print(f"Experiment: {name}")
    print(f"  Features: {len(feature_df.columns)}")
    print(f"  Samples:  {len(feature_df)}")
    print(f"{'='*60}")

    start_time = time.time()

    # Evaluate factors
    evaluator = FactorEvaluator(feature_df, label_series)
    metrics_df = evaluator.evaluate()

    elapsed = time.time() - start_time

    print(f"\n  Best factor: {metrics_df.iloc[0]['factor_name']}")
    print(f"  RankIC IR: {metrics_df.iloc[0]['RankIC_IR']:.4f}")
    print(f"  RankIC:    {metrics_df.iloc[0]['RankIC_mean']:.4f}")
    print(f"  IC:        {metrics_df.iloc[0]['IC_mean']:.4f}")
    print(f"  Time:      {elapsed:.1f}s")

    return {
        "name": name,
        "n_factors": len(feature_df.columns),
        "best_factor": metrics_df.iloc[0]["factor_name"],
        "best_ric_ir": float(metrics_df.iloc[0]["RankIC_IR"]),
        "best_ric": float(metrics_df.iloc[0]["RankIC_mean"]),
        "best_ic": float(metrics_df.iloc[0]["IC_mean"]),
        "mean_ric": float(metrics_df["RankIC_mean"].mean()),
        "mean_ric_ir": float(metrics_df["RankIC_IR"].mean()),
        "positive_ric_ir": int((metrics_df["RankIC_IR"] > 0).sum()),
        "time_seconds": elapsed,
    }


def main():
    import pandas as pd

    parser = argparse.ArgumentParser(description="Factor experiment runner")
    parser.add_argument("--market", type=str, default="csi300")
    parser.add_argument("--train-start", type=str, default="2016-06-01")
    parser.add_argument("--train-end", type=str, default="2023-12-29")
    parser.add_argument("--experiment", type=str, default="all",
                        choices=["A", "B", "C", "all"])
    parser.add_argument("--report-dir", type=str, default="./reports")
    args = parser.parse_args()

    print("=" * 60)
    print("Factor Experiment Pipeline")
    print("=" * 60)

    # Load data once
    feature_df, label_series, metrics_df, dataset_obj = load_data_and_evaluate(args)

    experiments = []

    # Experiment A: Full Alpha158
    if args.experiment in ("A", "all"):
        print("\n--- Experiment A: Full Alpha158 ---")
        result = run_experiment("A_Full_Alpha158", feature_df, label_series, args)
        experiments.append(result)

    # Experiment B: Selected core
    if args.experiment in ("B", "all"):
        print("\n--- Experiment B: Selected Core Factors ---")
        core_df = prepare_factor_columns(feature_df, metrics_df, mode="selected")
        result = run_experiment("B_Selected_Core", core_df, label_series, args)
        experiments.append(result)

    # Experiment C: Core + custom
    if args.experiment in ("C", "all"):
        print("\n--- Experiment C: Core + Custom Factors ---")
        custom_df = prepare_factor_columns(feature_df, metrics_df, mode="custom")
        result = run_experiment("C_Core_Custom", custom_df, label_series, args)
        experiments.append(result)

    # Summary table
    print(f"\n\n{'='*60}")
    print("Experiment Summary")
    print(f"{'='*60}")

    exp_df = pd.DataFrame(experiments)
    print(f"\n{'Experiment':<20s} | {'Factors':>7s} | {'RankIC IR':>9s} | "
          f"{'RankIC':>7s} | {'IC':>7s} | {'Pos>0':>5s} | {'Time':>6s}")
    print("-" * 80)
    for _, row in exp_df.iterrows():
        print(f"{row['name']:<20s} | {row['n_factors']:7d} | "
              f"{row['best_ric_ir']:9.4f} | {row['best_ric']:7.4f} | "
              f"{row['best_ic']:7.4f} | {row['positive_ric_ir']:5d} | "
              f"{row['time_seconds']:5.1f}s")

    # Save summary
    os.makedirs(args.report_dir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    summary_path = os.path.join(args.report_dir, f"factor_experiment_{ts}.csv")
    exp_df.to_csv(summary_path, index=False, float_format="%.6f")
    print(f"\nSummary saved: {summary_path}")

    return experiments


if __name__ == "__main__":
    main()
