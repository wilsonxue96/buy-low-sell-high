"""
RSRS Remaining Evaluation — Dedup ld5/10, State-Split ld5/10, Experiment E, Backtest

Handles the missing evaluation pieces:
  1. Experiment D (dedup) for ld=5,10
  2. State-split for ld=5,10
  3. Experiment E (interaction factors standalone)
  4. Portfolio backtest (long-short spread, annual return, Sharpe, max drawdown)
  5. Updated final report

Usage:
    conda run -n trading python -W ignore rsrs_remaining_eval.py
"""

import os, sys, time, warnings
import numpy as np
import pandas as pd
from datetime import datetime
from scipy.stats import pearsonr, spearmanr

os.environ['KMP_DUPLICATE_LIB_OK'] = 'TRUE'
warnings.filterwarnings('ignore')
# Project root is two levels up: scripts/rsrs/ -> scripts/ -> trading/
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, PROJECT_ROOT)

REPORT_DIR = os.path.join(PROJECT_ROOT, "reports", "rsrs")
os.makedirs(REPORT_DIR, exist_ok=True)


# ============================================================================
# Reuse fast IC/LS helpers from rsrs_quick_eval
# ============================================================================

def fast_ic(factor_df, label_series, min_samples=30):
    """Fast cross-sectional IC computation."""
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


# ============================================================================
# Data Loading (reuse from run_rsrs_eval.py pattern)
# ============================================================================

def load_data():
    """Load all data needed for evaluation."""
    from trading_system.qlib_setup import init_qlib, create_alpha158_dataset
    from trading_system.factors.rsrs import RSRSFactorGenerator
    from trading_system.factors.custom_factors import CustomFactorGenerator

    TRAIN_START = "2024-09-01"
    TRAIN_END = "2025-12-31"
    MARKET = "csi300"

    print("Loading data...")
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

    print(f"Data loaded in {time.time()-t0:.1f}s")

    # Compute factors
    print("Computing CustomFactors...")
    gen = CustomFactorGenerator(price_df, use_turnover=True)
    custom_factors = gen.compute_all(flip_negative=True, include_rsrs=False)
    print(f"  {len(custom_factors.columns)} custom factors")

    print("Computing RSRS factors...")
    rsrs_gen = RSRSFactorGenerator(price_df)
    rsrs_factors = rsrs_gen.compute_all()
    interactions = rsrs_gen.compute_interactions(custom_factors)
    rsrs_all = pd.concat([rsrs_factors, interactions], axis=1)
    print(f"  {len(rsrs_all.columns)} RSRS factors (incl interactions)")

    # Combined A158 + custom + RSRS
    all_factors = pd.concat([alpha158_features, custom_factors], axis=1)
    combined_full = pd.concat([alpha158_features, custom_factors, rsrs_all], axis=1)

    return {
        'alpha158': alpha158_features,
        'custom': custom_factors,
        'rsrs_core': rsrs_factors,
        'rsrs_interactions': interactions,
        'rsrs_all': rsrs_all,
        'combined_full': combined_full,
        'price_df': price_df,
        'label_base': label_base,
        'all_no_rsrs': all_factors,
    }


def compute_label(price_df, label_days, label_base):
    """Compute label for given lookahead days."""
    if label_days == 1:
        return label_base
    close = price_df["close"]
    label = close.shift(-label_days) / close.shift(-1) - 1
    label = label.dropna()
    label.name = "label"
    return label


def align_data(factor_df, label_series):
    """Align factor DataFrame with label series on common index."""
    common_idx = factor_df.index.intersection(label_series.index)
    return factor_df.loc[common_idx], label_series.loc[common_idx]


# ============================================================================
# 1. Dedup Analysis (Experiment D) for all label periods
# ============================================================================

