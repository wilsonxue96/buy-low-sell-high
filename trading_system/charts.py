"""
回测结果可视化

生成 PNG 格式的图表：
1. 净值曲线 + 回撤
2. 月度收益热力图
3. 交易盈亏分布
4. 持仓分布
"""

import os
import tempfile
from pathlib import Path
from typing import Dict, Any

# Matplotlib otherwise attempts to create its cache under the user's home
# directory, which may be read-only in batch or container environments.
_MPL_CACHE_DIR = Path(tempfile.gettempdir()) / "buy-low-sell-high-matplotlib"
_MPL_CACHE_DIR.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("MPLCONFIGDIR", str(_MPL_CACHE_DIR))
os.environ.setdefault("XDG_CACHE_HOME", str(_MPL_CACHE_DIR))

import matplotlib
matplotlib.use('Agg')  # 非交互式后端
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib import font_manager
import numpy as np
import pandas as pd


def _configure_chinese_font() -> str:
    """Select an installed CJK font without emitting Matplotlib findfont warnings."""
    candidates = (
        "Noto Sans CJK SC",
        "Microsoft YaHei",
        "SimHei",
        "PingFang SC",
        "WenQuanYi Zen Hei",
    )
    available_fonts = {font.name for font in font_manager.fontManager.ttflist}
    selected_font = next(
        (font_name for font_name in candidates if font_name in available_fonts),
        "DejaVu Sans",
    )
    plt.rcParams['font.sans-serif'] = [selected_font]
    return selected_font


_configure_chinese_font()
plt.rcParams['axes.unicode_minus'] = False


def plot_equity_curve(equity_df: pd.DataFrame, output_path: Path) -> Path:
    """
    绘制净值曲线和回撤

    Args:
        equity_df: 净值数据 (date, equity, positions_value, cash)
        output_path: 输出路径

    Returns:
        图表保存路径
    """
    if equity_df is None or equity_df.empty:
        return None

    df = equity_df.copy()
    df['date'] = pd.to_datetime(df['date'])
    df = df.sort_values('date')

    # 计算净值和回撤
    equity = df['equity'] / df['equity'].iloc[0]  # 归一化
    cummax = equity.cummax()
    drawdown = (equity - cummax) / cummax * 100

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 8), sharex=True,
                                    gridspec_kw={'height_ratios': [3, 1]})

    # 净值曲线
    ax1.plot(df['date'], equity, 'b-', linewidth=1.5, label='Equity')
    ax1.fill_between(df['date'], 1, equity, alpha=0.3)
    ax1.axhline(y=1, color='gray', linestyle='--', alpha=0.5)
    ax1.set_ylabel('Normalized Equity', fontsize=12)
    ax1.set_title('Equity Curve', fontsize=14, fontweight='bold')
    ax1.legend(loc='upper left')
    ax1.grid(True, alpha=0.3)

    # 回撤
    ax2.fill_between(df['date'], 0, drawdown, color='red', alpha=0.5)
    ax2.plot(df['date'], drawdown, 'r-', linewidth=0.8)
    ax2.set_ylabel('Drawdown (%)', fontsize=12)
    ax2.set_xlabel('Date', fontsize=12)
    ax2.grid(True, alpha=0.3)

    plt.tight_layout()
    fig.savefig(output_path, dpi=150, bbox_inches='tight')
    plt.close(fig)

    return output_path


