"""
统一回测脚本

支持参数化配置因子、模型、策略
默认使用最佳配置：AlphaPulse + QuantEdge (114因子) + LGBM + weekly_top5

Usage:
    python run_backtest.py                          # 使用默认配置
    python run_backtest.py --factor alpha158        # 使用 Alpha158 (158因子)
    python run_backtest.py --factor custom          # 使用 AlphaPulse + QuantEdge (114因子)
    python run_backtest.py --factor custom_combo    # Alpha158 + 自定义因子组合
    python run_backtest.py --model lgbm             # 指定模型（当前仅支持 LGBM）
    python run_backtest.py --strategy weekly_top5   # 指定策略
"""

import sys
import os
import argparse
from pathlib import Path
from datetime import datetime
import pandas as pd
import numpy as np
import json

# 项目路径
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from trading_system.common import setup_logger, log_section, log_step, log_result, log_table, ensure_standard_dirs
from trading_system.backtest import BacktestEngine, BacktestConfig
from trading_system.report_generator import generate_experiment_report
from trading_system.data import load_market_data
from trading_system.charts import generate_charts
from trading_system.config_loader import ConfigLoader, ConfigValidationError
from trading_system.labels import forward_close_return

# 实验存储路径（统一管理）
EXPERIMENT_STORE = project_root / "experiment_store"

# 默认参数
DEFAULT_CONFIG = {
    "factor": "custom",      # alpha158 / custom / custom_combo
    "model": "lgbm",         # 当前仅支持 lgbm
    "strategy": "weekly_top5",
    "top_n": 5,
    "train_start": "2021-01-01",
    "train_end": "2023-12-31",
    "valid_start": "2023-01-01",
    "valid_end": "2023-12-31",
    "test_start": "2024-01-01",
    "test_end": "2024-12-31",
    "initial_capital": 10_000_000,
}


def prepare_data_for_factors(df: pd.DataFrame) -> pd.DataFrame:
    """将 CSV 数据转换为因子计算需要的 MultiIndex DataFrame"""
    df = df.copy()
    df['date'] = pd.to_datetime(df['date'])
    df = df.set_index(['date', 'symbol'])
    df = df.rename(columns={
        'open': 'open', 'close': 'close', 'high': 'high',
        'low': 'low', 'volume': 'volume', 'amount': 'amount',
    })
    df = df.sort_index()
    return df


def load_factor_alpha158(data: pd.DataFrame, start: str, end: str) -> pd.DataFrame:
    """加载 Alpha158 因子（使用 qlib）"""
    from trading_system.qlib_setup import init_qlib, create_alpha158_dataset

    init_qlib()

    task = __import__('trading_system.config', fromlist=['TaskConfig', 'TaskType']).TaskConfig(
        task_type=__import__('trading_system.config', fromlist=['TaskType']).TaskType.CROSS_SECTIONAL,
        market="csi300",
        train_start=start, train_end=end,
        valid_start=start, valid_end=end,
        test_start=start, test_end=end,
    )
    dataset = create_alpha158_dataset(task)
    df_all = dataset.prepare("train", col_set=["feature"])
    features = df_all["feature"].copy()
    features = features.dropna(how="all", axis=1)
    if isinstance(features.index, pd.MultiIndex):
        features.index = features.index.set_names(["date", "symbol"])
    return features.sort_index()


def load_factor_custom(data: pd.DataFrame) -> pd.DataFrame:
    """计算 AlphaPulse + QuantEdge 自定义因子"""
    from trading_system.factors.alpha_pulse import AlphaPulseGenerator
    from trading_system.factors.quant_edge import QuantEdgeGenerator

    # AlphaPulse 因子
    alpha_pulse = AlphaPulseGenerator(data, use_turnover=False)
    alpha_factors = alpha_pulse.compute_all(flip_negative=True, include_rsrs=False)

    # QuantEdge 因子
    quant_edge = QuantEdgeGenerator(data)
    quant_factors = quant_edge.compute_all()

    # 合并
    all_factors = pd.concat([alpha_factors, quant_factors], axis=1)
    all_factors = all_factors.dropna(how='all', axis=0)
    return all_factors


