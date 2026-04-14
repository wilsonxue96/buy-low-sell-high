"""
CLI 公共辅助函数
"""

import os
import sys

# 确保项目根目录在Python路径中（处理绝对导入）
# 当通过 `python -m cli.env` 运行时，需要将父目录加入path
if "" not in sys.path and os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def print_header(text: str, width: int = 50) -> None:
    """打印标题"""
    print("=" * width)
    print(f"  {text}")
    print("=" * width)


def print_ok(text: str) -> None:
    """打印成功信息"""
    print(f"  [OK] {text}")


def print_fail(text: str) -> None:
    """打印失败信息"""
    print(f"  [FAIL] {text}")


def print_info(text: str) -> None:
    """打印普通信息"""
    print(f"  {text}")
