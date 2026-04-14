"""
Qlib二进制格式转换器

这是原 dump_bin.py 的包装器，用于将CSV转换为Qlib二进制格式。
"""

import os
import glob
import struct

import numpy as np
import pandas as pd


def dump_bin(csv_dir: str, qlib_dir: str, features: list, date_field: str = "date", symbol_field: str = "symbol"):
    """
    将CSV数据转换为Qlib二进制格式

    参数:
    ----------
    csv_dir : str
        Qlib格式CSV文件的目录
    qlib_dir : str
        Qlib数据根目录（~/.qlib/qlib_data/cn_data）
    features : list
        要转换的特征列表，例如 ["open", "close", "high", "low", "volume"]
    date_field : str, default "date"
        CSV中日期字段名
    symbol_field : str, default "symbol"
        CSV中股票代码字段名
    """
    os.makedirs(qlib_dir, exist_ok=True)
    cal_dir = os.path.join(qlib_dir, "calendars")
    inst_dir = os.path.join(qlib_dir, "instruments")
    feat_dir = os.path.join(qlib_dir, "features")
    os.makedirs(cal_dir, exist_ok=True)
    os.makedirs(inst_dir, exist_ok=True)
    os.makedirs(feat_dir, exist_ok=True)

    csv_files = sorted(glob.glob(os.path.join(csv_dir, "*.csv")))
    print(f"Processing {len(csv_files)} CSV files...")

    # 1. 收集所有日期和股票元数据
    all_dates = set()
    stock_meta = {}

    for csv_path in csv_files:
        df = pd.read_csv(csv_path)
        if df.empty:
            continue

        sym = df[symbol_field].iloc[0]
        dates = pd.to_datetime(df[date_field]).sort_values()
        all_dates.update(dates.dt.strftime("%Y-%m-%d").tolist())
        stock_meta[sym] = (
            dates.min().strftime("%Y-%m-%d"),
            dates.max().strftime("%Y-%m-%d"),
        )

    sorted_dates = sorted(all_dates)
    date_to_idx = {d: i for i, d in enumerate(sorted_dates)}

    # 2. 写交易日历
    cal_path = os.path.join(cal_dir, "day.txt")
    with open(cal_path, "w") as f:
        f.write("\n".join(sorted_dates))
    print(f"Calendar: {len(sorted_dates)} trading days -> {cal_path}")

    # 3. 写股票列表
    inst_path = os.path.join(inst_dir, "all.txt")
    with open(inst_path, "w") as f:
        for sym in sorted(stock_meta):
            start, end = stock_meta[sym]
            f.write(f"{sym}\t{start}\t{end}\n")
    print(f"Instruments: {len(stock_meta)} stocks -> {inst_path}")

    # 4. 写特征二进制文件
    feat_count = 0
    for csv_path in csv_files:
        df = pd.read_csv(csv_path)
        if df.empty:
            continue

        sym = df[symbol_field].iloc[0]
        sym_dir = os.path.join(feat_dir, sym)
        os.makedirs(sym_dir, exist_ok=True)

        df[date_field] = pd.to_datetime(df[date_field]).dt.strftime("%Y-%m-%d")
        date_idx = df[date_field].map(date_to_idx).values

        for feat in features:
            if feat not in df.columns:
                continue

            values = df[feat].values.astype(np.float32)
            out_path = os.path.join(sym_dir, f"{feat}.day.bin")

            # Qlib格式: 第一个float32是起始索引，后面是特征值
            start_idx = int(date_idx.min())
            full_values = np.full(len(sorted_dates) - start_idx, np.nan, dtype=np.float32)
            relative_idx = date_idx - start_idx
            full_values[relative_idx] = values

            out_data = np.concatenate([[np.float32(start_idx)], full_values])
            out_data.tofile(out_path)

            feat_count += 1

    print(f"Features: {feat_count} binary files written")
