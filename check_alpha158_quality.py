"""
Alpha158 Dataset Quality Check

This script directly tests the Alpha158 dataset creation and reports:
- Number of training samples
- Feature NaN rate
- Label distribution
- Feature-label correlations (if any)
- Market coverage issues
- Time period alignment
"""

import sys
import os
import argparse
import pandas as pd
import numpy as np
from datetime import datetime

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PROJECT_ROOT)

from trading_system.qlib_setup import init_qlib, create_alpha158_dataset
from trading_system.config import time_config

def print_header(text: str, width: int = 70):
    print("\n" + "=" * width)
    print(f"  {text}")
    print("=" * width)


def assess_dataset_quality(dataset, segment: str = "train") -> dict:
    """Assess quality of a Qlib dataset segment.

    Parameters
    ----------
    dataset : qlib.data.dataset.DatasetH
        A Qlib dataset object (already created).
    segment : str
        Segment name to assess: "train", "valid", or "test".

    Returns
    -------
    dict
        {
            "ok": bool,          # True if no critical issues
            "issues": [str],     # Critical issues (cause failure)
            "warnings": [str],   # Warnings (non-blocking)
            "metrics": dict      # Raw computed metrics
        }
    """
    issues = []
    warnings = []
    metrics = {
        "clean_samples": 0,
        "feature_nan_rate": 1.0,
        "label_nan_rate": 1.0,
        "label_mean": None,
        "label_std": 0.0,
        "median_corr": None,
    }

    try:
        df = dataset.prepare(segment, col_set=["feature", "label"])

        if len(df) == 0:
            issues.append(f"[{segment}] Segment is EMPTY")
            return {"ok": False, "issues": issues, "warnings": warnings, "metrics": metrics}

        feature_nan = df["feature"].isna().mean().mean()
        label_series_raw = df["label"]
        if isinstance(label_series_raw, pd.DataFrame):
            label_nan = label_series_raw.isna().mean().mean()
            label_col = label_series_raw.iloc[:, 0]
        else:
            label_nan = label_series_raw.isna().mean()
            label_col = label_series_raw

        # Count rows where label is valid (not NaN)
        label_valid_mask = label_col.notna()
        clean_samples = int(label_valid_mask.sum())

        # Compute label stats on valid rows only
        label_valid = label_col[label_valid_mask]
        label_mean = label_valid.mean() if len(label_valid) > 0 else None
        label_std = label_valid.std() if len(label_valid) > 0 else 0.0

        median_corr = None
        if clean_samples > 1000:
            sample_idx = np.random.choice(clean_samples, size=min(1000, clean_samples), replace=False)
            sample_df = df[label_valid_mask].iloc[sample_idx]
        elif clean_samples > 10:
            sample_df = df[label_valid_mask]
        else:
            sample_df = None

        if sample_df is not None and len(sample_df) > 10:
            try:
                features_df = pd.DataFrame(sample_df["feature"].tolist(), index=sample_df.index)
                labels = sample_df["label"]
                if isinstance(labels, pd.DataFrame):
                    labels = labels.iloc[:, 0]
                correlations = features_df.apply(lambda x: x.corr(labels))
                abs_corr = correlations.abs()
                median_corr = abs_corr.median()
            except Exception:
                pass

        metrics = {
            "samples": len(df),
            "clean_samples": clean_samples,
            "feature_nan_rate": feature_nan,
            "label_nan_rate": label_nan,
            "label_mean": label_mean,
            "label_std": label_std,
            "median_corr": median_corr,
        }

        if clean_samples < 10000:
            issues.append(f"Train samples too low: {clean_samples:,} (< 10K)")
        if feature_nan > 0.5:
            issues.append(f"Feature NaN rate too high: {feature_nan:.1%}")
        if label_std < 0.005:
            issues.append(f"Label variance too low: {label_std:.6f}")
        if median_corr is not None and median_corr < 0.01:
            issues.append(f"Feature-label correlation near zero: {median_corr:.4f}")

        if clean_samples < 50000 and clean_samples >= 10000:
            warnings.append(f"Train samples modest: {clean_samples:,} (could be higher)")
        if feature_nan > 0.2 and feature_nan <= 0.5:
            warnings.append(f"Feature NaN rate elevated: {feature_nan:.1%}")
        if label_std < 0.01 and label_std >= 0.005:
            warnings.append(f"Label variance low: {label_std:.6f}")
        if median_corr is not None and median_corr < 0.03 and median_corr >= 0.01:
            warnings.append(f"Feature-label correlation weak: {median_corr:.4f}")

    except Exception as e:
        issues.append(f"[{segment}] Failed to analyze segment: {e}")

    return {
        "ok": len(issues) == 0,
        "issues": issues,
        "warnings": warnings,
        "metrics": metrics,
    }


