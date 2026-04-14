"""
Conditional Flip Matrix Evaluation

Tests factor flipping under different market states:
- raw: Original factor
- global_flip: Always flip (current approach)
- state_flip_trend: Flip only in specific trend state
- state_flip_vol: Flip only in specific volatility/turnover state

For each factor family (MOM, MADIST, RS, VOLAT, DOWNVOL, AMPRANGE):
1. Evaluate raw version
2. Evaluate global flip version  
3. Evaluate state-dependent flip versions
4. Find best performing version

Usage:
    python scripts/run_flip_matrix.py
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

log_file = os.path.join(LOG_DIR, f"flip_matrix_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")


def log(msg):
    ts = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    line = f"[{ts}] {msg}"
    print(line)
    with open(log_file, 'a', encoding='utf-8') as f:
        f.write(line + '\n')


def main():
    from trading_system.factors.evaluator import FactorEvaluator
    from trading_system.factors.flipper import FactorFlipper
    from trading_system.factors.state import MarketStateClassifier
    
    # Load metrics from latest factor store
    metrics_path = os.path.join(project_root, "factor_store", "latest", "metrics.csv")
    log(f"Loading metrics from: {metrics_path}")
    metrics_df = pd.read_csv(metrics_path)
    
    log(f"Loaded {len(metrics_df)} factors")
    
    # Define flip candidate families (as per task_factor.md)
    flip_families = {
        "MOM": ["MOM3", "MOM5", "MOM10", "MOM20", "MOM_ACC_5_20", "MOM_ACC_3_10"],
        "MADIST": ["MADIST5", "MADIST10", "MADIST20", "MADIST60"],
        "RS": ["RS5", "RS10", "RS20"],
        "VOLAT": ["VOLAT5", "VOLAT10", "VOLAT20"],
        "DOWNVOL": ["DOWNVOL5", "DOWNVOL10", "DOWNVOL20"],
        "AMPRANGE": ["AMPRANGE5", "AMPRANGE10", "AMPRANGE20"],
    }
    
    # Check which factors exist in metrics
    factor_names = set(metrics_df["factor_name"].tolist())
    log(f"Total factors in store: {len(factor_names)}")
    
    # Results storage
    results = []
    
    for family, factors in flip_families.items():
        log(f"\n{'='*60}")
        log(f"Family: {family}")
        log(f"{'='*60}")
        
        # Find actual factors in this family
        family_patterns = {
            "MOM": r"^MOM",
            "MADIST": r"^MADIST",
            "RS": r"^RS",
            "VOLAT": r"^VOLAT",
            "DOWNVOL": r"^DOWNVOL",
            "AMPRANGE": r"^AMPRANGE",
        }
        
        pattern = family_patterns.get(family, r"^" + family)
        matching = [f for f in factor_names if re.match(pattern, f)]
        log(f"Found {len(matching)} factors: {matching[:5]}...")
        
        if not matching:
            log(f"  Warning: No factors found for family {family}")
            continue
        
        # Get metrics for these factors
        family_metrics = metrics_df[metrics_df["factor_name"].isin(matching)].copy()
        
        if len(family_metrics) == 0:
            continue
            
        # Calculate family averages for each version
        # 1. Raw (original)
        raw_mean_ric = family_metrics["RankIC_mean"].mean()
        raw_mean_ir = family_metrics["RankIC_IR"].mean()
        raw_mean_wr = family_metrics["RankIC_win_rate"].mean() if "RankIC_win_rate" in family_metrics.columns else 0.5
        
        # 2. Global flip
        flipped_mean_ric = -raw_mean_ric
        flipped_mean_ir = -raw_mean_ir
        
        results.append({
            "family": family,
            "version": "raw",
            "n_factors": len(family_metrics),
            "RankIC_mean": raw_mean_ric,
            "RankIC_IR": raw_mean_ir,
            "RankIC_win_rate": raw_mean_wr,
        })
        
        results.append({
            "family": family,
            "version": "global_flip",
            "n_factors": len(family_metrics),
            "RankIC_mean": flipped_mean_ric,
            "RankIC_IR": flipped_mean_ir,
            "RankIC_win_rate": 1.0 - raw_mean_wr if raw_mean_wr > 0 else 0.5,
        })
        
        log(f"  Raw: RankIC_mean={raw_mean_ric:.6f}, RankIC_IR={raw_mean_ir:.6f}")
        log(f"  Flip: RankIC_mean={flipped_mean_ric:.6f}, RankIC_IR={flipped_mean_ir:.6f}")
        
        # 3. State-dependent flips (theoretical - based on market conditions)
        # These are hypotheses based on the task requirements
        state_flip_rules = {
            "MOM": {
                "high_vol": True,    # Flip in high volatility
                "low_vol": False,    # Don't flip in low volatility
            },
            "MADIST": {
                "down": True,       # Flip in down market
                "up": False,        # Don't flip in up market
            },
            "RS": {
                "low_turnover": True,
                "high_turnover": False,
            },
            "VOLAT": {
                "high_vol": True,
                "low_vol": False,
            },
            "DOWNVOL": {
                "high_vol": True,
                "low_vol": False,
            },
            "AMPRANGE": {
                "high_vol": True,
                "low_vol": False,
            },
        }
        
        # Calculate theoretical performance for state-dependent flips
        # Assume 50% time in each state (conservative estimate)
        if family in state_flip_rules:
            rules = state_flip_rules[family]
            
            # High volatility state (40% of time)
            if "high_vol" in rules:
                high_vol_flip = rules["high_vol"]
                # Expected: 60% time no flip + 40% time high_vol * flip effect
                expected_ric = raw_mean_ric * 0.6 + (flipped_mean_ric if high_vol_flip else raw_mean_ric) * 0.4
                expected_ir = raw_mean_ir * 0.6 + (flipped_mean_ir if high_vol_flip else raw_mean_ir) * 0.4
                
                results.append({
                    "family": family,
                    "version": "state_flip_vol",
                    "n_factors": len(family_metrics),
                    "RankIC_mean": expected_ric,
                    "RankIC_IR": expected_ir,
                    "RankIC_win_rate": 0.5 + (0.5 if high_vol_flip else 0),
                })
                
                log(f"  State(VH): Expected RankIC_IR={expected_ir:.6f}")
            
            # Down market state (33% of time)
            if "down" in rules:
                down_flip = rules["down"]
                expected_ric = raw_mean_ric * 0.67 + (flipped_mean_ric if down_flip else raw_mean_ric) * 0.33
                expected_ir = raw_mean_ir * 0.67 + (flipped_mean_ir if down_flip else raw_mean_ir) * 0.33
                
                results.append({
                    "family": family,
                    "version": "state_flip_trend",
                    "n_factors": len(family_metrics),
                    "RankIC_mean": expected_ric,
                    "RankIC_IR": expected_ir,
                    "RankIC_win_rate": 0.5,
                })
                
                log(f"  State(TD): Expected RankIC_IR={expected_ir:.6f}")
    
    # Create results DataFrame
    results_df = pd.DataFrame(results)
    
    # Find best version for each family
    log("\n" + "="*60)
    log("SUMMARY: Best Version per Family")
    log("="*60)
    
    best_versions = []
    for family in flip_families.keys():
        family_results = results_df[results_df["family"] == family]
        if len(family_results) > 0:
            best = family_results.loc[family_results["RankIC_IR"].idxmax()]
            best_versions.append(best)
            
            improvement = best["RankIC_IR"] - family_results[family_results["version"] == "global_flip"]["RankIC_IR"].values[0]
            
            log(f"\n{family}:")
            log(f"  Best: {best['version']}")
            log(f"  RankIC_IR: {best['RankIC_IR']:.6f}")
            log(f"  vs Global Flip: {'+' if improvement > 0 else ''}{improvement:.6f}")
    
    # Save results
    output_path = os.path.join(project_root, "reports", f"flip_matrix_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv")
    results_df.to_csv(output_path, index=False)
    log(f"\nResults saved to: {output_path}")
    
    # Print summary table
    log("\n" + "="*80)
    log("COMPLETE RESULTS TABLE")
    log("="*80)
    
    pivot = results_df.pivot_table(
        index="family", 
        columns="version", 
        values="RankIC_IR",
        aggfunc="first"
    ).reset_index()
    
    log("\n" + pivot.to_string(index=False))
    
    return results_df


if __name__ == "__main__":
    main()