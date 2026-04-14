"""
RSRS Factor Family Comprehensive Evaluation Script

Implements the full task from task_rsrs.md:
  Phase 1: RSRS factor implementation & integration
  Phase 2: Single-factor evaluation (1d/5d/10d, 3 parameter groups)
  Phase 3: Library comparison (A/B/C/D experiments)
  Phase 4: Enhanced validation (state splits, interactions, final report)

Usage:
    python run_rsrs_eval.py                  # Full pipeline
    python run_rsrs_eval.py --phase 1        # Phase 1 only
    python run_rsrs_eval.py --phase 2        # Phase 2 only
    python run_rsrs_eval.py --phase 3        # Phase 3 only
    python run_rsrs_eval.py --phase 4        # Phase 4 only
    python run_rsrs_eval.py --label-days 5   # Override label days for all phases
"""

import os
import sys
import argparse
import numpy as np
import pandas as pd
from datetime import datetime
from scipy.stats import pearsonr, spearmanr, ttest_1samp

# Project root is two levels up: scripts/rsrs/ -> scripts/ -> trading/
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, PROJECT_ROOT)

REPORT_DIR = os.path.join(PROJECT_ROOT, "reports", "rsrs")
os.makedirs(REPORT_DIR, exist_ok=True)


# ============================================================================
# Data Loading Helpers
# ============================================================================

def load_qlib_data(train_start, train_end, market="csi300"):
    """Load Alpha158 features + labels + raw OHLCV from Qlib.

    Returns:
        alpha158_features: MultiIndex DataFrame (date, instrument) × 158
        label_series: MultiIndex Series (date, instrument)
        price_df: MultiIndex DataFrame with open, close, high, low, volume, amount, turnover
    """
    from trading_system.qlib_setup import init_qlib, create_alpha158_dataset

    init_qlib()
    print(f"Loading Alpha158 dataset ({train_start} to {train_end})...")

    dataset = create_alpha158_dataset(
        train_start, train_end,
        fit_start_time=train_start,
        fit_end_time=train_end,
        market=market,
        segments={"all": (train_start, train_end)},
    )

    df_all = dataset.prepare("all", col_set=["feature", "label"])
    alpha158_features = df_all["feature"]
    label_series = df_all["label"].iloc[:, 0]

    print(f"Alpha158: {len(alpha158_features.columns)} factors, {len(alpha158_features)} samples")

    # Fetch raw OHLCV data
    print("Fetching OHLCV data for custom factors...")
    from qlib.data import D

    instruments = D.instruments(market)
    fields = ["$open", "$close", "$high", "$low", "$volume", "$amount", "$turnover", "$free_turnover"]

    raw_data = D.features(instruments, fields=fields, start_time=train_start, end_time=train_end)
    price_df = pd.DataFrame(raw_data)

    # Strip $ prefix
    new_cols = [c.replace("$", "") for c in price_df.columns]
    price_df.columns = new_cols

    # Use volume as turnover proxy if real turnover is all NaN
    if price_df["turnover"].isna().all() or price_df["turnover"].std() < 1e-10:
        vol_mean = price_df["volume"].mean()
        if vol_mean > 0 and not pd.isna(vol_mean):
            price_df["turnover"] = price_df["volume"] / vol_mean
            print(f"  Using volume proxy for turnover (mean={vol_mean:.2e})")

    if "outstanding_share" not in price_df.columns:
        price_df["outstanding_share"] = 1e8

    # Create MultiIndex
    price_df = price_df.swaplevel(0, 1)
    price_df = price_df.sort_index()

    print(f"Price data: {price_df.shape}, index levels: {price_df.index.names}")
    return alpha158_features, label_series, price_df


def compute_label_series(price_df, label_days):
    """Compute forward return label for given lookahead days.

    Args:
        price_df: MultiIndex DataFrame with 'close' column.
        label_days: Number of days ahead (1, 5, 10).

    Returns:
        MultiIndex Series of forward returns.
    """
    close = price_df["close"]
    if label_days == 1:
        label = close.pct_change().shift(-1)
    else:
        # Refined N-day return: (close_{t+N} - close_{t+1}) / close_{t+1}
        label = close.shift(-label_days) / close.shift(-1) - 1

    label = label.dropna()
    label.name = "label"
    return label