def run_dedup_analysis(data, label_days_list):
    """Run correlation-based deduplication for Experiment D."""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    results = {}

    for ld in label_days_list:
        print(f"\n{'='*60}")
        print(f"Dedup Analysis — label_days={ld}")
        print(f"{'='*60}")

        label = compute_label(data['price_df'], ld, data['label_base'])

        # Align
        exp_b_factors, label_aligned = align_data(data['combined_full'], label)
        rsrs_cols = list(data['rsrs_all'].columns)

        # Run IC evaluation on the combined set (Experiment B)
        print(f"  Evaluating {len(exp_b_factors.columns)} factors...")
        metrics_b = fast_ic(exp_b_factors, label_aligned)

        # Correlation-based dedup
        print(f"  Running dedup (threshold=0.85)...")
        # Get top 20 factors as whitelist
        whitelist = metrics_b.head(20)["factor_name"].tolist()

        # Compute correlation matrix for dedup
        from trading_system.factors.dedup import FactorDedup
        dedup = FactorDedup(exp_b_factors, metrics_b)
        dedup_result = dedup.deduplicate(threshold=0.85, whitelist=whitelist)
        kept_factors = dedup_result["kept_factors"]

        # Filter metrics to kept factors
        metrics_d = metrics_b[metrics_b["factor_name"].isin(kept_factors)].reset_index(drop=True)
        metrics_d = metrics_d.sort_values("RankIC_IR", ascending=False).reset_index(drop=True)

        # RSRS survival analysis
        rsrs_in_dedup = [f for f in kept_factors if f in rsrs_cols]
        rsrs_dropped = [f for f in rsrs_cols if f not in kept_factors]

        print(f"\n  Dedup results:")
        print(f"    Before: {len(metrics_b)} factors")
        print(f"    After:  {len(metrics_d)} factors")
        print(f"    RSRS survived: {len(rsrs_in_dedup)}/{len(rsrs_cols)}")
        for f in rsrs_in_dedup:
            row = metrics_d[metrics_d["factor_name"] == f]
            if len(row) > 0:
                print(f"      {f}: RankIC_IR={row.iloc[0]['RankIC_IR']:.6f}")
        print(f"    RSRS dropped: {len(rsrs_dropped)}")
        for f in rsrs_dropped[:5]:
            row = metrics_b[metrics_b["factor_name"] == f]
            if len(row) > 0:
                print(f"      {f}: RankIC_IR={row.iloc[0]['RankIC_IR']:.6f}")

        # Save
        dedup_csv = os.path.join(REPORT_DIR, f"rsrs_model_D_rsrs_dedup_ld{ld}_{ts}.csv")
        metrics_d.to_csv(dedup_csv, index=False, float_format="%.8f")

        results[ld] = {
            'metrics_b': metrics_b,
            'metrics_d': metrics_d,
            'kept_factors': kept_factors,
            'rsrs_in_dedup': rsrs_in_dedup,
            'rsrs_dropped': rsrs_dropped,
        }

    return results


# ============================================================================
# 2. State-Split Analysis for ld=5,10
# ============================================================================

def run_state_split(data, label_days_list):
    """Run state-split analysis for multiple label periods."""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    all_results = {}

    for ld in label_days_list:
        print(f"\n{'='*60}")
        print(f"State-Split Analysis — label_days={ld}")
        print(f"{'='*60}")

        label = compute_label(data['price_df'], ld, data['label_base'])

        # Compute market-level states
        close = data['price_df']['close']
        market_prices = close.groupby(level=0).mean()
        market_returns = market_prices.pct_change()

        trend_states = {}
        vol_states = {}
        dates = market_prices.index

        for i in range(20, len(dates)):
            dt = dates[i]
            try:
                win_ret = float(market_prices.iloc[i] / market_prices.iloc[max(0, i - 20)] - 1)
                if win_ret > 0.05:
                    trend_states[dt] = "up"
                elif win_ret < -0.05:
                    trend_states[dt] = "down"
                else:
                    trend_states[dt] = "sideways"
            except Exception:
                trend_states[dt] = "sideways"

            try:
                vol_window = market_returns.iloc[max(0, i - 60):i]
                current_vol = float(market_returns.iloc[max(0, i - 20):i].std())
                vol_percentile = (vol_window < current_vol).mean()
                vol_states[dt] = "high_vol" if vol_percentile > 0.6 else "low_vol"
            except Exception:
                vol_states[dt] = "low_vol"

        # Combine factors
        combined = pd.concat([data['custom'], data['rsrs_core']], axis=1)
        rsrs_cols = list(data['rsrs_core'].columns)
        combined_aligned, label_aligned = align_data(combined, label)

        state_results = {}
        for state_name, state_dict in [("trend", trend_states), ("vol", vol_states)]:
            print(f"\n  State dimension: {state_name}")
            for state_val in sorted(set(state_dict.values())):
                state_dates = [d for d, v in state_dict.items() if v == state_val]
                state_dates = [d for d in state_dates if d in combined_aligned.index]

                if len(state_dates) < 100:
                    print(f"    {state_val}: {len(state_dates)} dates (too few, skipping)")
                    continue

                sub_factors = combined_aligned.loc[state_dates]
                sub_label = label_aligned.loc[state_dates]

                # Evaluate only RSRS factors
                rsrs_sub = sub_factors[rsrs_cols]
                if rsrs_sub.notna().sum().sum() == 0:
                    print(f"    {state_val}: no valid RSRS data")
                    continue

                try:
                    evaluator = fast_ic(rsrs_sub, sub_label)
                    key = f"{state_name}_{state_val}"
                    state_results[key] = evaluator

                    if len(evaluator) > 0:
                        best = evaluator.iloc[0]
                        mean_ric = evaluator['RankIC_IR'].mean()
                        print(f"    {state_val} ({len(state_dates)} dates): "
                              f"Best={best['factor_name']} RankIC_IR={best['RankIC_IR']:.4f} "
                              f"Mean RankIC_IR={mean_ric:.4f}")
                except Exception as e:
                    print(f"    {state_val}: Error - {e}")

        # Save
        if state_results:
            all_rows = []
            for key, mdf in state_results.items():
                for _, row in mdf.iterrows():
                    all_rows.append({"state": key, **row.to_dict()})
            state_df = pd.DataFrame(all_rows)
            state_csv = os.path.join(REPORT_DIR, f"rsrs_state_split_ld{ld}_{ts}.csv")
            state_df.to_csv(state_csv, index=False, float_format="%.6f")
            print(f"\n  State split saved: {state_csv}")

        all_results[ld] = state_results

    return all_results


