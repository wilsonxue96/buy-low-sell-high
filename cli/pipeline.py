"""
Pipeline CLI: end-to-end factor mining + model training

Usage:
    python -m cli pipeline full                          # eval factors -> select -> train
    python -m cli pipeline full --label 5                # 5-day return
    python -m clipipeline full --factors latest           # use cached factor results

Also supports standalone training with cached factors:
    python -m cli pipeline train                         # train with latest factor set
    python -m cli pipeline train --factors custom        # custom factor list
    python -m cli pipeline show                          # show cached factor/model status
"""

import argparse
import sys
import os
import json
import time
from pathlib import Path
from datetime import datetime

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from trading_system.common import (
    setup_logger, log_section, log_step, log_result, log_table,
    ensure_standard_dirs, LOG_DIR, REPORT_DIR, FACTOR_STORE, MODEL_STORE,
)
from cli.common import print_header
from trading_system.config import cross_sectional_config, EvalMetric
from trading_system.model_artifact import save_artifact
from trading_system.factor_store import list_runs as list_factor_runs, load_latest as load_factor_latest
from trading_system.model_store import list_runs as list_model_runs


_MODULE_INFO = {
    "LGBM":         {"type": "Tree",   "params": "lr=0.05, depth=8, leaves=210"},
    "XGB":          {"type": "Tree",   "params": "lr=0.05, depth=8, hist"},
    "CatBoost":     {"type": "Tree",   "params": "lr=0.05, depth=8, iters=200"},
    "HistGB":       {"type": "Tree",   "params": "lr=0.05, depth=8, iters=200"},
    "DoubleEnsemble":{"type": "Tree",  "params": "models=3, epochs=100"},
    "Linear":       {"type": "Linear", "params": "OLS"},
    "MLP":          {"type": "DL",     "params": "layers=(256,128), epochs=200"},
    "ALSTM":        {"type": "DL",     "params": "hidden=64, layers=2, epochs=200"},
    "LSTM":         {"type": "DL",     "params": "hidden=64, layers=2, epochs=200"},
    "GRU":          {"type": "DL",     "params": "hidden=64, layers=2, epochs=200"},
    "TabNet":       {"type": "DL",     "params": "vbs=128, epochs=100"},
}


def _log_factor_cache_status(logger):
    """Check and display factor cache status."""
    runs = list_factor_runs()
    if not runs:
        log_result(logger, "Factor store", "EMPTY")
        return None
    latest = runs[0]  # newest first
    log_result(logger, "Latest factor run", latest["name"])
    log_result(logger, "Factors", latest["n_factors"])
    log_result(logger, "Market", latest["market"])
    log_result(logger, "Created", latest["created_at"])
    return latest


def _cmd_show(args):
    """Show cached factor and model status."""
    logger = setup_logger("pipeline_show")
    log_section(logger, "Cached Resources Status")

    # Factor store
    log_step(logger, "Factor Store")
    factor_info = _log_factor_cache_status(logger)

    # Model store
    log_step(logger, "Model Store")
    runs = list_model_runs()
    if runs:
        r = runs[0]
        log_result(logger, "Latest model run", r["name"])
        log_result(logger, "Models", r["n_models"])
        log_result(logger, "Created", r["created_at"])
    else:
        log_result(logger, "Model store", "EMPTY")

    # Disk usage
    log_step(logger, "Disk Usage")
    for name, path in [("factor_store", FACTOR_STORE), ("model_store", MODEL_STORE),
                        ("log", LOG_DIR), ("reports", REPORT_DIR)]:
        if Path(path).exists():
            total = sum(f.stat().st_size for f in Path(path).rglob("*") if f.is_file())
            size_kb = total / 1024
            log_result(logger, name, f"{size_kb:.0f} KB")