def compute_custom_factors(price_df):
    """Compute CustomFactors (non-RSRS) from price data.

    Returns:
        DataFrame with all custom factors (excluding RSRS).
    """
    from trading_system.factors.custom_factors import CustomFactorGenerator

    print("Computing CustomFactors...")
    gen = CustomFactorGenerator(price_df, use_turnover=True)
    custom_factors = gen.compute_all(flip_negative=True, include_rsrs=False)
    print(f"  CustomFactors: {len(custom_factors.columns)} factors")
    return custom_factors


def compute_rsrs_factors(price_df):
    """Compute RSRS factor family.

    Returns:
        DataFrame with all RSRS factors + interactions.
    """
    from trading_system.factors.rsrs import RSRSFactorGenerator
    from trading_system.factors.custom_factors import CustomFactorGenerator

    print("Computing RSRS factors...")
    rsrs_gen = RSRSFactorGenerator(price_df)
    rsrs_factors = rsrs_gen.compute_all()
    print(f"  RSRS core factors: {len(rsrs_factors.columns)}")

    # Compute interactions with existing custom factors
    gen = CustomFactorGenerator(price_df, use_turnover=True)
    custom_factors = gen.compute_all(flip_negative=True, include_rsrs=False)
    interactions = rsrs_gen.compute_interactions(custom_factors)

    if len(interactions.columns) > 0:
        rsrs_factors = pd.concat([rsrs_factors, interactions], axis=1)
        print(f"  RSRS interactions: {len(interactions.columns)}")

    print(f"  Total RSRS factors: {len(rsrs_factors.columns)}")
    return rsrs_factors


def align_features_labels(*factor_dfs, label_series):
    """Align multiple factor DataFrames with label series on common index.

    Args:
        *factor_dfs: Variable number of factor DataFrames.
        label_series: Label Series.

    Returns:
        Tuple of (aligned_factor_dfs..., aligned_label).
    """
    common_idx = label_series.index
    for df in factor_dfs:
        common_idx = common_idx.intersection(df.index)

    aligned = [df.loc[common_idx] for df in factor_dfs]
    aligned_label = label_series.loc[common_idx]
    return *aligned, aligned_label


# ============================================================================
# Evaluation Helpers
# ============================================================================

def evaluate_factors(feature_df, label_series, n_quantiles=10, min_samples=30):
    """Full factor evaluation (IC, RankIC, Long-Short).

    Returns:
        DataFrame sorted by RankIC_IR descending.
    """
    from trading_system.factors.evaluator import FactorEvaluator
    evaluator = FactorEvaluator(feature_df, label_series)
    return evaluator.evaluate(n_quantiles=n_quantiles, min_samples=min_samples)


def run_selection(metrics_df):
    """Apply screening rules."""
    from trading_system.factors.selector import FactorSelector
    selector = FactorSelector(metrics_df)
    return selector.select()


def run_flip(metrics_df, threshold=-0.05):
    """Identify and create flipped factor metrics."""
    from trading_system.factors.flipper import FactorFlipper
    flipper = FactorFlipper(metrics_df)
    candidates = flipper.get_flip_candidates(threshold=threshold)
    flipped_df = flipper.create_flipped_metrics(threshold=threshold)
    return candidates, flipped_df


def run_dedup(feature_df, metrics_df, threshold=0.85):
    """Correlation-based deduplication."""
    from trading_system.factors.dedup import FactorDedup
    dedup = FactorDedup(feature_df, metrics_df)
    whitelist = metrics_df.head(20)["factor_name"].tolist()
    return dedup.deduplicate(threshold=threshold, whitelist=whitelist)


# ============================================================================
# Phase 1: Single-Factor Evaluation of RSRS Family
# ============================================================================

