"""
Phase 6: Multi-period Matching Matrix

Test factor windows vs label horizons to find optimal combinations:
- Factor windows: 5 / 10 / 20 / 60
- Label horizons: 1 / 3 / 5 / 10 days

Output: Best combinations table

Usage:
    python scripts/phase6_multi_period.py
"""

import os
import sys
import numpy as np
import pandas as pd
from datetime import datetime

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

LOG_DIR = os.path.join(project_root, "log")
os.makedirs(LOG_DIR, exist_ok=True)

log_file = os.path.join(LOG_DIR, f"phase6_multi_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")


def log(msg):
    ts = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    line = f"[{ts}] {msg}"
    print(line)
    with open(log_file, 'a', encoding='utf-8') as f:
        f.write(line + '\n')


def main():
    from qlib.data import D
    from trading_system.factors.custom_factors import CustomFactorGenerator
    from trading_system.factors.evaluator import FactorEvaluator
    from trading_system.qlib_setup import init_qlib
    
    log("="*70)
    log("Phase 6: Multi-period Matching")
    log("="*70)
    
    # Initialize Qlib
    log("[1] Initializing Qlib...")
    init_qlib()
    
    # Load data
    log("[2] Loading data...")
    train_start = "2021-01-01"
    train_end = "2024-12-31"
    market = "csi300"
    
    instruments = D.instruments(market)
    
    fields = ["$close", "$open", "$high", "$low", "$volume", "$amount"]
    price_df = D.features(instruments=instruments, fields=fields, 
                         start_time=train_start, end_time=train_end)
    
    rename_map = {"$close": "close", "$open": "open", "$high": "high", 
                  "$low": "low", "$volume": "volume", "$amount": "amount"}
    price_df = price_df.rename(columns=rename_map)
    price_df = price_df.swaplevel(0, 1).sort_index()
    
    log(f"  Price data: {price_df.shape}")
    
    # Generate factors with different windows
    log("[3] Computing factors with different windows...")
    close = price_df["close"]
    
    # For each factor window, compute factors
    factor_windows = [5, 10, 20, 60]
    label_horizons = [1, 3, 5, 10]
    
    # Compute key factors for each window
    all_features = {}
    
    for fw in factor_windows:
        # Momentum
        all_features[f"MOM{fw}"] = close.pct_change(fw)
        
        # MA Deviation
        ma = close.rolling(fw).mean()
        all_features[f"MADIST{fw}"] = close / ma - 1
        
        # Volatility
        daily_ret = close.pct_change()
        all_features[f"VOLAT{fw}"] = daily_ret.rolling(fw).std()
    
    # Convert to DataFrame
    feature_df = pd.DataFrame(all_features, index=close.index)
    feature_df = feature_df.dropna()
    
    log(f"  Feature columns: {list(feature_df.columns)}")
    
    # For each label horizon, evaluate
    log("[4] Evaluating across label horizons...")
    results = []
    
    for label_days in label_horizons:
        log(f"\n  Label horizon: {label_days} days")
        
        # Compute label
        label = close.pct_change(label_days).shift(-label_days)
        label.name = "label"
        
        # Align
        common_idx = feature_df.index.intersection(label.index)
        feat_aligned = feature_df.loc[common_idx]
        label_aligned = label.loc[common_idx]
        
        # Drop NaN
        valid_mask = ~label_aligned.isna()
        feat_aligned = feat_aligned.loc[valid_mask]
        label_aligned = label_aligned.loc[valid_mask]
        
        log(f"    Samples: {len(feat_aligned)}")
        
        # Evaluate
        evaluator = FactorEvaluator(feat_aligned, label_aligned)
        metrics = evaluator.evaluate()
        
        # Get best per factor family
        for fw in factor_windows:
            mom_row = metrics[metrics["factor_name"] == f"MOM{fw}"]
            madist_row = metrics[metrics["factor_name"] == f"MADIST{fw}"]
            volat_row = metrics[metrics["factor_name"] == f"VOLAT{fw}"]
            
            for row, family in [(mom_row, "MOM"), (madist_row, "MADIST"), (volat_row, "VOLAT")]:
                if len(row) > 0:
                    r = row.iloc[0]
                    results.append({
                        "factor_window": fw,
                        "label_horizon": label_days,
                        "factor_family": family,
                        "RankIC_mean": r["RankIC_mean"],
                        "RankIC_IR": r["RankIC_IR"],
                        "RankIC_win_rate": r.get("RankIC_win_rate", 0.5),
                    })
    
    # Create results DataFrame
    results_df = pd.DataFrame(results)
    
    # Find best combination per family
    log("\n" + "="*70)
    log("BEST COMBINATIONS PER FAMILY")
    log("="*70)
    
    for family in ["MOM", "MADIST", "VOLAT"]:
        family_results = results_df[results_df["factor_family"] == family]
        if len(family_results) > 0:
            best = family_results.loc[family_results["RankIC_IR"].idxmax()]
            log(f"\n{family}:")
            log(f"  Best: Factor window={int(best['factor_window'])}, Label={int(best['label_horizon'])}")
            log(f"  RankIC_IR: {best['RankIC_IR']:.4f}")
    
    # Pivot table
    log("\n" + "="*70)
    log("COMPLETE MATRIX: RankIC_IR")
    log("="*70)
    
    for family in ["MOM", "MADIST", "VOLAT"]:
        log(f"\n{family}:")
        family_results = results_df[results_df["factor_family"] == family]
        pivot = family_results.pivot(index="factor_window", columns="label_horizon", values="RankIC_IR")
        log(f"\n{pivot.to_string()}")
    
    # Save results
    output_path = os.path.join(project_root, "reports", f"phase6_multi_period_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv")
    results_df.to_csv(output_path, index=False)
    log(f"\nResults saved to: {output_path}")
    
    return results_df


if __name__ == "__main__":
    main()