"""
使用自定义因子（AlphaPulse + QuantEdge）训练模型并回测

使用本地 CSV 数据直接计算因子
"""

import sys
import os
from pathlib import Path
from datetime import datetime
import pandas as pd
import numpy as np

# 项目路径
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from trading_system.common import setup_logger, log_section, log_step, log_result, log_table, ensure_standard_dirs
from trading_system.backtest import BacktestEngine, BacktestConfig
from trading_system.report_generator import generate_experiment_report
from trading_system.data import load_market_data

# 回测参数
BACKTEST_START = "2024-01-01"
BACKTEST_END = "2024-12-31"
INITIAL_CAPITAL = 10_000_000

# 训练参数
TRAIN_START = "2021-01-01"
TRAIN_END = "2023-12-31"
VALID_START = "2023-01-01"
VALID_END = "2023-12-31"
TEST_START = "2024-01-01"
TEST_END = "2024-12-31"


def prepare_data_for_factors(df: pd.DataFrame) -> pd.DataFrame:
    """
    将 CSV 数据转换为因子计算需要的 MultiIndex DataFrame

    Args:
        df: CSV 数据 (date, open, close, high, low, volume, amount, symbol)

    Returns:
        MultiIndex DataFrame (datetime, instrument)
    """
    # 转换日期格式
    df = df.copy()
    df['date'] = pd.to_datetime(df['date'])

    # 设置 MultiIndex
    df = df.set_index(['date', 'symbol'])

    # 确保列名正确
    df = df.rename(columns={
        'open': 'open',
        'close': 'close',
        'high': 'high',
        'low': 'low',
        'volume': 'volume',
        'amount': 'amount',
    })

    df = df.sort_index()
    return df


