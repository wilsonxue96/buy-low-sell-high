"""
数据获取模块

整合原 data_pipeline.py 和 update_data.py 的功能：
- 股票池管理（沪深300、ETF、自定义）
- 数据下载（完整/增量）
- 格式转换（CSV -> Qlib二进制）
- 主流程编排

设计为模块化函数，便于CLI层组合使用。
"""

import os
import time
import random
import datetime
from typing import List, Tuple, Optional

import pandas as pd
import akshare as ak

from .config import data_config, time_config
from .utils import code_to_sina, code_to_qlib, is_etf, ensure_dir, get_today_date


def get_csi300_codes() -> List[str]:
    """获取沪深300成分股代码列表"""
    df = ak.index_stock_cons(symbol="000300")
    codes = df.iloc[:, 0].astype(str).tolist()
    print(f"CSI300 constituents: {len(codes)}")
    return codes


def get_etf_codes() -> List[str]:
    """获取所有ETF代码列表"""
    df = ak.fund_etf_spot_em()
    codes = df.iloc[:, 0].astype(str).tolist()
    print(f"ETF total: {len(codes)}")
    return codes


def parse_pool(pool_spec: str) -> List[str]:
    """
    解析股票池规格

    Parameters:
    -----------
    pool_spec : str
        可以是以下格式：
        - "csi300" 或 "etf"
        - "600519,000001,510300"（逗号分隔的代码列表）
        - "custom.txt"（文件路径，每行一个代码）

    Returns:
    --------
    list[str]: 股票代码列表（6位数字格式）
    """
    pools = pool_spec.split(",")
    all_codes = []

    for pool_name in pools:
        pool_name = pool_name.strip()
        if pool_name == "csi300":
            all_codes.extend(get_csi300_codes())
        elif pool_name == "etf":
            all_codes.extend(get_etf_codes())
        elif os.path.exists(pool_name):
            with open(pool_name) as f:
                all_codes.extend([line.strip() for line in f if line.strip()])
        else:
            # 可能是逗号分隔的代码列表
            all_codes.extend(pool_name.split(","))

    # 去重
    return sorted(set(all_codes))


def _download_single_stock(
    code: str,
    raw_dir: str,
    start_date: str,
    end_date: str,
    max_retry: int = 3,
    incremental: bool = False,
) -> bool:
    """
    下载单只股票数据（内部函数）

    Parameters:
    -----------
    code : str
        6位股票代码
    raw_dir : str
        原始数据目录
    start_date, end_date : str
        日期范围（yyyymmdd格式）
    max_retry : int
        最大重试次数

    Returns:
    --------
    bool: 是否成功
    """
    out_path = os.path.join(raw_dir, f"{code}.csv")

    sina_code = code_to_sina(code)

    for attempt in range(max_retry):
        try:
            df = None
            if is_etf(code):
                df = ak.fund_etf_hist_sina(symbol=sina_code)
                if df is not None and not df.empty:
                    df["date"] = pd.to_datetime(df["date"])
                    start_ts = pd.Timestamp(start_date)
                    end_ts = pd.Timestamp(end_date)
                    df = df[(df["date"] >= start_ts) & (df["date"] <= end_ts)]
            else:
                df = ak.stock_zh_a_daily(
                    symbol=sina_code,
                    start_date=start_date,
                    end_date=end_date,
                    adjust="qfq",
                )

            if df is not None and not df.empty:
                if incremental and os.path.exists(out_path):
                    historical = pd.read_csv(out_path)
                    df = pd.concat([historical, df], ignore_index=True)
                    df["date"] = pd.to_datetime(df["date"])
                    df = df.drop_duplicates("date", keep="last").sort_values("date")
                    df["date"] = df["date"].dt.strftime("%Y-%m-%d")
                temporary = out_path + ".tmp"
                df.to_csv(temporary, index=False)
                os.replace(temporary, out_path)
                return True

            return False

        except Exception as e:
            if attempt == max_retry - 1:
                print(f"[FAIL] {code}: {e}")
                return False
            time.sleep(10)

    return False


def download_all(
    codes: List[str],
    raw_dir: str,
    start_date: str,
    end_date: str,
    incremental: bool = False
) -> Tuple[int, int, int]:
    """
    批量下载股票数据

    Parameters:
    -----------
    codes : list[str]
        股票代码列表
    raw_dir : str
        保存目录
    start_date, end_date : str
        下载日期范围（yyyymmdd）
    incremental : bool
        是否增量下载（跳过已存在且最新的文件）

    Returns:
    --------
    tuple: (新增数量, 更新数量, 跳过数量)
    """
    ensure_dir(raw_dir)

    total = len(codes)
    new_count = 0
    updated_count = 0
    skipped_count = 0

    for i, code in enumerate(codes):
        out_path = os.path.join(raw_dir, f"{code}.csv")
        existed = os.path.exists(out_path)

        # 增量模式：跳过已存在且最新的文件
        if incremental and existed:
            try:
                existing = pd.read_csv(out_path)
                if not existing.empty and "date" in existing.columns:
                    last_date = pd.to_datetime(existing["date"]).max()
                    if last_date >= pd.Timestamp(end_date):
                        skipped_count += 1
                        if (i + 1) % 50 == 0:
                            print(f"  [{i+1}/{total}] new={new_count} updated={updated_count} skipped={skipped_count}")
                        continue
                    # QFQ corporate actions can rebase historical prices, so
                    # refresh the full configured history for each stale name.
            except Exception:
                pass

        # 执行下载
        success = _download_single_stock(
            code, raw_dir, start_date, end_date, incremental=incremental,
        )
        if success:
            if incremental and existed:
                # 增量模式下，文件已存在且成功下载新数据 → 算作更新
                updated_count += 1
            else:
                # 全新下载或非增量模式 → 算作新增
                new_count += 1

        if (i + 1) % 50 == 0:
            print(f"  [{i+1}/{total}] new={new_count} updated={updated_count} skipped={skipped_count}")

        time.sleep(random.uniform(1.0, 2.0))

    print(f"Download complete: new={new_count} updated={updated_count} skipped={skipped_count}")
    return new_count, updated_count, skipped_count


