"""
Quick RSRS Evaluation Script

Uses fast vectorized IC computation instead of the per-loop evaluator.
Run with: python -W ignore rsrs_quick_eval.py
"""

import os, sys, time, warnings
import numpy as np
import pandas as pd
from datetime import datetime

os.environ['KMP_DUPLICATE_LIB_OK'] = 'TRUE'
warnings.filterwarnings('ignore')
# Project root is two levels up: scripts/rsrs/ -> scripts/ -> trading/
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, PROJECT_ROOT)

from trading_system.qlib_setup import init_qlib, create_alpha158_dataset
from trading_system.factors.rsrs import RSRSFactorGenerator
from trading_system.factors.custom_factors import CustomFactorGenerator

REPORT_DIR = os.path.join(PROJECT_ROOT, "reports", "rsrs")
os.makedirs(REPORT_DIR, exist_ok=True)


def fast_ic(factor_df, label_series, min_samples=30):
    """Fast cross-sectional IC computation using per-date iteration."""
    from scipy.stats import pearsonr, spearmanr

    # Build combined for iteration
    dates = factor_df.index.get_level_values(0).unique()

    ic_records = {}
    ric_records = {}

    for dt in dates:
        try:
            lbl = label_series.loc[dt].values.astype(np.float64)
        except (KeyError, IndexError):
            continue
        mask = ~np.isnan(lbl)
        if mask.sum() < min_samples:
            continue

        for col in factor_df.columns:
            try:
                fv = factor_df.loc[dt, col].values.astype(np.float64)
            except (KeyError, IndexError):
                continue
            valid = mask & ~np.isnan(fv)
            if valid.sum() < min_samples:
                continue
            try:
                ic, _ = pearsonr(fv[valid], lbl[valid])
                ric, _ = spearmanr(fv[valid], lbl[valid])
                if not np.isnan(ic):
                    ic_records.setdefault(col, []).append(ic)
                    ric_records.setdefault(col, []).append(ric)
            except Exception:
                pass

    # Aggregate
    rows = []
    for col in factor_df.columns:
        ics = np.array(ic_records.get(col, []))
        rics = np.array(ric_records.get(col, []))
        if len(ics) < 10:
            continue

        valid_ratio = factor_df[col].notna().sum() / len(factor_df[col])
        ic_mean = float(np.mean(ics))
        ic_std = float(np.std(ics))
        ric_mean = float(np.mean(rics))
        ric_std = float(np.std(rics))

        rows.append({
            'factor_name': col,
            'IC_mean': ic_mean,
            'IC_std': ic_std,
            'IC_IR': ic_mean / ic_std if ic_std > 1e-15 else 0,
            'IC_win_rate': float((rics > 0).sum() / len(rics)),
            'RankIC_mean': ric_mean,
            'RankIC_std': ric_std,
            'RankIC_IR': ric_mean / ric_std if ric_std > 1e-15 else 0,
            'RankIC_win_rate': float((rics > 0).sum() / len(rics)),
            'valid_ratio': valid_ratio,
            'n_days': len(ics),
        })

    df = pd.DataFrame(rows)
    if len(df) == 0:
        return df
    return df.sort_values('RankIC_IR', ascending=False).reset_index(drop=True)


def fast_ls(factor_df, label_series, n_quantiles=10, min_samples=30):
    """Fast long-short spread computation."""
    combined = factor_df.copy()
    combined['__label__'] = label_series

    ls_records = {}
    for dt, group in combined.groupby(level=0):
        lbl = group['__label__'].values.astype(np.float64)
        mask = ~np.isnan(lbl)
        for col in factor_df.columns:
            fv = group[col].values.astype(np.float64)
            valid = mask & ~np.isnan(fv)
            if valid.sum() < min_samples:
                continue
            try:
                q = pd.qcut(fv[valid], n_quantiles, labels=False, duplicates='drop')
                top = lbl[valid][q == q.max()].mean()
                bot = lbl[valid][q == q.min()].mean()
                if not np.isnan(top) and not np.isnan(bot):
                    ls_records.setdefault(col, []).append(top - bot)
            except Exception:
                pass

    ls_stats = {}
    for col, vals in ls_records.items():
        arr = np.array(vals)
        ls_stats[col] = {
            'LS_return_mean': np.mean(arr),
            'LS_return_std': np.std(arr),
            'LS_Sharpe': np.mean(arr) / np.std(arr) if np.std(arr) > 1e-15 else 0,
            'LS_win_rate': (np.array(arr) > 0).mean(),
        }
    return ls_stats


