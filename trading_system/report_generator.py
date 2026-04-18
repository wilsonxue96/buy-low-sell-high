"""
实验报告生成器

生成 Markdown 格式的完整实验报告
"""

from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Optional
import json

import numpy as np
import pandas as pd


class ReportGenerator:
    """实验报告生成器"""

    def __init__(self, experiment_dir: Path):
        self.exp_dir = Path(experiment_dir)
        self.sections = []

    def add_section(self, title: str, content: str):
        """添加章节"""
        self.sections.append({"title": title, "content": content})

    def add_table(self, title: str, df: pd.DataFrame):
        """添加表格"""
        table_md = f"\n### {title}\n\n"
        table_md += df.to_markdown(index=False)
        self.sections.append({"title": "", "content": table_md})

    def add_metrics_table(self, title: str, metrics: Dict[str, Any]):
        """添加指标表格（从字典）"""
        rows = []
        for k, v in metrics.items():
            label = k.replace('_', ' ').title()
            if isinstance(v, float):
                if k in ('annual_return', 'max_drawdown', 'drawdown', 'volatility'):
                    rows.append([label, f"{v*100:.2f}%"])
                elif k in ('sharpe', 'sortino', 'calmar', 'information_ratio'):
                    rows.append([label, f"{v:.4f}"])
                elif k == 'win_rate':
                    rows.append([label, f"{v*100:.2f}%"])
                else:
                    rows.append([label, f"{v:.4f}"])
            elif isinstance(v, int):
                rows.append([label, str(v)])
            else:
                rows.append([label, str(v)])

        df = pd.DataFrame(rows, columns=["Metric", "Value"])
        self.add_table(title, df)

    def add_config_table(self, config: Dict[str, Any]):
        """添加配置表格"""
        rows = []
        for k, v in config.items():
            if k == 'func':
                continue
            label = k.replace('_', ' ').title()
            if isinstance(v, float):
                rows.append([label, f"{v:,.0f}" if v > 1000 else str(v)])
            else:
                rows.append([label, str(v)])

        df = pd.DataFrame(rows, columns=["Config", "Value"])
        self.add_table("Configuration", df)

    def generate(self) -> str:
        """生成完整报告"""
        report = f"""# 实验报告

**生成时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
**实验目录**: {self.exp_dir.name}

"""

        for section in self.sections:
            if section["title"]:
                report += f"\n## {section['title']}\n\n"
            report += section["content"] + "\n"

        return report

    def save(self, path: Path = None) -> Path:
        """保存报告"""
        if path is None:
            path = self.exp_dir / "report.md"
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.generate(), encoding="utf-8")
        return path


