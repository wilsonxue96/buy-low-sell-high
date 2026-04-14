"""
Phase 2-5: Extended Factor Mining

Add new factor families:
- Phase 2: Anchor Path Factors (DIST_HIGH/LOW, DAYS_SINCE, BREAKOUT)
- Phase 3: Turnover Imbalance Factors (TURN_SPIKE, ILLIQ_PROXY)
- Phase 4: Interaction Factors (PRICE_POS×TURN, etc)
- Phase 5: Non-linear Transforms (rank_pct, bucket, tanh)

Usage:
    python scripts/phase2_5_extended_factors.py
"""

import os
import sys
import numpy as np
import pandas as pd
from datetime import datetime
import re

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

LOG_DIR = os.path.join(project_root, "log")
os.makedirs(LOG_DIR, exist_ok=True)

log_file = os.path.join(LOG_DIR, f"phase2_5_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")


def log(msg):
    ts = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    line = f"[{ts}] {msg}"
    print(line)
    with open(log_file, 'a', encoding='utf-8') as f:
        f.write(line + '\n')


class ExtendedFactorGenerator:
    """Generate extended factors beyond standard CustomFactors."""
    
    def __init__(self, price_df, turnover_df=None):
        self.price_df = price_df
        self.close = price_df["close"]
        self.open = price_df["open"]
        self.high = price_df["high"]
        self.low = price_df["low"]
        self.volume = price_df["volume"]
        self.turnover = turnover_df["turnover"] if turnover_df is not None else None
        
    # =========================================================================
    # Phase 2: Anchor Path Factors
    # =========================================================================
    
    def compute_anchor_path_factors(self) -> dict:
        """Price path factors: distance from highs/lows, days since, breakouts."""
        factors = {}
        
        # Distance from N-day high
        for window in [20, 60, 120, 250]:
            rolling_high = self.close.rolling(window).max()
            factors[f"DIST_HIGH{window}"] = (self.close - rolling_high) / rolling_high
            
            # Distance from N-day low
            rolling_low = self.close.rolling(window).min()
            factors[f"DIST_LOW{window}"] = (self.close - rolling_low) / rolling_low
        
        # Days since N-day high/low
        for window in [20, 60, 120]:
            # Track when new high/low is made
            rolling_high = self.close.rolling(window).max()
            is_high = self.close == rolling_high
            
            # Count days since last high (simplified - use cumsum of ~is_high)
            # This is computationally expensive, use a simpler proxy
            factors[f"DAYS_SINCE_HIGH{window}"] = window - pd.Series(
                np.arange(len(self.close)))[::-1].rolling(window).min().values[::-1]
            factors[f"DAYS_SINCE_LOW{window}"] = window - pd.Series(
                np.arange(len(self.close)))[::-1].rolling(window).min().values[::-1]
        
        # Breakout failure: price breaks high but fails to sustain
        for window in [5, 10, 20]:
            # Did price break N-day high in last M days?
            rolling_high = self.close.rolling(window).max()
            broke_high = self.close > rolling_high.shift(1)
            
            # If broke high, does it close below?
            failed_break = (broke_high & (self.close < self.close.shift(1)))
            factors[f"BREAKOUT_FAIL{window}"] = failed_break.astype(float).rolling(20).sum()
        
        # Rebound from low: how quickly did price recover from low
        for window in [5, 10, 20]:
            rolling_low = self.close.rolling(window).min()
            at_low = self.close == rolling_low
            
            # After reaching low, what's the recovery?
            recovery = self.close / rolling_low - 1
            factors[f"REBOUND_FROM_LOW{window}"] = recovery
        
        # Delta distance to high (acceleration)
        for window in [20, 60]:
            rolling_high = self.close.rolling(window).max()
            dist_now = (self.close - rolling_high) / rolling_high
            dist_past = (self.close.shift(window) - rolling_high.shift(window)) / rolling_high.shift(window)
            factors[f"DELTA_DIST_HIGH{window}"] = dist_now - dist_past
        
        return factors
    
    # =========================================================================
    # Phase 3: Turnover Imbalance Factors
    # =========================================================================
    
    def compute_turnover_imbalance_factors(self) -> dict:
        """Turnover spike, persistence, divergence factors."""
        factors = {}
        
        if self.turnover is None:
            return factors
            
        # Turnover spike: sudden increase
        for window in [5, 10, 20]:
            turn_ma = self.turnover.rolling(window).mean()
            factors[f"TURN_SPIKE{window}"] = self.turnover / (turn_ma + 1e-10)
        
        # Turnover persistence: is high turnover sustained?
        for window in [5, 10, 20]:
            factors[f"TURN_PERSIST{window}"] = self.turnover.rolling(window).sum() / window
        
        # Turnover divergence: price vs turnover direction
        price_ret = self.close.pct_change()
        turn_ret = self.turnover.pct_change()
        
        # Same direction = divergence (price and turnover moving together)
        same_dir = np.sign(price_ret) == np.sign(turn_ret)
        factors["TURN_DIVERGENCE"] = same_dir.astype(float).rolling(10).mean()
        
        # Illiquidity proxy: price impact of volume
        # Amihud illiquidity = |return| / volume
        for window in [10, 20, 60]:
            ret_abs = np.abs(self.close.pct_change())
            factors[f"ILLIQ_PROXY{window}"] = (ret_abs / (self.volume + 1e-10)).rolling(window).mean()
        
        # Turnover reversal pressure
        # High turnover followed by reversal
        for window in [5, 10]:
            factors[f"TURN_REV_PRESSURE{window}"] = -self.turnover.rolling(window).mean() * self.close.pct_change(window)
        
        return factors
    
    # =========================================================================
    # Phase 4: Interaction Factors
    # =========================================================================
    
    def compute_interaction_factors(self, base_factors: dict) -> dict:
        """High-conviction interaction factors."""
        factors = {}
        
        # Need some base factors for interactions
        # We'll compute them inline if not provided
        
        # PRICE_POS (simplified)
        ma20 = self.close.rolling(20).mean()
        price_pos = self.close / ma20 - 1
        
        # TURN
        if self.turnover is None:
            return factors
        turn = self.turnover.rolling(10).mean()
        
        # VOL (volatility)
        vol = self.close.pct_change().rolling(20).std()
        
        # ON_RET (overnight return)
        on_ret = self.open / self.close.shift(1) - 1
        
        # GOLDEN_REV
        id_ret = self.close / self.open - 1
        GOLDEN_RATIO = 0.618
        golden_rev = -on_ret + GOLDEN_RATIO * (-id_ret)
        
        # Interactions
        factors["PRICE_POS_TURN"] = price_pos * turn
        factors["DOWNRATIO_VOL"] = base_factors.get("DOWNRATIO5", price_pos) * vol
        factors["ON_RET_DIST_HIGH"] = on_ret * base_factors.get("DIST_HIGH20", price_pos)
        factors["GOLDEN_REV_PRICE_POS"] = golden_rev * price_pos
        
        return factors
    
    # =========================================================================
    # Phase 5: Non-linear Transforms
    # =========================================================================
    
    def compute_nonlinear_transforms(self, base_factors: dict) -> dict:
        """Non-linear transforms on top factors."""
        factors = {}
        
        top_factors = ["DOWNRATIO5", "TURN_MA10", "GOLDEN_REV", "MOM5", "MADIST10"]
        
        for name in top_factors:
            if name in base_factors:
                f = base_factors[name]
                
                # Rank percentile
                factors[f"{name}_RANKPCT"] = f.groupby(level=0).rank(pct=True)
                
                # Bucket (5 buckets)
                factors[f"{name}_BUCKET5"] = pd.cut(
                    f, bins=5, labels=False
                ).astype(float)
                
                # Clip (3 std)
                f_std = f.groupby(level=0).transform(lambda x: x.std())
                f_mean = f.groupby(level=0).transform(lambda x: x.mean())
                clipped = f.clip(f_mean - 3*f_std, f_mean + 3*f_std)
                factors[f"{name}_CLIP3STD"] = clipped
                
                # Tanh (smooth normalization)
                factors[f"{name}_TANH"] = np.tanh(f / f.std())
        
        return factors