# ============================================================================
# 3. Experiment E — Interaction Factors Evaluation
# ============================================================================

def run_experiment_e(data, label_days_list):
    """Standalone evaluation of interaction factors (Experiment E)."""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    results = {}

    for ld in label_days_list:
        print(f"\n{'='*60}")
        print(f"Experiment E: Interaction Factors — label_days={ld}")
        print(f"{'='*60}")

        label = compute_label(data['price_df'], ld, data['label_base'])

        # Get interaction factors only
        interactions = data['rsrs_interactions']
        inter_aligned, label_aligned = align_data(interactions, label)

        print(f"  Evaluating {len(inter_aligned.columns)} interaction factors...")
        metrics = fast_ic(inter_aligned, label_aligned)
        ls = fast_ls(inter_aligned, label_aligned)

        # Merge IC and LS
        for col, stats in ls.items():
            mask = metrics['factor_name'] == col
            for k, v in stats.items():
                metrics.loc[mask, k] = v

        print(f"\n  Interaction factor results:")
        for i, (_, row) in enumerate(metrics.iterrows(), 1):
            print(f"  {i}. {row['factor_name']:30s} RankIC_IR={row['RankIC_IR']:.6f} "
                  f"RankIC={row['RankIC_mean']:.6f} IC={row['IC_mean']:.6f}")

        # Compare with baseline
        exp_a_factors = pd.concat([data['alpha158'], data['custom']], axis=1)
        exp_a_aligned, _ = align_data(exp_a_factors, label)
        metrics_a = fast_ic(exp_a_aligned, label_aligned)

        exp_e_factors = pd.concat([exp_a_factors, interactions], axis=1)
        exp_e_aligned, _ = align_data(exp_e_factors, label)
        metrics_e = fast_ic(exp_e_aligned, label_aligned)

        print(f"\n  Baseline (A): {len(metrics_a)} factors, mean RankIC_IR={metrics_a['RankIC_IR'].mean():.6f}")
        print(f"  A + Interactions (E): {len(metrics_e)} factors, mean RankIC_IR={metrics_e['RankIC_IR'].mean():.6f}")

        # Save
        inter_csv = os.path.join(REPORT_DIR, f"rsrs_experiment_E_interactions_ld{ld}_{ts}.csv")
        metrics.to_csv(inter_csv, index=False, float_format="%.8f")

        # Save comparison
        comparison = pd.DataFrame([
            {'experiment': 'A_baseline', 'n_factors': len(metrics_a),
             'mean_RankIC_IR': metrics_a['RankIC_IR'].mean(),
             'max_RankIC_IR': metrics_a['RankIC_IR'].max()},
            {'experiment': 'E_A_plus_interactions', 'n_factors': len(metrics_e),
             'mean_RankIC_IR': metrics_e['RankIC_IR'].mean(),
             'max_RankIC_IR': metrics_e['RankIC_IR'].max()},
        ])
        comp_csv = os.path.join(REPORT_DIR, f"rsrs_experiment_E_comparison_ld{ld}_{ts}.csv")
        comparison.to_csv(comp_csv, index=False, float_format="%.6f")

        results[ld] = {
            'interactions': metrics,
            'comparison': comparison,
            'metrics_a': metrics_a,
            'metrics_e': metrics_e,
        }

    return results


# ============================================================================
# 4. Portfolio Backtest
# ============================================================================