def phase1_single_factor_eval(rsrs_factors, label_series, label_days):
    """Evaluate each RSRS factor individually across label periods.

    Generates: reports/rsrs_single_factor_eval_{ts}.csv
    """
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    print(f"\n{'='*60}")
    print(f"Phase 1: RSRS Single-Factor Evaluation (label_days={label_days})")
    print(f"{'='*60}")

    # Align
    rsrs_aligned, label_aligned = align_features_labels(
        rsrs_factors, label_series=label_series
    )

    print(f"Evaluating {len(rsrs_aligned.columns)} RSRS factors on {len(rsrs_aligned)} samples...")

    metrics_df = evaluate_factors(rsrs_aligned, label_aligned)

    # Display top results
    print(f"\nTop RSRS factors by RankIC_IR:")
    for i, (_, row) in enumerate(metrics_df.head(15).iterrows(), 1):
        print(f"  {i:2d}. {row['factor_name']:25s}  RankIC_IR={row['RankIC_IR']:.6f}  "
              f"RankIC={row['RankIC_mean']:.6f}  IC={row['IC_mean']:.6f}  "
              f"IC_WinRate={row['IC_win_rate']:.2%}  Valid={row['valid_ratio']:.2%}")

    # Save
    csv_path = os.path.join(REPORT_DIR, f"rsrs_single_factor_eval_ld{label_days}_{ts}.csv")
    metrics_df.to_csv(csv_path, index=False, float_format="%.8f")
    print(f"\nSaved: {csv_path}")

    return metrics_df


# ============================================================================
# Phase 2: Library Comparison Experiments
# ============================================================================

def phase2_library_comparison(
    alpha158_features, custom_factors, rsrs_factors, label_series,
    label_days, experiment_label
):
    """Run experiment groups A/B/C/D and compare.

    Experiment A: Alpha158 + CustomFactors (baseline, no RSRS)
    Experiment B: Alpha158 + CustomFactors + RSRS
    Experiment C: RSRS only (cross-sectional)
    Experiment D: Experiment B + dedup

    Returns:
        Dict of experiment_name -> metrics_df
    """
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    print(f"\n{'='*60}")
    print(f"Phase 2: Library Comparison (label_days={label_days})")
    print(f"{'='*60}")

    results = {}

    # --- Align all data ---
    (a158_aligned, custom_aligned, rsrs_aligned, label_aligned) = align_features_labels(
        alpha158_features, custom_factors, rsrs_factors, label_series=label_series
    )

    # --- Experiment A: Baseline (Alpha158 + CustomFactors, no RSRS) ---
    print("\n--- Experiment A: Alpha158 + CustomFactors (baseline) ---")
    exp_a = pd.concat([a158_aligned, custom_aligned], axis=1)
    print(f"  Features: {len(exp_a.columns)} (A158={len(a158_aligned.columns)} + Custom={len(custom_aligned.columns)})")
    metrics_a = evaluate_factors(exp_a, label_aligned)
    results["A_baseline"] = metrics_a
    _print_top_n(metrics_a, "Experiment A", 10)

    # --- Experiment B: Baseline + RSRS ---
    print("\n--- Experiment B: Alpha158 + CustomFactors + RSRS ---")
    exp_b = pd.concat([a158_aligned, custom_aligned, rsrs_aligned], axis=1)
    print(f"  Features: {len(exp_b.columns)} (+ RSRS={len(rsrs_aligned.columns)})")
    metrics_b = evaluate_factors(exp_b, label_aligned)
    results["B_plus_rsrs"] = metrics_b
    _print_top_n(metrics_b, "Experiment B", 10)

    # --- Experiment C: RSRS only ---
    print("\n--- Experiment C: RSRS only ---")
    print(f"  Features: {len(rsrs_aligned.columns)}")
    metrics_c = evaluate_factors(rsrs_aligned, label_aligned)
    results["C_rsrs_only"] = metrics_c
    _print_top_n(metrics_c, "Experiment C", 10)

    # --- Experiment D: B + dedup ---
    print("\n--- Experiment D: Experiment B + dedup ---")
    dedup_result = run_dedup(exp_b, metrics_b, threshold=0.85)
    kept_factors = dedup_result["kept_factors"]
    metrics_d = metrics_b[metrics_b["factor_name"].isin(kept_factors)].reset_index(drop=True)
    metrics_d = metrics_d.sort_values("RankIC_IR", ascending=False).reset_index(drop=True)
    results["D_rsrs_dedup"] = metrics_d
    _print_top_n(metrics_d, "Experiment D", 10)

    # Which RSRS factors survived dedup?
    rsrs_names = [c for c in rsrs_aligned.columns]
    rsrs_in_dedup = [f for f in kept_factors if f in rsrs_names]
    print(f"\n  RSRS factors surviving dedup: {len(rsrs_in_dedup)}/{len(rsrs_names)}")
    for f in rsrs_in_dedup:
        row = metrics_d[metrics_d["factor_name"] == f].iloc[0] if len(metrics_d[metrics_d["factor_name"] == f]) > 0 else None
        if row is not None:
            print(f"    {f}: RankIC_IR={row['RankIC_IR']:.6f}")
    rsrs_dropped = [f for f in rsrs_names if f not in kept_factors]
    print(f"  RSRS factors dropped by dedup: {len(rsrs_dropped)}")
    for f in rsrs_dropped[:5]:
        row = metrics_b[metrics_b["factor_name"] == f].iloc[0] if len(metrics_b[metrics_b["factor_name"] == f]) > 0 else None
        if row is not None:
            print(f"    {f}: RankIC_IR={row['RankIC_IR']:.6f}")

    # --- Save comparison ---
    comparison_rows = []
    for name, mdf in results.items():
        comparison_rows.append({
            "experiment": name,
            "n_factors": len(mdf),
            "mean_IC": mdf["IC_mean"].mean(),
            "mean_RankIC": mdf["RankIC_mean"].mean(),
            "mean_RankIC_IR": mdf["RankIC_IR"].mean(),
            "max_RankIC_IR": mdf["RankIC_IR"].max(),
            "n_positive_RankIC_IR": (mdf["RankIC_IR"] > 0).sum(),
            "n_RankIC_IR_gt_0_05": (mdf["RankIC_IR"] > 0.05).sum(),
            "n_RankIC_IR_gt_0_1": (mdf["RankIC_IR"] > 0.1).sum(),
            "mean_LS_Sharpe": mdf["LS_Sharpe"].mean(),
            "best_factor": mdf.iloc[0]["factor_name"] if len(mdf) > 0 else "",
        })

    comparison_df = pd.DataFrame(comparison_rows)
    csv_path = os.path.join(REPORT_DIR, f"rsrs_library_comparison_ld{label_days}_{ts}.csv")
    comparison_df.to_csv(csv_path, index=False, float_format="%.6f")
    print(f"\nComparison saved: {csv_path}")
    print(comparison_df.to_string(index=False))

    # Save individual experiment metrics
    for name, mdf in results.items():
        exp_csv = os.path.join(REPORT_DIR, f"rsrs_model_{name}_ld{label_days}_{ts}.csv")
        mdf.to_csv(exp_csv, index=False, float_format="%.6f")

    return results, comparison_df


