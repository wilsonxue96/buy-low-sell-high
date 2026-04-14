"""
Training runner with log rotation and WinError 1455 workaround.

Usage:
    python run_train.py [--gpu] [--report] [--label N]
"""

import os
import sys
import glob
import csv
from datetime import datetime
from pathlib import Path

# ========== Pre-import torch BEFORE qlib spawns any subprocesses ===========
print("Pre-loading torch to avoid WinError 1455...")
import torch
print(f"  Torch {torch.__version__} loaded. CUDA available: {torch.cuda.is_available()}")

# Import qlib modules (also happens before any subprocess)
import qlib
from qlib.config import REG_CN, C as QLIB_CONFIG

project_root = os.path.dirname(os.path.abspath(__file__))
if project_root not in sys.path:
    sys.path.insert(0, project_root)


# ========== Run training ===================================================

def run():
    from trading_system.config import cross_sectional_config, EvalMetric, time_config
    from trading_system.pipeline import train
    from trading_system import pipeline as _pipeline_mod

    print("=" * 60)
    print("  Model Comparison")
    print("=" * 60)

    task = cross_sectional_config(
        label_days=ARGS.label_days,
        use_gpu=ARGS.gpu,
        eval_metric=EvalMetric(ARGS.eval),
        output_path=ARGS.output,
    )

    artifact = train(task)
    if ARGS.report:
        _save_report(artifact, ARGS.report_dir)


# ========== Report generation ==============================================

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
            "model": name, "type": info["type"], "params": info["params"],
            "score": detail.get("score"), "ic": detail.get("ic"),
            "ic_ir": detail.get("ic_ir"), "rank_ic": detail.get("rank_ic"),
            "rank_ic_ir": detail.get("rank_ic_ir"), "time_s": detail.get("time"),
            "status": detail.get("status", "OK"),
        })

    if not rows:
        print("\n  Warning: No rows to report, report not generated.")
        return

    csv_path = os.path.join(report_dir, f"model_scores_{timestamp}.csv")
    fieldnames = ["model", "type", "params", "score", "ic", "ic_ir",
                  "rank_ic", "rank_ic_ir", "time_s", "status"]
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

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


# ========== Argument parsing and log rotation ===============================

def rotate_logs(log_dir: str = "log", max_logs: int = 50):
    """Keep only max_logs most recent log files matching log_*.txt pattern."""
    os.makedirs(log_dir, exist_ok=True)
    pattern = os.path.join(log_dir, "log_*.txt")
    existing = glob.glob(pattern)
    if len(existing) > max_logs:
        existing.sort(key=os.path.getmtime, reverse=True)
        for old in existing[max_logs:]:
            os.remove(old)
            print(f"  Removed old log: {os.path.basename(old)}")


def redirect_to_log():
    """Set up output redirection to timestamped log file."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = os.path.join("log", f"log_{timestamp}.txt")
    rotate_logs("log", 50)
    print(f"\nLog file: {log_file}", flush=True)
    sys.stdout.flush()
    # Open log file for writing (stdout will be redirected)
    log_fh = open(log_file, "w", encoding="utf-8", buffering=1)
    sys.stdout = log_fh
    sys.stderr = log_fh
    return log_file


class Args:
    def __init__(self):
        self.gpu = "--gpu" in sys.argv
        self.report = "--report" in sys.argv
        self.label_days = 1
        # parse --label N
        for i, arg in enumerate(sys.argv):
            if arg == "--label" and i + 1 < len(sys.argv):
                self.label_days = int(sys.argv[i + 1])
        self.eval = "rank_ic_ir"
        self.output = "./model.pkl"
        self.report_dir = "./reports"


ARGS = Args()

if __name__ == "__main__":
    log_file = redirect_to_log()
    try:
        run()
    except Exception as e:
        print(f"\nFATAL: {e}", flush=True)
        import traceback
        traceback.print_exc()
        sys.exit(1)
