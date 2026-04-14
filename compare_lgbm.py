"""
LGBM Training Comparison: Alpha158 vs AlphaPulse

This script trains LGBM on both factor libraries and outputs comparison results.
Uses qlib's native training API.

Usage:
    python compare_lgbm.py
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

log_file = os.path.join(LOG_DIR, f"lgbm_compare_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")


def log(msg):
    """Log to both console and file."""
    ts = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    line = f"[{ts}] {msg}"
    print(line)
    with open(log_file, 'a', encoding='utf-8') as f:
        f.write(line + '\n')


def main():
    from trading_system.qlib_setup import init_qlib, create_alpha158_dataset
    from trading_system.factors.alpha_pulse import AlphaPulseGenerator
    from trading_system.model_trainer import train_single_model, ic_eval, rank_ic_eval
    from qlib.data import D
    from sklearn.metrics import mean_squared_error
    from scipy.stats import pearsonr, spearmanr

    log("=" * 80)
    log("LGBM Training Comparison: Alpha158 vs AlphaPulse")
    log("=" * 80)
    
    # Initialize Qlib
    log("[1] Initializing Qlib...")
    init_qlib()
    
    # Configuration
    train_start = "2021-01-01"
    train_end = "2024-12-31"
    market = "csi300"
    
    # ========================================================================
    # Alpha158 Training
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
    
    # Combine for feature analysis
    import pandas as pd
    alpha158_features = pd.concat([df_train["feature"], df_valid["feature"]])
    label_series = pd.concat([df_train["label"].iloc[:, 0], df_valid["label"].iloc[:, 0]])
    
    log(f"  Alpha158: {len(alpha158_features.columns)} factors, {len(alpha158_features)} samples")
    
    # Train LGBM on Alpha158 using qlib's native API
    log("\n[3] Training LGBM on Alpha158...")
    model_158, train_info_158 = train_single_model(dataset, model_name="LGBM", use_gpu=False)
    
    # Evaluate on validation set using qlib's eval functions
    # Get validation data directly from dataset
    valid_df = dataset.prepare("valid", col_set=["feature", "label"])
    X_valid_158 = valid_df["feature"].values
    y_valid_158 = valid_df["label"].iloc[:, 0].values
    
    # Use the model object's internal model for prediction
    # qlib's LGBModel wraps lightgbm, access the internal model
    pred_158 = model_158.model.predict(X_valid_158)
    
    # Calculate metrics (using scipy for proper correlation)
    # Filter out NaN values
    valid_mask_158 = ~(np.isnan(pred_158.flatten()) | np.isnan(y_valid_158))
    ic_158 = pearsonr(pred_158.flatten()[valid_mask_158], y_valid_158[valid_mask_158])[0]
    rank_ic_158 = spearmanr(pred_158.flatten()[valid_mask_158], y_valid_158[valid_mask_158])[0]
    mse_158 = mean_squared_error(y_valid_158[valid_mask_158], pred_158.flatten()[valid_mask_158])
    
    log(f"  Alpha158 LGBM Results:")
    log(f"    IC: {ic_158:.6f}")
    log(f"    Rank IC: {rank_ic_158:.6f}")
    log(f"    MSE: {mse_158:.8f}")
    
    # ========================================================================
    # CustomFactors Training
    # ========================================================================
    log("\n[4] Fetching data for CustomFactors...")
    
    instruments = D.instruments(market)
    fields = ["$open", "$close", "$high", "$low", "$volume", "$amount", "$turnover", "$free_turnover"]
    
    try:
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
        
        # Compute custom factors
        log("  Computing CustomFactors...")
        gen = CustomFactorGenerator(price_df, use_turnover=True)
        custom_features = gen.compute_all()
        
        # Align with label index
        common_idx = label_series.index.intersection(custom_features.index)
        custom_features = custom_features.loc[common_idx]
        label_aligned = label_series.loc[common_idx]
        
        log(f"  CustomFactors: {len(custom_features.columns)} factors, {len(custom_features)} samples")
        
        # For custom factors, we need to manually train LGBM
        # Split by date
        dates_cf = custom_features.index.get_level_values(0)
        train_mask_cf = dates_cf < "2024-01-01"
        valid_mask_cf = dates_cf >= "2024-01-01"
        
        X_train_cf = custom_features[train_mask_cf].values
        X_valid_cf = custom_features[valid_mask_cf].values
        y_train_cf = label_aligned[train_mask_cf].values
        y_valid_cf = label_aligned[valid_mask_cf].values
        
        log(f"  Train: {X_train_cf.shape}, Valid: {X_valid_cf.shape}")
        
        # Filter out NaN in labels
        train_valid_mask = ~np.isnan(y_train_cf)
        valid_valid_mask = ~np.isnan(y_valid_cf)
        
        X_train_cf = X_train_cf[train_valid_mask]
        y_train_cf = y_train_cf[train_valid_mask]
        X_valid_cf = X_valid_cf[valid_valid_mask]
        y_valid_cf = y_valid_cf[valid_valid_mask]
        
        # Also drop rows with NaN in features
        train_nan_mask = ~np.any(np.isnan(X_train_cf), axis=1)
        valid_nan_mask = ~np.any(np.isnan(X_valid_cf), axis=1)
        
        X_train_cf = X_train_cf[train_nan_mask]
        y_train_cf = y_train_cf[train_nan_mask]
        X_valid_cf = X_valid_cf[valid_nan_mask]
        y_valid_cf = y_valid_cf[valid_nan_mask]
        
        log(f"  After NaN filtering - Train: {X_train_cf.shape}, Valid: {X_valid_cf.shape}")
        
        # Train LGBM using sklearn-style API (since custom factors don't use qlib dataset)
        from lightgbm import LGBMRegressor
        
        log("\n[5] Training LGBM on CustomFactors...")
        model_cf = LGBMRegressor(
            n_estimators=100,
            learning_rate=0.05,
            max_depth=6,
            num_leaves=31,
            random_state=42,
            verbose=-1,
        )
        
        model_cf.fit(
            X_train_cf, y_train_cf,
            eval_set=[(X_valid_cf, y_valid_cf)],
        )
        
        # Evaluate
        pred_cf = model_cf.predict(X_valid_cf)
        
        # Calculate metrics (using scipy) - filter out NaN
        valid_mask_cf = ~(np.isnan(pred_cf) | np.isnan(y_valid_cf))
        ic_cf = pearsonr(pred_cf[valid_mask_cf], y_valid_cf[valid_mask_cf])[0]
        rank_ic_cf = spearmanr(pred_cf[valid_mask_cf], y_valid_cf[valid_mask_cf])[0]
        mse_cf = mean_squared_error(y_valid_cf[valid_mask_cf], pred_cf[valid_mask_cf])
        
        log(f"  CustomFactors LGBM Results:")
        log(f"    IC: {ic_cf:.6f}")
        log(f"    Rank IC: {rank_ic_cf:.6f}")
        log(f"    MSE: {mse_cf:.8f}")
        
        has_custom = True
        
    except Exception as e:
        log(f"  Error: {e}")
        import traceback
        traceback.print_exc()
        has_custom = False
    
    # ========================================================================
    # Comparison Results
    # ========================================================================
    log("\n" + "=" * 80)
    log("COMPARISON RESULTS: LGBM on Alpha158 vs CustomFactors")
    log("=" * 80)
    log(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    log(f"Period: {train_start} to {train_end}")
    log(f"Market: {market}")
    log("")
    
    log("-" * 80)
    log(f"{'Metric':<30} {'Alpha158':>20} {'CustomFactors':>20}")
    log("-" * 80)
    log(f"{'Number of Factors':<30} {len(alpha158_features.columns):>20} {len(custom_features.columns) if has_custom else 'N/A':>20}")
    log(f"{'IC':<30} {ic_158:>20.6f} {ic_cf if has_custom else 0:>20.6f}")
    log(f"{'Rank IC':<30} {rank_ic_158:>20.6f} {rank_ic_cf if has_custom else 0:>20.6f}")
    log(f"{'MSE':<30} {mse_158:>20.8f} {mse_cf if has_custom else 0:>20.8f}")
    log("-" * 80)
    
    # Winner determination
    log("\n## Analysis")
    log("-" * 40)
    
    if has_custom:
        if rank_ic_cf > rank_ic_158:
            log(f"  >> CustomFactors WINS on Rank IC (+{rank_ic_cf - rank_ic_158:.6f})")
        elif rank_ic_158 > rank_ic_cf:
            log(f"  >> Alpha158 WINS on Rank IC (+{rank_ic_158 - rank_ic_cf:.6f})")
        else:
            log("  >> Tie on Rank IC")
        
        if ic_cf > ic_158:
            log(f"  >> CustomFactors WINS on IC (+{ic_cf - ic_158:.6f})")
        elif ic_158 > ic_cf:
            log(f"  >> Alpha158 WINS on IC (+{ic_158 - ic_cf:.6f})")
        else:
            log("  >> Tie on IC")
    else:
        log("  >> CustomFactors training failed, showing Alpha158 results only")
    
    # Save results
    results = {
        "metric": ["IC", "Rank IC", "MSE", "Num Factors"],
        "Alpha158": [ic_158, rank_ic_158, mse_158, len(alpha158_features.columns)],
    }
    if has_custom:
        results["CustomFactors"] = [ic_cf, rank_ic_cf, mse_cf, len(custom_features.columns)]
    
    results_df = pd.DataFrame(results)
    os.makedirs("reports", exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    results_df.to_csv(f"reports/lgbm_comparison_{ts}.csv", index=False)
    log(f"\nResults saved to: reports/lgbm_comparison_{ts}.csv")
    
    return results_df


if __name__ == "__main__":
    main()