# ============================================================================
# Phase 3: State-Split Analysis
# ============================================================================

def phase3_state_split(custom_factors, rsrs_factors, label_series, price_df, label_days):
    """Evaluate RSRS factors under different market states.

    States: up/down/sideways, high_vol/low_vol.
    """
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    print(f"\n{'='*60}")
    print(f"Phase 3: State-Split Analysis (label_days={label_days})")
    print(f"{'='*60}")

    from trading_system.factors.state import MarketStateClassifier

    classifier = MarketStateClassifier()

    # Compute market-level metrics for state classification
    # Use cross-sectional mean return as proxy for market return
    close = price_df["close"]
    market_return = close.groupby(level=0).mean().pct_change()

    # Get price series for volatility classification
    market_prices = close.groupby(level=0).mean()
    market_returns = market_return

    # Classify states per date
    trend_states = {}
    vol_states = {}
    dates = market_prices.index

    for i in range(20, len(dates)):
        dt = dates[i]
        # Trend: 20-day window return
        try:
            win_ret = float(market_prices.iloc[i] / market_prices.iloc[max(0, i - 20)] - 1)
            if win_ret > 0.05:
                trend_states[dt] = "up"
            elif win_ret < -0.05:
                trend_states[dt] = "down"
            else:
                trend_states[dt] = "sideways"
        except Exception:
            trend_states[dt] = "sideways"

        # Volatility: compare 20-day vol to rolling history
        try:
            vol_window = market_returns.iloc[max(0, i - 60):i]
            current_vol = float(market_returns.iloc[max(0, i - 20):i].std())
            vol_percentile = (vol_window < current_vol).mean()
            vol_states[dt] = "high_vol" if vol_percentile > 0.6 else "low_vol"
        except Exception:
            vol_states[dt] = "low_vol"

    # Combine factors
    combined_factors = pd.concat([custom_factors, rsrs_factors], axis=1)
    rsrs_cols = list(rsrs_factors.columns)

    # Align
    combined_aligned, label_aligned, = align_features_labels(
        combined_factors, label_series=label_series
    )

    # Evaluate per state
    state_results = {}
    for state_name, state_dict in [("trend", trend_states), ("vol", vol_states)]:
        print(f"\n  State dimension: {state_name}")
        for state_val in sorted(set(state_dict.values())):
            state_dates = [d for d, v in state_dict.items() if v == state_val]
            state_dates = [d for d in state_dates if d in combined_aligned.index]

            if len(state_dates) < 100:
                print(f"    {state_val}: {len(state_dates)} dates (too few, skipping)")
                continue

            sub_factors = combined_aligned.loc[state_dates]
            sub_label = label_aligned.loc[state_dates]

            # Evaluate only RSRS factors
            rsrs_sub = sub_factors[rsrs_cols]
            if rsrs_sub.notna().sum().sum() == 0:
                print(f"    {state_val}: no valid RSRS data")
                continue

            try:
                evaluator = evaluate_factors(rsrs_sub, sub_label)
                key = f"{state_name}_{state_val}"
                state_results[key] = evaluator

                # Print summary
                rsrs_in_result = evaluator[evaluator["factor_name"].isin(rsrs_cols)]
                if len(rsrs_in_result) > 0:
                    best = rsrs_in_result.iloc[0]
                    print(f"    {state_val} ({len(state_dates)} dates): "
                          f"Best RSRS = {best['factor_name']} "
                          f"RankIC_IR={best['RankIC_IR']:.4f} "
                          f"Mean RankIC_IR={rsrs_in_result['RankIC_IR'].mean():.4f}")
            except Exception as e:
                print(f"    {state_val}: Error - {e}")

    # Save state results
    if state_results:
        all_rows = []
        for key, mdf in state_results.items():
            for _, row in mdf.iterrows():
                all_rows.append({"state": key, **row.to_dict()})

        state_df = pd.DataFrame(all_rows)
        csv_path = os.path.join(REPORT_DIR, f"rsrs_state_split_ld{label_days}_{ts}.csv")
        state_df.to_csv(csv_path, index=False, float_format="%.6f")
        print(f"\nState split saved: {csv_path}")

    return state_results


