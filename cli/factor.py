"""
Unified CLI for factor operations: eval, select, dedup, list

Usage:
    python -m cli factor eval                          # evaluate all factors
    python -m cli factor eval --market csi300 --label-days 5
    python -m cli factor select                        # screen factors from latest eval
    python -m cli factor dedup                         # dedup factors from latest eval
    python -m cli factor list                          # list all saved factor runs
    python -m cli factor mine                          # full pipeline: eval + select + dedup
"""

import argparse
import sys
from pathlib import Path
import pandas as pd

# Ensure project root on sys.path
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))


def _cmd_eval(args):
    """Evaluate all factors and save to factor_store."""
    from trading_system.common import setup_logger, log_section, log_step, log_result, log_table
    from trading_system.factor_store import save_factor_run
    from trading_system.factors.evaluator import FactorEvaluator

    logger = setup_logger("factor_eval")
    log_section(logger, f"Factor Evaluation  market={args.market}  label_days={args.label_days}")

    # Load data
    from trading_system.qlib_setup import init_qlib, create_alpha158_dataset

    init_qlib()
    log_step(logger, "Loading Alpha158 dataset")

    dataset = create_alpha158_dataset(
        args.train_start, args.train_end,
        fit_start_time=args.train_start,
        fit_end_time=args.train_end,
        market=args.market,
        segments={"all": (args.train_start, args.train_end)},
    )
    df_all = dataset.prepare("all", col_set=["feature", "label"])
    feature_df = df_all["feature"]
    label_series = df_all["label"].iloc[:, 0]

    n_days = len(feature_df.index.get_level_values(0).unique())
    log_result(logger, "Factors", len(feature_df.columns))
    log_result(logger, "Samples", len(feature_df))
    log_result(logger, "Trading days", n_days)

    # Evaluate
    log_step(logger, "Computing IC/RankIC/LS metrics")
    evaluator = FactorEvaluator(feature_df, label_series)
    metrics_df = evaluator.evaluate()

    # Top 10
    log_step(logger, "Top 10 factors by RankIC_IR")
    top10 = metrics_df.head(10)
    rows = []
    for i, (_, r) in enumerate(top10.iterrows(), 1):
        rows.append([
            str(i), r["factor_name"],
            f"{r['RankIC_IR']:.4f}", f"{r['RankIC_mean']:.4f}",
            f"{r['IC_mean']:.4f}", f"{r['LS_Sharpe']:.4f}",
        ])
    log_table(logger, ["#", "Factor", "RankIC_IR", "RankIC_mean", "IC_mean", "LS_Sharpe"], rows)

    # Summary
    pos_ic = int((metrics_df["IC_mean"] > 0).sum())
    high_ir = int((metrics_df["RankIC_IR"] >= 0.1).sum())
    log_step(logger, "Summary")
    log_result(logger, "Positive IC", f"{pos_ic}/{len(metrics_df)} ({pos_ic/max(len(metrics_df),1):.1%})")
    log_result(logger, "RankIC_IR >= 0.1", f"{high_ir}")
    log_result(logger, "Mean RankIC", f"{metrics_df['RankIC_mean'].mean():.6f}")

    # Save to factor_store
    metadata = {
        "market": args.market,
        "label_days": args.label_days,
        "train_start": args.train_start,
        "train_end": args.train_end,
        "n_factors": len(metrics_df.columns),
        "n_samples": len(metrics_df),
        "n_days": n_days,
    }
    run_dir = save_factor_run(metrics_df, metadata=metadata,
                               factor_list=metrics_df["factor_name"].tolist())
    log_result(logger, "Saved to", str(run_dir))

    # Also save CSV report
    from trading_system.common import REPORT_DIR, ensure_standard_dirs
    from datetime import datetime as _dt
    ensure_standard_dirs()
    ts = _dt.now().strftime("%Y%m%d_%H%M%S")
    csv_path = REPORT_DIR / f"factor_eval_{ts}.csv"
    metrics_df.to_csv(csv_path, index=False, float_format="%.6f")
    log_result(logger, "CSV report", str(csv_path))

    return metrics_df