def _cmd_train(args):
    """Train using cached factor set."""
    import pandas as pd
    logger = setup_logger("pipeline_train")
    log_section(logger, f"Model Training  label={args.label}  gpu={args.gpu}")

    # Check factor cache
    log_step(logger, "Checking factor cache")
    factor_info = _log_factor_cache_status(logger)

    if factor_info is None:
        log_result(logger, "Warning", "No factor cache found. Consider running 'python -m cli factor eval' first.")
        log_result(logger, "Action", "Falling back to full Alpha158 training (all 158 factors)")

    # Check if there's a 'selected' run with filtered factors
    best_run = None
    for r in list_factor_runs():
        meta_path = Path(r["dir"]) / "metadata.json"
        if meta_path.exists():
            meta = json.loads(meta_path.read_text())
            if meta.get("action") in ("mine_full", "select", "dedup"):
                best_run = r
                break

    if best_run:
        log_result(logger, "Using factor set", best_run["name"])
        log_result(logger, "Factor count", best_run.get("n_factors", "?"))
    else:
        log_result(logger, "Using", "Full Alpha158 (158 factors)")

    # Build config with new options
    task_config = cross_sectional_config(
        label_days=args.label,
        use_gpu=args.gpu,
        eval_metric=EvalMetric(args.eval),
        output_path=args.output,
        # NEW options
        factor_source=args.factor_source,
        selected_factors=args.factors,
        preprocess=args.preprocess,
        winsorize=not args.no_winsorize,
        zscore=not args.no_zscore,
        neutralize_market_cap=not args.no_neutralize_size,
        neutralize_industry=not args.no_neutralize_industry,
        objective=args.objective,
        rank_bins=args.rank_bins,
    )

    # Save factor source info
    factor_source = best_run["name"] if best_run else "alpha158_full"
    if args.objective != "regression":
        factor_source = f"{factor_source}_{args.objective}"
    if args.preprocess:
        factor_source = f"{factor_source}_preproc"

    # Run training
    from trading_system.pipeline import train as run_train

    log_step(logger, "Starting training")
    log_result(logger, "Objective", args.objective)
    log_result(logger, "Preprocess", args.preprocess)
    artifact = run_train(task_config)

    # Save to model_store
    log_step(logger, "Saving model run metadata")

    # Read results from pipeline
    from trading_system import pipeline as _pipeline_mod
    _model_details = getattr(_pipeline_mod, '_last_run_results', {})

    rows = []
    for name, detail in _model_details.items():
        info = _MODULE_INFO.get(name, {"type": "Unknown", "params": ""})
        rows.append({
            "model": name,
            "type": info["type"],
            "params": info["params"],
            "score": detail.get("score"),
            "ic": detail.get("ic"),
            "ic_ir": detail.get("ic_ir"),
            "rank_ic": detail.get("rank_ic"),
            "rank_ic_ir": detail.get("rank_ic_ir"),
            "time_s": detail.get("time"),
            "status": detail.get("status", "OK"),
        })

    if rows:
        from trading_system.model_store import save_model_run
        from trading_system.common import REPORT_DIR, ensure_standard_dirs
        ensure_standard_dirs()

        results_df = pd.DataFrame(rows)
        metadata = {
            "market": "csi300",
            "label_days": args.label,
            "eval_metric": args.eval,
            "use_gpu": args.gpu,
            "factor_source": factor_source,
        }
        store_run = save_model_run(
            results_df,
            metadata=metadata,
            best_model_path=str(artifact.output_path) if hasattr(artifact, 'output_path') else None,
            factor_source=factor_source,
        )
        log_result(logger, "Saved to", str(store_run))

    # Summary table
    log_section(logger, "Training Results")
    if rows:
        sorted_rows = sorted(rows, key=lambda x: x.get("score") or -999, reverse=True)
        table_rows = []
        for r in sorted_rows:
            score_str = f"{r['score']:.4f}" if r["score"] is not None else "N/A"
            table_rows.append([
                r["model"], r["type"], score_str,
                f"{r['rank_ic']:.4f}" if r["rank_ic"] is not None else "N/A",
                f"{r['rank_ic_ir']:.4f}" if r["rank_ic_ir"] is not None else "N/A",
                f"{r['time_s']:.1f}s" if r["time_s"] is not None else "N/A",
            ])
        log_table(logger, ["Model", "Type", "Score", "RankIC", "RankIC_IR", "Time"], table_rows)

        best = sorted_rows[0]
        log_section(logger, f"Best: {best['model']} (score={best['score']:.4f})", char="-")

    return 0


