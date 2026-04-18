"""
回测引擎

A 股模拟回测：
- T+1 交易
- 涨跌停约束
- 费用计算
- 净值计算
"""

from typing import Optional, Dict, List, Union
from dataclasses import dataclass
import pandas as pd
import numpy as np
import os
import sys

# 确保 backtest 目录在 path 中
_backtest_dir = os.path.dirname(os.path.abspath(__file__))
if _backtest_dir not in sys.path:
    sys.path.insert(0, _backtest_dir)

try:
    from .cost import CostConfig, calculate_trade_cost
    from .recorder import BacktestRecorder
except ImportError:
    # 直接运行时的导入
    from cost import CostConfig, calculate_trade_cost
    from recorder import BacktestRecorder


@dataclass
class BacktestConfig:
    """回测配置"""

    # 初始资金
    initial_capital: float = 10_000_000  # 1000 万

    # 费用
    cost_config: CostConfig = None

    # 约束
    enable_t1: bool = True  # T+1 约束
    enable_limit_up_filter: bool = True  # 涨跌停过滤

    # 执行
    execution_delay_days: int = 0  # 执行延迟（0=收盘价，T+1=下日开盘）
    execution_price: str = "close"  # close/open

    # 交易阈值（避免小额交易）
    min_trade_value: float = 1000  # 最小交易金额