def _cmd_select(args):
    """Screen factors from latest eval and save results."""
    from trading_system.common import setup_logger, log_section, log_step, log_result, log_table
    from trading_system.factor_store import load_latest, save_factor_run
    from trading_system.factors.selector import FactorSelector, print_selection_summary
    from trading_system.factors.flipper import FactorFlipper

    logger = setup_logger("factor_select")
    log_section(logger, "Factor Selection")

    # Load latest
    log_step(logger, "Loading latest factor evaluation")
    data = load_latest()
    metrics_df = data["metrics"]
    log_result(logger, "Loaded run", data["run_dir"])
    log_result(logger, "Total factors", len(metrics_df))

    # Selection
    log_step(logger, "Applying screening rules")
    selector = FactorSelector(metrics_df)
    selection = selector.select()
    print_selection_summary(selection)

    # Flip candidates
    log_step(logger, "Checking for flip candidates")
    flipper = FactorFlipper(metrics_df)
    flip_candidates = flipper.get_flip_candidates(threshold=-0.05)
    log_result(logger, "Flip candidates", len(flip_candidates))
    if flip_candidates:
        for name in flip_candidates[:5]:
            row = metrics_df[metrics_df["factor_name"] == name].iloc[0]
            log_result(logger, f"  {name}", f"RankIC_IR={row['RankIC_IR']:.4f}")

    # Create flipped metrics
    if args.flip:
        log_step(logger, "Creating flipped factor metrics")
        flipped_df = flipper.create_flipped_metrics(threshold=-0.05)
        # Merge: keep selected original + flipped
        combined = pd.concat([
            selection.selected[["factor_name"] + [c for c in metrics_df.columns
                                                   if c != "selection"]],
            flipped_df[flipped_df["factor_name"].str.endswith("_flipped")]
        ], ignore_index=True)
        combined = combined.sort_values("RankIC_IR", ascending=False).reset_index(drop=True)
    else:
        combined = selection.selected

    # Save to factor_store
    metadata = {
        "action": "select",
        "source_run": data["run_dir"],
        "flipped": args.flip,
    }
    merged_meta = {**data["metadata"], **metadata}
    run_dir = save_factor_run(
        metrics_df,
        selected_df=combined,
        dropped_df=selection.dropped,
        metadata=merged_meta,
        factor_list=combined["factor_name"].tolist(),
    )
    log_result(logger, "Saved to", str(run_dir))
    log_result(logger, "Selected factors", len(combined))

    return combined


def _cmd_dedup(args):
    """Deduplicate factors from latest eval."""
    from trading_system.common import setup_logger, log_section, log_step, log_result, log_table
    from trading_system.factor_store import load_latest, save_factor_run
    from trading_system.factors.dedup import FactorDedup

    logger = setup_logger("factor_dedup")
    log_section(logger, f"Factor Dedup  threshold={args.threshold}")

    # Load data
    data = load_latest()
    metrics_df = data["metrics"]
    log_step(logger, "Loading latest factor evaluation")
    log_result(logger, "Loaded run", data["run_dir"])
    log_result(logger, "Total factors", len(metrics_df))

    # Need feature_df for correlation computation
    from trading_system.qlib_setup import init_qlib, create_alpha158_dataset
    init_qlib()

    log_step(logger, "Loading Alpha158 dataset for correlation matrix")
    dataset = create_alpha158_dataset(
        args.train_start, args.train_end,
        fit_start_time=args.train_start,
        fit_end_time=args.train_end,
        market=args.market,
        segments={"all": (args.train_start, args.train_end)},
    )
    df_all = dataset.prepare("all", col_set=["feature"])
    feature_df = df_all["feature"]

    # Dedup
    log_step(logger, "Computing correlation-based deduplication")
    dedup = FactorDedup(feature_df, metrics_df)
    whitelist = metrics_df.head(20)["factor_name"].tolist()
    result = dedup.deduplicate(threshold=float(args.threshold), whitelist=whitelist)

    log_result(logger, "Kept", f"{len(result['kept_factors'])}/{len(metrics_df)}")
    log_result(logger, "Dropped", len(result["dropped_factors"]))

    # Top correlations
    if len(result["correlation_clusters"]) > 0:
        log_step(logger, "Top correlation clusters")
        rows = []
        for _, r in result["correlation_clusters"].head(10).iterrows():
            rows.append([r["survivor"], r["dropped"], f"{r['correlation']:.3f}",
                         f"{r['survivor_ric_ir']:.4f}", f"{r['dropped_ric_ir']:.4f}"])
        log_table(logger, ["Survivor", "Dropped", "Corr", "Survivor_IR", "Dropped_IR"], rows)

        # Save correlation clusters
        from trading_system.common import REPORT_DIR, ensure_standard_dirs
        from datetime import datetime as _dt
        ensure_standard_dirs()
        ts = _dt.now().strftime("%Y%m%d_%H%M%S")
        result["correlation_clusters"].to_csv(REPORT_DIR / f"correlation_clusters_{ts}.csv", index=False)

    # Save to factor_store
    kept_metrics = metrics_df[metrics_df["factor_name"].isin(result["kept_factors"])].reset_index(drop=True)
    metadata = {
        "action": "dedup",
        "source_run": data["run_dir"],
        "threshold": args.threshold,
        "kept": len(result["kept_factors"]),
        "dropped": len(result["dropped_factors"]),
    }
    merged_meta = {**data["metadata"], **metadata}
    run_dir = save_factor_run(
        metrics_df,
        selected_df=kept_metrics,
        metadata=merged_meta,
        factor_list=result["kept_factors"],
    )
    log_result(logger, "Saved to", str(run_dir))

    return kept_metrics


