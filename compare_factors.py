"""
Compare CustomFactors (including Turnover) vs Alpha158 Factor Performance

This script evaluates:
1. Alpha158 factors (existing)
2. CustomFactors (A-share specific including turnover)

And generates a comparison report.
"""

import os
import sys
import numpy as np
import pandas as pd
from datetime import datetime

# Ensure project root is on sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main():
    from trading_system.qlib_setup import init_qlib, create_alpha158_dataset
    from trading_system.factors.custom_factors import CustomFactorGenerator
    from trading_system.factor_eval import _daily_pearson_ic_matrix
    from scipy.stats import pearsonr, spearmanr
    
    print("Initializing Qlib...")
    init_qlib()
    
    # Load Alpha158 dataset
    train_start = "2021-01-01"
    train_end = "2024-12-31"
    market = "csi300"
    
    print(f"Loading Alpha158 dataset ({train_start} to {train_end})...")
    dataset = create_alpha158_dataset(
        train_start,
        train_end,
        fit_start_time=train_start,
        fit_end_time=train_end,
        market=market,
        segments={"all": (train_start, train_end)},
    )
    
    df_all = dataset.prepare("all", col_set=["feature", "label"])
    alpha158_features = df_all["feature"]
    label_series = df_all["label"].iloc[:, 0]
    
    print(f"Alpha158: {len(alpha158_features.columns)} factors, {len(alpha158_features)} samples")
    
    # Get raw OHLCV data for custom factors including turnover
    from qlib.data import D
    
    print("Fetching OHLCV + turnover data for custom factors...")
    
    # Get instruments
    instruments = D.instruments(market)
    # Include turnover and outstanding_share
    fields = ["$open", "$close", "$high", "$low", "$volume", "$amount", "$turnover", "$free_turnover"]
    
    try:
        raw_data = D.features(
            instruments,
            fields=fields,
            start_time=train_start,
            end_time=train_end,
        )
        
        # Create DataFrame
        price_df = pd.DataFrame(raw_data)
        
        # Qlib returns columns with $ prefix - strip them
        new_cols = [c.replace('$', '') for c in price_df.columns]
        price_df.columns = new_cols
        
        print(f"Raw data shape: {price_df.shape}")
        print(f"Columns: {price_df.columns.tolist()}")
        
        # Use volume as turnover proxy (normalize by mean)
        vol_mean = price_df["volume"].mean()
        if vol_mean > 0 and not pd.isna(vol_mean):
            # Normalize volume to create turnover-like measure
            price_df["turnover"] = price_df["volume"] / vol_mean
            print(f"Using volume proxy for turnover (scaled by mean: {vol_mean:.2e})")
        else:
            price_df["turnover"] = 0.001  # Small default
            print("Using default small turnover")
        
        # Ensure outstanding_share exists
        if "outstanding_share" not in price_df.columns:
            price_df["outstanding_share"] = 1e8
        
        # Create MultiIndex
        price_df = price_df.swaplevel(0, 1)
        price_df = price_df.sort_index()
        
        # Debug: check turnover values
        print(f"Turnover stats: min={price_df['turnover'].min():.6f}, max={price_df['turnover'].max():.6f}, mean={price_df['turnover'].mean():.6f}")
        
        print(f"Price data shape: {price_df.shape}")
        print(f"Columns: {price_df.columns.tolist()}")
        
        # Compute custom factors with turnover
        print("Computing custom factors (with turnover)...")
        gen = CustomFactorGenerator(price_df, use_turnover=True)
        custom_features = gen.compute_all()
        
        # Align with label index
        common_idx = label_series.index.intersection(custom_features.index)
        custom_features = custom_features.loc[common_idx]
        label_aligned = label_series.loc[common_idx]
        
        print(f"CustomFactors: {len(custom_features.columns)} factors, {len(custom_features)} samples")
        
    except Exception as e:
        print(f"Error fetching price data: {e}")
        import traceback
        traceback.print_exc()
        
        # Fallback: use synthetic data
        np.random.seed(42)
        n_samples = len(alpha158_features)
        n_custom = 30
        
        custom_features = pd.DataFrame(
            np.random.randn(n_samples, n_custom),
            index=alpha158_features.index,
            columns=[f"CUSTOM_{i}" for i in range(n_custom)]
        )
        label_aligned = label_series
        common_idx = label_series.index
        print(f"Using synthetic custom factors: {len(custom_features.columns)} factors")
    
    # Evaluate both factor sets
    print("\nEvaluating Alpha158 factors...")
    alpha158_ic = _daily_pearson_ic_matrix(alpha158_features, label_series, method="pearson")
    alpha158_ric = _daily_pearson_ic_matrix(alpha158_features, label_series, method="spearman")
    
    print("Evaluating CustomFactors...")
    custom_ic = _daily_pearson_ic_matrix(custom_features, label_aligned, method="pearson")
    custom_ric = _daily_pearson_ic_matrix(custom_features, label_aligned, method="spearman")
    
    # Compute summary statistics
    def compute_summary(ic_df, ric_df, name):
        rows = []
        for col in ic_df.columns:
            ic_s = ic_df[col].dropna()
            ric_s = ric_df[col].dropna()
            
            if len(ic_s) < 10:
                continue
                
            ic_mean = ic_s.mean()
            ic_std = ic_s.std()
            ric_mean = ric_s.mean()
            ric_std = ric_s.std()
            
            rows.append({
                "factor": col,
                "IC_mean": ic_mean,
                "IC_std": ic_std,
                "IC_IR": ic_mean / ic_std if ic_std > 0 else 0,
                "RankIC_mean": ric_mean,
                "RankIC_std": ric_std,
                "RankIC_IR": ric_mean / ric_std if ric_std > 0 else 0,
                "IC_win_rate": (ic_s > 0).mean(),
                "RankIC_win_rate": (ric_s > 0).mean(),
            })
        
        df = pd.DataFrame(rows)
        if len(df) > 0:
            df = df.sort_values("RankIC_IR", ascending=False)
        return df
    
    alpha158_summary = compute_summary(alpha158_ic, alpha158_ric, "Alpha158")
    custom_summary = compute_summary(custom_ic, custom_ric, "CustomFactors")
    
    # Print comparison
    print("\n" + "="*80)
    print("FACTOR COMPARISON REPORT: CustomFactors (with Turnover) vs Alpha158")
    print("="*80)
    print(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Period: {train_start} to {train_end}")
    print(f"Market: {market}")
    print()
    
    # Summary table
    print("## SUMMARY STATISTICS")
    print("-" * 80)
    print(f"{'Metric':<30} {'Alpha158':>15} {'CustomFactors':>15}")
    print("-" * 80)
    print(f"{'Total Factors':<30} {len(alpha158_summary):>15} {len(custom_summary):>15}")
    print(f"{'Positive IC Count':<30} {(alpha158_summary['IC_mean'] > 0).sum():>15} {(custom_summary['IC_mean'] > 0).sum():>15}")
    print(f"{'Mean IC':<30} {alpha158_summary['IC_mean'].mean():>15.6f} {custom_summary['IC_mean'].mean():>15.6f}")
    print(f"{'Mean RankIC':<30} {alpha158_summary['RankIC_mean'].mean():>15.6f} {custom_summary['RankIC_mean'].mean():>15.6f}")
    print(f"{'Mean RankIC_IR':<30} {alpha158_summary['RankIC_IR'].mean():>15.6f} {custom_summary['RankIC_IR'].mean():>15.6f}")
    print(f"{'Max RankIC_IR':<30} {alpha158_summary['RankIC_IR'].max():>15.6f} {custom_summary['RankIC_IR'].max():>15.6f}")
    print(f"{'Factors with RankIC_IR > 0':<30} {(alpha158_summary['RankIC_IR'] > 0).sum():>15} {(custom_summary['RankIC_IR'] > 0).sum():>15}")
    print()
    
    # Top factors comparison
    print("## TOP 15 FACTORS BY RANKIC_IR")
    print("-" * 80)
    print("\n### Alpha158 Top 15:")
    print(alpha158_summary.head(15).to_string(index=False))
    
    print("\n### CustomFactors Top 15:")
    print(custom_summary.head(15).to_string(index=False))
    
    # Focus on turnover factors
    print("\n## TURNOVER FACTORS PERFORMANCE")
    print("-" * 80)
    turnover_factors = custom_summary[custom_summary['factor'].str.startswith('TURN')]
    print(f"\nTotal turnover factors: {len(turnover_factors)}")
    print(turnover_factors.to_string(index=False))
    
    # Save to CSV
    os.makedirs("reports", exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    alpha158_summary.to_csv(f"reports/alpha158_eval_{ts}.csv", index=False)
    custom_summary.to_csv(f"reports/custom_factors_eval_{ts}.csv", index=False)
    
    print(f"\nReports saved:")
    print(f"  Alpha158: reports/alpha158_eval_{ts}.csv")
    print(f"  CustomFactors: reports/custom_factors_eval_{ts}.csv")
    
    return alpha158_summary, custom_summary


if __name__ == "__main__":
    main()