def main():
    """主函数"""
    logger = setup_logger("custom_factors_backtest")
    log_section(logger, "Custom Factors (AlphaPulse + QuantEdge) Backtest")

    # 创建实验目录
    exp_dir = project_root / "experiment_store" / f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}_custom"
    exp_dir.mkdir(parents=True, exist_ok=True)
    ensure_standard_dirs()

    # 1. 加载本地数据
    log_section(logger, "Step 1: Loading Local Data")
    df = load_market_data()
    log_result(logger, "Total records", len(df))
    log_result(logger, "Total symbols", df['symbol'].nunique())

    # 转换数据格式
    data = prepare_data_for_factors(df)
    log_result(logger, "Data shape", str(data.shape))

    # 筛选日期范围
    data = data[(data.index.get_level_values('date') >= TRAIN_START) &
                (data.index.get_level_values('date') <= TEST_END)]
    log_result(logger, "Filtered shape", str(data.shape))

    # 2. 计算自定义因子
    log_section(logger, "Step 2: Computing Custom Factors")

    try:
        # 计算 AlphaPulse 因子
        log_step(logger, "Computing AlphaPulse factors", "")
        from trading_system.factors.alpha_pulse import AlphaPulseGenerator

        alpha_pulse = AlphaPulseGenerator(data, use_turnover=False)
        alpha_factors = alpha_pulse.compute_all(flip_negative=True, include_rsrs=False)
        log_result(logger, "AlphaPulse factors", alpha_factors.shape[1])

        # 计算 QuantEdge 因子
        log_step(logger, "Computing QuantEdge factors", "")
        from trading_system.factors.quant_edge import QuantEdgeGenerator

        quant_edge = QuantEdgeGenerator(data)
        quant_factors = quant_edge.compute_all()
        log_result(logger, "QuantEdge factors", quant_factors.shape[1])

        # 合并因子
        all_factors = pd.concat([alpha_factors, quant_factors], axis=1)
        all_factors = all_factors.dropna(how='all', axis=0)
        log_result(logger, "Total custom factors", all_factors.shape[1])

    except Exception as e:
        print(f"Custom factor computation failed: {e}")
        import traceback
        traceback.print_exc()
        return 1

    # 3. 计算标签（未来5日收益率）
    log_section(logger, "Step 3: Computing Labels")
    label_series = data['close'].unstack('symbol').pct_change(-5).stack('symbol')
    label_series = label_series.dropna()
    label_series.name = 'label'
    log_result(logger, "Label samples", len(label_series))

    # 4. 对齐数据
    log_section(logger, "Step 4: Aligning Data")

    # 对齐因子和标签
    common_idx = all_factors.index.intersection(label_series.index)
    aligned_factors = all_factors.loc[common_idx]
    aligned_label = label_series.loc[common_idx]

    log_result(logger, "Aligned samples", len(common_idx))
    log_result(logger, "Aligned features", aligned_factors.shape[1])

    # 5. 训练模型
    log_section(logger, "Step 5: Training LGBM Model")

    # 分割数据
    train_mask = aligned_factors.index.get_level_values('date') <= TRAIN_END
    valid_mask = (aligned_factors.index.get_level_values('date') > VALID_START) & \
                 (aligned_factors.index.get_level_values('date') <= VALID_END)

    X_train = aligned_factors[train_mask].dropna()
    y_train = aligned_label.reindex(X_train.index).dropna()
    common_train = X_train.index.intersection(y_train.index)
    X_train = X_train.loc[common_train]
    y_train = y_train.loc[common_train]

    X_valid = aligned_factors[valid_mask].dropna()
    y_valid = aligned_label.reindex(X_valid.index).dropna()
    common_valid = X_valid.index.intersection(y_valid.index)
    X_valid = X_valid.loc[common_valid]
    y_valid = y_valid.loc[common_valid]

    log_result(logger, "Train samples", len(X_train))
    log_result(logger, "Valid samples", len(X_valid))

    if len(X_train) == 0 or len(X_valid) == 0:
        print("ERROR: No training or validation samples!")
        return 1

    # 训练
    from lightgbm import LGBMRegressor

    model = LGBMRegressor(
        n_estimators=200,
        learning_rate=0.05,
        max_depth=8,
        num_leaves=63,
        min_child_samples=50,
        subsample=0.8,
        colsample_bytree=0.8,
        random_state=42,
        n_jobs=-1,
        verbose=-1,
    )

    model.fit(X_train, y_train, eval_set=[(X_valid, y_valid)], eval_metric='rmse')
    log_result(logger, "Model trained", "LGBM")

    # 计算验证集 IC
    pred = model.predict(X_valid)
    from scipy.stats import spearmanr
    corr, _ = spearmanr(pred, y_valid)
    log_result(logger, "Validation Spearman", f"{corr:.4f}")

    # 6. 生成预测
    log_section(logger, "Step 6: Generating Predictions")

    test_mask = aligned_factors.index.get_level_values('date') >= TEST_START
    X_test = aligned_factors[test_mask].dropna()
    predictions = model.predict(X_test)

    pred_series = pd.Series(predictions, index=X_test.index, name='prediction')
    log_result(logger, "Predictions", len(pred_series))

    # 7. 生成信号
    log_section(logger, "Step 7: Generating Signals")

    all_dates = sorted(pred_series.index.get_level_values('date').unique())
    rebalance_dates = [d for d in all_dates if pd.Timestamp(d).day_name() == 'Tuesday']

    log_result(logger, "Rebalance days", len(rebalance_dates))

    signals = []
    for date in rebalance_dates:
        day_pred = pred_series.loc[pd.IndexSlice[date, :]].dropna()
        if day_pred.empty:
            continue

        day_pred = day_pred.sort_values(ascending=False)
        top_stocks = day_pred.head(5)
        weight = 1.0 / len(top_stocks)

        for inst, score in top_stocks.items():
            signals.append({
                'date': str(date)[:10],
                'instrument': inst,
                'weight': weight,
                'score': score,
            })

    signals_df = pd.DataFrame(signals)
    log_result(logger, "Total signals", len(signals_df))

    if signals_df.empty:
        print("No signals generated!")
        return 1

    # 8. 回测
    log_section(logger, "Step 8: Running Backtest")

    # 准备价格数据
    price_data = data.reset_index()
    price_data = price_data.rename(columns={'date': 'datetime'})
    price_data = price_data.sort_values(['symbol', 'datetime'])
    price_data['pct_change'] = price_data.groupby('symbol')['close'].pct_change() * 100

    # 筛选回测区间
    price_data = price_data[(price_data['datetime'] >= TEST_START) & (price_data['datetime'] <= TEST_END)]

    # 转换信号格式
    signal_dict = {}
    for _, row in signals_df.iterrows():
        date_key = row['date']
        if date_key not in signal_dict:
            signal_dict[date_key] = {}
        signal_dict[date_key][row['instrument']] = row['weight']

    # 回测引擎
    bt_config = BacktestConfig(
        initial_capital=INITIAL_CAPITAL,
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

    performance = engine.get_performance()

    # 9. 显示结果
    log_section(logger, "Performance")
    log_table(logger, ["Metric", "Value"], [
        ["Annual Return", f"{performance['annual_return']*100:.2f}%"],
        ["Annual Volatility", f"{performance['annual_vol']*100:.2f}%"],
        ["Sharpe Ratio", f"{performance['sharpe']:.2f}"],
        ["Max Drawdown", f"{performance['max_drawdown']*100:.2f}%"],
        ["Win Rate", f"{performance['win_rate']*100:.2f}%"],
        ["Total Return", f"{performance['total_return']*100:.2f}%"],
        ["Total Trades", f"{performance['total_trades']}"],
        ["Profit/Loss Ratio", f"{performance.get('profit_loss_ratio', 0):.2f}"],
    ])

    # 10. 保存结果
    log_section(logger, "Step 9: Saving Results")

    config = {
        "strategy": "weekly_top5_custom_factors",
        "factor_set": f"AlphaPulse + QuantEdge ({all_factors.shape[1]} factors)",
        "model": "LGBM_regression",
        "backtest_start": TEST_START,
        "backtest_end": TEST_END,
        "initial_capital": INITIAL_CAPITAL,
        "rebalance_freq": "weekly_tuesday",
        "n_features": all_factors.shape[1],
    }

    report_path = generate_experiment_report(
        exp_dir=exp_dir,
        config=config,
        backtest_results={"performance": performance},
    )
    log_result(logger, "Report saved", str(report_path))

    # 保存文件
    results = engine.get_results()
    if "equity_curve" in results and not results["equity_curve"].empty:
        results["equity_curve"].to_csv(exp_dir / "equity_curve.csv", index=False)
    if "trades" in results and not results["trades"].empty:
        results["trades"].to_csv(exp_dir / "trades.csv", index=False)
    signals_df.to_csv(exp_dir / "signals.csv", index=False)

    # 保存模型
    import pickle
    with open(exp_dir / "model.pkl", 'wb') as f:
        pickle.dump(model, f)

    # 保存因子列表
    with open(exp_dir / "factor_list.txt", 'w') as f:
        for i, col in enumerate(all_factors.columns):
            f.write(f"{i+1}. {col}\n")

    log_section(logger, "Complete")
    log_result(logger, "Results", str(exp_dir))

    return exp_dir


if __name__ == "__main__":
    result = main()
    if result:
        print(f"\nReport: {result}/report.md")