def plot_monthly_returns(equity_df: pd.DataFrame, output_path: Path) -> Path:
    """
    绘制月度收益热力图

    Args:
        equity_df: 净值数据
        output_path: 输出路径

    Returns:
        图表保存路径
    """
    if equity_df is None or equity_df.empty:
        return None

    df = equity_df.copy()
    df['date'] = pd.to_datetime(df['date'])
    df['year'] = df['date'].dt.year
    df['month'] = df['date'].dt.month

    # 计算日收益率
    df['daily_return'] = df['equity'].pct_change()

    # 计算月度收益
    monthly = df.groupby(['year', 'month'])['daily_return'].sum() * 100

    # 创建透视表
    pivot = monthly.unstack(level='month').fillna(0)

    # 确保所有月份都有列
    all_months = list(range(1, 13))
    for m in all_months:
        if m not in pivot.columns:
            pivot[m] = 0

    pivot = pivot[all_months]

    # 绘制热力图
    fig, ax = plt.subplots(figsize=(12, 6))

    im = ax.imshow(pivot.values, cmap='RdYlGn', aspect='auto', vmin=-15, vmax=15)

    # 设置标签
    ax.set_xticks(range(12))
    ax.set_xticklabels(['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
                       'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'])
    ax.set_yticks(range(len(pivot.index)))
    ax.set_yticklabels(pivot.index)

    # 添加数值标注
    for i in range(len(pivot.index)):
        for j in range(12):
            val = pivot.values[i, j]
            if not np.isnan(val):
                color = 'white' if abs(val) > 8 else 'black'
                ax.text(j, i, f'{val:.1f}', ha='center', va='center',
                       color=color, fontsize=9)

    ax.set_title('Monthly Returns (%)', fontsize=14, fontweight='bold')
    ax.set_xlabel('Month', fontsize=12)
    ax.set_ylabel('Year', fontsize=12)

    # 颜色条
    cbar = plt.colorbar(im, ax=ax)
    cbar.set_label('Return (%)', fontsize=10)

    plt.tight_layout()
    fig.savefig(output_path, dpi=150, bbox_inches='tight')
    plt.close(fig)

    return output_path


def plot_trade_distribution(trades_df: pd.DataFrame, output_path: Path) -> Path:
    """
    绘制交易盈亏分布

    Args:
        trades_df: 交易记录 (date, instrument, action, price, volume, amount, cost)
        output_path: 输出路径

    Returns:
        图表保存路径
    """
    if trades_df is None or trades_df.empty:
        return None

    df = trades_df.copy()

    # 分离买卖交易
    buy_trades = df[df['action'] == 'buy'].copy()
    sell_trades = df[df['action'] == 'sell'].copy()

    # 配对计算盈亏（简化版：按 instrument 分组计算）
    # 这里简单按每笔卖出计算收益
    if sell_trades.empty:
        return None

    # 计算每笔卖出的收益（简化：收盘价与买入价差）
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))

    # 左图：卖出收益分布
    if 'amount' in sell_trades.columns:
        returns = sell_trades['amount'].values  # 简化表示
        axes[0].hist(returns, bins=30, color='steelblue', edgecolor='white', alpha=0.7)
        axes[0].set_xlabel('Trade Amount', fontsize=11)
        axes[0].set_ylabel('Frequency', fontsize=11)
        axes[0].set_title('Sell Trade Distribution', fontsize=12, fontweight='bold')
        axes[0].grid(True, alpha=0.3)

    # 右图：买卖笔数对比
    trade_counts = df['action'].value_counts()
    colors = ['green' if x == 'buy' else 'red' for x in trade_counts.index]
    axes[1].bar(trade_counts.index, trade_counts.values, color=colors, edgecolor='white')
    axes[1].set_xlabel('Action', fontsize=11)
    axes[1].set_ylabel('Count', fontsize=11)
    axes[1].set_title('Buy vs Sell Trades', fontsize=12, fontweight='bold')
    axes[1].grid(True, alpha=0.3)

    plt.tight_layout()
    fig.savefig(output_path, dpi=150, bbox_inches='tight')
    plt.close(fig)

    return output_path