def load_factor_combo(data: pd.DataFrame, start: str, end: str) -> pd.DataFrame:
    """组合因子：Alpha158 + 自定义因子"""
    # 加载 Alpha158
    alpha158 = load_factor_alpha158(data, start, end)

    # 计算自定义因子
    custom = load_factor_custom(data)

    # 对齐索引
    common_idx = alpha158.index.intersection(custom.index)
    alpha158_aligned = alpha158.loc[common_idx]
    custom_aligned = custom.loc[common_idx]

    # 合并
    combo = pd.concat([alpha158_aligned, custom_aligned], axis=1)
    return combo


def load_factors(factor_type: str, data: pd.DataFrame, start: str, end: str) -> pd.DataFrame:
    """根据类型加载因子"""
    if factor_type == "alpha158":
        return load_factor_alpha158(data, start, end)
    elif factor_type == "custom":
        return load_factor_custom(data)
    elif factor_type == "custom_combo":
        return load_factor_combo(data, start, end)
    else:
        raise ValueError(f"Unknown factor type: {factor_type}")


def train_lgbm(X_train, y_train, X_valid, y_valid, model_params: dict = None):
    """训练 LGBM 模型"""
    from lightgbm import LGBMRegressor

    if model_params is None:
        model_params = {}

    default_params = {
        "n_estimators": 200,
        "learning_rate": 0.05,
        "max_depth": 8,
        "num_leaves": 31,
        "min_child_samples": 20,
        "subsample": 0.8,
        "colsample_bytree": 0.8,
        "random_state": 42,
        "n_jobs": -1,
        "verbose": -1,
    }
    # 合并参数
    params = {**default_params, **model_params}

    model = LGBMRegressor(**params)
    model.fit(X_train, y_train, eval_set=[(X_valid, y_valid)], eval_metric='rmse')
    return model


def generate_signals_weekly_top5(predictions: pd.Series, top_n: int) -> pd.DataFrame:
    """生成 weekly_top5 策略信号（周二调仓，持仓 top_n）"""
    all_dates = sorted(predictions.index.get_level_values('date').unique())
    rebalance_dates = [d for d in all_dates if pd.Timestamp(d).day_name() == 'Tuesday']

    signals = []
    for date in rebalance_dates:
        day_pred = predictions.loc[pd.IndexSlice[date, :]].dropna()
        if day_pred.empty:
            continue

        day_pred = day_pred.sort_values(ascending=False)
        top_stocks = day_pred.head(top_n)
        weight = 1.0 / len(top_stocks)

        for inst, score in top_stocks.items():
            signals.append({
                'date': str(date)[:10],
                'instrument': inst,
                'weight': weight,
                'score': score,
            })

    return pd.DataFrame(signals)


def run_backtest(signals_df: pd.DataFrame, price_data: pd.DataFrame,
                 start: str, end: str, initial_capital: float) -> tuple:
    """运行回测"""
    # 准备价格数据
    price_data = price_data.copy()
    price_data['pct_change'] = price_data.groupby('symbol')['close'].pct_change() * 100
    price_data = price_data[(price_data['datetime'] >= start) & (price_data['datetime'] <= end)]

    # 转换信号格式
    signal_dict = {}
    for _, row in signals_df.iterrows():
        date_key = row['date']
        if date_key not in signal_dict:
            signal_dict[date_key] = {}
        signal_dict[date_key][row['instrument']] = row['weight']

    # 回测引擎
    bt_config = BacktestConfig(
        initial_capital=initial_capital,
        execution_price='close',
        enable_t1=True,
        enable_limit_up_filter=True,
        min_trade_value=1000,
    )
    engine = BacktestEngine(bt_config)

    backtest_dates = sorted(price_data['datetime'].unique())

    for date in backtest_dates:
        day_data = price_data[price_data['datetime'] == date]
        if day_data.empty:
            continue

        price_series = day_data.set_index('symbol')[['close', 'pct_change']]
        target_weights = pd.Series(signal_dict.get(str(date)[:10], {}))

        if not target_weights.empty:
            engine.update_positions(target_weights, price_series, str(date))

        positions_value = 0.0
        for inst, pos in engine.positions.items():
            if inst in price_series.index:
                positions_value += pos['volume'] * price_series.loc[inst, 'close']
        total_equity = engine.cash + positions_value

        engine.recorder.record_equity(
            date=str(date),
            equity=total_equity,
            positions_value=positions_value,
            cash=engine.cash,
        )

    return engine, engine.get_performance()