def main():
    from qlib.data import D
    from trading_system.factors.custom_factors import CustomFactorGenerator
    from trading_system.factors.evaluator import FactorEvaluator
    from trading_system.qlib_setup import init_qlib
    
    log("="*70)
    log("Phase 2-5: Extended Factor Mining")
    log("="*70)
    
    # Initialize Qlib
    log("[1] Initializing Qlib...")
    init_qlib()
    
    # Load data
    log("[2] Loading A-share data...")
    train_start = "2021-01-01"
    train_end = "2024-12-31"
    market = "csi300"
    
    instruments = D.instruments(market)
    log(f"  Market: {market}, Instruments: {len(instruments)}")
    
    # Get price data
    fields = ["$close", "$open", "$high", "$low", "$volume", "$amount"]
    price_df = D.features(instruments=instruments, fields=fields, 
                         start_time=train_start, end_time=train_end)
    
    rename_map = {"$close": "close", "$open": "open", "$high": "high", 
                  "$low": "low", "$volume": "volume", "$amount": "amount"}
    price_df = price_df.rename(columns=rename_map)
    price_df = price_df.swaplevel(0, 1).sort_index()
    
    log(f"  Price data: {price_df.shape}")
    
    # Also try to get turnover data
    try:
        # Try to get turnover from qlib (if available)
        # Note: qlib may not have turnover field, use volume proxy
        turnover_data = D.features(instruments=instruments, fields=["$volume"],
                                   start_time=train_start, end_time=train_end)
        turnover_df = pd.DataFrame({"turnover": turnover_data["$volume"]}, index=turnover_data.index)
        turnover_df = turnover_df.swaplevel(0, 1).sort_index()
        # Normalize to turnover rate (volume relative to average)
        turnover_df["turnover"] = turnover_df["turnover"] / turnover_df["turnover"].rolling(60).mean()
    except:
        turnover_df = None
    
    log("[3] Computing base CustomFactors...")
    base_gen = CustomFactorGenerator(price_df, use_turnover=False)
    base_factors = base_gen.compute_all(flip_negative=True)
    log(f"  Base factors: {len(base_factors.columns)}")
    
    # Compute extended factors
    log("[4] Computing extended factors...")
    ext_gen = ExtendedFactorGenerator(price_df, turnover_df)
    
    # Phase 2: Anchor Path
    log("  Phase 2: Anchor Path Factors...")
    anchor_factors = ext_gen.compute_anchor_path_factors()
    log(f"    Anchor factors: {len(anchor_factors)}")
    
    # Phase 3: Turnover Imbalance
    log("  Phase 3: Turnover Imbalance...")
    turnover_factors = ext_gen.compute_turnover_imbalance_factors()
    log(f"    Turnover factors: {len(turnover_factors)}")
    
    # Phase 4: Interactions
    log("  Phase 4: Interaction Factors...")
    all_base = {**{k: v for k, v in anchor_factors.items() if k.startswith("DIST_")}}
    interaction_factors = ext_gen.compute_interaction_factors(all_base)
    log(f"    Interaction factors: {len(interaction_factors)}")
    
    # Phase 5: Non-linear
    log("  Phase 5: Non-linear Transforms...")
    nonlinear_factors = ext_gen.compute_nonlinear_transforms(base_factors)
    log(f"    Non-linear factors: {len(nonlinear_factors)}")
    
    # Combine all extended factors
    extended_features = pd.concat([base_factors, 
                                   pd.DataFrame(anchor_factors, index=base_factors.index),
                                   pd.DataFrame(turnover_factors, index=base_factors.index),
                                   pd.DataFrame(interaction_factors, index=base_factors.index),
                                   pd.DataFrame(nonlinear_factors, index=base_factors.index)], axis=1)
    
    log(f"  Total features: {len(extended_features.columns)}")
    
    # Get label
    log("[5] Getting label...")
    close_prices = price_df["close"]
    label = close_prices.pct_change(5).shift(-5)
    label.name = "label"
    
    # Align index
    common_idx = extended_features.index.intersection(label.index)
    feature_aligned = extended_features.loc[common_idx]
    label_aligned = label.loc[common_idx]
    
    # Drop NaN labels
    valid_mask = ~label_aligned.isna()
    feature_aligned = feature_aligned.loc[valid_mask]
    label_aligned = label_aligned.loc[valid_mask]
    
    log(f"  Aligned samples: {len(feature_aligned)}")
    
    # Evaluate all factors
    log("[6] Evaluating all factors...")
    evaluator = FactorEvaluator(feature_aligned, label_aligned)
    metrics_df = evaluator.evaluate()
    
    log(f"  Evaluated: {len(metrics_df)} factors")
    
    # Find best by category
    log("\n" + "="*70)
    log("TOP FACTORS BY CATEGORY")
    log("="*70)
    
    # Anchor path factors
    anchor_cols = [c for c in metrics_df["factor_name"] if any(x in c for x in ["DIST_HIGH", "DIST_LOW", "DAYS_SINCE", "BREAKOUT", "REBOUND", "DELTA"])]
    if anchor_cols:
        anchor_metrics = metrics_df[metrics_df["factor_name"].isin(anchor_cols)].head(5)
        log("\n[Anchor Path Factors]")
        for _, row in anchor_metrics.iterrows():
            log(f"  {row['factor_name']}: RankIC_IR={row['RankIC_IR']:.4f}")
    
    # Turnover imbalance
    turnover_cols = [c for c in metrics_df["factor_name"] if any(x in c for x in ["TURN_SPIKE", "TURN_PERSIST", "ILLIQ", "TURN_REV", "TURN_DIV"])]
    if turnover_cols:
        turn_metrics = metrics_df[metrics_df["factor_name"].isin(turnover_cols)].head(5)
        log("\n[Turnover Imbalance]")
        for _, row in turn_metrics.iterrows():
            log(f"  {row['factor_name']}: RankIC_IR={row['RankIC_IR']:.4f}")
    
    # Interactions
    inter_cols = [c for c in metrics_df["factor_name"] if "_" in c and any(x in c for x in ["TURN", "VOL", "DIST", "GOLDEN"])]
    inter_cols = [c for c in inter_cols if c not in anchor_cols and c not in turnover_cols]
    if inter_cols:
        inter_metrics = metrics_df[metrics_df["factor_name"].isin(inter_cols)].head(5)
        log("\n[Interaction Factors]")
        for _, row in inter_metrics.iterrows():
            log(f"  {row['factor_name']}: RankIC_IR={row['RankIC_IR']:.4f}")
    
    # Non-linear transforms
    nonlinear_cols = [c for c in metrics_df["factor_name"] if any(x in c for x in ["_RANKPCT", "_BUCKET", "_CLIP", "_TANH"])]
    if nonlinear_cols:
        nl_metrics = metrics_df[metrics_df["factor_name"].isin(nonlinear_cols)].head(5)
        log("\n[Non-linear Transforms]")
        for _, row in nl_metrics.iterrows():
            log(f"  {row['factor_name']}: RankIC_IR={row['RankIC_IR']:.4f}")
    
    # Overall top factors
    log("\n" + "="*70)
    log("TOP 20 OVERALL FACTORS")
    log("="*70)
    
    top20 = metrics_df.head(20)
    for i, row in enumerate(top20.itertuples(), 1):
        log(f"  {i}. {row.factor_name}: RankIC_IR={row.RankIC_IR:.4f}, RankIC_mean={row.RankIC_mean:.4f}")
    
    # Save results
    output_path = os.path.join(project_root, "reports", f"phase2_5_extended_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv")
    metrics_df.to_csv(output_path, index=False)
    log(f"\nResults saved to: {output_path}")
    
    return metrics_df


if __name__ == "__main__":
    main()