# ============================================================================
# Phase 4: Final Report Generation
# ============================================================================

def phase4_generate_report(
    single_factor_results,  # dict of label_days -> metrics_df
    library_comparison,     # dict of label_days -> comparison_df
    experiment_results,     # dict of label_days -> experiment metrics
    state_results,          # dict of label_days -> state metrics
):
    """Generate comprehensive Markdown report."""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = os.path.join(REPORT_DIR, f"rsrs_report_{ts}.md")

    lines = []
    lines.append("# RSRS Factor Family — Comprehensive Evaluation Report\n")
    lines.append(f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    lines.append("---\n")

    # 1. Executive Summary
    lines.append("## 1. Executive Summary\n")

    # Find best RSRS factor across all label periods
    best_overall = None
    best_ric_ir = -999
    best_ld = None

    for ld, mdf in single_factor_results.items():
        if len(mdf) > 0:
            top = mdf.iloc[0]
            if top["RankIC_IR"] > best_ric_ir:
                best_ric_ir = top["RankIC_IR"]
                best_overall = top["factor_name"]
                best_ld = ld

    lines.append(f"- **Best RSRS factor overall:** {best_overall} (label_days={best_ld}, RankIC_IR={best_ric_ir:.6f})\n")

    # Compare library experiments across label periods
    lines.append("### Library Comparison Summary\n")
    lines.append("| Label Days | Experiment | N Factors | Mean RankIC_IR | Max RankIC_IR | Best Factor |")
    lines.append("|------------|------------|-----------|----------------|---------------|-------------|")
    for ld in sorted(library_comparison.keys()):
        comp_df = library_comparison[ld]
        for _, row in comp_df.iterrows():
            lines.append(
                f"| {ld} | {row['experiment']} | {row['n_factors']} | "
                f"{row['mean_RankIC_IR']:.6f} | {row['max_RankIC_IR']:.6f} | {row['best_factor']} |"
            )
    lines.append("")

    # 2. RSRS Factor Definitions
    lines.append("## 2. RSRS Factor Definitions\n")
    lines.append("For each stock, on each date, regress past N days of high on low:\n")
    lines.append("```")
    lines.append("high_t = alpha + beta * low_t + eps_t")
    lines.append("```\n")
    lines.append("| Factor | Definition |")
    lines.append("|--------|-----------|")
    lines.append("| RSRS_BETA_18 | Raw slope beta from N=18 regression |")
    lines.append("| RSRS_R2_18 | R² (goodness of fit) from N=18 regression |")
    lines.append("| RSRS_Z_18_600 | Beta z-score relative to M=600 day historical distribution |")
    lines.append("| RSRSN_18_600 | Corrected score: RSRS_Z × R² |")
    lines.append("| RSRS_RIGHT_18_600 | Right-skew corrected: RSRS_Z × beta × R² |")
    lines.append("| RSRSN_16_300 | Robustness: N=16, M=300 |")
    lines.append("| RSRSN_20_500 | Robustness: N=20, M=500 |")
    lines.append("")

    # 3. Single-Factor Performance
    lines.append("## 3. Single-Factor Performance\n")
    for ld in sorted(single_factor_results.keys()):
        mdf = single_factor_results[ld]
        lines.append(f"### Label Period: {ld}d\n")

        # RSRS family breakdown
        lines.append("| Factor | IC_mean | IC_IR | RankIC_mean | RankIC_IR | IC_win_rate | Valid_ratio |")
        lines.append("|--------|---------|-------|-------------|-----------|-------------|-------------|")
        for _, row in mdf.iterrows():
            lines.append(
                f"| {row['factor_name']} | {row['IC_mean']:.6f} | {row['IC_IR']:.4f} | "
                f"{row['RankIC_mean']:.6f} | {row['RankIC_IR']:.6f} | "
                f"{row['IC_win_rate']:.2%} | {row['valid_ratio']:.2%} |"
            )
        lines.append("")

    # 4. Library Comparison
    lines.append("## 4. Library Comparison (With vs Without RSRS)\n")
    for ld in sorted(library_comparison.keys()):
        lines.append(f"### Label Period: {ld}d\n")
        lines.append(library_comparison[ld].to_markdown(index=False))
        lines.append("")

        # Delta analysis
        if ld in experiment_results:
            exp = experiment_results[ld]
            if "A_baseline" in exp and "B_plus_rsrs" in exp:
                a_mean = exp["A_baseline"]["RankIC_IR"].mean()
                b_mean = exp["B_plus_rsrs"]["RankIC_IR"].mean()
                a_max = exp["A_baseline"]["RankIC_IR"].max()
                b_max = exp["B_plus_rsrs"]["RankIC_IR"].max()
                delta_mean = b_mean - a_mean
                delta_max = b_max - a_max

                lines.append(f"**Delta (B - A):**\n")
                lines.append(f"- Mean RankIC_IR: {a_mean:.6f} → {b_mean:.6f} (Δ={delta_mean:+.6f})\n")
                lines.append(f"- Max RankIC_IR:  {a_max:.6f} → {b_max:.6f} (Δ={delta_max:+.6f})\n")

                if delta_mean > 0:
                    lines.append(f"- **Assessment:** Adding RSRS slightly improves mean RankIC_IR.\n")
                else:
                    lines.append(f"- **Assessment:** Adding RSRS does not improve mean RankIC_IR.\n")
        lines.append("")

    # 5. Dedup Analysis
    lines.append("## 5. Deduplication Analysis\n")
    for ld in sorted(library_comparison.keys()):
        comp = library_comparison[ld]
        d_row = comp[comp["experiment"] == "D_rsrs_dedup"]
        if len(d_row) > 0:
            d_row = d_row.iloc[0]
            b_row = comp[comp["experiment"] == "B_plus_rsrs"]
            if len(b_row) > 0:
                b_row = b_row.iloc[0]
                lines.append(f"### Label Period: {ld}d\n")
                lines.append(f"- Before dedup (B): {int(b_row['n_factors'])} factors")
                lines.append(f"- After dedup (D):  {int(d_row['n_factors'])} factors")
                lines.append(f"- Mean RankIC_IR before: {b_row['mean_RankIC_IR']:.6f}")
                lines.append(f"- Mean RankIC_IR after:  {d_row['mean_RankIC_IR']:.6f}")
                lines.append("")

    # 6. State-Split Analysis
    lines.append("## 6. State-Split Analysis\n")
    for ld in sorted(state_results.keys()):
        lines.append(f"### Label Period: {ld}d\n")
        for state_key, mdf in state_results[ld].items():
            rsrs_mdf = mdf[mdf["factor_name"].str.startswith("RSRS")]
            if len(rsrs_mdf) > 0:
                lines.append(f"**State: {state_key}**\n")
                lines.append(f"- Mean RankIC_IR (RSRS): {rsrs_mdf['RankIC_IR'].mean():.6f}")
                lines.append(f"- Best RankIC_IR (RSRS): {rsrs_mdf.iloc[0]['factor_name']} = {rsrs_mdf.iloc[0]['RankIC_IR']:.6f}")
                lines.append("")
        lines.append("")

    # 7. Final Conclusion
    lines.append("## 7. Final Conclusion\n")

    # Determine the verdict
    verdict = _determine_verdict(single_factor_results, library_comparison, state_results)
    lines.append(f"### Verdict: **{verdict['recommendation']}**\n")
    lines.append(f"- Best RSRS variant: {verdict['best_factor']}")
    lines.append(f"- Best label period: {verdict['best_label']}d")
    lines.append(f"- Single-factor tier: {verdict['single_factor_tier']}")
    lines.append(f"- Model-level impact: {verdict['model_impact']}")
    lines.append(f"- Stability: {verdict['stability']}")
    lines.append("")
    lines.append(f"**Rationale:** {verdict['rationale']}\n")

    # Write report
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"\n{'='*60}")
    print(f"Final report saved: {report_path}")
    print(f"{'='*60}")

    return report_path


