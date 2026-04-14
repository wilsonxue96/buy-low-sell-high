"""
命令行接口 - 环境检查

对应原 check_env.py
"""

import sys
import os

# 项目根目录添加到sys.path（如果尚未添加）
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from trading_system.config import data_config
from cli.common import print_header, print_ok, print_fail


def check_imports() -> bool:
    """检查Python依赖包"""
    checks = []
    errors = []

    checks.append(("Python", f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"))

    modules = {
        "pandas": "pandas",
        "numpy": "numpy",
        "akshare": "akshare",
        "qlib": "pyqlib",
        "lightgbm": "lightgbm",
        "sklearn": "scikit-learn",
    }

    for import_name, package_name in modules.items():
        try:
            mod = __import__(import_name)
            ver = getattr(mod, "__version__", "unknown")
            checks.append((package_name, ver))
        except ImportError as e:
            errors.append((package_name, str(e)))

    print_header("A股量化信号系统 — 环境检查")

    for name, ver in checks:
        print_ok(f"{name:15s} {ver}")

    if errors:
        print()
        for name, err in errors:
            print_fail(f"{name:15s} {err}")
        print(f"\n  共 {len(errors)} 个包缺失，请先安装。")
        return False

    print(f"\n  全部 {len(checks)} 项检查通过!")
    return True


def check_qlib_data_dir() -> bool:
    """检查Qlib数据目录"""
    qlib_dir = data_config.QLIB_DIR
    exists = os.path.isdir(qlib_dir)
    print(f"\n  Qlib 数据目录: {qlib_dir}")
    print(f"  状态: {'已存在' if exists else '不存在（需运行数据下载）'}")
    return exists


def main(args=None):
    """环境检查主函数"""
    ok = check_imports()
    check_qlib_data_dir()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
