"""
Phase 7-8: Family Budget Constraints + Final Evaluation

- Apply family budget limits:
  - 反转类: ≤ 10
  - 换手类: ≤ 8
  - 锚定类: ≤ 10
  
- Final evaluation with unified metrics:
  - RankIC / IR
  - Yearly performance
  - Long-Short returns
  - Stability

Usage:
    python scripts/phase7_8_final_eval.py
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

log_file = os.path.join(LOG_DIR, f"phase7_8_final_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")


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
    log("Phase 7-8: Family Budget + Final Evaluation")
    log("="*70)
    
    # Initialize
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
    
    # Compute all factors
    log("[3] Computing all factors...")
    gen = CustomFactorGenerator(price_df, use_turnover=False)
    features = gen.compute_all(flip_negative=True)
    log(f"  Total factors: {len(features.columns)}")
    
    # Get label (5-day forward return)
    close = price_df["close"]
    label = close.pct_change(5).shift(-5)
    label.name = "label"
    
    # Align
    common_idx = features.index.intersection(label.index)
    feat_aligned = features.loc[common_idx]
    label_aligned = label.loc[common_idx]
    
    valid_mask = ~label_aligned.isna()
    feat_aligned = feat_aligned.loc[valid_mask]
    label_aligned = label_aligned.loc[valid_mask]
    
    log(f"  Samples: {len(feat_aligned)}")
    
    # Evaluate
    log("[4] Evaluating all factors...")
    evaluator = FactorEvaluator(feat_aligned, label_aligned)
    metrics_df = evaluator.evaluate()
    
    # =========================================================================
    # Phase 7: Family Budget
    # =========================================================================
    log("\n" + "="*70)
    log("Phase 7: FAMILY BUDGET CONSTRAINTS")
    log("="*70)
    
    # Define factor families
    family_rules = {
        "reversal": ["MOM", "MADIST", "RS", "VOLAT", "DOWNVOL", "AMPRANGE"],
        "turnover": ["TURN", "VOLZ", "VOLMA", "PV_COOP", "VPCORR"],
        "anchor": ["DIST_HIGH", "DIST_LOW", "DAYS_SINCE", "BREAKOUT", "REBOUND"],
    }
    
    budgets = {
        "reversal": 10,
        "turnover": 8,
        "anchor": 10,
    }
    
    # Assign factors to families
    selected_by_family = {}
    
    for family, prefixes in family_rules.items():
        # Find factors in this family
        family_factors = []
        for col in metrics_df["factor_name"]:
            for prefix in prefixes:
                if col.startswith(prefix):
                    family_factors.append(col)
                    break
        
        # Sort by RankIC_IR and take top budget
        family_metrics = metrics_df[metrics_df["factor_name"].isin(family_factors)]
        family_metrics = family_metrics.sort_values("RankIC_IR", ascending=False)
        
        selected = family_metrics.head(budgets[family])["factor_name"].tolist()
        selected_by_family[family] = selected
        
        log(f"\n{family} (budget: {budgets[family]}):")
        for i, fn in enumerate(selected[:5], 1):
            ir = family_metrics[family_metrics["factor_name"] == fn]["RankIC_IR"].values[0]
            log(f"  {i}. {fn}: RankIC_IR={ir:.4f}")
        if len(selected) > 5:
            log(f"  ... and {len(selected) - 5} more")
    
    # Combine selected
    all_selected = []
    for family, factors in selected_by_family.items():
        all_selected.extend(factors)
    
    log(f"\nTotal selected after budget: {len(all_selected)}")
    
    # =========================================================================
    # Phase 8: Final Evaluation
    # =========================================================================
    log("\n" + "="*70)
    log("Phase 8: FINAL EVALUATION")
    log("="*70)
    
    # Get metrics for selected factors
    selected_metrics = metrics_df[metrics_df["factor_name"].isin(all_selected)]
    
    log(f"\n[Selected Factors Summary]")
    log(f"  Count: {len(selected_metrics)}")
    log(f"  Mean RankIC: {selected_metrics['RankIC_mean'].mean():.6f}")
    log(f"  Mean RankIC_IR: {selected_metrics['RankIC_IR'].mean():.6f}")
    log(f"  Positive IC: {(selected_metrics['RankIC_mean'] > 0).sum()}/{len(selected_metrics)}")
    
    # Yearly performance
    log(f"\n[Yearly RankIC_mean]")
    dates = feat_aligned.index.get_level_values(0)
    years = dates.year.unique()
    
    yearly_results = []
    for year in sorted(years):
        year_mask = dates == year
        year_features = feat_aligned[year_mask]
        year_labels = label_aligned[year_mask]
        
        if len(year_features) > 0:
            year_eval = FactorEvaluator(year_features, year_labels)
            year_metrics = year_eval.evaluate()
            
            # Match selected factors
            year_selected = year_metrics[year_metrics["factor_name"].isin(all_selected)]
            if len(year_selected) > 0:
                mean_ric = year_selected["RankIC_mean"].mean()
                yearly_results.append({"year": year, "RankIC_mean": mean_ric})
                log(f"  {year}: {mean_ric:.6f}")
    
    # Long-Short return
    log(f"\n[Long-Short Performance]")
    for q in [0.1, 0.2]:
        top_return = selected_metrics[f"LS_return_q{int(q*100)}"].mean() if f"LS_return_q{int(q*100)}" in selected_metrics.columns else 0
        log(f"  Top {int(q*100)}% avg return: {top_return:.6f}")
    
    # Top 10 factors
    log(f"\n[TOP 10 SELECTED FACTORS]")
    top10 = selected_metrics.sort_values("RankIC_IR", ascending=False).head(10)
    for i, row in enumerate(top10.itertuples(), 1):
        log(f"  {i}. {row.factor_name}: RankIC_IR={row.RankIC_IR:.4f}, RankIC_mean={row.RankIC_mean:.4f}")
    
    # Compare with baseline (original CustomFactors)
    log(f"\n[COMPARISON WITH BASELINE]")
    
    # Get baseline from previous results
    baseline_path = os.path.join(project_root, "factor_store", "latest", "metrics.csv")
    if os.path.exists(baseline_path):
        baseline_df = pd.read_csv(baseline_path)
        baseline_top30 = baseline_df.head(30)
        
        log(f"  Baseline (Alpha158 top 30): Mean RankIC_IR = {baseline_top30['RankIC_IR'].mean():.4f}")
        log(f"  Current (Budget-selected): Mean RankIC_IR = {selected_metrics['RankIC_IR'].mean():.4f}")
        
        improvement = selected_metrics['RankIC_IR'].mean() - baseline_top30['RankIC_IR'].mean()
        log(f"  Improvement: {'+' if improvement > 0 else ''}{improvement:.4f}")
    
    # Save final results
    output_path = os.path.join(project_root, "reports", f"phase7_8_final_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv")
    selected_metrics.to_csv(output_path, index=False)
    log(f"\nResults saved to: {output_path}")
    
    # Save factor list
    factor_list_path = os.path.join(project_root, "factor_store", "latest", "selected_final.csv")
    pd.DataFrame({"factor_name": all_selected}).to_csv(factor_list_path, index=False)
    log(f"Factor list saved to: {factor_list_path}")
    
    return selected_metrics


if __name__ == "__main__":
    main()