def _cmd_full(args):
    """End-to-end: factor mine + screen + dedup + train."""
    import pandas as pd

    logger = setup_logger("pipeline_full")
    log_section(logger, f"Full Pipeline  label={args.label}  gpu={args.gpu}")

    # ===== PHASE 1: Factor Evaluation =====
    log_section(logger, "PHASE 1: Factor Evaluation", char="=")
    from trading_system.qlib_setup import init_qlib, create_alpha158_dataset
    from trading_system.factors.evaluator import FactorEvaluator
    from trading_system.factor_store import save_factor_run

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
    log_result(logger, "Days", n_days)

    log_step(logger, "Evaluating factors")
    evaluator = FactorEvaluator(feature_df, label_series)
    metrics_df = evaluator.evaluate()

    pos_ic = int((metrics_df["IC_mean"] > 0).sum())
    log_result(logger, "Evaluated", len(metrics_df))
    log_result(logger, "Positive IC", f"{pos_ic}/{len(metrics_df)}")
    log_result(logger, "Best", f"{metrics_df.iloc[0]['factor_name']} (RankIC_IR={metrics_df.iloc[0]['RankIC_IR']:.4f})")

    # ===== PHASE 2: Selection + Dedup =====
    log_section(logger, "PHASE 2: Factor Selection & Dedup", char="=")
    from trading_system.factors.selector import FactorSelector, print_selection_summary
    from trading_system.factors.flipper import FactorFlipper
    from trading_system.factors.dedup import FactorDedup

    log_step(logger, "Screening")
    selector = FactorSelector(metrics_df)
    selection = selector.select()
    print_selection_summary(selection)

    log_step(logger, "Flip candidates")
    flipper = FactorFlipper(metrics_df)
    flip_candidates = flipper.get_flip_candidates(threshold=-0.05)
    log_result(logger, "Flip candidates", len(flip_candidates))

    if args.flip and flip_candidates:
        flipped_df = flipper.create_flipped_metrics(threshold=-0.05)
        flipped_only = flipped_df[flipped_df["factor_name"].str.endswith("_flipped")]
        all_selected = pd.concat([selection.selected, flipped_only], ignore_index=True)
        all_selected = all_selected.sort_values("RankIC_IR", ascending=False).reset_index(drop=True)
    else:
        all_selected = selection.selected

    log_step(logger, "Deduplication")
    
    # Use appropriate dedup mode
    if args.dedup_mode == "corr_incremental":
        from trading_system.factors.dedup import IncrementalDedup
        dedup = IncrementalDedup(feature_df, all_selected)
        dedup_result = dedup.deduplicate(
            corr_threshold=args.dedup_threshold,
            incremental_threshold=0.01,
            max_factors=100,
        )
        log_result(logger, "Dedup mode", "corr_incremental (two-stage)")
    else:
        dedup = FactorDedup(feature_df, all_selected)
        dedup_result = dedup.deduplicate(threshold=args.dedup_threshold, whitelist=all_selected.head(20)["factor_name"].tolist())
        log_result(logger, "Dedup mode", "correlation only")
    
    final_factors = all_selected[all_selected["factor_name"].isin(dedup_result["kept_factors"])].reset_index(drop=True)
    log_result(logger, "Final factors", f"{len(final_factors)}")

    # Save factor results
    factor_meta = {
        "market": args.market, "label_days": 1,
        "train_start": args.train_start, "train_end": args.train_end,
        "action": "mine_full", "n_final": len(final_factors),
        "dedup_mode": args.dedup_mode,
    }
    factor_dir = save_factor_run(
        metrics_df, selected_df=final_factors, dropped_df=selection.dropped,
        metadata=factor_meta, factor_list=final_factors["factor_name"].tolist(),
    )
    log_result(logger, "Factor store", str(factor_dir))

    # ===== PHASE 3: Model Training =====
    log_section(logger, "PHASE 3: Model Training", char="=")

    # Build config with selected factors and new options
    task_config = cross_sectional_config(
        label_days=args.label,
        use_gpu=args.gpu,
        eval_metric=EvalMetric(args.eval),
        output_path=args.output,
        # NEW: Use selected factors
        factor_source="custom",
        selected_factors=final_factors["factor_name"].tolist(),
        # Preprocessing options
        preprocess=args.preprocess,
        winsorize=not args.no_winsorize,
        zscore=not args.no_zscore,
        neutralize_market_cap=not args.no_neutralize_size,
        neutralize_industry=not args.no_neutralize_industry,
        # Ranking objective
        objective=args.objective,
        rank_bins=args.rank_bins,
    )

    from trading_system.pipeline import train as run_train
    
    log_step(logger, "Starting training with selected features")
    log_result(logger, "Features used", len(final_factors))
    log_result(logger, "Objective", args.objective)
    log_result(logger, "Preprocess", args.preprocess)
    artifact = run_train(task_config)

    # Save model results
    log_step(logger, "Saving model run")
    from trading_system import pipeline as _pipeline_mod
    _model_details = getattr(_pipeline_mod, '_last_run_results', {})

    rows = []
    for name, detail in _model_details.items():
        info = _MODULE_INFO.get(name, {"type": "Unknown", "params": ""})
        rows.append({
            "model": name, "type": info["type"], "params": info["params"],
            "score": detail.get("score"), "ic": detail.get("ic"),
            "ic_ir": detail.get("ic_ir"), "rank_ic": detail.get("rank_ic"),
            "rank_ic_ir": detail.get("rank_ic_ir"), "time_s": detail.get("time"),
            "status": detail.get("status", "OK"),
        })

    if rows:
        from trading_system.model_store import save_model_run
        ensure_standard_dirs()
        results_df = pd.DataFrame(rows)
        metadata = {
            "market": args.market, "label_days": args.label,
            "eval_metric": args.eval, "use_gpu": args.gpu,
            "factor_source": f"mine_full ({len(final_factors)})",
        }
        store_run = save_model_run(
            results_df, metadata=metadata,
            best_model_path=str(artifact.output_path) if hasattr(artifact, 'output_path') else None,
            factor_source=f"mine_full ({len(final_factors)} factors)",
        )
        log_result(logger, "Model store", str(store_run))

    # Summary
    log_section(logger, "Pipeline Complete", char="=")
    if rows:
        sorted_rows = sorted(rows, key=lambda x: x.get("score") or -999, reverse=True)
        table_rows = []
        for r in sorted_rows:
            score_str = f"{r['score']:.4f}" if r["score"] is not None else "N/A"
            table_rows.append([
                r["model"], r["type"], score_str,
                f"{r['rank_ic']:.4f}" if r["rank_ic"] is not None else "N/A",
                f"{r['time_s']:.1f}s" if r["time_s"] is not None else "N/A",
            ])
        log_table(logger, ["Best Model", "Type", "Score", "RankIC", "Time"], table_rows)
        best = sorted_rows[0]
        log_result(logger, "Best model", best["model"])
        log_result(logger, "Best Score", f"{best['score']:.4f}")
        log_result(logger, "RankIC", f"{best['rank_ic']:.4f}")

    log_result(logger, "Factors saved", str(factor_dir))
    log_result(logger, "Model saved", str(store_run) if rows else "N/A")

    # Summary report
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    ensure_standard_dirs()
    summary = pd.DataFrame({
        "phase": ["1. Factor Eval", "2. Selection", "2. Dedup", "3. Training Best"],
        "input": [len(metrics_df), len(metrics_df), len(all_selected), "—"],
        "output": [len(metrics_df), len(all_selected), len(final_factors), artifact.model_name if artifact else "N/A"],
        "metric": [f"best={metrics_df.iloc[0]['RankIC_IR']:.4f}",
                   f"after_screen={len(all_selected)}",
                   f"after_dedup={len(final_factors)}",
                   f"score={sorted_rows[0]['score']:.4f}" if sorted_rows else "N/A"],
    })
    summary.to_csv(REPORT_DIR / f"pipeline_summary_{ts}.csv", index=False)
    log_result(logger, "Summary", str(REPORT_DIR / f"pipeline_summary_{ts}.csv"))

    return 0