def transform_to_qlib_csv(raw_dir: str, csv_dir: str) -> int:
    """
    将原始CSV数据转换为Qlib CSV格式

    Parameters:
    -----------
    raw_dir : str
        原始数据目录（AKShare下载的CSV）
    csv_dir : str
        Qlib格式CSV输出目录

    Returns:
    --------
    int: 转换的文件数量
    """
    ensure_dir(csv_dir)

    files = [f for f in os.listdir(raw_dir) if f.endswith(".csv")]
    count = 0

    for fname in files:
        code = fname.replace(".csv", "")
        qlib_symbol = code_to_qlib(code)

        src_path = os.path.join(raw_dir, fname)
        df = pd.read_csv(src_path)

        if df.empty:
            continue

        # 重命名和整理列
        df["symbol"] = qlib_symbol
        df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")

        # 选择Qlib标准列（包括amount用于VWAP计算）
        # Alpha158 requires amount (turnover) for VWAP features
        # Also include turnover and outstanding_share for custom factors
        required_cols = [
            "date", "open", "close", "high", "low", 
            "volume", "amount", "symbol",
            "turnover", "outstanding_share"  # Added for custom factors
        ]
        # Only keep columns that exist in raw data
        available_cols = [col for col in required_cols if col in df.columns]
        df = df[available_cols].sort_values("date").reset_index(drop=True)

        # 清洗
        df = df.dropna(subset=["open", "close", "high", "low"])
        df["volume"] = df["volume"].fillna(0)
        if "amount" in df.columns:
            df["amount"] = df["amount"].fillna(0)
        if "turnover" in df.columns:
            df["turnover"] = df["turnover"].fillna(0)
        if "outstanding_share" in df.columns:
            df["outstanding_share"] = df["outstanding_share"].fillna(0)

        # 保存
        out_path = os.path.join(csv_dir, f"{qlib_symbol}.csv")
        df.to_csv(out_path, index=False)
        count += 1

    print(f"Transform done: {count} files -> {csv_dir}")
    return count


def dump_to_binary(csv_dir: str, qlib_dir: str, features: List[str] = None) -> bool:
    """
    生成Qlib二进制格式

    调用 dump_bin.py 或内置实现

    Parameters:
    -----------
    csv_dir : str
        Qlib格式CSV目录
    qlib_dir : str
        Qlib二进制数据输出目录
    features : list[str], optional
        要转换的特征列表，默认 ["open", "close", "high", "low", "volume"]

    Returns:
    --------
    bool: 是否成功
    """
    if features is None:
        features = ["open", "close", "high", "low", "volume"]

    try:
        # 尝试导入内置的dump_bin（如果存在）
        from .dump_bin_wrapper import dump_bin
        dump_bin(csv_dir, qlib_dir, features)
    except ImportError:
        # 否则使用顶层的dump_bin.py（这发生在重构过渡期）
        try:
            import sys
            import importlib.util
            spec = importlib.util.spec_from_file_location("dump_bin", "./dump_bin.py")
            dump_bin_mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(dump_bin_mod)
            dump_bin_mod.dump_bin(csv_dir, qlib_dir, features)
        except Exception as e:
            print(f"dump_bin failed: {e}")
            return False

    return True


def create_instrument_files(qlib_dir: str, pool_names: List[str]) -> None:
    """
    创建 instruments 文件（如 csi300.txt, etf.txt）

    从 all.txt 中筛选生成。

    Parameters:
    -----------
    qlib_dir : str
        Qlib数据根目录
    pool_names : list[str]
        需要创建的文件名列表（不含.txt后缀）
    """
    inst_dir = os.path.join(qlib_dir, "instruments")
    all_path = os.path.join(inst_dir, "all.txt")

    if not os.path.exists(all_path):
        print(f"Warning: {all_path} not found, skip instrument files creation")
        return

    with open(all_path) as f:
        content = f.read()

    for pool_name in pool_names:
        pool_file = os.path.join(inst_dir, f"{pool_name}.txt")
        with open(pool_file, "w") as f:
            if pool_name == "csi300":
                # 选股：沪深300成分股（排除ETF和5/1开头的）
                stock_lines = [l for l in content.split("\n") if l.startswith("SH") or l.startswith("SZ")]
                for line in stock_lines:
                    if line.strip():
                        sym = line.split("\t")[0]
                        if not (len(sym) > 2 and (sym[2:].startswith("5") or sym[2:].startswith("1"))):
                            f.write(line + "\n")
            elif pool_name == "etf":
                # ETF：5/1开头的
                for line in content.split("\n"):
                    if line.strip():
                        sym = line.split("\t")[0]
                        if len(sym) > 2 and (sym[2:].startswith("5") or sym[2:].startswith("1")):
                            f.write(line + "\n")
            else:
                # 自定义池：直接复制 all.txt（后续可以扩展）
                f.write(content)

    print(f"Instrument files created: {', '.join(pool_names)}")