def _cmd_list(args):
    """List all factor evaluation runs in factor_store."""
    from trading_system.common import setup_logger, log_section, log_step, log_result, log_table
    from trading_system.factor_store import list_runs

    logger = setup_logger("factor_list")
    log_section(logger, "Factor Evaluation Runs")

    runs = list_runs()
    if not runs:
        log_result(logger, "Status", "No runs found. Run 'python -m cli factor eval' first.")
        return

    rows = []
    for r in runs:
        flag = "*" if r["is_latest"] else " "
        rows.append([
            f"{r['name']:25s}", r["market"],
            f"{r['n_factors']}", r["created_at"][:19], flag,
        ])
    log_table(logger, ["Run", "Market", "Factors", "Created", ""], rows)


def _cmd_mine(args):
    """Full pipeline: eval + select + dedup + save all outputs."""
    from trading_system.common import setup_logger, log_section, log_step, log_result
    from trading_system.factor_store import save_factor_run
    from trading_system.factors.evaluator import FactorEvaluator
    from trading_system.factors.selector import FactorSelector, print_selection_summary
    from trading_system.factors.flipper import FactorFlipper
    from trading_system.factors.dedup import FactorDedup

    logger = setup_logger("factor_mine")
    log_section(logger, f"Full Factor Mining Pipeline  market={args.market}")

    # ===== STEP 1: Load data =====
    from trading_system.qlib_setup import init_qlib, create_alpha158_dataset
    init_qlib()

    log_step(logger, "Step 1: Loading Alpha158 dataset")
    dataset = create_alpha158_dataset(
        args.train_start, args.train_end,
        fit_start_time=args.train_start,
        fit_end_time=args.train_end,
        market=args.market,
        segments={"all": (args.train_start, args.train_end)},
    )
    df_all = dataset.prepare("all", col_set=["feature", "label"])
    feature_df = df_all["feature"]
    label_series = df_all["label"].iloc[:, 0]
    n_days = len(feature_df.index.get_level_values(0).unique())
    log_result(logger, "Factors", len(feature_df.columns))
    log_result(logger, "Days", n_days)

    # ===== STEP 2: Evaluate =====
    log_step(logger, "Step 2: Evaluating all factors")
    evaluator = FactorEvaluator(feature_df, label_series)
    metrics_df = evaluator.evaluate()

    pos_ic = int((metrics_df["IC_mean"] > 0).sum())
    log_result(logger, "Evaluated", len(metrics_df))
    log_result(logger, "Positive IC", f"{pos_ic}/{len(metrics_df)}")
    log_result(logger, "Best", f"{metrics_df.iloc[0]['factor_name']} (RankIC_IR={metrics_df.iloc[0]['RankIC_IR']:.4f})")

    # Save eval-only run
    eval_meta = {"market": args.market, "label_days": args.label_days,
                  "train_start": args.train_start, "train_end": args.train_end}
    save_factor_run(metrics_df, metadata=eval_meta,
                     factor_list=metrics_df["factor_name"].tolist())

    # ===== STEP 3: Selection =====
    log_step(logger, "Step 3: Screening factors")
    selector = FactorSelector(metrics_df)
    selection = selector.select()
    print_selection_summary(selection)

    # ===== STEP 4: Flip =====
    log_step(logger, "Step 4: Checking for flip candidates")
    flipper = FactorFlipper(metrics_df)
    flip_candidates = flipper.get_flip_candidates(threshold=-0.05)
    log_result(logger, "Flip candidates", len(flip_candidates))

    if args.flip and flip_candidates:
        flipped_df = flipper.create_flipped_metrics(threshold=-0.05)
        flipped_only = flipped_df[flipped_df["factor_name"].str.endswith("_flipped")]

        # Merge selected originals + flipped
        all_selected = pd.concat([
            selection.selected,
            flipped_only
        ], ignore_index=True)
        all_selected = all_selected.sort_values("RankIC_IR", ascending=False).reset_index(drop=True)
        log_result(logger, "After flip", len(all_selected))
    else:
        all_selected = selection.selected

    # ===== STEP 5: Dedup =====
    log_step(logger, "Step 5: Deduplication")
    dedup = FactorDedup(feature_df, all_selected)
    whitelist = all_selected.head(20)["factor_name"].tolist()
    dedup_result = dedup.deduplicate(threshold=0.85, whitelist=whitelist)
    kept = dedup_result["kept_factors"]
    final_selected = all_selected[all_selected["factor_name"].isin(kept)].reset_index(drop=True)
    log_result(logger, "Core factors", f"{len(final_selected)}")

    # ===== STEP 6: Save all outputs =====
    from trading_system.common import REPORT_DIR, ensure_standard_dirs
    from datetime import datetime as _dt
    ensure_standard_dirs()

    final_meta = {
        "market": args.market,
        "label_days": args.label_days,
        "train_start": args.train_start,
        "train_end": args.train_end,
        "action": "mine_full",
        "n_original": len(metrics_df),
        "n_final": len(final_selected),
    }
    run_dir = save_factor_run(
        metrics_df,
        selected_df=final_selected,
        dropped_df=selection.dropped,
        metadata=final_meta,
        factor_list=final_selected["factor_name"].tolist(),
    )

    # CSV report
    ts = _dt.now().strftime("%Y%m%d_%H%M%S")
    final_csv = REPORT_DIR / f"factor_mine_{ts}.csv"
    final_selected.to_csv(final_csv, index=False, float_format="%.6f")

    log_section(logger, "Final Result", char="=")
    log_result(logger, "Original factors", len(metrics_df))
    log_result(logger, "Selected (after screening)", len(all_selected))
    log_result(logger, "Final (after dedup)", len(final_selected))
    log_result(logger, "Saved to", str(run_dir))
    log_result(logger, "CSV", str(final_csv))

    # Print final factor list
    log_step(logger, "Final factor list")
    for i, (_, r) in enumerate(final_selected.iterrows(), 1):
        logger.info(f"  {i:3d}. {r['factor_name']:20s}  RankIC_IR={r['RankIC_IR']:.4f}  "
                     f"RankIC={r['RankIC_mean']:.4f}  IC={r['IC_mean']:.4f}")

    return final_selected