def main():
    from trading_system.legacy import print_legacy_notice

    print_legacy_notice()
    parser = argparse.ArgumentParser(
        description="Pipeline: factor mining + training",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s full                   # Factor eval -> select -> dedup -> train all
  %(prog)s full --label 5         # 5-day return prediction pipeline
  %(prog)s full --flip            # Also create flipped factor versions
  %(prog)s full --objective lambdarank  # Use ranking objective
  %(prog)s full --preprocess       # Enable preprocessing
  %(prog)s train                  # Train with latest factor cache
  %(prog)s train --objective lambdarank --rank-bins 5
  %(prog)s show                   # Show cached factor/model status
        """,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # Shared training args
    train_shared = argparse.ArgumentParser(add_help=False)
    train_shared.add_argument("--gpu", action="store_true", help="Use GPU for deep learning")
    train_shared.add_argument("--label", type=int, default=1, dest="label",
                               help="Days ahead to predict (default: 1)")
    train_shared.add_argument("--eval", default="rank_ic_ir",
                               choices=["ic", "ic_ir", "rank_ic", "rank_ic_ir", "mse"])
    train_shared.add_argument(
        "--output", default="./artifact_store/legacy/model.pkl", help="Model output path"
    )
    
    # NEW: Factor source options
    train_shared.add_argument("--factor-source", default=None,
                              choices=["latest", "selected", "custom", None],
                              help="Source of features: latest from factor_store, selected, or custom")
    train_shared.add_argument("--factors", nargs="+", default=None,
                              help="Custom factor list (used with --factor-source custom)")
    
    # NEW: Preprocessing options
    train_shared.add_argument("--preprocess", action="store_true", default=False,
                              help="Enable factor preprocessing (winsorize, zscore, neutralization)")
    train_shared.add_argument("--no-winsorize", action="store_true", default=False,
                              help="Disable winsorization in preprocessing")
    train_shared.add_argument("--no-zscore", action="store_true", default=False,
                              help="Disable z-score normalization")
    train_shared.add_argument("--no-neutralize-size", action="store_true", default=False,
                              help="Disable market-cap neutralization")
    train_shared.add_argument("--no-neutralize-industry", action="store_true", default=False,
                              help="Disable industry neutralization")
    
    # NEW: Ranking objective options
    train_shared.add_argument("--objective", default="regression",
                              choices=["regression", "lambdarank", "rank_xendcg"],
                              help="LGBM objective: regression (default), lambdarank, or rank_xendcg")
    train_shared.add_argument("--rank-bins", type=int, default=5,
                              help="Number of bins for ranking labels (default: 5)")

    # --- full ---
    p_full = sub.add_parser("full", help="End-to-end: factor mine + train", parents=[train_shared])
    p_full.add_argument("--market", default="csi300")
    p_full.add_argument("--train-start", default="2016-06-01")
    p_full.add_argument("--train-end", default="2023-12-29")
    p_full.add_argument("--flip", action="store_true", help="Create flipped factor versions")
    p_full.add_argument("--dedup-mode", default="corr",
                        choices=["corr", "corr_incremental"],
                        help="Dedup mode: corr (correlation only) or corr_incremental (two-stage)")
    p_full.add_argument("--dedup-threshold", type=float, default=0.85,
                        help="Correlation threshold for dedup (default: 0.85)")
    p_full.add_argument("--with-interactions", action="store_true",
                        help="Include interaction factors")
    p_full.set_defaults(func=_cmd_full)

    # --- train ---
    p_train = sub.add_parser("train", help="Train with cached factor set", parents=[train_shared])
    p_train.set_defaults(func=_cmd_train)

    # --- show ---
    p_show = sub.add_parser("show", help="Show cached factor/model status")
    p_show.set_defaults(func=_cmd_show)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