def plot_performance_summary(performance: Dict[str, Any], output_path: Path) -> Path:
    """
    绘制绩效指标摘要

    Args:
        performance: 绩效字典
        output_path: 输出路径

    Returns:
        图表保存路径
    """
    fig, ax = plt.subplots(figsize=(10, 6))

    metrics = [
        ('Annual Return', f"{performance.get('annual_return', 0)*100:.2f}%"),
        ('Sharpe Ratio', f"{performance.get('sharpe', 0):.2f}"),
        ('Max Drawdown', f"{performance.get('max_drawdown', 0)*100:.2f}%"),
        ('Win Rate', f"{performance.get('win_rate', 0)*100:.2f}%"),
        ('Total Return', f"{performance.get('total_return', 0)*100:.2f}%"),
        ('Total Trades', str(performance.get('total_trades', 0))),
    ]

    labels = [m[0] for m in metrics]
    values = [m[1] for m in metrics]

    # 创建条形图
    y_pos = np.arange(len(labels))
    bars = ax.barh(y_pos, [float(v.rstrip('%')) if '%' in v else float(v) for v in values], color='steelblue')

    # 添加数值标签
    for bar, val in zip(bars, values):
        ax.text(bar.get_width() + 0.5, bar.get_y() + bar.get_height()/2,
                val, va='center', fontsize=11)

    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=11)
    ax.set_xlabel('Value', fontsize=11)
    ax.set_title('Performance Summary', fontsize=14, fontweight='bold')
    ax.grid(True, alpha=0.3, axis='x')

    plt.tight_layout()
    fig.savefig(output_path, dpi=150, bbox_inches='tight')
    plt.close(fig)

    return output_path


def plot_signals_timeline(signals_df: pd.DataFrame, output_path: Path) -> Path:
    """
    绘制信号时间线

    Args:
        signals_df: 信号数据 (date, instrument, weight, score)
        output_path: 输出路径

    Returns:
        图表保存路径
    """
    if signals_df is None or signals_df.empty:
        return None

    df = signals_df.copy()
    df['date'] = pd.to_datetime(df['date'])

    # 统计每周调仓数量
    weekly_counts = df.groupby(df['date'].dt.strftime('%Y-%W')).size()

    fig, ax = plt.subplots(figsize=(12, 4))

    ax.bar(range(len(weekly_counts)), weekly_counts.values, color='steelblue', alpha=0.7)
    ax.set_xticks(range(len(weekly_counts)))
    ax.set_xticklabels(weekly_counts.index, rotation=45, fontsize=8)
    ax.set_xlabel('Week', fontsize=11)
    ax.set_ylabel('Number of Signals', fontsize=11)
    ax.set_title('Weekly Signal Distribution', fontsize=12, fontweight='bold')
    ax.grid(True, alpha=0.3, axis='y')

    plt.tight_layout()
    fig.savefig(output_path, dpi=150, bbox_inches='tight')
    plt.close(fig)

    return output_path


def generate_charts(exp_dir: Path, equity_df: pd.DataFrame = None,
                   trades_df: pd.DataFrame = None,
                   signals_df: pd.DataFrame = None,
                   performance: Dict[str, Any] = None) -> Dict[str, Path]:
    """
    生成所有图表

    Args:
        exp_dir: 实验目录
        equity_df: 净值数据
        trades_df: 交易记录
        signals_df: 信号数据
        performance: 绩效指标

    Returns:
        图表路径字典
    """
    charts_dir = exp_dir / "charts"
    charts_dir.mkdir(exist_ok=True)

    paths = {}

    # 1. 净值曲线 + 回撤
    if equity_df is not None and not equity_df.empty:
        path = plot_equity_curve(equity_df, charts_dir / "equity_curve.png")
        if path:
            paths['equity_curve'] = path

        # 2. 月度收益热力图
        path = plot_monthly_returns(equity_df, charts_dir / "monthly_returns.png")
        if path:
            paths['monthly_returns'] = path

    # 3. 交易分布
    if trades_df is not None and not trades_df.empty:
        path = plot_trade_distribution(trades_df, charts_dir / "trade_distribution.png")
        if path:
            paths['trade_distribution'] = path

    # 4. 绩效摘要
    if performance:
        path = plot_performance_summary(performance, charts_dir / "performance_summary.png")
        if path:
            paths['performance_summary'] = path

    # 5. 信号时间线
    if signals_df is not None and not signals_df.empty:
        path = plot_signals_timeline(signals_df, charts_dir / "signals_timeline.png")
        if path:
            paths['signals_timeline'] = path

    return paths
