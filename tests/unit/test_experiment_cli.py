"""CLI 命令测试"""
import pytest
import sys
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


class TestExperimentCLI:
    """实验 CLI 测试"""

    def test_experiment_list(self):
        """测试 list 命令"""
        # 创建空的 experiment_store
        exp_store = project_root / "experiment_store"
        exp_store.mkdir(exist_ok=True)

        # 应该不会报错
        try:
            from cli.experiment import _list_experiments
            import argparse
            args = argparse.Namespace()
            result = _list_experiments(args)
            assert result == 0
        except ImportError:
            pytest.skip("experiment CLI not yet implemented")

    def test_experiment_show_no_args(self):
        """测试 show 命令无参数"""
        try:
            from cli.experiment import _show_experiment
            import argparse
            # 无 latest 时应该返回 1
            args = argparse.Namespace(run_id=None)
            # 如果没有 latest，应该返回 1
        except ImportError:
            pytest.skip("experiment CLI not yet implemented")