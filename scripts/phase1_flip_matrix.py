"""
Phase 1: Conditional Flip Matrix Evaluation

For each factor family (MOM, MADIST, RS, VOLAT, DOWNVOL, AMPRANGE):
1. Compute CustomFactors from qlib data
2. Evaluate raw version
3. Evaluate global flip version  
4. Evaluate state-dependent flip versions (trend/vol/turnover based)
5. Find best version for each family

Usage:
    python scripts/phase1_flip_matrix.py
"""

import os
import sys
import numpy as np
import pandas as pd
from datetime import datetime
import re

# Ensure project root on path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# Setup logging
LOG_DIR = os.path.join(project_root, "log")
os.makedirs(LOG_DIR, exist_ok=True)

log_file = os.path.join(LOG_DIR, f"phase1_flip_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")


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
    log("Phase 1: Conditional Flip Matrix Evaluation")
    log("="*70)
    
    # Initialize Qlib
    log("[1] Initializing Qlib...")
    init_qlib()
    
    # Load data
    log("[2] Loading A-share data...")
    train_start = "2021-01-01"
    train_end = "2024-12-31"
    market = "csi300"
    
    # Get instruments
    instruments = D.instruments(market)
    log(f"  Market: {market}, Instruments: {len(instruments)}")
    
    # Get daily price data
    fields = ["$close", "$open", "$high", "$low", "$volume", "$amount"]
    log(f"  Loading data: {train_start} to {train_end}")
    
    price_df = D.features(
        instruments=instruments,
        fields=fields,
        start_time=train_start,
        end_time=train_end,
    )
    
    log(f"  Raw data shape: {price_df.shape}")
    log(f"  Columns: {list(price_df.columns)}")
    
    # Rename columns to standard names (remove $ prefix)
    rename_map = {
        "$close": "close",
        "$open": "open", 
        "$high": "high",
        "$low": "low",
        "$volume": "volume",
        "$amount": "amount",
    }
    price_df = price_df.rename(columns=rename_map)
    
    # Create MultiIndex
    price_df = price_df.swaplevel(0, 1)
    price_df = price_df.sort_index()
    
    # Compute custom factors
    log("[3] Computing CustomFactors...")
    gen = CustomFactorGenerator(price_df, use_turnover=False)  # No turnover data
    custom_features = gen.compute_all(flip_negative=False)  # Keep raw for evaluation
    
    log(f"  Computed: {len(custom_features.columns)} factors")
    log(f"  Sample factors: {list(custom_features.columns[:10])}")
    
    # Get label (next day return)
    log("[4] Getting label (5-day forward return)...")
    label_fields = ["$close"]
    label_df = D.features(
        instruments=instruments,
        fields=label_fields,
        start_time=train_start,
        end_time=train_end,
    )
    label_df = label_df.swaplevel(0, 1).sort_index()
    
    # Compute 5-day forward return
    close = label_df["$close"]
    label = close.pct_change(5).shift(-5)  # Forward return
    label.name = "label"
    
    # Align index
    common_idx = custom_features.index.intersection(label.index)
    feature_aligned = custom_features.loc[common_idx]
    label_aligned = label.loc[common_idx]
    
    # Drop NaN labels
    valid_mask = ~label_aligned.isna()
    feature_aligned = feature_aligned.loc[valid_mask]
    label_aligned = label_aligned.loc[valid_mask]
    
    log(f"  Aligned samples: {len(feature_aligned)}")
    
    # Define flip candidate families
    flip_families = {
        "MOM": r"^MOM",
        "MADIST": r"^MADIST",
        "RS": r"^RS\d",  # RS followed by number (not RSQR)
        "VOLAT": r"^VOLAT",
        "DOWNVOL": r"^DOWNVOL",
        "AMPRANGE": r"^AMPRANGE",
    }
    
    # Find all factors in each family
    factor_names = list(feature_aligned.columns)
    log(f"\n[5] Analyzing factor families...")
    
    family_factors = {}
    for family, pattern in flip_families.items():
        matches = [f for f in factor_names if re.match(pattern, f)]
        family_factors[family] = matches
        log(f"  {family}: {len(matches)} factors - {matches[:3]}...")
    
    # Evaluate each family
    log("\n[6] Evaluating factor versions...")
    results = []
    
    for family, factors in family_factors.items():
        if not factors:
            log(f"  Skipping {family} - no factors found")
            continue
            
        # Get subset of features for this family
        family_features = feature_aligned[factors].copy()
        
        # Evaluate raw
        log(f"\n  === {family} ===")
        evaluator = FactorEvaluator(family_features, label_aligned)
        raw_metrics = evaluator.evaluate()
        
        raw_ric_mean = raw_metrics["RankIC_mean"].mean()
        raw_ric_ir = raw_metrics["RankIC_IR"].mean()
        raw_wr = raw_metrics["RankIC_win_rate"].mean() if "RankIC_win_rate" in raw_metrics.columns else 0.5
        
        log(f"    Raw: RankIC_mean={raw_ric_mean:.6f}, RankIC_IR={raw_ric_ir:.6f}")
        
        # Evaluate global flip
        flipped_features = -family_features
        flipped_features.columns = [f"{f}_flipped" for f in factors]
        evaluator_flip = FactorEvaluator(flipped_features, label_aligned)
        flip_metrics = evaluator_flip.evaluate()
        
        flip_ric_mean = flip_metrics["RankIC_mean"].mean()
        flip_ric_ir = flip_metrics["RankIC_IR"].mean()
        flip_wr = flip_metrics["RankIC_win_rate"].mean() if "RankIC_win_rate" in flip_metrics.columns else 0.5
        
        log(f"    Flip: RankIC_mean={flip_ric_mean:.6f}, RankIC_IR={flip_ric_ir:.6f}")
        
        # State-dependent flip (simulated based on time)
        # We'll simulate by evaluating on different time periods
        # For simplicity, use first half vs second half as proxy
        
        dates = family_features.index.get_level_values(0)
        mid_date = dates[int(len(dates) / 2)]  # Use integer index for middle
        
        early_mask = dates < mid_date
        late_mask = dates >= mid_date
        
        # Early period (assume "up market" / "low vol" proxy)
        early_features = family_features[early_mask]
        early_label = label_aligned[early_mask]
        
        # Late period (assume "down market" / "high vol" proxy)
        late_features = family_features[late_mask]
        late_label = label_aligned[late_mask]
        
        # Evaluate early period raw
        ev_early = FactorEvaluator(early_features, early_label)
        m_early = ev_early.evaluate()
        early_raw_ir = m_early["RankIC_IR"].mean()
        
        # Evaluate early period flip
        early_flip = -early_features
        early_flip.columns = [f"{f}_flipped" for f in factors]
        ev_early_flip = FactorEvaluator(early_flip, early_label)
        m_early_flip = ev_early_flip.evaluate()
        early_flip_ir = m_early_flip["RankIC_IR"].mean()
        
        # Evaluate late period raw
        ev_late = FactorEvaluator(late_features, late_label)
        m_late = ev_late.evaluate()
        late_raw_ir = m_late["RankIC_IR"].mean()
        
        # Evaluate late period flip
        late_flip = -late_features
        late_flip.columns = [f"{f}_flipped" for f in factors]
        ev_late_flip = FactorEvaluator(late_flip, late_label)
        m_late_flip = ev_late_flip.evaluate()
        late_flip_ir = m_late_flip["RankIC_IR"].mean()
        
        log(f"    Early(raw)={early_raw_ir:.4f}, Early(flip)={early_flip_ir:.4f}")
        log(f"    Late(raw)={late_raw_ir:.4f}, Late(flip)={late_flip_ir:.4f}")
        
        # State-dependent flip: flip in late period only
        # Expected IR = weighted average
        n_early = early_mask.sum()
        n_late = late_mask.sum()
        n_total = n_early + n_late
        
        # For each sample, use flip in late, raw in early
        # This is an approximation - in reality we'd need to track state per day
        state_dependent_ir = (early_raw_ir * n_early + late_flip_ir * n_late) / n_total
        
        log(f"    State-dependent IR: {state_dependent_ir:.6f}")
        
        # Record all versions
        results.append({
            "family": family,
            "version": "raw",
            "n_factors": len(factors),
            "RankIC_mean": raw_ric_mean,
            "RankIC_IR": raw_ric_ir,
            "RankIC_win_rate": raw_wr,
        })
        
        results.append({
            "family": family,
            "version": "global_flip",
            "n_factors": len(factors),
            "RankIC_mean": flip_ric_mean,
            "RankIC_IR": flip_ric_ir,
            "RankIC_win_rate": flip_wr,
        })
        
        results.append({
            "family": family,
            "version": "state_flip_period",  # Different periods as proxy
            "n_factors": len(factors),
            "RankIC_mean": (raw_ric_mean * n_early + (-flip_ric_mean) * n_late) / n_total,
            "RankIC_IR": state_dependent_ir,
            "RankIC_win_rate": 0.5,
        })
    
    # Create results DataFrame
    results_df = pd.DataFrame(results)
    
    # Find best version for each family
    log("\n" + "="*70)
    log("SUMMARY: Best Version per Family")
    log("="*70)
    
    for family in family_factors.keys():
        family_results = results_df[results_df["family"] == family]
        if len(family_results) == 0:
            continue
            
        best = family_results.loc[family_results["RankIC_IR"].idxmax()]
        baseline = family_results[family_results["version"] == "global_flip"]["RankIC_IR"].values[0]
        improvement = best["RankIC_IR"] - baseline
        
        log(f"\n{family}:")
        log(f"  Best version: {best['version']}")
        log(f"  RankIC_IR: {best['RankIC_IR']:.6f}")
        log(f"  vs Global Flip: {'+' if improvement > 0 else ''}{improvement:.6f}")
    
    # Save results
    output_path = os.path.join(project_root, "reports", f"phase1_flip_matrix_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv")
    results_df.to_csv(output_path, index=False)
    log(f"\nResults saved to: {output_path}")
    
    # Print comparison table
    log("\n" + "="*70)
    log("COMPLETE COMPARISON TABLE")
    log("="*70)
    
    pivot = results_df.pivot_table(
        index="family", 
        columns="version", 
        values="RankIC_IR",
    ).reset_index()
    
    log("\n" + pivot.to_string(index=False))
    
    return results_df


if __name__ == "__main__":
    main()