def get_price_data(qlib_symbol: str, start_date: str = None, end_date: str = None) -> pd.DataFrame:
    """
    获取股票价格数据（用于回测和分析）

    优先从CSV文件读取，fallback到AkShare。

    Parameters:
    -----------
    qlib_symbol : str
        股票代码（SH/SZ前缀）
    start_date, end_date : str, optional
        日期范围（YYYY-MM-DD格式），默认使用全部可用数据

    Returns:
    --------
    pd.DataFrame or None
    """
    csv_path = f"./qlib_csv_data/{qlib_symbol}.csv"
    if os.path.exists(csv_path):
        df = pd.read_csv(csv_path)
        df["date"] = pd.to_datetime(df["date"])
        if start_date and end_date:
            mask = (df["date"] >= pd.Timestamp(start_date)) & (df["date"] <= pd.Timestamp(end_date))
            df = df[mask]
        df = df.sort_values("date").reset_index(drop=True)
        return df

    # 尝试从AkShare获取
    code = qlib_symbol[2:]
    try:
        import akshare as ak
        sina_code = f"{'sh' if qlib_symbol.startswith('SH') else 'sz'}{code}"
        df = ak.stock_zh_a_daily(symbol=sina_code, start_date=start_date, end_date=end_date, adjust="qfq")
        if df is not None and not df.empty:
            df["date"] = pd.to_datetime(df["date"])
            df = df.sort_values("date").reset_index(drop=True)
            return df
    except Exception:
        pass

    return None


def update_data(
    pool: str = "csi300,etf",
    full: bool = False,
    skip_binary: bool = False,
    start_date: str = None,
    end_date: str = None,
    raw_dir: str = None,
    csv_dir: str = None,
    qlib_dir: str = None
) -> None:
    """
    主流程：下载数据 -> 转换CSV -> 生成二进制

    这是统一的入口，替代原 data_pipeline.py 和 update_data.py。

    Parameters:
    -----------
    pool : str
        股票池，逗号分隔。支持 "csi300", "etf", 文件路径, 或代码列表
    full : bool
        True: 完全重新下载（删除已有文件）
        False: 增量下载（只下载新数据）
    skip_binary : bool
        是否跳过二进制转换（仅下载和转换CSV）
    start_date, end_date : str, optional
        日期范围（yyyymmdd），默认使用配置
    raw_dir, csv_dir, qlib_dir : str, optional
        目录路径，默认使用配置
    """
    raw_dir = raw_dir or data_config.RAW_DIR
    csv_dir = csv_dir or data_config.CSV_DIR
    qlib_dir = qlib_dir or data_config.QLIB_DIR

    start_date = start_date or time_config.DEFAULT_START
    end_date = end_date or get_today_date()

    print(f"Updating data to {end_date}")

    # 1. 解析股票池
    codes = parse_pool(pool)
    print(f"Pool: {pool} -> {len(codes)} total codes")

    # 2. 下载数据
    print("\n[1/3] Downloading stock data...")
    if full:
        # 完全下载：删除已有文件
        for code in codes:
            out_path = os.path.join(raw_dir, f"{code}.csv")
            if os.path.exists(out_path):
                os.remove(out_path)
        new_count, _, _ = download_all(codes, raw_dir, start_date, end_date, incremental=False)
        print(f"Full download: {new_count}/{len(codes)} files")
    else:
        # 增量下载
        new_count, updated_count, skipped_count = download_all(
            codes, raw_dir, start_date, end_date, incremental=True
        )
        print(f"Incremental: new={new_count} updated={updated_count} skipped={skipped_count}")

    # 3. 转换CSV
    print("\n[2/3] Transforming to Qlib CSV format...")
    transform_to_qlib_csv(raw_dir, csv_dir)

    # 4. 生成二进制
    if not skip_binary:
        print("\n[3/3] Converting to Qlib binary format...")
        if dump_to_binary(csv_dir, qlib_dir):
            print(f"Qlib binary data: {qlib_dir}")

            # 创建instrument文件
            create_instrument_files(qlib_dir, ["csi300", "etf"])
        else:
            print("Binary conversion failed!")
            return
    else:
        print("\n[3/3] Skipped binary conversion")

    print("\nDone.")
    print("For the selected T3 workflow: python -m cli.t3 score --help")