def generate_experiment_report(
    exp_dir: Path,
    config: dict,
    factor_metrics: pd.DataFrame = None,
    model_results: dict = None,
    strategy_results: dict = None,
    backtest_results: dict = None,
) -> Path:
    """
    生成完整实验报告

    Args:
        exp_dir: 实验目录
        config: 实验配置
        factor_metrics: 因子评估指标 DataFrame
        model_results: 模型结果字典
        strategy_results: 策略结果字典
        backtest_results: 回测结果字典

    Returns:
        报告文件路径
    """
    exp_dir = Path(exp_dir)
    exp_dir.mkdir(parents=True, exist_ok=True)

    gen = ReportGenerator(exp_dir)

    # 1. 执行摘要
    summary_data = [
        ["策略", config.get('strategy', 'N/A')],
        ["因子库", config.get('factor_set', 'N/A')],
        ["模型", config.get('model', 'N/A')],
        ["股票池", config.get('market', 'N/A')],
        ["训练区间", f"{config.get('train_start', 'N/A')} ~ {config.get('train_end', 'N/A')}"],
        ["回测区间", f"{config.get('backtest_start', 'N/A')} ~ {config.get('backtest_end', 'N/A')}"],
        ["初始资金", f"{config.get('initial_capital', 0):,.0f}"],
    ]
    summary_df = pd.DataFrame(summary_data, columns=["项目", "值"])
    gen.add_table("执行摘要", summary_df)

    # 2. 因子分析
    if factor_metrics is not None and isinstance(factor_metrics, pd.DataFrame):
        if len(factor_metrics) > 0:
            gen.add_section("因子分析", "")
            # 显示关键指标
            key_cols = ['factor_name', 'IC', 'RankIC', 'IR']
            available_cols = [c for c in key_cols if c in factor_metrics.columns]
            if available_cols:
                display_df = factor_metrics[available_cols].head(20)
                gen.add_table("Top 20 因子", display_df)

    # 3. 模型结果
    if model_results is not None:
        gen.add_section("模型训练", "")
        if isinstance(model_results, dict):
            if 'status' in model_results:
                gen.add_section("模型训练", f"\n状态: {model_results['status']}")
            if 'metrics' in model_results:
                gen.add_metrics_table("模型指标", model_results['metrics'])
            if 'run_dir' in model_results:
                gen.add_section("模型训练", f"\n模型目录: {model_results['run_dir']}")

    # 4. 策略结果
    if strategy_results is not None:
        gen.add_section("策略生成", "")
        if isinstance(strategy_results, dict):
            if 'status' in strategy_results:
                gen.add_section("策略生成", f"\n状态: {strategy_results['status']}")
            if 'n_signals' in strategy_results:
                gen.add_section("策略生成", f"\n生成信号数: {strategy_results['n_signals']}")
            if 'params' in strategy_results:
                gen.add_metrics_table("策略参数", strategy_results['params'])

    # 5. 回测绩效
    if backtest_results is not None:
        gen.add_section("回测分析", "")
        perf = backtest_results.get('performance', {})

        if perf:
            perf_table = [
                ["年化收益", f"{perf.get('annual_return', 0)*100:.2f}%"],
                ["年化波动", f"{perf.get('annual_vol', 0)*100:.2f}%"],
                ["Sharpe", f"{perf.get('sharpe', 0):.2f}"],
                ["最大回撤", f"{perf.get('max_drawdown', 0)*100:.2f}%"],
                ["Calmar", f"{perf.get('calmar', 0):.2f}"],
                ["Sortino", f"{perf.get('sortino', 0):.2f}"],
                ["胜率", f"{perf.get('win_rate', 0)*100:.2f}%"],
                ["盈亏比", f"{perf.get('profit_loss_ratio', 0):.2f}"],
            ]
            perf_df = pd.DataFrame(perf_table, columns=["指标", "值"])
            gen.add_table("绩效指标", perf_df)

        # 交易统计
        if 'trade_stats' in backtest_results:
            gen.add_metrics_table("交易统计", backtest_results['trade_stats'])

    # 6. 实验结果摘要
    gen.add_section("实验结果", "")

    # 保存报告
    report_path = gen.save()

    # 同时保存报告文本副本到 JSON
    def _to_serializable(obj):
        """转换值为 JSON 可序列化类型"""
        if isinstance(obj, np.integer):
            return int(obj)
        elif isinstance(obj, np.floating):
            return float(obj)
        elif isinstance(obj, np.ndarray):
            return obj.tolist()
        elif isinstance(obj, dict):
            return {k: _to_serializable(v) for k, v in obj.items()}
        elif isinstance(obj, (list, tuple)):
            return [_to_serializable(x) for x in obj]
        return obj

    report_summary = {
        "experiment_dir": str(exp_dir),
        "generated_at": datetime.now().isoformat(),
        "config": _to_serializable(config),
        "report_path": str(report_path),
    }

    if backtest_results and 'performance' in backtest_results:
        report_summary['performance'] = _to_serializable(backtest_results['performance'])

    (exp_dir / "report_summary.json").write_text(
        json.dumps(report_summary, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    return report_path


def generate_quick_report(exp_dir: Path, title: str, metrics: dict) -> Path:
    """
    快速生成简单报告

    Args:
        exp_dir: 实验目录
        title: 报告标题
        metrics: 关键指标字典

    Returns:
        报告文件路径
    """
    exp_dir = Path(exp_dir)
    exp_dir.mkdir(parents=True, exist_ok=True)

    gen = ReportGenerator(exp_dir)
    gen.add_section(title, "")
    gen.add_metrics_table("Results", metrics)

    return gen.save()