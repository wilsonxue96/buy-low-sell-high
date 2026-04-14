"""
LGBM Training Comparison: Alpha158 vs CustomFactors vs CustomFactors+RSRS

Compare three factor libraries:
1. Alpha158 (158 factors)
2. Alpha158 + CustomFactors (258 factors)
3. Alpha158 + CustomFactors + RSRS (272 factors)

Usage:
    python compare_lgbm_with_rsrs.py
"""

import os
import sys
import numpy as np
import pandas as pd
from datetime import datetime

# Ensure project root is on sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Setup logging
LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "log")
os.makedirs(LOG_DIR, exist_ok=True)

log_file = os.path.join(LOG_DIR, f"lgbm_rsrs_compare_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")


def log(msg):
    """Log to both console and file."""
    ts = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    line = f"[{ts}] {msg}"
    print(line)
    with open(log_file, 'a', encoding='utf-8') as f:
        f.write(line + '\n')


def main():
    from trading_system.qlib_setup import init_qlib, create_alpha158_dataset
    from trading_system.factors.custom_factors import CustomFactorGenerator
    from trading_system.factors.rsrs import RSRSFactorGenerator
    from lightgbm import LGBMRegressor
    from qlib.data import D
    from sklearn.metrics import mean_squared_error
    from scipy.stats import pearsonr, spearmanr

    log("=" * 80)
    log("LGBM Comparison: Alpha158 vs CustomFactors vs CustomFactors+RSRS")
    log("=" * 80)
    
    # Initialize Qlib
    log("[1] Initializing Qlib...")
    init_qlib()
    
    # Configuration
    train_start = "2021-01-01"
    train_end = "2025-12-31"
    market = "csi300"
    
    # ========================================================================
    # Load Alpha158 dataset
    # ========================================================================
    log("\n[2] Loading Alpha158 dataset...")
    
    dataset = create_alpha158_dataset(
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
    
    df_train = dataset.prepare("train", col_set=["feature", "label"])
    df_valid = dataset.prepare("valid", col_set=["feature", "label"])
    
    # Combine for aligned index
    alpha158_features = pd.concat([df_train["feature"], df_valid["feature"]])
    label_series = pd.concat([df_train["label"].iloc[:, 0], df_valid["label"].iloc[:, 0]])
    
    log(f"  Alpha158: {len(alpha158_features.columns)} factors, {len(alpha158_features)} samples")
    
    # ========================================================================
    # Load CustomFactors
    # ========================================================================
    log("\n[3] Fetching data for CustomFactors + RSRS...")
    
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
    
    # Use volume as turnover proxy
    vol_mean = price_df["volume"].mean()
    if vol_mean > 0 and not pd.isna(vol_mean):
        price_df["turnover"] = price_df["volume"] / vol_mean
    else:
        price_df["turnover"] = 0.001
    
    if "outstanding_share" not in price_df.columns:
        price_df["outstanding_share"] = 1e8
    
    # Create MultiIndex
    price_df = price_df.swaplevel(0, 1)
    price_df = price_df.sort_index()
    
    log(f"  Raw data shape: {price_df.shape}")
    
    # ========================================================================
    # Compute CustomFactors
    # ========================================================================
    log("  Computing CustomFactors...")
    gen = CustomFactorGenerator(price_df, use_turnover=True)
    custom_features = gen.compute_all(flip_negative=True, include_rsrs=False)
    log(f"  CustomFactors: {len(custom_features.columns)} factors")
    
    # ========================================================================
    # Compute RSRS factors
    # ========================================================================
    log("  Computing RSRS factors...")
    rsrs_gen = RSRSFactorGenerator(price_df)
    rsrs_features = rsrs_gen.compute_all()
    
    # Compute interactions
    interactions = rsrs_gen.compute_interactions(custom_features)
    if len(interactions.columns) > 0:
        rsrs_features = pd.concat([rsrs_features, interactions], axis=1)
    
    log(f"  RSRS factors: {len(rsrs_features.columns)} factors")
    
    # ========================================================================
    # Align all features
    # ========================================================================
    log("\n[4] Aligning all feature sets...")
    
    # Align Alpha158 with label
    common_idx = label_series.index.intersection(alpha158_features.index)
    alpha158_aligned = alpha158_features.loc[common_idx]
    label_aligned = label_series.loc[common_idx]
    
    # Align CustomFactors
    common_idx_cf = label_aligned.index.intersection(custom_features.index)
    custom_aligned = custom_features.loc[common_idx_cf]
    
    # Align RSRS
    common_idx_rsrs = label_aligned.index.intersection(rsrs_features.index)
    rsrs_aligned = rsrs_features.loc[common_idx_rsrs]
    
    # Create combined sets
    # Set 1: Alpha158 only
    features_158 = alpha158_aligned.copy()
    
    # Set 2: Alpha158 + CustomFactors
    features_cf = pd.concat([alpha158_aligned, custom_aligned], axis=1)
    
    # Set 3: Alpha158 + CustomFactors + RSRS
    features_rsrs = pd.concat([alpha158_aligned, custom_aligned, rsrs_aligned], axis=1)
    
    log(f"  Alpha158: {features_158.shape}")
    log(f"  Alpha158+CF: {features_cf.shape}")
    log(f"  Alpha158+CF+RSRS: {features_rsrs.shape}")
    
    # ========================================================================
    # Train and evaluate LGBM on each feature set
    # ========================================================================
    results = {}
    
    feature_sets = [
        ("Alpha158", features_158),
        ("Alpha158+Custom", features_cf),
        ("Alpha158+Custom+RSRS", features_rsrs),
        ("CustomOnly", custom_aligned),
        ("RSRSOnly", rsrs_aligned),
    ]
    
    for name, features in feature_sets:
        log(f"\n{'='*60}")
        log(f"Training LGBM on {name}")
        log(f"{'='*60}")
        
        # Align features with label
        common_idx_feat = label_aligned.index.intersection(features.index)
        feat_aligned = features.loc[common_idx_feat]
        label_feat = label_aligned.loc[common_idx_feat]
        
        # Split by date - use the aligned index
        dates_feat = feat_aligned.index.get_level_values(0)
        
        # Convert dates to string for comparison
        dates_str = pd.to_datetime(dates_feat).strftime('%Y-%m-%d')
        train_mask_feat = dates_str < "2024-01-01"
        valid_mask_feat = dates_str >= "2024-01-01"
        
        log(f"  Total dates: {len(set(dates_feat))}")
        log(f"  Train samples: {train_mask_feat.sum()}, Valid samples: {valid_mask_feat.sum()}")
        
        X_train = feat_aligned[train_mask_feat].values
        X_valid = feat_aligned[valid_mask_feat].values
        y_train = label_feat[train_mask_feat].values
        y_valid = label_feat[valid_mask_feat].values
        
        # Remove NaN rows - only check if label is NaN, not features
        # Features can have NaN, LGBM handles them
        train_nan_mask = ~np.isnan(y_train)
        valid_nan_mask = ~np.isnan(y_valid)
        
        log(f"  Before NaN filter - Train: {X_train.shape}, Valid: {X_valid.shape}")
        log(f"  Train NaN mask: {train_nan_mask.sum()} / {len(train_nan_mask)}")
        log(f"  Valid NaN mask: {valid_nan_mask.sum()} / {len(valid_nan_mask)}")
        log(f"  y_train sample (first 5): {y_train[:5]}")
        log(f"  X_train sample (first row, first 5): {X_train[0, :5]}")
        
        X_train = X_train[train_nan_mask]
        y_train = y_train[train_nan_mask]
        X_valid = X_valid[valid_nan_mask]
        y_valid = y_valid[valid_nan_mask]
        
        log(f"  Train: {X_train.shape}, Valid: {X_valid.shape}")
        
        # Train LGBM
        model = LGBMRegressor(
            n_estimators=100,
            learning_rate=0.05,
            max_depth=6,
            num_leaves=31,
            random_state=42,
            verbose=-1,
        )
        
        model.fit(X_train, y_train)
        
        # Predict
        pred = model.predict(X_valid)
        
        # Calculate metrics
        valid_mask_final = ~np.isnan(pred) & ~np.isnan(y_valid)
        ic = pearsonr(pred[valid_mask_final], y_valid[valid_mask_final])[0]
        rank_ic = spearmanr(pred[valid_mask_final], y_valid[valid_mask_final])[0]
        mse = mean_squared_error(y_valid[valid_mask_final], pred[valid_mask_final])
        
        log(f"  Results:")
        log(f"    IC: {ic:.6f}")
        log(f"    Rank IC: {rank_ic:.6f}")
        log(f"    MSE: {mse:.8f}")
        
        results[name] = {
            "IC": ic,
            "Rank_IC": rank_ic,
            "MSE": mse,
            "n_factors": feat_aligned.shape[1],
        }
    
    # ========================================================================
    # Comparison Results
    # ========================================================================
    log("\n" + "=" * 80)
    log("COMPARISON RESULTS")
    log("=" * 80)
    log(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    log(f"Period: {train_start} to {train_end}")
    log(f"Market: {market}")
    log("")
    
    log("-" * 80)
    log(f"{'Metric':<25} {'Alpha158':>15} {'Alpha158+CF':>18} {'Alpha158+CF+RSRS':>20}")
    log("-" * 80)
    
    for name, res in results.items():
        log(f"{'Factors':<25} {res['n_factors']:>15} {res['n_factors']:>18} {res['n_factors']:>20}")
        break
    
    log("-" * 80)
    log(f"{'IC':<25} {results['Alpha158']['IC']:>15.6f} {results['Alpha158+Custom']['IC']:>18.6f} {results['Alpha158+Custom+RSRS']['IC']:>20.6f}")
    log(f"{'Rank IC':<25} {results['Alpha158']['Rank_IC']:>15.6f} {results['Alpha158+Custom']['Rank_IC']:>18.6f} {results['Alpha158+Custom+RSRS']['Rank_IC']:>20.6f}")
    log(f"{'MSE':<25} {results['Alpha158']['MSE']:>15.8f} {results['Alpha158+Custom']['MSE']:>18.8f} {results['Alpha158+Custom+RSRS']['MSE']:>20.8f}")
    log("-" * 80)
    
    # Delta analysis
    log("\n## Delta Analysis (vs Alpha158 baseline)")
    log("-" * 50)
    
    base_rank_ic = results['Alpha158']['Rank_IC']
    base_ic = results['Alpha158']['IC']
    
    for name in ['Alpha158+Custom', 'Alpha158+Custom+RSRS']:
        delta_ri = results[name]['Rank_IC'] - base_rank_ic
        delta_i = results[name]['IC'] - base_ic
        log(f"{name}:")
        log(f"  Rank IC delta: {delta_ri:+.6f} ({'+' if delta_ri > 0 else ''}{delta_ri/base_rank_ic*100:.2f}%)")
        log(f"  IC delta: {delta_i:+.6f}")
    
    # Winner determination
    log("\n## Winner")
    log("-" * 50)
    
    best_rank_ic = max(results.items(), key=lambda x: x[1]['Rank_IC'])
    log(f"  Best on Rank IC: {best_rank_ic[0]} ({best_rank_ic[1]['Rank_IC']:.6f})")
    
    # Save results to CSV
    results_df = pd.DataFrame(results).T
    results_df = results_df.reset_index().rename(columns={'index': 'feature_set'})
    
    os.makedirs("reports", exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_path = f"reports/lgbm_rsrs_comparison_{ts}.csv"
    results_df.to_csv(csv_path, index=False)
    log(f"\nResults saved to: {csv_path}")
    
    return results_df


if __name__ == "__main__":
    main()