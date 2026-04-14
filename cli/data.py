"""
数据管理 CLI

整合原 data_pipeline.py 和 update_data.py 的功能。

命令：
  python -m cli.data update     # 增量更新（默认）
  python -m cli.data full       # 完全重新下载
  python -m cli.data download   # 下载原始数据
  python -m cli.data transform  # 仅转换CSV格式
  python -m cli.data dump       # 仅生成二进制
"""

import argparse
import sys
import os

# 添加项目根目录到路径
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from trading_system.config import data_config, time_config
from trading_system.data_fetcher import (
    update_data,
    transform_to_qlib_csv,
)
from trading_system.utils import ensure_dir, get_today_date
from cli.common import print_header


def main():
    parser = argparse.ArgumentParser(
        description="Data management: download, transform, and convert to Qlib format"
    )
    parser.add_argument(
        "command",
        choices=["update", "full", "download", "transform", "dump"],
        nargs="?",
        default="update",
        help="Command to execute"
    )
    parser.add_argument(
        "--pool",
        type=str,
        default="csi300,etf",
        help="Stock pool: csi300, etf, comma-separated codes, or file path"
    )
    parser.add_argument(
        "--start",
        type=str,
        default=time_config.DEFAULT_START,
        help="Start date (yyyymmdd)"
    )
    parser.add_argument(
        "--end",
        type=str,
        default=None,
        help="End date (yyyymmdd), default: today"
    )
    parser.add_argument(
        "--raw-dir",
        type=str,
        default=data_config.RAW_DIR,
        help="Raw data directory"
    )
    parser.add_argument(
        "--csv-dir",
        type=str,
        default=data_config.CSV_DIR,
        help="Qlib CSV directory"
    )
    parser.add_argument(
        "--qlib-dir",
        type=str,
        default=data_config.QLIB_DIR,
        help="Qlib binary directory"
    )
    parser.add_argument(
        "--skip-binary",
        action="store_true",
        help="Skip binary conversion"
    )
    args = parser.parse_args()

    end_date = args.end or get_today_date()

    if args.command == "update":
        print_header("Incremental Data Update")
        update_data(
            pool=args.pool,
            full=False,
            skip_binary=args.skip_binary,
            start_date=args.start,
            end_date=end_date,
            raw_dir=args.raw_dir,
            csv_dir=args.csv_dir,
            qlib_dir=args.qlib_dir,
        )

    elif args.command == "full":
        print_header("Full Data Download")
        update_data(
            pool=args.pool,
            full=True,
            skip_binary=args.skip_binary,
            start_date=args.start,
            end_date=end_date,
            raw_dir=args.raw_dir,
            csv_dir=args.csv_dir,
            qlib_dir=args.qlib_dir,
        )

    elif args.command == "download":
        print_header("Download Raw Data Only")
        codes = parse_pool(args.pool)
        ensure_dir(args.raw_dir)
        from trading_system.data_fetcher import download_all
        download_all(codes, args.raw_dir, args.start, end_date, incremental=False)
        print("Next steps:")
        print("  python -m cli.data transform")
        print("  python -m cli.data dump")

    elif args.command == "transform":
        print_header("Transform to Qlib CSV")
        count = transform_to_qlib_csv(args.raw_dir, args.csv_dir)
        print(f"Transformed {count} files")
        print("Next steps:")
        print("  python -m cli.data dump")

    elif args.command == "dump":
        print_header("Convert to Qlib Binary")
        from trading_system.dump_bin_wrapper import dump_bin
        if dump_bin(args.csv_dir, args.qlib_dir, ["open", "close", "high", "low", "volume", "amount", "turnover", "outstanding_share"]):
            print("Binary conversion successful")
            # 创建instrument文件
            from trading_system.data_fetcher import create_instrument_files
            create_instrument_files(args.qlib_dir, ["csi300", "etf"])


if __name__ == "__main__":
    main()