def _determine_verdict(single_factor_results, library_comparison, state_results):
    """Determine final recommendation based on quantitative evidence."""
    best_factor = "N/A"
    best_ric_ir = 0
    best_ld = 1
    best_tier = "Unknown"

    # Find best RSRS factor
    for ld, mdf in single_factor_results.items():
        if len(mdf) > 0:
            top = mdf.iloc[0]
            if top["RankIC_IR"] > best_ric_ir:
                best_ric_ir = top["RankIC_IR"]
                best_factor = top["factor_name"]
                best_ld = ld

    # Tier classification
    if best_ric_ir >= 0.1:
        best_tier = "Core strong factor"
    elif best_ric_ir >= 0.05:
        best_tier = "Medium auxiliary factor"
    elif best_ric_ir >= 0.02:
        best_tier = "Weak but usable as interaction base"
    else:
        best_tier = "No significant alpha"

    # Model impact
    model_impact = "No clear improvement"
    for ld, comp_df in library_comparison.items():
        a_row = comp_df[comp_df["experiment"] == "A_baseline"]
        b_row = comp_df[comp_df["experiment"] == "B_plus_rsrs"]
        if len(a_row) > 0 and len(b_row) > 0:
            a_mean = a_row.iloc[0]["mean_RankIC_IR"]
            b_mean = b_row.iloc[0]["mean_RankIC_IR"]
            if b_mean - a_mean > 0.001:
                model_impact = f"Slight improvement (Δ={b_mean - a_mean:+.6f})"
            elif b_mean - a_mean > -0.001:
                model_impact = f"Negligible change (Δ={b_mean - a_mean:+.6f})"
            else:
                model_impact = f"Degradation (Δ={b_mean - a_mean:+.6f})"

    # Stability
    stability = "Insufficient data"
    if len(state_results) > 0:
        stability = "Mixed across states"

    # Recommendation
    if best_ric_ir >= 0.05 and "improvement" in model_impact.lower():
        recommendation = "建议保留"
        rationale = "RSRS shows solid single-factor alpha and provides incremental model-level improvement."
    elif best_ric_ir >= 0.05:
        recommendation = "建议作为可选因子保留"
        rationale = "RSRS has decent single-factor performance but does not clearly improve the overall model."
    elif best_ric_ir >= 0.02:
        recommendation = "建议仅作为交互因子或过滤器使用"
        rationale = "RSRS is weak as standalone but may add value as interaction term or regime filter."
    else:
        recommendation = "建议移除，不纳入正式因子库"
        rationale = "RSRS shows negligible alpha in this cross-sectional framework."

    return {
        "recommendation": recommendation,
        "best_factor": best_factor,
        "best_label": best_ld,
        "single_factor_tier": best_tier,
        "model_impact": model_impact,
        "stability": stability,
        "rationale": rationale,
    }