def main():
    from trading_system.legacy import print_legacy_notice

    print_legacy_notice()
    parser = argparse.ArgumentParser(
        description="统一回测脚本 - 支持参数化配置因子、模型、策略",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python run_backtest.py                           # 使用最佳配置
  python run_backtest.py --factor alpha158          # 使用 Alpha158
  python run_backtest.py --factor custom            # 使用自定义因子
  python run_backtest.py --factor custom_combo      # 组合因子
  python run_backtest.py --top-n 10                 # 持仓 10 只
  python run_backtest.py --train-start 2020-01-01  # 自定义训练区间
        """
    )

    # 因子选择
    parser.add_argument("--factor", "-f", default=DEFAULT_CONFIG["factor"],
                        choices=["alpha158", "custom", "custom_combo"],
                        help="因子类型: alpha158(158) / custom(114) / custom_combo(272)")

    # 模型选择
    parser.add_argument("--model", "-m", default=DEFAULT_CONFIG["model"],
                        choices=["lgbm"],
                        help="模型类型: lgbm")

    # 策略选择
    parser.add_argument("--strategy", "-s", default=DEFAULT_CONFIG["strategy"],
                        choices=["weekly_top5"],
                        help="策略类型: weekly_top5")

    # 持仓数量
    parser.add_argument("--top-n", "-n", type=int, default=DEFAULT_CONFIG["top_n"],
                        help=f"持仓数量 (默认: {DEFAULT_CONFIG['top_n']})")

    # 时间参数
    parser.add_argument("--train-start", default=DEFAULT_CONFIG["train_start"])
    parser.add_argument("--train-end", default=DEFAULT_CONFIG["train_end"])
    parser.add_argument("--test-start", default=DEFAULT_CONFIG["test_start"])
    parser.add_argument("--test-end", default=DEFAULT_CONFIG["test_end"])

    # 资金
    parser.add_argument("--capital", type=float, default=DEFAULT_CONFIG["initial_capital"])

    # 配置文件
    parser.add_argument("--config", "-c", type=str, default=None,
                        help="配置文件路径 (默认: configs/best.json)")
    parser.add_argument("--save-config", type=str, default=None,
                        help="保存当前配置到指定路径")

    args = parser.parse_args()

    # 加载配置
    try:
        if args.config:
            loader = ConfigLoader(args.config)
        else:
            loader = ConfigLoader()  # 默认 configs/best.json
        config = loader.load()
    except FileNotFoundError as e:
        print(f"ERROR: {e}")
        print("Please specify a config file with --config or create configs/best.json")
        return 1
    except ConfigValidationError as e:
        print(f"ERROR: {e}")
        return 1

    print(
        "\n[LEGACY WARNING] run_backtest.py is retained for compatibility only. "
        "Its historical results are not a formal factor/model research baseline "
        "until the unified artifact pipeline migration is complete."
    )

    # 命令行参数覆盖配置
    if args.factor:
        config.factor_type = args.factor
    if args.top_n:
        config.top_n = args.top_n
    if args.train_start:
        config.train_start = args.train_start
    if args.train_end:
        config.train_end = args.train_end
    if args.test_start:
        config.test_start = args.test_start
    if args.test_end:
        config.test_end = args.test_end
    if args.capital:
        config.initial_capital = args.capital

    # 保存配置（如果指定）
    if args.save_config:
        config_dict = config.to_dict()
        with open(args.save_config, 'w', encoding='utf-8') as f:
            json.dump(config_dict, f, indent=2, ensure_ascii=False)
        print(f"Config saved to {args.save_config}")

    # 创建实验目录
    exp_id = f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    exp_dir = EXPERIMENT_STORE / exp_id
    exp_dir.mkdir(parents=True, exist_ok=True)

    logger = setup_logger("backtest")
    log_section(logger, f"Backtest: {config.factor_type} + {config.model_type} + {config.strategy_type}")

    # 保存实验配置
    config_dict = config.to_dict()
    config_dict["run_id"] = exp_id
    config_dict["entrypoint_status"] = "legacy_untrusted_until_pipeline_migration"
    with open(exp_dir / "config.json", 'w', encoding='utf-8') as f:
        json.dump(config_dict, f, indent=2, ensure_ascii=False)

    log_result(logger, "Run ID", exp_id)
    log_result(logger, "Factor", config.factor_type)
    log_result(logger, "Model", config.model_type)
    log_result(logger, "Strategy", config.strategy_type)
    log_result(logger, "Top N", config.top_n)

    # 1. 加载数据
    log_section(logger, "Step 1: Loading Data")
    df = load_market_data()
    log_result(logger, "Records", len(df))
    log_result(logger, "Symbols", df['symbol'].nunique())

    data = prepare_data_for_factors(df)
    data = data[(data.index.get_level_values('date') >= config.train_start) &
                (data.index.get_level_values('date') <= config.test_end)]

    # 2. 加载因子
    log_section(logger, "Step 2: Loading Factors")
    try:
        factors = load_factors(config.factor_type, data, config.train_start, config.test_end)
        log_result(logger, "Features", factors.shape[1])
    except Exception as e:
        log_step(logger, "Error", str(e))
        print(f"Factor loading failed: {e}")
        return 1

    # 3. 计算标签
    log_section(logger, "Step 3: Computing Labels")
    # Canonical direction: close[t+5] / close[t] - 1. The previous
    # pct_change(-5) implementation computed the inverse-looking quantity and
    # could silently reverse the research conclusion.
    label_series = forward_close_return(data, horizon=5)
    label_series = label_series.dropna()
    label_series.name = 'label'
    log_result(logger, "Labels", len(label_series))

    # 4. 对齐数据
    log_section(logger, "Step 4: Aligning Data")
    common_idx = factors.index.intersection(label_series.index)
    aligned_factors = factors.loc[common_idx]
    aligned_label = label_series.loc[common_idx]
    log_result(logger, "Aligned", len(common_idx))

    # 5. 训练模型
    log_section(logger, "Step 5: Training Model")

    dates = pd.DatetimeIndex(aligned_factors.index.get_level_values('date'))
    valid_start = pd.Timestamp(config.valid_start)
    valid_end = pd.Timestamp(config.valid_end)
    pre_valid_dates = dates[dates < valid_start].unique().sort_values()
    purge_dates = pre_valid_dates[-5:] if len(pre_valid_dates) >= 5 else pre_valid_dates[:0]
    train_mask = (
        (dates >= pd.Timestamp(config.train_start))
        & (dates <= pd.Timestamp(config.train_end))
        & (dates < valid_start)
        & ~dates.isin(purge_dates)
    )
    valid_mask = (dates >= valid_start) & (dates <= valid_end)

    X_train = aligned_factors[train_mask].copy()
    y_train = aligned_label.reindex(X_train.index).dropna()
    common_train = X_train.index.intersection(y_train.index)
    X_train = X_train.loc[common_train]
    y_train = y_train.loc[common_train]

    X_valid = aligned_factors[valid_mask].copy()
    y_valid = aligned_label.reindex(X_valid.index).dropna()
    common_valid = X_valid.index.intersection(y_valid.index)
    X_valid = X_valid.loc[common_valid]
    y_valid = y_valid.loc[common_valid]

    # Tree models can consume individual missing values; only discard rows
    # where every feature is missing. This keeps the feature-library schema
    # stable instead of changing columns independently per split.
    X_train = X_train.loc[~X_train.isna().all(axis=1)]
    y_train = y_train.reindex(X_train.index)
    X_valid = X_valid.loc[~X_valid.isna().all(axis=1)]
    y_valid = y_valid.reindex(X_valid.index)

    log_result(logger, "Train", len(X_train))
    log_result(logger, "Valid", len(X_valid))
    log_result(logger, "Purged dates", len(purge_dates))

    if len(X_train) == 0 or len(X_valid) == 0:
        print("ERROR: No training or validation samples!")
        return 1

    model = train_lgbm(X_train, y_train, X_valid, y_valid, config.model_params)
    log_result(logger, "Model", "LGBM trained")

    # 计算验证集 IC
    pred = model.predict(X_valid)
    from scipy.stats import spearmanr
    corr, _ = spearmanr(pred, y_valid)
    log_result(logger, "Validation IC", f"{corr:.4f}")

    # 6. 生成预测
    log_section(logger, "Step 6: Generating Predictions")
    test_mask = aligned_factors.index.get_level_values('date') >= config.test_start
    X_test = aligned_factors[test_mask].copy()
    X_test = X_test.loc[~X_test.isna().all(axis=1)]
    predictions = model.predict(X_test)
    pred_series = pd.Series(predictions, index=X_test.index, name='prediction')
    log_result(logger, "Predictions", len(pred_series))

    # 7. 生成信号
    log_section(logger, "Step 7: Generating Signals")
    signals_df = generate_signals_weekly_top5(pred_series, config.top_n)
    log_result(logger, "Signals", len(signals_df))

    if signals_df.empty:
        print("No signals generated!")
        return 1

    # 8. 回测
    log_section(logger, "Step 8: Running Backtest")
    price_data = data.reset_index()
    price_data = price_data.rename(columns={'date': 'datetime'})
    engine, performance = run_backtest(signals_df, price_data, config.test_start, config.test_end, config.initial_capital)

    # 9. 显示结果
    log_section(logger, "Performance")
    log_table(logger, ["Metric", "Value"], [
        ["Annual Return", f"{performance['annual_return']*100:.2f}%"],
        ["Sharpe", f"{performance['sharpe']:.2f}"],
        ["Max Drawdown", f"{performance['max_drawdown']*100:.2f}%"],
        ["Win Rate", f"{performance['win_rate']*100:.2f}%"],
        ["Total Trades", f"{performance['total_trades']}"],
    ])

    # 10. 保存结果
    log_section(logger, "Step 9: Saving Results")

    # 生成报告
    report_config = {
        "strategy": f"{config.strategy_type}_{config.factor_type}",
        "factor_set": config.factor_type,
        "model": config.model_type,
        "backtest_start": config.test_start,
        "backtest_end": config.test_end,
        "initial_capital": config.initial_capital,
        "n_features": factors.shape[1],
        "top_n": config.top_n,
    }
    report_path = generate_experiment_report(exp_dir, report_config, backtest_results={"performance": performance})
    log_result(logger, "Report", str(report_path))

    # 保存结果文件并获取数据用于绘图
    results = engine.get_results()
    equity_df = results.get("equity_curve", pd.DataFrame())
    trades_df = results.get("trades", pd.DataFrame())

    if not equity_df.empty:
        equity_df.to_csv(exp_dir / "equity_curve.csv", index=False)
    if not trades_df.empty:
        trades_df.to_csv(exp_dir / "trades.csv", index=False)
    signals_df.to_csv(exp_dir / "signals.csv", index=False)

    # 保存模型
    import pickle
    with open(exp_dir / "model.pkl", 'wb') as f:
        pickle.dump(model, f)

    # 保存因子列表
    with open(exp_dir / "factor_list.txt", 'w', encoding='utf-8') as f:
        for i, col in enumerate(factors.columns):
            f.write(f"{i+1}. {col}\n")

    # 10. 生成图表
    log_section(logger, "Step 10: Generating Charts")

    chart_paths = generate_charts(
        exp_dir=exp_dir,
        equity_df=equity_df if not equity_df.empty else None,
        trades_df=trades_df if not trades_df.empty else None,
        signals_df=signals_df,
        performance=performance,
    )

    log_result(logger, "Charts generated", len(chart_paths))
    for name, path in chart_paths.items():
        log_result(logger, name, path.name)

    # 更新 latest 链接
    latest_link = EXPERIMENT_STORE / "latest"
    try:
        # 先删除现有的 latest（无论是符号链接还是目录）
        if latest_link.is_symlink():
            latest_link.unlink()
        elif latest_link.exists():
            import shutil
            # 如果是目录，删除它
            shutil.rmtree(latest_link)
        # 创建符号链接
        latest_link.symlink_to(exp_dir, target_is_directory=True)
        logger.info(f"Updated latest symlink to {exp_dir.name}")
    except OSError as e:
        # Windows 上符号链接可能失败（需要管理员权限或开发者模式）
        # 使用复制替代方案
        import shutil
        logger.warning(f"Cannot create symlink (WinError {e.winerror if hasattr(e, 'winerror') else 'N/A'}): {e}")
        logger.info("Falling back to directory copy")
        if latest_link.exists():
            shutil.rmtree(latest_link)
        shutil.copytree(exp_dir, latest_link, dirs_exist_ok=True)
        logger.info(f"Copied results to latest (symlink not available)")

    log_section(logger, "Complete")
    log_result(logger, "Results", str(exp_dir))
    log_result(logger, "Report", str(exp_dir / "report.md"))

    return exp_dir


if __name__ == "__main__":
    result = main()
    if result:
        print(f"\nReport: {result / 'report.md'}")