class BacktestEngine:
    """回测引擎"""

    def __init__(self, config: BacktestConfig = None):
        if config is None:
            config = BacktestConfig()
        self.config = config

        if config.cost_config is None:
            config.cost_config = CostConfig()

        self.recorder = BacktestRecorder()
        self._reset()

    def _reset(self):
        """重置状态"""
        self.cash = self.config.initial_capital
        self.positions: Dict[str, dict] = {}  # {instrument: {volume, avg_cost}}
        self.holdable: set = set()  # 当日可卖的股票（T+1）
        self.current_date: Optional[str] = None

    def update_positions(
        self, target_weights: pd.Series, price_data: pd.DataFrame, date: str
    ):
        """
        更新持仓

        Args:
            target_weights: 目标权重 Series (index=instrument, value=weight)
            price_data: 价格数据 (index=instrument, columns=[close, open, ...])
            date: 交易日期
        """
        self.current_date = date

        # 计算当前持仓市值
        positions_value = sum(
            pos["volume"] * price_data.loc[inst, "close"]
            for inst, pos in self.positions.items()
            if inst in price_data.index
        )
        total_value = self.cash + positions_value

        if total_value <= 0:
            return

        # 获取涨跌停限制
        cannot_buy = set()
        cannot_sell = set()

        if self.config.enable_limit_up_filter and "pct_change" in price_data.columns:
            for inst in price_data.index:
                pct = float(price_data.loc[inst, "pct_change"])
                if pct >= 9.9:  # 涨停（ST股10%，普通股10%）
                    cannot_buy.add(inst)
                elif pct <= -9.9:  # 跌停
                    cannot_sell.add(inst)

        # 获取可交易标的（排除涨跌停）
        tradeable = set(target_weights.index) & set(price_data.index)
        tradeable -= cannot_buy  # 排除涨停不能买的

        # 归一化权重（只考虑可交易的）
        total_weight = sum(target_weights.loc[i] for i in tradeable)
        if total_weight <= 0:
            return

        # 执行调仓
        for inst in list(tradeable):
            if inst not in price_data.index:
                continue

            # 获取执行价格
            price = self._get_execution_price(inst, price_data)
            if price <= 0:
                continue

            # 目标市值
            norm_weight = target_weights.loc[inst] / total_weight
            target_value = total_value * norm_weight

            # 当前市值
            current_value = 0.0
            if inst in self.positions:
                current_value = self.positions[inst]["volume"] * price

            # 差额
            diff = target_value - current_value

            # 检查最小交易金额
            if abs(diff) < self.config.min_trade_value:
                continue

            # 买入
            if diff > 0:
                if inst in cannot_buy:
                    continue
                self._execute_trade(inst, 0, price, date, is_buy=True, diff=diff)
            # 卖出
            elif diff < 0:
                # 检查T+1
                if self.config.enable_t1 and inst not in self.holdable:
                    continue
                if inst in cannot_sell:
                    continue
                self._execute_trade(inst, 0, price, date, is_buy=False, diff=diff)

    def _get_execution_price(
        self, instrument: str, price_data: pd.DataFrame
    ) -> float:
        """获取执行价格"""
        if instrument not in price_data.index:
            return 0.0

        price_col = self.config.execution_price
        if price_col not in price_data.columns:
            price_col = "close"

        return float(price_data.loc[instrument, price_col])

    def _execute_trade(
        self,
        instrument: str,
        target_vol: int,
        price: float,
        date: str,
        is_buy: bool,
        diff: float = None,
    ):
        """
        执行单笔交易

        Args:
            instrument: 股票代码
            target_vol: 目标持仓量
            price: 成交价格
            date: 交易日期
            is_buy: 是否买入
            diff: 交易金额差额（用于计算实际交易量）
        """
        if price <= 0:
            return

        if is_buy:
            # 买入：从现金中扣除
            if diff is not None:
                amount = abs(diff)
            else:
                # 按目标持仓计算
                amount = target_vol * price

            # 扣除成本后的可用金额
            cost = calculate_trade_cost(
                amount, is_sell=False, config=self.config.cost_config
            )
            available = amount + cost

            if available > self.cash:
                # 资金不足，按实际可用资金买入
                available = self.cash
                cost = calculate_trade_cost(
                    available / (1 + self.config.cost_config.slippage_rate),
                    is_sell=False,
                    config=self.config.cost_config,
                )
                amount = available - cost
                if amount <= 0:
                    return

            # 计算实际买入量（手取整，A股100股一手）
            volume = int(amount / price / 100) * 100

            if volume < 100:
                return

            actual_amount = volume * price
            actual_cost = calculate_trade_cost(
                actual_amount, is_sell=False, config=self.config.cost_config
            )
            total_deduction = actual_amount + actual_cost

            if total_deduction > self.cash:
                # 重新计算能买的数量
                max_amount = self.cash / (
                    1
                    + self.config.cost_config.commission_rate
                    + self.config.cost_config.slippage_rate
                )
                volume = int(max_amount / price / 100) * 100
                if volume < 100:
                    return
                actual_amount = volume * price
                actual_cost = calculate_trade_cost(
                    actual_amount, is_sell=False, config=self.config.cost_config
                )
                total_deduction = actual_amount + actual_cost

            self.cash -= total_deduction

            # 更新持仓
            if instrument in self.positions:
                old_vol = self.positions[instrument]["volume"]
                old_cost = self.positions[instrument]["avg_cost"]
                total_cost = old_vol * old_cost + actual_amount
                new_vol = old_vol + volume
                self.positions[instrument]["volume"] = new_vol
                self.positions[instrument]["avg_cost"] = total_cost / new_vol
            else:
                self.positions[instrument] = {
                    "volume": volume,
                    "avg_cost": price,
                }

            # T+1: 买入当天不能卖，加入 holdable
            if self.config.enable_t1:
                self.holdable.add(instrument)

            # 记录交易
            self.recorder.record_trade(
                date=date,
                instrument=instrument,
                action="buy",
                price=price,
                volume=volume,
                amount=actual_amount,
                cost=actual_cost,
            )

        else:
            # 卖出
            if instrument not in self.positions:
                return

            current_pos = self.positions[instrument]
            current_vol = current_pos["volume"]

            if diff is not None:
                # 按金额计算卖出量
                amount = abs(diff)
                volume = min(int(amount / price / 100) * 100, current_vol)
            else:
                volume = min(target_vol, current_vol)

            if volume < 100:
                return

            actual_amount = volume * price
            actual_cost = calculate_trade_cost(
                actual_amount, is_sell=True, config=self.config.cost_config
            )

            self.cash += actual_amount - actual_cost

            # 更新持仓
            remaining = current_vol - volume
            if remaining >= 100:
                self.positions[instrument]["volume"] = remaining
            else:
                # 清除持仓
                del self.positions[instrument]
                # 从 holdable 中移除（下个交易日可重新买入）
                self.holdable.discard(instrument)

            # 记录交易
            self.recorder.record_trade(
                date=date,
                instrument=instrument,
                action="sell",
                price=price,
                volume=volume,
                amount=actual_amount,
                cost=actual_cost,
            )

    def _calculate_portfolio_value(self, price_data: pd.DataFrame) -> float:
        """计算当前组合市值"""
        positions_value = 0.0
        for inst, pos in self.positions.items():
            if inst in price_data.index:
                positions_value += pos["volume"] * price_data.loc[inst, "close"]

        return self.cash + positions_value

    def run(
        self,
        signals: Union[Dict[str, pd.Series], pd.DataFrame],
        price_data: Union[Dict[str, pd.DataFrame], pd.DataFrame],
        dates: List[str] = None,
    ) -> Dict[str, pd.DataFrame]:
        """
        运行回测

        Args:
            signals: 调仓信号
                   格式1: Dict[date, Series(instrument -> weight)]
                   格式2: pd.DataFrame (index=date, columns=instrument)
            price_data: 价格数据
                   格式1: Dict[date, DataFrame(index=instrument))]
                   格式2: pd.DataFrame (MultiIndex: date, instrument)
            dates: 日期列表（当使用 Dict 格式时需要）

        Returns:
            回测结果字典，包含 DataFrame
        """
        self._reset()
        self.recorder.clear()

        # 标准化信号格式
        if isinstance(signals, pd.DataFrame):
            # DataFrame 格式: index=date, columns=instrument
            signal_dict: Dict[str, Dict[str, float]] = {}
            for date in signals.index:
                signal_dict[str(date)] = {}
                for instrument in signals.columns:
                    weight = signals.loc[date, instrument]
                    if pd.notna(weight) and weight != 0:
                        signal_dict[str(date)][instrument] = float(weight)
        else:
            # Dict 格式: {date: Series}
            signal_dict = {}
            for date, series in signals.items():
                signal_dict[str(date)] = {}
                for instrument, weight in series.items():
                    if pd.notna(weight) and weight != 0:
                        signal_dict[str(date)][instrument] = float(weight)

        # 标准化价格数据格式
        if isinstance(price_data, dict):
            # Dict 格式: {date: DataFrame(index=instrument)}
            price_dict = {str(k): v for k, v in price_data.items()}
        else:
            # DataFrame 格式: MultiIndex (date, instrument) 或普通 index
            if isinstance(price_data.index, pd.MultiIndex):
                # MultiIndex 格式转换为 Dict
                price_dict = {}
                for (date, instrument), row in price_data.iterrows():
                    date_str = str(date)
                    if date_str not in price_dict:
                        price_dict[date_str] = {}
                    price_dict[date_str][instrument] = row.to_dict()
                # 转换为 DataFrames
                for date_str in price_dict:
                    price_dict[date_str] = pd.DataFrame(price_dict[date_str]).T
            else:
                # 普通 DataFrame 格式: index=instrument
                # 假设所有价格数据适用于所有日期
                price_dict = {}
                for date in signal_dict.keys():
                    price_dict[date] = price_data.copy()
                    # 确保 index 是字符串
                    price_dict[date].index = price_dict[date].index.astype(str)

        # 获取交易日期
        if dates is not None:
            trade_dates = [str(d) for d in dates]
        else:
            trade_dates = sorted(signal_dict.keys())

        # 添加 pct_change 列（如果缺失）
        for date in trade_dates:
            if date in price_dict:
                if "pct_change" not in price_dict[date].columns:
                    if "close" in price_dict[date].columns:
                        price_dict[date] = price_dict[date].copy()
                        price_dict[date]["pct_change"] = 0.0

        # 主循环
        for date in trade_dates:
            # 获取当日价格数据
            if date not in price_dict:
                continue

            date_price = price_dict[date]

            # 执行调仓
            if date in signal_dict and signal_dict[date]:
                target_weights = pd.Series(signal_dict[date])
                self.update_positions(target_weights, date_price, date)

            # 计算当日市值并记录
            positions_value = 0.0
            for inst, pos in self.positions.items():
                if inst in date_price.index:
                    positions_value += pos["volume"] * date_price.loc[inst, "close"]

            total_equity = self.cash + positions_value

            # 构建持仓 DataFrame
            if self.positions:
                positions_list = []
                for inst, pos in self.positions.items():
                    if inst in date_price.index:
                        current_price = date_price.loc[inst, "close"]
                        value = pos["volume"] * current_price
                        positions_list.append(
                            {
                                "instrument": inst,
                                "volume": pos["volume"],
                                "avg_cost": pos["avg_cost"],
                                "current_price": current_price,
                                "value": value,
                                "pnl": (current_price - pos["avg_cost"]) * pos["volume"],
                            }
                        )
                positions_df = pd.DataFrame(positions_list)
            else:
                positions_df = pd.DataFrame()

            # 记录
            self.recorder.record_equity(
                date=date,
                equity=total_equity,
                positions_value=positions_value,
                cash=self.cash,
            )
            self.recorder.record_position(date, positions_df)

        return self.get_results()

    def get_results(self) -> Dict[str, pd.DataFrame]:
        """获取回测结果"""
        return self.recorder.to_dataframes()

    def get_performance(self) -> Dict[str, float]:
        """计算绩效指标"""
        equity_df = self.recorder.to_dataframes().get("equity_curve", pd.DataFrame())

        if equity_df.empty:
            return {
                "annual_return": 0.0,
                "annual_vol": 0.0,
                "sharpe": 0.0,
                "max_drawdown": 0.0,
                "win_rate": 0.0,
                "total_return": 0.0,
                "total_trades": 0,
            }

        equity = equity_df.set_index("date")["equity"].sort_index()

        # 日收益率
        returns = equity.pct_change().dropna()

        # 年化收益率
        n_days = len(returns)
        if n_days > 0:
            total_return = (equity.iloc[-1] / equity.iloc[0]) - 1
            annual_return = (1 + total_return) ** (252 / n_days) - 1
        else:
            total_return = 0.0
            annual_return = 0.0

        # 年化波动率
        if n_days > 1:
            annual_vol = returns.std() * np.sqrt(252)
        else:
            annual_vol = 0.0

        # 夏普比率 (假设无风险利率为 3%)
        risk_free_rate = 0.03
        if annual_vol > 0:
            sharpe = (annual_return - risk_free_rate) / annual_vol
        else:
            sharpe = 0.0

        # 最大回撤
        cumulative = (1 + returns).cumprod()
        peak = cumulative.expanding().max()
        drawdown = (cumulative - peak) / peak
        max_drawdown = drawdown.min()

        # 胜率
        if n_days > 0:
            win_rate = (returns > 0).sum() / n_days
        else:
            win_rate = 0.0

        # 交易次数
        trades_df = self.recorder.to_dataframes().get("trades", pd.DataFrame())
        total_trades = len(trades_df) if not trades_df.empty else 0

        # 盈亏比
        if not trades_df.empty:
            buy_trades = trades_df[trades_df["action"] == "buy"]
            sell_trades = trades_df[trades_df["action"] == "sell"]
            avg_profit = (
                sell_trades["amount"].sum() / sell_trades["volume"].sum()
                if not sell_trades.empty and sell_trades["volume"].sum() > 0
                else 0
            )
            avg_loss = (
                buy_trades["amount"].sum() / buy_trades["volume"].sum()
                if not buy_trades.empty and buy_trades["volume"].sum() > 0
                else 0
            )
            profit_loss_ratio = avg_profit / avg_loss if avg_loss > 0 else 0
        else:
            profit_loss_ratio = 0.0

        return {
            "annual_return": annual_return,
            "annual_vol": annual_vol,
            "sharpe": sharpe,
            "max_drawdown": max_drawdown,
            "win_rate": win_rate,
            "total_return": total_return,
            "total_trades": total_trades,
            "profit_loss_ratio": profit_loss_ratio,
            "final_equity": equity.iloc[-1] if n_days > 0 else self.config.initial_capital,
        }

    def get_trade_summary(self) -> Dict[str, float]:
        """获取交易汇总统计"""
        trades_df = self.recorder.to_dataframes().get("trades", pd.DataFrame())

        if trades_df.empty:
            return {
                "total_trades": 0,
                "buy_trades": 0,
                "sell_trades": 0,
                "total_cost": 0.0,
                "avg_cost_per_trade": 0.0,
            }

        buy_trades = trades_df[trades_df["action"] == "buy"]
        sell_trades = trades_df[trades_df["action"] == "sell"]

        return {
            "total_trades": len(trades_df),
            "buy_trades": len(buy_trades),
            "sell_trades": len(sell_trades),
            "total_cost": trades_df["cost"].sum(),
            "avg_cost_per_trade": trades_df["cost"].mean(),
            "total_volume": trades_df["volume"].sum(),
            "total_amount": trades_df["amount"].sum(),
        }