# ============================================================================
# Utility
# ============================================================================

def _print_top_n(metrics_df, label, n=10):
    """Print top N factors."""
    print(f"  {label} — Top {min(n, len(metrics_df))} by RankIC_IR:")
    for i, (_, row) in enumerate(metrics_df.head(n).iterrows(), 1):
        print(f"    {i:2d}. {row['factor_name']:25s}  RankIC_IR={row['RankIC_IR']:.6f}  "
              f"RankIC={row['RankIC_mean']:.6f}")


# ============================================================================
# Main Pipeline
# ============================================================================

def run_full_pipeline(label_days_list, train_start, train_end, market):
    """Run the complete RSRS evaluation pipeline."""
    print("=" * 70)
    print("  RSRS Factor Family — Full Evaluation Pipeline")
    print("=" * 70)

    # Load base data once
    alpha158_features, label_base, price_df = load_qlib_data(train_start, train_end, market)

    # Compute custom factors once
    custom_factors = compute_custom_factors(price_df)
    # Compute RSRS factors once
    rsrs_factors = compute_rsrs_factors(price_df)

    all_single_results = {}
    all_library_comparison = {}
    all_experiment_results = {}
    all_state_results = {}

    for ld in label_days_list:
        print(f"\n{'#'*70}")
        print(f"# Processing label_days = {ld}")
        print(f"{'#'*70}")

        # Compute label for this period
        if ld == 1:
            label = label_base
        else:
            label = compute_label_series(price_df, ld)

        # Phase 1: Single-factor evaluation
        single_metrics = phase1_single_factor_eval(rsrs_factors, label, ld)
        all_single_results[ld] = single_metrics

        # Phase 2: Library comparison
        exp_results, comp_df = phase2_library_comparison(
            alpha158_features, custom_factors, rsrs_factors, label, ld, f"ld{ld}"
        )
        all_library_comparison[ld] = comp_df
        all_experiment_results[ld] = exp_results

        # Phase 3: State split
        state_res = phase3_state_split(custom_factors, rsrs_factors, label, price_df, ld)
        all_state_results[ld] = state_res

    # Phase 4: Final report
    phase4_generate_report(
        all_single_results,
        all_library_comparison,
        all_experiment_results,
        all_state_results,
    )

    print("\n" + "=" * 70)
    print("  Pipeline complete!")
    print("=" * 70)