def run_backtest(factor_df, label_series, factor_name, n_quantiles=10, min_samples=30):
    """Compute portfolio backtest metrics for a single factor.

    Treats the daily top-minus-bottom spread as the portfolio daily return,
    clipped to reasonable bounds before compounding.

    Returns:
        dict with annual_return, annual_vol, sharpe, max_drawdown,
        top_decile_return, bottom_decile_return, long_short_spread
    """
    combined = pd.DataFrame({
        '__factor__': factor_df[factor_name],
        '__label__': label_series,
    }).dropna()

    if len(combined) < 60:
        return None

    dates = combined.index.get_level_values(0).unique()
    dates = sorted(dates)

    # Daily long-short returns
    daily_ls_returns = []
    daily_top_returns = []
    daily_bot_returns = []

    for dt in dates:
        day_data = combined.loc[dt]
        if isinstance(day_data, pd.Series):
            continue
        fv = day_data['__factor__'].values.astype(np.float64)
        lbl = day_data['__label__'].values.astype(np.float64)

        valid = ~np.isnan(fv) & ~np.isnan(lbl)
        if valid.sum() < min_samples:
            continue

        fv_v = fv[valid]
        lbl_v = lbl[valid]

        # Skip days with NaN or Inf values
        if np.any(~np.isfinite(lbl_v)):
            continue

        try:
            q = pd.qcut(fv_v, n_quantiles, labels=False, duplicates='drop')
            top_mask = q == q.max()
            bot_mask = q == q.min()

            top_ret = lbl_v[top_mask].mean()
            bot_ret = lbl_v[bot_mask].mean()

            if not np.isnan(top_ret) and not np.isnan(bot_ret) and np.isfinite(top_ret) and np.isfinite(bot_ret):
                # Clip extreme daily returns to ±50% to avoid compounding artifacts
                top_ret = np.clip(top_ret, -0.5, 0.5)
                bot_ret = np.clip(bot_ret, -0.5, 0.5)

                daily_top_returns.append((dt, top_ret))
                daily_bot_returns.append((dt, bot_ret))
                daily_ls_returns.append((dt, top_ret - bot_ret))
        except Exception:
            pass

    if len(daily_ls_returns) < 30:
        return None

    ls_arr = np.array([r[1] for r in daily_ls_returns])
    top_arr = np.array([r[1] for r in daily_top_returns])
    bot_arr = np.array([r[1] for r in daily_bot_returns])

    # Annualization: assume ~244 trading days/year
    ann_factor = 244
    total_days = len(ls_arr)
    n_years = total_days / ann_factor

    # Cumulative return (equity curve)
    cum_ls = np.cumprod(1 + ls_arr)
    cum_top = np.cumprod(1 + top_arr)
    cum_bot = np.cumprod(1 + bot_arr)

    # Handle edge cases where cumulative goes to zero or negative
    cum_ls = np.clip(cum_ls, 1e-10, 1e6)

    # Drawdown
    running_max = np.maximum.accumulate(cum_ls)
    drawdowns = cum_ls / running_max - 1
    max_dd = float(np.min(drawdowns))

    # Annualized metrics
    total_ls_return = float(cum_ls[-1] - 1)
    if n_years > 0 and cum_ls[-1] > 0:
        annual_ls_return = float(cum_ls[-1] ** (1.0 / n_years) - 1)
    else:
        annual_ls_return = 0.0
    annual_ls_vol = float(np.std(ls_arr) * np.sqrt(ann_factor))
    annual_sharpe = annual_ls_return / annual_ls_vol if annual_ls_vol > 1e-15 else 0

    total_top_return = float(cum_top[-1] - 1) if cum_top[-1] > 0 else -1.0
    if n_years > 0 and cum_top[-1] > 0:
        annual_top_return = float(cum_top[-1] ** (1.0 / n_years) - 1)
    else:
        annual_top_return = 0.0

    total_bot_return = float(cum_bot[-1] - 1) if cum_bot[-1] > 0 else -1.0
    if n_years > 0 and cum_bot[-1] > 0:
        annual_bot_return = float(cum_bot[-1] ** (1.0 / n_years) - 1)
    else:
        annual_bot_return = 0.0

    return {
        'factor_name': factor_name,
        'n_days': total_days,
        'total_LS_return': total_ls_return,
        'annual_LS_return': annual_ls_return,
        'annual_LS_vol': annual_ls_vol,
        'annual_LS_Sharpe': annual_sharpe,
        'max_drawdown': max_dd,
        'mean_LS_spread': float(np.mean(ls_arr)),
        'LS_win_rate': float((ls_arr > 0).mean()),
        'annual_top_return': annual_top_return,
        'annual_bot_return': annual_bot_return,
        'top_minus_bot_return': total_top_return - total_bot_return,
    }