def main():
    from trading_system.legacy import print_legacy_notice

    print_legacy_notice()
    parser = argparse.ArgumentParser(description="Factor operations: eval, select, dedup, mine")
    sub = parser.add_subparsers(dest="command", required=True)

    # --- eval ---
    p_eval = sub.add_parser("eval", help="Evaluate all factors")
    p_eval.add_argument("--market", default="csi300")
    p_eval.add_argument("--train-start", default="2016-06-01")
    p_eval.add_argument("--train-end", default="2023-12-29")
    p_eval.add_argument("--label-days", type=int, default=1)
    p_eval.set_defaults(func=_cmd_eval)

    # --- select ---
    p_sel = sub.add_parser("select", help="Screen factors from latest eval")
    p_sel.add_argument("--flip", action="store_true", help="Also create flipped versions of negative factors")
    p_sel.set_defaults(func=_cmd_select)

    # --- dedup ---
    p_dedup = sub.add_parser("dedup", help="Deduplicate factors from latest eval")
    p_dedup.add_argument("--threshold", type=float, default=0.85, help="Correlation threshold")
    p_dedup.add_argument("--market", default="csi300")
    p_dedup.add_argument("--train-start", default="2016-06-01")
    p_dedup.add_argument("--train-end", default="2023-12-29")
    p_dedup.set_defaults(func=_cmd_dedup)

    # --- list ---
    p_list = sub.add_parser("list", help="List all factor evaluation runs")
    p_list.set_defaults(func=_cmd_list)

    # --- mine ---
    p_mine = sub.add_parser("mine", help="Full pipeline: eval -> select -> flip -> dedup")
    p_mine.add_argument("--market", default="csi300")
    p_mine.add_argument("--train-start", default="2016-06-01")
    p_mine.add_argument("--train-end", default="2023-12-29")
    p_mine.add_argument("--label-days", type=int, default=1)
    p_mine.add_argument("--flip", action="store_true", help="Create flipped factor versions")
    p_mine.set_defaults(func=_cmd_mine)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
