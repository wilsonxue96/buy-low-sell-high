"""
工具函数集合

包含股票代码转换、ETF判断、日期处理等纯函数。
"""

import os
import datetime
from typing import Optional


def code_to_sina(code: str) -> str:
    """
    转换为新浪财经格式

    输入: 6位数字代码 (如 "600000", "000001")
    输出: "sh600000" 或 "sz000001"
    """
    if code.startswith("6") or code.startswith("5"):
        return f"sh{code}"
    return f"sz{code}"


def code_to_qlib(code: str) -> str:
    """
    转换为Qlib格式

    输入: 6位数字代码 (如 "600000", "000001")
    输出: "SH600000" 或 "SZ000001"
    """
    if len(code) == 6:
        if code.startswith("5") or code.startswith("6"):
            return f"SH{code}"
        return f"SZ{code}"
    # 已经是SH/SZ前缀
    return code.upper()


def normalize_code(raw_code: str) -> str:
    """
    标准化股票代码

    支持多种输入格式: "600519" -> "SH600519", "SZ000001" -> "SZ000001"
    """
    raw_code = raw_code.strip().upper()
    if raw_code.startswith("SH") or raw_code.startswith("SZ"):
        return raw_code
    if raw_code.startswith("6"):
        return f"SH{raw_code}"
    return f"SZ{raw_code}"


def is_etf(code: str) -> bool:
    """
    判断是否为ETF

    ETF代码通常以5（上证ETF）或1（深证ETF）开头
    """
    return code.startswith("5") or code.startswith("1")


def get_today_date(format: str = "%Y%m%d") -> str:
    """
    获取今天日期字符串

    Parameters:
    -----------
    format : str
        日期格式，默认 "%Y%m%d"（如 "20260326"）
        可选 "%Y-%m-%d"（如 "2026-03-26"）

    Returns:
    --------
    str: 格式化日期
    """
    return datetime.datetime.now().strftime(format)


def ensure_dir(path: str) -> None:
    """确保目录存在，不存在则创建"""
    os.makedirs(path, exist_ok=True)


def get_stock_name_from_code(code: str) -> Optional[str]:
    """
    根据股票代码获取名称（调用akshare）

    注意：这个函数依赖akshare，可能较慢，仅用于需要显示名称的场景。
    """
    try:
        import akshare as ak
        sina_code = code_to_sina(code[2:] if code.startswith("SH") or code.startswith("SZ") else code)
        df = ak.stock_zh_a_spot_em()
        if df is not None and not df.empty:
            row = df[df["代码"] == code[2:]] if code.startswith("SH") or code.startswith("SZ") else df[df["代码"] == code]
            if not row.empty:
                return row.iloc[0]["名称"]
    except Exception:
        pass
    return None