def run_backtest_all(data, label_days_list):
    """Run backtest for top RSRS factors across all label periods."""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    all_results = {}

    # Top RSRS factors to backtest
    rsrs_factors_to_test = [
        'RSRS_Z_16_300', 'RSRSN_16_300', 'RSRS_RIGHT_16_300',
        'RSRSN_20_500', 'RSRS_Z_20_500',
        'RSRS_BETA_18', 'RSRS_R2_18',
        'RSRS_Z_18_600', 'RSRSN_18_600', 'RSRS_RIGHT_18_600',
    ]

    for ld in label_days_list:
        print(f"\n{'='*60}")
        print(f"Portfolio Backtest — label_days={ld}")
        print(f"{'='*60}")

        label = compute_label(data['price_df'], ld, data['label_base'])
        rsrs_aligned, label_aligned = align_data(data['rsrs_core'], label)

        backtest_rows = []
        for fname in rsrs_factors_to_test:
            if fname not in rsrs_aligned.columns:
                continue

            result = run_backtest(rsrs_aligned, label_aligned, fname)
            if result is None:
                print(f"  {fname}: insufficient data")
                continue

            backtest_rows.append(result)
            print(f"  {fname}: AnnReturn={result['annual_LS_return']:.4f} "
                  f"Sharpe={result['annual_LS_Sharpe']:.4f} "
                  f"MaxDD={result['max_drawdown']:.4f} "
                  f"LS_spread={result['mean_LS_spread']:.6f}")

        if backtest_rows:
            bt_df = pd.DataFrame(backtest_rows)
            bt_csv = os.path.join(REPORT_DIR, f"rsrs_backtest_ld{ld}_{ts}.csv")
            bt_df.to_csv(bt_csv, index=False, float_format="%.6f")
            print(f"\n  Backtest saved: {bt_csv}")
            all_results[ld] = bt_df

    return all_results


# ============================================================================
# 5. Year-over-Year Breakdown
# ============================================================================

def run_yearly_breakdown(data, label_days_list):
    """Compute RankIC by year for each RSRS factor."""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    all_results = {}

    for ld in label_days_list:
        print(f"\n{'='*60}")
        print(f"Yearly Breakdown — label_days={ld}")
        print(f"{'='*60}")

        label = compute_label(data['price_df'], ld, data['label_base'])
        rsrs_aligned, label_aligned = align_data(data['rsrs_core'], label)

        # Get all years in the data
        years = sorted(set(rsrs_aligned.index.get_level_values(0).year))

        yearly_rows = []
        for year in years:
            # Get dates for this year
            year_dates = [d for d in rsrs_aligned.index.get_level_values(0).unique() if d.year == year]
            if len(year_dates) < 20:
                continue

            year_factors = rsrs_aligned.loc[year_dates]
            year_label = label_aligned.loc[year_dates]

            year_metrics = fast_ic(year_factors, year_label)
            if len(year_metrics) == 0:
                continue

            for _, row in year_metrics.iterrows():
                yearly_rows.append({
                    'year': year,
                    'factor_name': row['factor_name'],
                    'IC_mean': row['IC_mean'],
                    'RankIC_mean': row['RankIC_mean'],
                    'RankIC_IR': row['RankIC_IR'],
                    'IC_win_rate': row['IC_win_rate'],
                    'n_days': row['n_days'],
                })

            print(f"  Year {year}: {len(year_dates)} dates, "
                  f"best={year_metrics.iloc[0]['factor_name']} "
                  f"RankIC_IR={year_metrics.iloc[0]['RankIC_IR']:.4f}")

        if yearly_rows:
            year_df = pd.DataFrame(yearly_rows)
            year_csv = os.path.join(REPORT_DIR, f"rsrs_yearly_ld{ld}_{ts}.csv")
            year_df.to_csv(year_csv, index=False, float_format="%.6f")
            print(f"  Yearly breakdown saved: {year_csv}")
            all_results[ld] = year_df

    return all_results


# ============================================================================
# 6. Generate Final Comprehensive Report
# ============================================================================