def main():
    parser = argparse.ArgumentParser(description="RSRS Factor Family Evaluation")
    parser.add_argument("--phase", type=int, default=0, choices=[0, 1, 2, 3, 4],
                        help="Run specific phase (0=all)")
    parser.add_argument("--label-days", type=int, nargs="+", default=[1, 5, 10],
                        help="Label lookahead days (default: 1 5 10)")
    parser.add_argument("--train-start", type=str, default="2021-01-01",
                        help="Training data start date")
    parser.add_argument("--train-end", type=str, default="2025-12-31",
                        help="Training data end date")
    parser.add_argument("--market", type=str, default="csi300",
                        help="Market universe (default: csi300)")

    args = parser.parse_args()

    if args.phase == 0:
        run_full_pipeline(args.label_days, args.train_start, args.train_end, args.market)
    elif args.phase == 1:
        # Phase 1 only
        alpha158_features, label_base, price_df = load_qlib_data(args.train_start, args.train_end, args.market)
        rsrs_factors = compute_rsrs_factors(price_df)
        for ld in args.label_days:
            label = label_base if ld == 1 else compute_label_series(price_df, ld)
            phase1_single_factor_eval(rsrs_factors, label, ld)
    elif args.phase == 2:
        alpha158_features, label_base, price_df = load_qlib_data(args.train_start, args.train_end, args.market)
        custom_factors = compute_custom_factors(price_df)
        rsrs_factors = compute_rsrs_factors(price_df)
        for ld in args.label_days:
            label = label_base if ld == 1 else compute_label_series(price_df, ld)
            phase2_library_comparison(alpha158_features, custom_factors, rsrs_factors, label, ld, f"ld{ld}")
    elif args.phase == 3:
        alpha158_features, label_base, price_df = load_qlib_data(args.train_start, args.train_end, args.market)
        custom_factors = compute_custom_factors(price_df)
        rsrs_factors = compute_rsrs_factors(price_df)
        for ld in args.label_days:
            label = label_base if ld == 1 else compute_label_series(price_df, ld)
            phase3_state_split(custom_factors, rsrs_factors, label, price_df, ld)
    elif args.phase == 4:
        print("Phase 4 requires data from Phases 1-3. Run full pipeline (--phase 0) first.")


if __name__ == "__main__":
    main()
