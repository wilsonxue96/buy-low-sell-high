"""
Factor Evaluation Runner

Evaluate all Alpha158 factors with standard quantitative metrics,
generate CSV + Markdown reports.

Usage:
    python evaluate_factors.py                          # default settings
    python evaluate_factors.py --market csi300          # custom pool
    python evaluate_factors.py --label-days 5           # multi-day returns
    python evaluate_factors.py --train-end 2024-12-31   # custom time range
"""

import argparse
import os
import sys

# Ensure project root is on sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main():
    parser = argparse.ArgumentParser(description="Evaluate Alpha158 factor quality")
    parser.add_argument("--market", type=str, default="csi300", help="Stock pool (default: csi300)")
    parser.add_argument("--train-start", type=str, default="2016-06-01", help="Train start date")
    parser.add_argument("--train-end", type=str, default="2024-12-31", help="Train end date")
    parser.add_argument("--label-days", type=int, default=5, help="Label prediction horizon (default: 5 for A-share)")
    parser.add_argument("--label-expr", type=str, default=None, help="Custom label expression")
    parser.add_argument("--report-dir", type=str, default="./reports", help="Report output directory")
    args = parser.parse_args()

    from trading_system.factor_eval import evaluate_all_factors, generate_report

    df, feature_df, label_df = evaluate_all_factors(
        train_start=args.train_start,
        train_end=args.train_end,
        market=args.market,
        label_days=args.label_days,
        label_expr=args.label_expr,
    )

    report_path = generate_report(df, save_dir=args.report_dir)
    print(f"\nDone. Report: {report_path}")


if __name__ == "__main__":
    main()
