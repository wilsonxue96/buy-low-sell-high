"""
Comprehensive Evaluation of New Five Factor Categories

Evaluate residual, liquidity, idiosyncratic risk, behavioral, and fundamental factors:
- Single factor evaluation
- Factor library comparison (A-G groups)
- LGBM model comparison
- Final recommendations

Usage:
    python evaluate_new_factors.py
"""

import os
import sys
import numpy as np
import pandas as pd
from datetime import datetime
from scipy.stats import pearsonr, spearmanr
from sklearn.metrics import mean_squared_error

# Ensure project root is on sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Setup logging
LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "log")
os.makedirs(LOG_DIR, exist_ok=True)

ts = datetime.now().strftime('%Y%m%d_%H%M%S')
log_file = os.path.join(LOG_DIR, f"new_factors_eval_{ts}.log")


def log(msg):
    """Log to both console and file."""
    ts_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    line = f"[{ts_str}] {msg}"
    print(line)
    with open(log_file, 'a', encoding='utf-8') as f:
        f.write(line + '\n')


def main():
    from trading_system.qlib_setup import init_qlib, create_alpha158_dataset
    from trading_system.factors.custom_factors import CustomFactorGenerator
    from trading_system.factors.new_factor_groups import NewFactorGenerator
    from trading_system.factors.evaluator import FactorEvaluator
    from trading_system.factors.dedup import FactorDedup
    from qlib.data import D
    from lightgbm import LGBMRegressor

    log("=" * 80)
    log("NEW FACTORS EVALUATION: Five Categories")
    log("=" * 80)
    
    # ========================================================================
    # [1/6] Initialize Qlib and Load Data
    # ========================================================================
    log("\n[1/6] Initializing Qlib and loading CSI300 data...")
    init_qlib()
    
    train_start = "2021-01-01"
    train_end = "2024-12-31"
    market = "csi300"
    
    # Load raw price data for new factors
    instruments = D.instruments(market)
    fields = ["$open", "$close", "$high", "$low", "$volume", "$amount", "$turnover", "$free_turnover"]
    
    raw_data = D.features(
        instruments,
        fields=fields,
        start_time=train_start,
        end_time=train_end,
    )
    
    price_df = pd.DataFrame(raw_data)
    new_cols = [c.replace('$', '') for c in price_df.columns]
    price_df.columns = new_cols
    
    # Create proper MultiIndex
    price_df = price_df.swaplevel(0, 1)
    price_df = price_df.sort_index()
    
    # Ensure required columns exist
    if "outstanding_share" not in price_df.columns:
        price_df["outstanding_share"] = 1e8
    
    log(f"  Price data shape: {price_df.shape}")
    log(f"  Date range: {price_df.index.get_level_values(0).min()} to {price_df.index.get_level_values(0).max()}")
    
    # ========================================================================
    # [2/6] Compute All Factor Libraries
    # ========================================================================
    log("\n[2/6] Computing all factor libraries...")
    
    # A: Alpha158
    log("  Computing Alpha158...")
    dataset_158 = create_alpha158_dataset(
        train_start,
        train_end,
        fit_start_time=train_start,
        fit_end_time=train_end,
        market=market,
        segments={
            "train": (train_start, "2023-12-31"),
            "valid": ("2024-01-01", train_end),
        },
    )
    
    df_train_158 = dataset_158.prepare("train", col_set=["feature", "label"])
    df_valid_158 = dataset_158.prepare("valid", col_set=["feature", "label"])
    
    alpha158_features = pd.concat([df_train_158["feature"], df_valid_158["feature"]])
    alpha158_labels = pd.concat([df_train_158["label"].iloc[:, 0], df_valid_158["label"].iloc[:, 0]])
    
    # Ensure consistent index format: (date, instrument) for all
    if alpha158_features.index.names == ['instrument', 'datetime']:
        alpha158_features = alpha158_features.swaplevel(0, 1).sort_index()
        alpha158_labels = alpha158_labels.swaplevel(0, 1).sort_index()
    elif alpha158_features.index.names == ['datetime', 'instrument']:
        alpha158_features = alpha158_features.sort_index()
        alpha158_labels = alpha158_labels.sort_index()
    
    log(f"    Alpha158: {len(alpha158_features.columns)} factors")
    
    # Compute market return for residual factors
    log("  Computing market index...")
    try:
        mkt_fields = ["$close"]
        mkt_raw = D.features(
            D.instruments("all"),
            mkt_fields,
            start_time=train_start,
            end_time=train_end,
        )
        mkt_df = pd.DataFrame(mkt_raw)
        mkt_df.columns = [c.replace('$', '') for c in mkt_df.columns]
        mkt_df = mkt_df.swaplevel(0, 1).sort_index()
        mkt_series = mkt_df["close"].groupby(level=0).mean().pct_change()
        mkt_index = pd.DataFrame({"close": mkt_series})
        mkt_index.index.name = "instrument"
        mkt_index = mkt_index.swaplevel(0, 1)
    except Exception as e:
        log(f"    Warning: Could not compute market index: {e}")
        mkt_index = None
    
    # B: CustomFactors
    log("  Computing CustomFactors...")
    gen_cf = CustomFactorGenerator(price_df, use_turnover=True)
    custom_factors = gen_cf.compute_all(flip_negative=True)
    log(f"    CustomFactors: {len(custom_factors.columns)} factors")
    
    # Align CustomFactors with labels
    common_idx_cf = alpha158_labels.index.intersection(custom_factors.index)
    custom_factors_aligned = custom_factors.loc[common_idx_cf]
    labels_aligned = alpha158_labels.loc[common_idx_cf]
    
    # C: New Factor Groups
    log("  Computing New Factor Groups...")
    gen_new = NewFactorGenerator(price_df, market_index=mkt_index, use_turnover=True)
    new_factors = gen_new.compute_all()
    log(f"    New Factors: {len(new_factors.columns)} factors")
    
    # Align new factors with labels
    common_idx_new = alpha158_labels.index.intersection(new_factors.index)
    new_factors_aligned = new_factors.loc[common_idx_new]
    labels_for_eval = alpha158_labels.loc[common_idx_new]
    
    # Combine Custom + New
    combined_cf_new = pd.concat([custom_factors_aligned, new_factors_aligned], axis=1)
    combined_cf_new = combined_cf_new.dropna(axis=1, how='all')
    
    # ========================================================================
    # [3/6] Single Factor Evaluation
    # ========================================================================
    log("\n[3/6] Running single factor evaluation...")
    
    # Evaluate new factors only
    evaluator_new = FactorEvaluator(new_factors_aligned, labels_for_eval)
    eval_results_new = evaluator_new.evaluate()
    
    os.makedirs("reports", exist_ok=True)
    eval_results_new.to_csv(f"reports/new_factor_eval_{ts}.csv", index=False)
    log(f"  Saved new factor evaluation to reports/new_factor_eval_{ts}.csv")
    
    # Top 10 new factors by RankIC_IR
    top10_new = eval_results_new.head(10)[["factor_name", "RankIC_IR", "IC_mean", "valid_ratio"]]
    log("\n  Top 10 New Factors by RankIC_IR:")
    for _, row in top10_new.iterrows():
        log(f"    {row['factor_name']}: RankIC_IR={row['RankIC_IR']:.4f}, IC={row['IC_mean']:.6f}")
    
    # Evaluate custom factors too for comparison
    evaluator_cf = FactorEvaluator(custom_factors_aligned, labels_aligned)
    eval_results_cf = evaluator_cf.evaluate()
    
    # Merge to find which new factors beat existing ones
    existing_top20 = eval_results_cf.head(20)["factor_name"].tolist()
    
    # ========================================================================
    # [4/6] Factor Library Comparison
    # ========================================================================
    log("\n[4/6] Computing factor library comparison...")
    
    # Define factor groups
    groups = {
        "A_Alpha158": alpha158_features,
        "B_CustomOnly": custom_factors_aligned,
        "C_CustomNew": combined_cf_new,
        "D_NewOnly": new_factors_aligned,
    }
    
    # Compute deduped version
    log("  Computing deduped version (E)...")
    all_features_for_dedup = pd.concat([custom_factors_aligned, new_factors_aligned], axis=1)
    all_features_for_dedup = all_features_for_dedup.dropna(axis=1, how='all')
    
    # Get combined metrics
    combined_metrics = pd.concat([eval_results_cf, eval_results_new])
    
    dedup_instance = FactorDedup(all_features_for_dedup, combined_metrics)
    dedup_result = dedup_instance.deduplicate(threshold=0.85)
    
    kept_factors_e = dedup_result["kept_factors"]
    groups["E_CustomNew_dedup"] = all_features_for_dedup[kept_factors_e]
    
    # Alpha158 + Custom + New
    log("  Computing Alpha158 + Custom + New (F)...")
    alpha158_common = alpha158_features.loc[common_idx_cf]
    combined_f = pd.concat([alpha158_common, combined_cf_new], axis=1)
    combined_f = combined_f.dropna(axis=1, how='all')
    groups["F_Alpha158CustomNew"] = combined_f
    
    # Alpha158 + Custom + New + dedup (G)
    log("  Computing Alpha158 + Custom + New + dedup (G)...")
    # Dedup within combined F
    # First get all features in F
    all_features_f = pd.concat([alpha158_common, custom_factors_aligned, new_factors_aligned], axis=1)
    all_features_f = all_features_f.dropna(axis=1, how='all')
    
    # Evaluate all F features
    try:
        evaluator_f = FactorEvaluator(all_features_f, labels_for_eval)
        eval_results_f = evaluator_f.evaluate()
        
        dedup_instance_g = FactorDedup(all_features_f, eval_results_f)
        dedup_result_g = dedup_instance_g.deduplicate(threshold=0.85)
        groups["G_Alpha158CustomNew_dedup"] = all_features_f[dedup_result_g["kept_factors"]]
    except Exception as e:
        log(f"    Warning: Could not compute dedup for G: {e}")
        groups["G_Alpha158CustomNew_dedup"] = groups["F_Alpha158CustomNew"]
    
    # Compute summary stats for each group
    category_results = []
    for group_name, features in groups.items():
        n_factors = len(features.columns)
        # Compute mean RankIC_IR from available metrics
        available = [c for c in features.columns if c in combined_metrics["factor_name"].values]
        if available:
            sub_metrics = combined_metrics[combined_metrics["factor_name"].isin(available)]
            if len(sub_metrics) > 0:
                mean_ric_ir = sub_metrics["RankIC_IR"].mean()
                mean_ic = sub_metrics["IC_mean"].mean()
            else:
                mean_ric_ir = np.nan
                mean_ic = np.nan
        else:
            mean_ric_ir = np.nan
            mean_ic = np.nan
        
        category_results.append({
            "group": group_name,
            "n_factors": n_factors,
            "mean_RankIC_IR": mean_ric_ir,
            "mean_IC": mean_ic,
        })
    
    category_df = pd.DataFrame(category_results)
    category_df.to_csv(f"reports/factor_category_comparison_{ts}.csv", index=False)
    log(f"  Saved category comparison to reports/factor_category_comparison_{ts}.csv")
    
    # ========================================================================
    # [5/6] LGBM Comparison
    # ========================================================================
    log("\n[5/6] Running LGBM comparison for each group...")
    
    lgbm_results = []
    
    # Split dates for all groups
    split_date = "2024-01-01"
    
    for group_name, features in groups.items():
        log(f"  Training LGBM for {group_name}...")
        
        try:
            # Get common index with labels
            common_idx = labels_for_eval.index.intersection(features.index)
            feat_aligned = features.loc[common_idx]
            label_aligned = labels_for_eval.loc[common_idx]
            
            # Split train/valid
            dates = feat_aligned.index.get_level_values(0)
            train_mask = dates < split_date
            valid_mask = dates >= split_date
            
            X_train = feat_aligned[train_mask].values
            X_valid = feat_aligned[valid_mask].values
            y_train = label_aligned[train_mask].values
            y_valid = label_aligned[valid_mask].values
            
            # Drop NaN
            train_valid = ~np.isnan(y_train)
            valid_valid = ~np.isnan(y_valid)
            X_train = X_train[train_valid]
            y_train = y_train[train_valid]
            X_valid = X_valid[valid_valid]
            y_valid = y_valid[valid_valid]
            
            # Drop rows with NaN in features
            train_nan = ~np.any(np.isnan(X_train), axis=1)
            valid_nan = ~np.any(np.isnan(X_valid), axis=1)
            X_train = X_train[train_nan]
            y_train = y_train[train_nan]
            X_valid = X_valid[valid_nan]
            y_valid = y_valid[valid_nan]
            
            if len(X_train) < 100 or len(X_valid) < 100:
                log(f"    Insufficient samples, skipping")
                continue
            
            # Train LGBM
            model = LGBMRegressor(
                n_estimators=100,
                learning_rate=0.05,
                max_depth=6,
                num_leaves=31,
                random_state=42,
                verbose=-1,
            )
            model.fit(X_train, y_train, eval_set=[(X_valid, y_valid)])
            
            # Predict
            pred = model.predict(X_valid)
            
            # Metrics
            valid_mask = ~(np.isnan(pred) | np.isnan(y_valid))
            ic = pearsonr(pred[valid_mask], y_valid[valid_mask])[0] if valid_mask.sum() > 0 else 0
            rank_ic = spearmanr(pred[valid_mask], y_valid[valid_mask])[0] if valid_mask.sum() > 0 else 0
            mse = mean_squared_error(y_valid[valid_mask], pred[valid_mask]) if valid_mask.sum() > 0 else 0
            
            # Quantile returns
            n_quant = 10
            quantile_labels = pd.qcut(y_valid, n_quant, labels=False, duplicates='drop')
            top_quantile = quantile_labels == (n_quant - 1)
            bottom_quantile = quantile_labels == 0
            
            top_ret = y_valid[top_quantile].mean() if top_quantile.sum() > 0 else 0
            bottom_ret = y_valid[bottom_quantile].mean() if bottom_quantile.sum() > 0 else 0
            ls_spread = top_ret - bottom_ret
            
            lgbm_results.append({
                "group": group_name,
                "IC": ic,
                "Rank_IC": rank_ic,
                "MSE": mse,
                "TopDecileReturn": top_ret,
                "BottomDecileReturn": bottom_ret,
                "LongShortSpread": ls_spread,
                "n_factors": len(features.columns),
                "n_train": len(X_train),
                "n_valid": len(X_valid),
            })
            
            log(f"    IC={ic:.6f}, RankIC={rank_ic:.6f}, LS={ls_spread:.6f}")
            
        except Exception as e:
            log(f"    Error training {group_name}: {e}")
            import traceback
            traceback.print_exc()
    
    lgbm_df = pd.DataFrame(lgbm_results)
    lgbm_df.to_csv(f"reports/lgbm_new_factors_comparison_{ts}.csv", index=False)
    log(f"  Saved LGBM comparison to reports/lgbm_new_factors_comparison_{ts}.csv")
    
    # ========================================================================
    # [6/6] Generate Markdown Report
    # ========================================================================
    log("\n[6/6] Generating markdown report...")
    
    report_path = f"reports/new_factors_report_{ts}.md"
    
    # Determine best group
    best_group = lgbm_df.loc[lgbm_df["Rank_IC"].idxmax()] if len(lgbm_df) > 0 else None
    
    # Top new factors
    top_new_5 = eval_results_new.head(5)[["factor_name", "RankIC_IR", "IC_mean", "valid_ratio"]].to_dict('records')
    
    # Category effectiveness
    category_summary = []
    for cat in ["RES_", "AMIHUD", "ILLIQ", "IVOL", "BETA", "DOWNSIDE", "MAXRET", "STR_", "STV_", "LOTTERY"]:
        cat_factors = eval_results_new[eval_results_new["factor_name"].str.startswith(cat)]
        if len(cat_factors) > 0 and len(cat_factors["RankIC_IR"].dropna()) > 0:
            avg_ric_ir = cat_factors["RankIC_IR"].mean()
            n_effective = (cat_factors["RankIC_IR"] > 0.5).sum()
            category_summary.append({
                "prefix": cat,
                "n_factors": len(cat_factors),
                "avg_RankIC_IR": avg_ric_ir,
                "n_effective": n_effective,
            })
    
    report = f"""# New Factors Evaluation Report

**Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}**

---

## 1. Executive Summary

### Best Performing Group
{"+" if best_group is not None else "N/A"}

| Metric | Value |
|--------|-------|
| Group | {best_group['group'] if best_group is not None else 'N/A'} |
| IC | {best_group['IC']:.6f if best_group is not None else 0:.6f} |
| Rank IC | {best_group['Rank_IC']:.6f if best_group is not None else 0:.6f} |
| Long-Short Spread | {best_group['LongShortSpread']:.6f if best_group is not None else 0:.6f} |
| N Factors | {best_group['n_factors'] if best_group is not None else 0} |

### Top 5 New Factors
| Factor | RankIC_IR | IC_mean | Valid_Ratio |
|--------|-----------|---------|-------------|
"""
    for f in top_new_5:
        report += f"| {f['factor_name']} | {f['RankIC_IR']:.4f} | {f['IC_mean']:.6f} | {f['valid_ratio']:.2%} |\n"
    
    report += """
### Key Findings
"""
    
    # Analyze which groups improved
    if len(lgbm_df) > 0:
        alpha158_result = lgbm_df[lgbm_df["group"] == "A_Alpha158"]
        custom_new_result = lgbm_df[lgbm_df["group"] == "C_CustomNew"]
        
        if len(alpha158_result) > 0 and len(custom_new_result) > 0:
            a_ric = alpha158_result.iloc[0]["Rank_IC"]
            c_ric = custom_new_result.iloc[0]["Rank_IC"]
            
            if c_ric > a_ric:
                report += f"- **Custom+New beats Alpha158** on RankIC (+{c_ric - a_ric:.4f})\n"
            else:
                report += f"- Alpha158 still leads on RankIC ({a_ric:.4f} vs {c_ric:.4f})\n"
        
        # Find best group overall
        best_idx = lgbm_df["Rank_IC"].idxmax()
        best = lgbm_df.loc[best_idx]
        report += f"- **Best LGBM group**: {best['group']} with RankIC={best['Rank_IC']:.4f}\n"
        
        # Dedup effect
        dedup_groups = [g for g in lgbm_df["group"] if "dedup" in g]
        non_dedup = [g.replace("_dedup", "") for g in dedup_groups]
        
        for dg in dedup_groups:
            base = dg.replace("_dedup", "")
            if base in lgbm_df["group"].values:
                base_ric = lgbm_df[lgbm_df["group"] == base]["Rank_IC"].values[0]
                dedup_ric = lgbm_df[lgbm_df["group"] == dg]["Rank_IC"].values[0]
                if dedup_ric > base_ric:
                    report += f"- Dedup helps for {dg}: +{dedup_ric - base_ric:.4f}\n"
                else:
                    report += f"- Dedup {'+' if base_ric > dedup_ric else '-'} for {dg}: {dedup_ric - base_ric:+.4f}\n"

    report += """
---

## 2. New Factor Categories Summary

| Category | N Factors | Avg RankIC_IR | N Effective (RankIC_IR>0.5) |
|----------|-----------|---------------|----------------------------|
"""
    
    for cat in category_summary:
        report += f"| {cat['prefix']} | {cat['n_factors']} | {cat['avg_RankIC_IR']:.4f} | {cat['n_effective']} |\n"
    
    report += """
---

## 3. Single Factor Evaluation (Top 20)

| Rank | Factor | RankIC_IR | IC_mean | Valid_Ratio |
|------|--------|-----------|---------|-------------|
"""
    
    for i, row in eval_results_new.head(20).iterrows():
        report += f"| {i+1} | {row['factor_name']} | {row['RankIC_IR']:.4f} | {row['IC_mean']:.6f} | {row['valid_ratio']:.2%} |\n"
    
    report += """
---

## 4. Factor Library Comparison

| Group | N Factors | Mean RankIC_IR | Mean IC |
|-------|-----------|----------------|---------|
"""
    
    for _, row in category_df.iterrows():
        report += f"| {row['group']} | {row['n_factors']} | {row['mean_RankIC_IR']:.4f} | {row['mean_IC']:.6f} |\n"
    
    report += """
---

## 5. LGBM Comparison Results

| Group | IC | Rank IC | MSE | TopDecile | BottomDecile | LS Spread | N Factors |
|-------|-----|---------|-----|-----------|--------------|-----------|-----------|
"""
    
    for _, row in lgbm_df.iterrows():
        report += f"| {row['group']} | {row['IC']:.6f} | {row['Rank_IC']:.6f} | {row['MSE']:.8f} | {row['TopDecileReturn']:.6f} | {row['BottomDecileReturn']:.6f} | {row['LongShortSpread']:.6f} | {row['n_factors']} |\n"
    
    report += """
---

## 6. Recommendations by Category

### 6.1 Residual Factors (RES_*)
"""
    
    res_factors = eval_results_new[eval_results_new["factor_name"].str.startswith("RES_")]
    res_effective = (res_factors["RankIC_IR"] > 0.5).sum() if len(res_factors) > 0 else 0
    report += f"- Total: {len(res_factors)} factors\n"
    report += f"- Effective (RankIC_IR > 0.5): {res_effective}\n"
    
    if len(res_factors) > 0:
        top_res = res_factors.head(3)
        for _, f in top_res.iterrows():
            report += f"- **{f['factor_name']}**: RankIC_IR={f['RankIC_IR']:.4f}\n"
    
    report += """
**Recommendation**: 
"""
    if res_effective > 0:
        report += "- Keep effective residual factors (RES_REV, RES_MOM)\n"
    report += "- Residual factors provide market-neutral signals\n"
    
    report += """
### 6.2 Liquidity Factors (AMIHUD, ILLIQ, TURN_*)
"""
    
    liq_factors = eval_results_new[
        eval_results_new["factor_name"].str.contains("AMIHUD|ILLIQ|TURN_", regex=True)
    ]
    liq_effective = (liq_factors["RankIC_IR"] > 0.5).sum() if len(liq_factors) > 0 else 0
    report += f"- Total: {len(liq_factors)} factors\n"
    report += f"- Effective: {liq_effective}\n"
    
    if len(liq_factors) > 0:
        top_liq = liq_factors.head(3)
        for _, f in top_liq.iterrows():
            report += f"- **{f['factor_name']}**: RankIC_IR={f['RankIC_IR']:.4f}\n"
    
    report += """
**Recommendation**:
"""
    
    report += """
### 6.3 Idiosyncratic Risk Factors (IVOL, BETA, DOWNSIDE)
"""
    
    risk_factors = eval_results_new[
        eval_results_new["factor_name"].str.contains("IVOL|BETA|DOWNSIDE|SEMI_VOL|SKEW", regex=True)
    ]
    risk_effective = (risk_factors["RankIC_IR"] > 0.5).sum() if len(risk_factors) > 0 else 0
    report += f"- Total: {len(risk_factors)} factors\n"
    report += f"- Effective: {risk_effective}\n"
    
    report += """
**Recommendation**:
"""
    
    report += """
### 6.4 Behavioral Factors (MAXRET, STR_, STV_, LOTTERY)
"""
    
    beh_factors = eval_results_new[
        eval_results_new["factor_name"].str.contains("MAXRET|STR_|STV_|LOTTERY|RET_SKEW", regex=True)
    ]
    beh_effective = (beh_factors["RankIC_IR"] > 0.5).sum() if len(beh_factors) > 0 else 0
    report += f"- Total: {len(beh_factors)} factors\n"
    report += f"- Effective: {beh_effective}\n"
    
    report += """
**Recommendation**:
"""
    
    report += """
### 6.5 Fundamental Factors (EP, BP, ROA, etc.)
"""
    
    fund_factors = eval_results_new[
        eval_results_new["factor_name"].str.contains("EP|BP|CFP|SP|ROA|ROE|GROSS|OPER|ASSET", regex=True)
    ]
    report += f"- Total: {len(fund_factors)} factors\n"
    
    if len(fund_factors) == 0:
        report += "- **Note**: No fundamental factors computed - financial data not available in price/volume dataset\n"
    
    report += """
**Recommendation**: 
- Need separate financial data pipeline for fundamental factors
"""
    
    report += f"""
---

## 7. Conclusion

### What Works
"""
    
    # Summarize effectiveness
    effective_cats = [(cat['prefix'], cat['n_effective']) for cat in category_summary if cat['n_effective'] > 0]
    if effective_cats:
        for cat, n in effective_cats:
            report += f"- {cat}: {n} effective factors\n"
    else:
        report += "- No categories with RankIC_IR > 0.5\n"
    
    report += """
### What Doesn't Work
"""
    
    ineffective_cats = [(cat['prefix'], cat['n_factors'] - cat['n_effective']) for cat in category_summary if cat['n_factors'] - cat['n_effective'] > 0]
    if ineffective_cats:
        for cat, n in ineffective_cats:
            report += f"- {cat}: {n} ineffective factors\n"
    
    report += """
### Final Verdict

"""
    
    # LGBM improvement analysis
    if len(lgbm_df) >= 2:
        best_idx = lgbm_df["Rank_IC"].idxmax()
        best = lgbm_df.loc[best_idx]
        worst_idx = lgbm_df["Rank_IC"].idxmin()
        worst = lgbm_df.loc[worst_idx]
        
        report += f"- **Best LGBM group**: {best['group']} (RankIC={best['Rank_IC']:.4f})\n"
        report += f"- **Worst LGBM group**: {worst['group']} (RankIC={worst['Rank_IC']:.4f})\n"
        
        # Check if new factors help
        c_result = lgbm_df[lgbm_df["group"] == "C_CustomNew"]
        a_result = lgbm_df[lgbm_df["group"] == "A_Alpha158"]
        
        if len(c_result) > 0 and len(a_result) > 0:
            c_ric = c_result.iloc[0]["Rank_IC"]
            a_ric = a_result.iloc[0]["Rank_IC"]
            
            if c_ric > a_ric:
                report += f"- **New factors help**: Custom+New beats Alpha158 by {c_ric - a_ric:.4f} in RankIC\n"
            else:
                report += f"- **Alpha158 still leads**: by {a_ric - c_ric:.4f} in RankIC\n"

    report += """
---

*Report generated by evaluate_new_factors.py*
"""
    
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write(report)
    
    log(f"  Report saved to {report_path}")
    
    log("\n" + "=" * 80)
    log("EVALUATION COMPLETE")
    log("=" * 80)
    log(f"Output files:")
    log(f"  - reports/new_factor_eval_{ts}.csv")
    log(f"  - reports/factor_category_comparison_{ts}.csv")
    log(f"  - reports/lgbm_new_factors_comparison_{ts}.csv")
    log(f"  - {report_path}")
    
    return lgbm_df


if __name__ == "__main__":
    main()