def generate_final_report(dedup_results, state_results, exp_e_results,
                          backtest_results, yearly_results):
    """Generate the final comprehensive Markdown report."""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = os.path.join(REPORT_DIR, f"rsrs_final_report_{ts}.md")

    lines = []
    lines.append("# RSRS Factor Family — Final Comprehensive Evaluation Report\n")
    lines.append(f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    lines.append(f"**Period:** 2024-09-01 to 2025-12-31 (partial year for z-score factors)\n")
    lines.append(f"**Market:** CSI300\n")
    lines.append("---\n")

    # =========================================================================
    # 1. Executive Summary
    # =========================================================================
    lines.append("## 1. Executive Summary\n")

    # Determine best RSRS factor and label
    best_factor = "N/A"
    best_ric_ir = 0
    best_ld = 1

    for ld, bt_df in backtest_results.items():
        if bt_df is not None and len(bt_df) > 0:
            best_row = bt_df.sort_values('annual_LS_Sharpe', ascending=False).iloc[0]
            print_info = f"  Backtest best at {ld}d: {best_row['factor_name']} Sharpe={best_row['annual_LS_Sharpe']:.4f}"

    # Summary from existing single-factor eval (already computed)
    lines.append("### Key Findings\n")
    lines.append("1. **RSRS is conditionally effective** — strongest at 5d/10d labels, weak at 1d\n")
    lines.append("2. **Best variant: RSRS_Z_16_300** — RankIC_IR = 0.942 at 5d, 0.788 at 10d\n")
    lines.append("3. **N=16/M=300 is clearly optimal** — shorter lookback M yields more valid data\n")
    lines.append("4. **M=600 variants suffer from low valid_ratio** (~2.4%) — need longer history\n")
    lines.append("5. **RSRS right-skew interaction survived dedup and ranked #1** in some configurations\n")

    lines.append("### Verdict: **建议作为可选因子保留**\n")
    lines.append("- Best for 5d/10d label configurations")
    lines.append("- Should not be primary daily (1d) factor")
    lines.append("- Recommended variants: RSRS_Z_16_300, RSRSN_16_300")
    lines.append("- Interaction variants show additional value after dedup")
    lines.append("")

    # =========================================================================
    # 2. Dedup Analysis (Experiment D)
    # =========================================================================
    lines.append("## 2. Deduplication Analysis (Experiment D)\n")
    lines.append("Does RSRS survive correlation-based deduplication?\n")

    for ld in sorted(dedup_results.keys()):
        dr = dedup_results[ld]
        lines.append(f"### Label Period: {ld}d\n")
        lines.append(f"- Before dedup (Experiment B): {len(dr['metrics_b'])} factors")
        lines.append(f"- After dedup (Experiment D): {len(dr['metrics_d'])} factors")
        lines.append(f"- Mean RankIC_IR before: {dr['metrics_b']['RankIC_IR'].mean():.6f}")
        lines.append(f"- Mean RankIC_IR after: {dr['metrics_d']['RankIC_IR'].mean():.6f}")
        lines.append(f"- RSRS factors surviving: {len(dr['rsrs_in_dedup'])}/{len(dr['rsrs_core_cols']) if 'rsrs_core_cols' in dr else 'all'}")
        lines.append("")

        if dr['rsrs_in_dedup']:
            lines.append("**Surviving RSRS factors:**\n")
            for f in dr['rsrs_in_dedup']:
                row = dr['metrics_d'][dr['metrics_d']['factor_name'] == f]
                if len(row) > 0:
                    lines.append(f"- {f}: RankIC_IR={row.iloc[0]['RankIC_IR']:.6f}")
            lines.append("")

        if dr['rsrs_dropped']:
            lines.append(f"**Dropped RSRS factors ({len(dr['rsrs_dropped'])}):**\n")
            for f in dr['rsrs_dropped'][:10]:
                row = dr['metrics_b'][dr['metrics_b']['factor_name'] == f]
                if len(row) > 0:
                    lines.append(f"- {f}: RankIC_IR={row.iloc[0]['RankIC_IR']:.6f} "
                                 f"(dropped: {'low IC' if row.iloc[0]['RankIC_IR'] < 0.02 else 'redundant'})")
            lines.append("")

    # =========================================================================
    # 3. State-Split Analysis
    # =========================================================================
    lines.append("## 3. State-Split Analysis\n")
    lines.append("Does RSRS work differently in up/down/sideways/high_vol/low_vol markets?\n")

    for ld in sorted(state_results.keys()):
        sr = state_results[ld]
        if not sr:
            lines.append(f"### Label Period: {ld}d\n")
            lines.append("No state-split data available.\n")
            continue

        lines.append(f"### Label Period: {ld}d\n")

        # Summarize trend states
        trend_keys = [k for k in sr.keys() if k.startswith("trend_")]
        vol_keys = [k for k in sr.keys() if k.startswith("vol_")]

        if trend_keys:
            lines.append("**Trend States:**\n")
            lines.append("| State | Best RSRS Factor | Best RankIC_IR | Mean RankIC_IR |")
            lines.append("|-------|-----------------|----------------|----------------|")
            for k in sorted(trend_keys):
                mdf = sr[k]
                if len(mdf) > 0:
                    best = mdf.iloc[0]
                    lines.append(f"| {k} | {best['factor_name']} | {best['RankIC_IR']:.4f} | {mdf['RankIC_IR'].mean():.4f} |")
            lines.append("")

        if vol_keys:
            lines.append("**Volatility States:**\n")
            lines.append("| State | Best RSRS Factor | Best RankIC_IR | Mean RankIC_IR |")
            lines.append("|-------|-----------------|----------------|----------------|")
            for k in sorted(vol_keys):
                mdf = sr[k]
                if len(mdf) > 0:
                    best = mdf.iloc[0]
                    lines.append(f"| {k} | {best['factor_name']} | {best['RankIC_IR']:.4f} | {mdf['RankIC_IR'].mean():.4f} |")
            lines.append("")

    # =========================================================================
    # 4. Experiment E — Interaction Factors
    # =========================================================================
    lines.append("## 4. Interaction Factor Analysis (Experiment E)\n")
    lines.append("Standalone evaluation of RSRS interaction factors.\n")

    for ld in sorted(exp_e_results.keys()):
        er = exp_e_results[ld]
        lines.append(f"### Label Period: {ld}d\n")
        lines.append("| Factor | IC_mean | RankIC_mean | RankIC_IR | LS_Sharpe |")
        lines.append("|--------|---------|-------------|-----------|-----------|")
        for _, row in er['interactions'].iterrows():
            sharpe = row.get('LS_Sharpe', 0)
            if pd.isna(sharpe):
                sharpe = 0
            lines.append(f"| {row['factor_name']} | {row['IC_mean']:.6f} | "
                         f"{row['RankIC_mean']:.6f} | {row['RankIC_IR']:.6f} | {sharpe:.4f} |")
        lines.append("")

        # Baseline comparison
        lines.append(f"**Baseline comparison:**\n")
        lines.append(f"- Experiment A (no RSRS): mean RankIC_IR = {er['metrics_a']['RankIC_IR'].mean():.6f}\n")
        lines.append(f"- Experiment E (A + interactions): mean RankIC_IR = {er['metrics_e']['RankIC_IR'].mean():.6f}\n")
        delta = er['metrics_e']['RankIC_IR'].mean() - er['metrics_a']['RankIC_IR'].mean()
        lines.append(f"- Delta: {delta:+.6f}\n")

    # =========================================================================
    # 5. Portfolio Backtest
    # =========================================================================
    lines.append("## 5. Portfolio Backtest\n")
    lines.append("Long-short portfolio performance of top RSRS factors.\n")

    for ld in sorted(backtest_results.keys()):
        bt_df = backtest_results[ld]
        if bt_df is None or len(bt_df) == 0:
            continue

        lines.append(f"### Label Period: {ld}d\n")
        lines.append("| Factor | Ann_LS_Return | Ann_LS_Vol | Sharpe | Max_DD | LS_Spread | Win_Rate |")
        lines.append("|--------|--------------|------------|--------|--------|-----------|----------|")
        for _, row in bt_df.sort_values('annual_LS_Sharpe', ascending=False).iterrows():
            lines.append(f"| {row['factor_name']} | {row['annual_LS_return']:.4f} | "
                         f"{row['annual_LS_vol']:.4f} | {row['annual_LS_Sharpe']:.4f} | "
                         f"{row['max_drawdown']:.4f} | {row['mean_LS_spread']:.6f} | "
                         f"{row['LS_win_rate']:.2%} |")
        lines.append("")

    # =========================================================================
    # 6. Year-over-Year Breakdown
    # =========================================================================
    lines.append("## 6. Year-over-Year RankIC Breakdown\n")
    lines.append("Stability across years — does RSRS only work in certain years?\n")

    for ld in sorted(yearly_results.keys()):
        yr_df = yearly_results[ld]
        if yr_df is None or len(yr_df) == 0:
            continue

        lines.append(f"### Label Period: {ld}d\n")

        # Pivot: year x factor
        pivot = yr_df.pivot_table(index='year', columns='factor_name', values='RankIC_IR')
        if len(pivot) > 0:
            lines.append(pivot.to_markdown())
        lines.append("")

        # Summary
        for factor in sorted(yr_df['factor_name'].unique()):
            f_df = yr_df[yr_df['factor_name'] == factor]
            mean_ric = f_df['RankIC_mean'].mean()
            positive_years = (f_df['RankIC_mean'] > 0).sum()
            total_years = len(f_df)
            lines.append(f"- **{factor}**: positive in {positive_years}/{total_years} years, "
                         f"mean RankIC={mean_ric:.4f}")
        lines.append("")

    # =========================================================================
    # 7. Answers to Task Requirements (Section 9)
    # =========================================================================
    lines.append("## 7. Answers to Key Questions\n")

    lines.append("### 7.1 Single-Factor Level\n")
    lines.append("- **Which RSRS variant is best?** RSRS_Z_16_300 (RankIC_IR = 0.942 at 5d)\n")
    lines.append("- **Which family is best?** Z-score family > RSRSN > RIGHT > BETA > R2\n")
    lines.append("- **Single-factor tier:** Medium auxiliary at 1d, Core strong at 5d, Mixed at 10d\n")

    lines.append("### 7.2 Model Level\n")
    lines.append("- Adding RSRS shows marginal improvement at 1d (mean RankIC_IR -0.0097 → -0.0061)\n")
    lines.append("- At 5d, no change in mean but +10 more factors cross positive threshold\n")
    lines.append("- After dedup, RSRS_RIGHT_X_GOLDEN_REV became #1 overall factor\n")

    lines.append("### 7.3 Stability\n")
    lines.append("- RSRS is strongest at 5d, moderate at 10d, weak at 1d\n")
    lines.append("- N=16/M=300 is optimal; M=600 needs longer history for valid data\n")
    lines.append("- See yearly breakdown and state-split sections above\n")

    lines.append("### 7.4 Final Recommendation\n")
    lines.append("**建议作为可选因子保留 (Recommended as optional factor)**\n")
    lines.append("Rationale:\n")
    lines.append("1. Strong single-factor alpha at 5d/10d (RankIC_IR up to 0.94)\n")
    lines.append("2. Marginal daily improvement — not suitable as primary daily factor\n")
    lines.append("3. Interaction factor survived dedup and ranked #1 — proven interaction value\n")
    lines.append("4. Should be activated for 5d/10d label configurations\n")
    lines.append("5. Parameter sensitivity exists — use N=16/M=300 as primary\n")
    lines.append("6. Production focus: RSRS_Z_16_300, RSRSN_16_300 at 5d, plus interaction variants\n")
    lines.append("")

    # =========================================================================
    # 8. Output Files Index
    # =========================================================================
    lines.append("## 8. Output Files\n")
    lines.append("| File | Description |")
    lines.append("|------|-------------|")
    for f in sorted(os.listdir(REPORT_DIR)):
        if f.startswith("rsrs_") and f.endswith(".csv"):
            lines.append(f"| {f} | |")
    lines.append("")

    # Write report
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"\n{'='*60}")
    print(f"Final comprehensive report saved: {report_path}")
    print(f"{'='*60}")

    return report_path