def check_dataset_quality(label_expr: str = None):
    """Main function to check dataset quality.

    Parameters
    ----------
    label_expr : str, optional
        Custom label expression to pass to create_alpha158_dataset().
        If None, uses Qlib Alpha158 default label.
    """

    print_header("ALPHA158 DATASET QUALITY CHECK")
    print(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    # Initialize Qlib
    print("\n[1/5] Initializing Qlib...")
    try:
        init_qlib()
        print("  [OK] Qlib initialized")
    except Exception as e:
        print(f"  [ERROR] Qlib initialization failed: {e}")
        return

    # Define test configuration
    print("\n[2/5] Dataset configuration:")
    print(f"  Train: {time_config.TRAIN_START} -> {time_config.TRAIN_END}")
    print(f"  Valid: {time_config.VALID_START} -> {time_config.VALID_END}")
    print(f"  Test:  {time_config.TEST_START} -> {time_config.TEST_END}")
    print(f"  Market: csi300")
    print(f"  Features: Alpha158")
    if label_expr:
        print(f"  Label expr: {label_expr}")
    else:
        print(f"  Label expr: (default Alpha158)")

    # Create dataset
    print("\n[3/5] Creating Alpha158 dataset...")
    try:
        dataset = create_alpha158_dataset(
            start_time=time_config.TRAIN_START,
            end_time=time_config.TEST_END,
            fit_start_time=time_config.TRAIN_START,
            fit_end_time=time_config.TRAIN_END,
            market="csi300",
            label_expr=label_expr,
            segments={
                "train": (time_config.TRAIN_START, time_config.TRAIN_END),
                "valid": (time_config.VALID_START, time_config.VALID_END),
                "test": (time_config.TEST_START, time_config.TEST_END),
            }
        )
        print("  [OK] Dataset created")
    except Exception as e:
        print(f"  [ERROR] Dataset creation failed: {e}")
        import traceback
        traceback.print_exc()
        return

    # Analyze each segment
    segments = ["train", "valid", "test"]
    results = {}
    segment_assessments = {}

    for seg in segments:
        print(f"\n[4/5] Analyzing '{seg}' segment...")
        result = assess_dataset_quality(dataset, segment=seg)
        m = result["metrics"]
        results[seg] = m
        segment_assessments[seg] = result

        if result["issues"] and m["clean_samples"] == 0:
            print("  [WARNING] Segment is EMPTY!")
            continue

        print(f"  Feature NaN rate: {m['feature_nan_rate']:.2%}")
        print(f"  Label NaN rate: {m['label_nan_rate']:.2%}")
        print(f"  Clean samples (after dropna): {m['clean_samples']:,}")

        if m["label_mean"] is not None:
            print(f"  Label mean: {m['label_mean']:.6f}")
        print(f"  Label std: {m['label_std']:.6f}")

        if m["label_std"] == 0:
            print("  [WARNING] Label has zero variance!")

        if m["median_corr"] is not None:
            print(f"  Median absolute correlation: {m['median_corr']:.4f}")
            if m["median_corr"] < 0.02:
                print("  [WARNING] Very low correlations - features may not predict label")
        else:
            print("  Skipping correlation analysis (too few samples)")

        for issue in result["issues"]:
            print(f"  [ERROR] {issue}")
        for warning in result["warnings"]:
            print(f"  [!] {warning}")

    # Summary
    print_header("SUMMARY")

    print("\nSegment Statistics:")
    print(f"{'Segment':<10} {'Samples':>12} {'Clean':>12} {'Feat NaN':>12} {'Label NaN':>12} {'Label Std':>12} {'Med Corr':>12}")
    print("-" * 80)

    for seg in segments:
        r = results.get(seg, {})
        samples = r.get("samples", 0)
        clean = r.get("clean_samples", 0)
        feat_nan = r.get("feature_nan_rate", 1.0) * 100
        label_nan = r.get("label_nan_rate", 1.0) * 100
        label_std = r.get("label_std", 0)
        med_corr = r.get("median_corr", None)

        if med_corr is None:
            med_corr_str = "N/A"
        else:
            med_corr_str = f"{med_corr:.4f}"

        print(f"{seg:<10} {samples:>12,} {clean:>12,} {feat_nan:>11.2f}% {label_nan:>11.2f}% {label_std:>11.6f} {med_corr_str:>12}")

    # Overall assessment
    print("\n" + "=" * 80)
    print("  ASSESSMENT")
    print("=" * 80)

    train_assessment = segment_assessments.get("train", {"issues": [], "warnings": []})
    issues = train_assessment["issues"]
    warnings = train_assessment["warnings"]

    if issues:
        print("\nCRITICAL ISSUES:")
        for issue in issues:
            print(f"  [X] {issue}")

    if warnings:
        print("\nWARNINGS:")
        for warning in warnings:
            print(f"  [!] {warning}")

    if not issues and not warnings:
        print("\n[OK] All quality checks passed!")

    # Recommendations
    print("\n" + "=" * 80)
    print("  RECOMMENDATIONS")
    print("=" * 80)

    if issues:
        print("""
Based on the critical issues, you should:

1. Rebuild data from scratch:
   - Delete raw_stock_data/, qlib_csv_data/, and ~/.qlib/qlib_data/cn_data
   - Run: python -m cli.data full --pool csi300

2. Monitor the download process carefully:
   - Check that each stock file gets at least 1000 rows
   - Verify the data covers 2021-2024 (7 years of data)

3. After rebuild, run this check again before training.

4. If NaN rate remains high after rebuild:
   - Check Alpha158 feature computation settings
   - Verify Qlib version compatibility
   - Consider reducing feature set (use only liquid stocks)
        """)
    elif warnings:
        print("""
Based on the warnings:

1. Consider increasing training universe:
   - Use more stocks (500+ instead of 300)
   - Extend training period if possible

2. Try feature selection:
   - Remove high-NaN features
   - Use only features with >95% completeness

3. If correlations remain weak, consider:
   - Different label definition (e.g., 5-day returns instead of 1-day)
   - Different features (add technical indicators, market microstructural features)
   - Longer training period (more samples)
        """)
    else:
        print("""
Dataset quality looks good! If model performance is still poor:

1. Try hyperparameter tuning:
   - Increase model complexity (more trees, deeper trees)
   - Adjust learning rate and early stopping
   - Try different model types (XGBoost, CatBoost)

2. Feature engineering:
   - Add custom technical indicators (RSI, MACD, Bollinger Bands)
   - Industry/sector factors
   - Market-wide factors (index returns, volatility, volume)

3. Problem formulation:
   - Current label: next-day return (very noisy)
   - Try multi-day returns (3-day, 5-day)
   - Try classification instead of regression (up/down)
   - Try ranking-based loss (Rank IC optimization)
        """)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Alpha158 Dataset Quality Check")
    parser.add_argument(
        "--label-expr",
        type=str,
        default=None,
        help='Custom label expression, e.g. "Ref($close, -5)/Ref($open, -1) - 1"',
    )
    args = parser.parse_args()
    check_dataset_quality(label_expr=args.label_expr)
