"""
数据加载模块

简化版数据加载器，用于实验流程
"""

import os
from pathlib import Path
from typing import Optional, List
import pandas as pd

from .config import data_config


def load_market_data(market: str = "csi300") -> pd.DataFrame:
    """
    加载市场数据

    Args:
        market: 市场名称 (csi300, etf, etc.)

    Returns:
        价格数据 DataFrame
    """
    csv_dir = Path(data_config.CSV_DIR)

    if not csv_dir.exists():
        # 尝试 qlib 数据
        qlib_dir = Path(data_config.QLIB_DIR)
        if qlib_dir.exists():
            return load_from_qlib(market)

        return pd.DataFrame()

    # 加载 CSV 数据
    all_data = []
    for csv_file in csv_dir.glob("*.csv"):
        try:
            df = pd.read_csv(csv_file)
            if not df.empty:
                df["symbol"] = csv_file.stem
                all_data.append(df)
        except Exception:
            pass

    if all_data:
        return pd.concat(all_data, ignore_index=True)

    return pd.DataFrame()


def load_from_qlib(market: str = "csi300") -> pd.DataFrame:
    """
    从 Qlib 加载数据

    Args:
        market: 市场名称

    Returns:
        数据 DataFrame
    """
    try:
        import qlib
        from qlib.data import D

        # 获取成分股
        if market.lower() == "csi300":
            instruments = D.instruments(market="csi300")
        else:
            instruments = D.instruments()

        # 加载字段
        fields = ["$close", "$open", "$high", "$low", "$volume", "$amount"]

        # 获取数据
        data = D.features(instruments, fields)

        return data

    except Exception as e:
        print(f"Qlib data loading failed: {e}")
        return pd.DataFrame()


def load_price_data(
    instruments: List[str],
    start_date: str,
    end_date: str,
    fields: Optional[List[str]] = None,
) -> pd.DataFrame:
    """
    加载价格数据

    Args:
        instruments: 股票代码列表
        start_date: 起始日期
        end_date: 结束日期
        fields: 字段列表

    Returns:
        价格数据 DataFrame
    """
    if fields is None:
        fields = ["$close", "$open", "$high", "$low", "$volume", "$amount"]

    try:
        import qlib
        from qlib.data import D

        # 加载数据
        data = D.features(instruments, fields, start_time=start_date, end_time=end_date)

        return data

    except Exception as e:
        print(f"Price data loading failed: {e}")
        return pd.DataFrame()


def get_instruments(market: str = "csi300") -> List[str]:
    """
    获取股票代码列表

    Args:
        market: 市场名称

    Returns:
        股票代码列表
    """
    try:
        import qlib
        from qlib.data import D

        instruments = D.instruments(market=market)
        return list(instruments.keys())

    except Exception:
        return []