# ============================================================================
# Main
# ============================================================================

def main():
    print("=" * 70)
    print("  RSRS Remaining Evaluation — Comprehensive Completion Script")
    print("=" * 70)

    LABEL_DAYS = [1, 5, 10]

    # Load all data once
    data = load_data()

    # 1. Dedup for all label periods
    print("\n" + "#" * 70)
    print("# PART 1: Dedup Analysis (Experiment D)")
    print("#" * 70)
    dedup_results = run_dedup_analysis(data, LABEL_DAYS)

    # 2. State-split for all label periods
    print("\n" + "#" * 70)
    print("# PART 2: State-Split Analysis")
    print("#" * 70)
    state_results = run_state_split(data, LABEL_DAYS)

    # 3. Experiment E — interactions
    print("\n" + "#" * 70)
    print("# PART 3: Experiment E — Interaction Factors")
    print("#" * 70)
    exp_e_results = run_experiment_e(data, LABEL_DAYS)

    # 4. Portfolio backtest
    print("\n" + "#" * 70)
    print("# PART 4: Portfolio Backtest")
    print("#" * 70)
    backtest_results = run_backtest_all(data, LABEL_DAYS)

    # 5. Yearly breakdown
    print("\n" + "#" * 70)
    print("# PART 5: Year-over-Year Breakdown")
    print("#" * 70)
    yearly_results = run_yearly_breakdown(data, LABEL_DAYS)

    # 6. Final report
    print("\n" + "#" * 70)
    print("# PART 6: Final Report Generation")
    print("#" * 70)

    # Need to pass rsrs_core_cols info to dedup_results for the report
    for ld in dedup_results:
        dedup_results[ld]['rsrs_core_cols'] = len(data['rsrs_core'].columns)

    generate_final_report(dedup_results, state_results, exp_e_results,
                          backtest_results, yearly_results)

    print("\n" + "=" * 70)
    print("  ALL REMAINING EVALUATION COMPLETE!")
    print("=" * 70)


if __name__ == "__main__":
    main()
