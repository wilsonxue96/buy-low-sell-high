"""
Unified Prediction CLI

Usage:
    python -m cli.predict rank --top 20
    python -m cli.predict signal
"""

import argparse
import sys
import os

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from trading_system.config import data_config
from trading_system.pipeline import PredictPipeline
from cli.common import print_header


def cmd_rank(args):
    print_header("Prediction Ranking")
    pipeline = PredictPipeline(args.model)
    df = pipeline.get_latest_rank(top_n=args.top)

    print(f"\n  {'Rank':<6}{'Instrument':<14}{'Score':>14}")
    print(f"  {'-' * 36}")
    for _, row in df.iterrows():
        print(f"  {int(row['rank']):<6}{row['instrument']:<14}{row['score']:>14.6f}")

    return 0


def cmd_signal(args):
    print_header("Prediction Signals")
    pipeline = PredictPipeline(args.model)
    df = pipeline.get_latest_rank(top_n=99999)

    out_path = args.output or data_config.SIGNALS_OUTPUT
    df.to_csv(out_path, index=False)
    print(f"  Saved {len(df)} predictions to {out_path}")

    top_n = min(10, len(df))
    print(f"\n  Top {top_n}:")
    print(f"  {'Rank':<6}{'Instrument':<14}{'Score':>14}")
    print(f"  {'-' * 36}")
    for _, row in df.head(top_n).iterrows():
        print(f"  {int(row['rank']):<6}{row['instrument']:<14}{row['score']:>14.6f}")

    return 0


def main():
    from trading_system.legacy import print_legacy_notice

    print_legacy_notice()
    parser = argparse.ArgumentParser(
        description="Unified model prediction",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s rank --top 20              # Top 20 ranked predictions
  %(prog)s rank --model my_model.pkl  # Use specific model
  %(prog)s signal                     # Generate signal CSV
        """,
    )
    sub = parser.add_subparsers(dest="command")

    p_rank = sub.add_parser("rank", help="Show ranked predictions")
    p_rank.add_argument("--top", type=int, default=50)
    p_rank.add_argument("--model", default=data_config.MODEL_PATH)
    p_rank.set_defaults(func=cmd_rank)

    p_sig = sub.add_parser("signal", help="Generate signal CSV")
    p_sig.add_argument("--model", default=data_config.MODEL_PATH)
    p_sig.add_argument("--output", help="Output CSV path")
    p_sig.set_defaults(func=cmd_signal)

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        return 1
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
