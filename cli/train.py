"""
Unified Training CLI

Usage:
    python -m cli.train cross-sectional [--gpu] [--eval ic] [--report]
    python -m cli.train compare [--gpu] [--report]
"""

import argparse
import sys
import os
import csv
from datetime import datetime

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from trading_system.config import cross_sectional_config, EvalMetric
from trading_system.pipeline import train
from cli.common import print_header
from trading_system.model_artifact import save_artifact


# Model type and key params lookup for reports
_MODEL_INFO = {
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
    "TCN":          {"type": "DL",     "params": "chans=128, kernel=5, layers=5"},
    "Transformer":  {"type": "DL",     "params": "d_model=64, heads=2, layers=2"},
    "Localformer":  {"type": "DL",     "params": "d_model=64, heads=2, layers=2"},
    "GATs":         {"type": "DL",     "params": "hidden=64, layers=2, epochs=200"},
    "AdaRNN":       {"type": "DL",     "params": "hidden=64, layers=2, epochs=200"},
    "ADD":          {"type": "DL",     "params": "hidden=64, layers=2, epochs=200"},
    "SFM":          {"type": "DL",     "params": "hidden=64, layers=2, epochs=200"},
    "TabNet":       {"type": "DL",     "params": "vbs=128, epochs=100"},
    "IGMTF":        {"type": "DL",     "params": "hidden=64, layers=2, epochs=200"},
    "Ensemble":     {"type": "Ensemble","params": "softmax weighted"},
}


def _save_report(artifact, report_dir: str):
    """Save model comparison results as CSV and Markdown.

    Reads _model_results from pipeline module's module-level storage.
    This is populated during training by the patched RunPipeline.
    """
    # Import the module-level results storage
    from trading_system import pipeline as _pipeline_mod

    _model_details = getattr(_pipeline_mod, '_last_run_results', {})
    if not _model_details:
        print("\n  Warning: No model details found, report not generated.")
        return

    os.makedirs(report_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    rows = []
    for name, detail in _model_details.items():
        info = _MODEL_INFO.get(name, {"type": "Unknown", "params": ""})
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

    if not rows:
        print("\n  Warning: No rows to report, report not generated.")
        return

    # CSV output
    csv_path = os.path.join(report_dir, f"model_scores_{timestamp}.csv")
    fieldnames = ["model", "type", "params", "score", "ic", "ic_ir",
                  "rank_ic", "rank_ic_ir", "time_s", "status"]
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    # Markdown output
    md_path = os.path.join(report_dir, f"model_scores_{timestamp}.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("# Model Comparison Report\n\n")
        f.write(f"**Generated**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"**Best model**: {artifact.model_name} (score={artifact.eval_score})\n")
        f.write(f"**Eval metric**: {artifact.eval_metric}\n\n")

        f.write("## All Models\n\n")
        f.write("| Model | Type | Score | IC | IC IR | RankIC | RankIC IR | Time |\n")
        f.write("|-------|------|-------|-----|-------|--------|-----------|------|\n")
        for r in sorted(rows, key=lambda x: x.get("score") or -999, reverse=True):
            score_str = f"{r['score']:.4f}" if r["score"] is not None else "N/A"
            ic_str = f"{r['ic']:.4f}" if r["ic"] is not None else "N/A"
            ic_ir_str = f"{r['ic_ir']:.4f}" if r["ic_ir"] is not None else "N/A"
            ric_str = f"{r['rank_ic']:.4f}" if r["rank_ic"] is not None else "N/A"
            ric_ir_str = f"{r['rank_ic_ir']:.4f}" if r["rank_ic_ir"] is not None else "N/A"
            time_str = f"{r['time_s']:.1f}s" if r["time_s"] is not None else "N/A"
            marker = " *" if r["model"] == artifact.model_name else ""
            f.write(f"| {r['model']}{marker} | {r['type']} | {score_str} | {ic_str} | "
                    f"{ic_ir_str} | {ric_str} | {ric_ir_str} | {time_str} |\n")

    print(f"\n  Report saved: {csv_path}")
    print(f"  Report saved: {md_path}")


def cmd_cross_sectional(args):
    print_header("Cross-Sectional Training")
    task = cross_sectional_config(
        label_days=args.label_days,
        use_gpu=args.gpu,
        eval_metric=EvalMetric(args.eval),
        output_path=args.output,
    )
    artifact = train(task)
    if getattr(args, 'report', False):
        _save_report(artifact, getattr(args, 'report_dir', './reports'))
    return 0


def cmd_compare(args):
    """Compare all models and optionally save report."""
    print_header("Model Comparison")
    task = cross_sectional_config(
        label_days=args.label_days,
        use_gpu=args.gpu,
        eval_metric=EvalMetric(args.eval),
        output_path=args.output,
    )
    artifact = train(task)
    if getattr(args, 'report', False):
        _save_report(artifact, getattr(args, 'report_dir', './reports'))
    return 0


def main():
    from trading_system.legacy import print_legacy_notice

    print_legacy_notice()
    parser = argparse.ArgumentParser(
        description="Unified model training",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s cross-sectional              # Train CSI300 model (next-day return)
  %(prog)s cross-sectional --label 5    # Train for 5-day return prediction
  %(prog)s cross-sectional --gpu        # GPU accelerated
  %(prog)s cross-sectional --report     # Generate CSV/Markdown report
  %(prog)s compare                      # Compare all models
  %(prog)s compare --report             # Compare with report output
        """,
    )
    sub = parser.add_subparsers(dest="command")

    # Shared report arguments
    report_shared = argparse.ArgumentParser(add_help=False)
    report_shared.add_argument("--report", action="store_true",
                               help="Generate CSV/Markdown report for all models")
    report_shared.add_argument("--report-dir", default="./reports",
                               help="Report output directory (default: ./reports)")

    p_cs = sub.add_parser("cross-sectional",
                          help="Cross-sectional training (CSI300)",
                          parents=[report_shared])
    p_cs.add_argument("--gpu", action="store_true")
    p_cs.add_argument("--label", type=int, default=1, dest="label_days",
                      help="Days ahead to predict (default: 1)")
    p_cs.add_argument("--eval", default="rank_ic_ir",
                      choices=["ic", "ic_ir", "rank_ic", "rank_ic_ir", "mse"],
                      help="Metric for model selection (default: rank_ic_ir)")
    p_cs.add_argument("--output", default="./artifact_store/legacy/model.pkl")
    p_cs.set_defaults(func=cmd_cross_sectional)

    p_cmp = sub.add_parser("compare",
                           help="Compare all models",
                           parents=[report_shared])
    p_cmp.add_argument("--gpu", action="store_true")
    p_cmp.add_argument("--label", type=int, default=1, dest="label_days",
                       help="Days ahead to predict (default: 1)")
    p_cmp.add_argument("--eval", default="rank_ic_ir",
                       choices=["ic", "ic_ir", "rank_ic", "rank_ic_ir", "mse"],
                       help="Metric for model selection (default: rank_ic_ir)")
    p_cmp.add_argument("--output", default="./artifact_store/legacy/model.pkl")
    p_cmp.set_defaults(func=cmd_compare)

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        return 1
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