def main():
    print("=" * 70)
    print("  RSRS Factor Family — Quick Evaluation")
    print("=" * 70)

    # Parameters
    TRAIN_START = "2024-09-01"
    TRAIN_END = "2025-12-31"
    MARKET = "csi300"
    LABEL_DAYS_LIST = [1, 5, 10]
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    # Load data
    print(f"Loading data ({TRAIN_START} to {TRAIN_END})...")
    t0 = time.time()
    init_qlib()

    dataset = create_alpha158_dataset(
        TRAIN_START, TRAIN_END,
        fit_start_time=TRAIN_START,
        fit_end_time=TRAIN_END,
        market=MARKET,
        segments={"all": (TRAIN_START, TRAIN_END)},
    )
    df_all = dataset.prepare("all", col_set=["feature", "label"])
    alpha158_features = df_all["feature"]
    label_base = df_all["label"].iloc[:, 0]

    # Load raw OHLCV
    from qlib.data import D
    instruments = D.instruments(MARKET)
    fields = ["$open", "$close", "$high", "$low", "$volume", "$amount", "$turnover"]
    raw = D.features(instruments, fields=fields, start_time=TRAIN_START, end_time=TRAIN_END)
    price_df = pd.DataFrame(raw)
    price_df.columns = [c.replace("$", "") for c in price_df.columns]
    vol_mean = price_df["volume"].mean()
    if vol_mean > 0:
        price_df["turnover"] = price_df["volume"] / vol_mean
    price_df["outstanding_share"] = 1e8
    price_df = price_df.swaplevel(0, 1).sort_index()

    t1 = time.time()
    print(f"Data loaded in {t1-t0:.1f}s")

    # Compute factors
    print("Computing CustomFactors...")
    t0 = time.time()
    gen = CustomFactorGenerator(price_df, use_turnover=True)
    custom_factors = gen.compute_all(flip_negative=True, include_rsrs=False)
    t1 = time.time()
    print(f"  {len(custom_factors.columns)} custom factors in {t1-t0:.1f}s")

    print("Computing RSRS factors...")
    t0 = time.time()
    rsrs_gen = RSRSFactorGenerator(price_df)
    rsrs_factors = rsrs_gen.compute_all()
    interactions = rsrs_gen.compute_interactions(custom_factors)
    rsrs_all = pd.concat([rsrs_factors, interactions], axis=1)
    t1 = time.time()
    print(f"  {len(rsrs_all.columns)} RSRS factors in {t1-t0:.1f}s")

    # Per-label-day evaluation
    for ld in LABEL_DAYS_LIST:
        print(f"\n{'='*60}")
        print(f"  Label days = {ld}")
        print(f"{'='*60}")

        if ld == 1:
            label = label_base
        else:
            close = price_df["close"]
            label = close.shift(-ld) / close.shift(-1) - 1
            label = label.dropna()

        # Align indices
        common_idx = label.index.intersection(rsrs_all.index)
        label_aligned = label.loc[common_idx]
        rsrs_aligned = rsrs_all.loc[common_idx]
        custom_aligned = custom_factors.loc[common_idx]
        a158_aligned = alpha158_features.loc[common_idx]

        # === Single Factor Eval: RSRS ===
        print(f"\n--- Single Factor Evaluation (RSRS, {len(rsrs_aligned)} samples) ---")
        t0 = time.time()
        ric = fast_ic(rsrs_aligned, label_aligned)
        ls = fast_ls(rsrs_aligned, label_aligned)
        ric_df = ric.copy()
        for col, stats in ls.items():
            mask = ric_df['factor_name'] == col
            for k, v in stats.items():
                ric_df.loc[mask, k] = v
        t1 = time.time()
        print(f"  Completed in {t1-t0:.1f}s")

        print(f"\nTop RSRS factors by RankIC_IR:")
        for i, (_, row) in enumerate(ric_df.head(15).iterrows(), 1):
            print(f"  {i:2d}. {row['factor_name']:30s}  RankIC_IR={row['RankIC_IR']:.6f}  "
                  f"RankIC={row['RankIC_mean']:.6f}  IC={row['IC_mean']:.6f}  "
                  f"IC_Win={row['IC_win_rate']:.2%}  Valid={row['valid_ratio']:.2%}")

        csv_path = os.path.join(REPORT_DIR, f"rsrs_single_factor_eval_ld{ld}_{ts}.csv")
        ric_df.to_csv(csv_path, index=False, float_format="%.8f")
        print(f"  Saved: {csv_path}")

        # === Experiment A: Baseline (A158 + Custom, no RSRS) ===
        print(f"\n--- Experiment A: Alpha158 + Custom (baseline) ---")
        exp_a = pd.concat([a158_aligned, custom_aligned], axis=1)
        print(f"  {len(exp_a.columns)} factors")
        t0 = time.time()
        metrics_a = fast_ic(exp_a, label_aligned)
        t1 = time.time()
        print(f"  Completed in {t1-t0:.1f}s")
        print(f"  Mean RankIC_IR: {metrics_a['RankIC_IR'].mean():.6f}")

        # === Experiment B: Baseline + RSRS ===
        print(f"\n--- Experiment B: Alpha158 + Custom + RSRS ---")
        exp_b = pd.concat([a158_aligned, custom_aligned, rsrs_aligned], axis=1)
        print(f"  {len(exp_b.columns)} factors")
        t0 = time.time()
        metrics_b = fast_ic(exp_b, label_aligned)
        t1 = time.time()
        print(f"  Completed in {t1-t0:.1f}s")
        print(f"  Mean RankIC_IR: {metrics_b['RankIC_IR'].mean():.6f}")

        # === Experiment C: RSRS only ===
        print(f"\n--- Experiment C: RSRS only ---")
        print(f"  {len(rsrs_aligned.columns)} factors")
        t0 = time.time()
        metrics_c = fast_ic(rsrs_aligned, label_aligned)
        t1 = time.time()
        print(f"  Completed in {t1-t0:.1f}s")
        print(f"  Mean RankIC_IR: {metrics_c['RankIC_IR'].mean():.6f}")

        # === Save comparison ===
        comparison_rows = []
        for name, mdf in [("A_baseline", metrics_a), ("B_plus_rsrs", metrics_b), ("C_rsrs_only", metrics_c)]:
            comparison_rows.append({
                'experiment': name,
                'n_factors': len(mdf),
                'mean_IC': mdf['IC_mean'].mean(),
                'mean_RankIC': mdf['RankIC_mean'].mean(),
                'mean_RankIC_IR': mdf['RankIC_IR'].mean(),
                'max_RankIC_IR': mdf['RankIC_IR'].max(),
                'n_positive_RankIC_IR': (mdf['RankIC_IR'] > 0).sum(),
                'n_RankIC_IR_gt_0_05': (mdf['RankIC_IR'] > 0.05).sum(),
                'best_factor': mdf.iloc[0]['factor_name'] if len(mdf) > 0 else '',
            })
        comp_df = pd.DataFrame(comparison_rows)
        comp_csv = os.path.join(REPORT_DIR, f"rsrs_library_comparison_ld{ld}_{ts}.csv")
        comp_df.to_csv(comp_csv, index=False, float_format="%.6f")
        print(f"\n  Library Comparison:")
        print(comp_df.to_string(index=False))

        # Save individual experiment metrics
        for name, mdf in [("A_baseline", metrics_a), ("B_plus_rsrs", metrics_b),
                          ("C_rsrs_only", metrics_c)]:
            exp_csv = os.path.join(REPORT_DIR, f"rsrs_model_{name}_ld{ld}_{ts}.csv")
            mdf.to_csv(exp_csv, index=False, float_format="%.8f")

    print(f"\n{'='*70}")
    print(f"  All evaluations complete!")
    print(f"  Reports in: {REPORT_DIR}")
    print(f"{'='*70}")


if __name__ == "__main__":
    main()
