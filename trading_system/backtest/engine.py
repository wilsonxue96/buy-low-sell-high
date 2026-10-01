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
    from ..contracts.panel import TradabilityPanel
    from .tradability import build_tradability_panel
except ImportError:
    # 直接运行时的导入
    from cost import CostConfig, calculate_trade_cost
    from recorder import BacktestRecorder
    TradabilityPanel = None
    build_tradability_panel = None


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

    # Execution contract fields mirrored from ExecutionSpec.
    lot_size: int = 100
    missing_price_policy: str = "skip"
    max_participation_rate: float | None = None

    def __post_init__(self) -> None:
        if self.lot_size < 1:
            raise ValueError("lot_size must be positive")
        if self.missing_price_policy not in {"skip", "fail"}:
            raise ValueError("missing_price_policy must be 'skip' or 'fail'")
        if self.max_participation_rate is not None and not 0 < self.max_participation_rate <= 1:
            raise ValueError("max_participation_rate must be in (0, 1]")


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
        self,
        target_weights: pd.Series,
        price_data: pd.DataFrame,
        date: str,
        tradability: pd.DataFrame | None = None,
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
            pos["volume"] * self._get_valuation_price(inst, price_data, pos)
            for inst, pos in self.positions.items()
            if inst in price_data.index or pos.get("last_price") is not None
        )
        total_value = self.cash + positions_value

        if total_value <= 0:
            return

        # 获取涨跌停限制
        cannot_buy = set()
        cannot_sell = set()
        unavailable = set()

        if tradability is not None:
            tradability_index = set(tradability.index.astype(str))
            for inst, row in tradability.iterrows():
                if not bool(row.get("price_available", False)):
                    unavailable.add(inst)
                if not bool(row.get("can_buy", False)):
                    cannot_buy.add(inst)
                if not bool(row.get("can_sell", False)):
                    cannot_sell.add(inst)
            # A required point-in-time row cannot be silently interpreted as
            # tradable.  Missing state is an unavailable execution row.
            for inst in set(self.positions) | set(target_weights.index):
                if inst in price_data.index and str(inst) not in tradability_index:
                    unavailable.add(inst)
                    self.recorder.record_constraint(date, str(inst), "rebalance", "missing_tradability")

        if tradability is None and self.config.enable_limit_up_filter and "pct_change" in price_data.columns:
            for inst in price_data.index:
                pct = float(price_data.loc[inst, "pct_change"])
                if pd.isna(pct):
                    continue
                if pct >= 9.9:  # 涨停（ST股10%，普通股10%）
                    cannot_buy.add(inst)
                elif pct <= -9.9:  # 跌停
                    cannot_sell.add(inst)

        # 归一化目标权重。旧持仓不在新信号中时，隐含目标权重为 0，
        # 否则调仓会永远无法卖出被淘汰的股票。
        target_weights = target_weights.astype(float).fillna(0.0)
        target_weights = target_weights.clip(lower=0.0)
        missing_targets = set(target_weights.index) - set(price_data.index)
        if missing_targets and self.config.missing_price_policy == "fail":
            raise RuntimeError(
                f"missing execution prices for target instruments on {date}: "
                f"{sorted(map(str, missing_targets))}"
            )
        for inst in sorted(missing_targets, key=str):
            self.recorder.record_constraint(date, str(inst), "rebalance", "missing_price")
        buy_candidates = {
            inst
            for inst in target_weights.index
            if inst in price_data.index and inst not in cannot_buy and target_weights.loc[inst] > 0
        }
        requested_weight = float(target_weights[target_weights > 0].sum())
        # Target weights are absolute portfolio weights. Preserve a cash
        # buffer when the strategy intentionally returns weights below 1.0;
        # normalize only malformed legacy signals whose sum exceeds 1.0.
        weight_scale = max(1.0, requested_weight)

        all_candidates = sorted(
            (set(self.positions) | set(target_weights.index)) & set(price_data.index)
        )
        target_values: dict[str, float] = {}
        for inst in all_candidates:
            price = self._get_execution_price(inst, price_data)
            if price <= 0 or inst in unavailable:
                if price <= 0 and self.config.missing_price_policy == "fail":
                    raise RuntimeError(f"missing or invalid execution price for {inst} on {date}")
                if inst in unavailable:
                    self.recorder.record_constraint(date, inst, "rebalance", "missing_price")
                continue
            if (
                inst in cannot_buy
                and inst in self.positions
                and float(target_weights.get(inst, 0.0)) > 0
            ):
                # A held limit-up stock cannot be bought or sold; maintain it.
                target_values[inst] = self.positions[inst]["volume"] * price
            elif inst in buy_candidates:
                target_values[inst] = total_value * float(target_weights.loc[inst]) / weight_scale
            else:
                target_values[inst] = 0.0

        # Sell first so released cash can fund the new target portfolio.
        for inst in all_candidates:
            price = self._get_execution_price(inst, price_data)
            if price <= 0 or inst not in self.positions:
                continue
            diff = target_values.get(inst, 0.0) - self.positions[inst]["volume"] * price
            if diff >= -self.config.min_trade_value:
                continue
            if self.config.enable_t1 and inst not in self.holdable:
                self.recorder.record_constraint(date, inst, "sell", "t1_hold")
                continue
            if inst in cannot_sell:
                self.recorder.record_constraint(date, inst, "sell", "cannot_sell")
                continue
            self._execute_trade(
                inst,
                0,
                price,
                date,
                is_buy=False,
                diff=diff,
                max_volume=self._max_participation_volume(inst, price_data),
            )

        # Buy/increase after sales. Recalculate cash availability inside
        # _execute_trade, while target values remain based on opening equity.
        for inst in all_candidates:
            price = self._get_execution_price(inst, price_data)
            if price <= 0 or inst not in target_values or inst in cannot_buy or inst in unavailable:
                if inst in cannot_buy and target_values.get(inst, 0.0) > 0:
                    self.recorder.record_constraint(date, inst, "buy", "cannot_buy")
                continue
            current_value = (
                self.positions[inst]["volume"] * price if inst in self.positions else 0.0
            )
            diff = target_values[inst] - current_value
            if diff <= self.config.min_trade_value:
                continue
            self._execute_trade(
                inst,
                0,
                price,
                date,
                is_buy=True,
                diff=diff,
                max_volume=self._max_participation_volume(inst, price_data),
            )

    def _max_participation_volume(self, instrument: str, price_data: pd.DataFrame) -> int | None:
        rate = self.config.max_participation_rate
        if rate is None or "volume" not in price_data.columns or instrument not in price_data.index:
            return None
        volume = pd.to_numeric(price_data.loc[instrument, "volume"], errors="coerce")
        if pd.isna(volume) or volume <= 0:
            return 0
        return int(float(volume) * rate / self.config.lot_size) * self.config.lot_size

    def _get_execution_price(
        self, instrument: str, price_data: pd.DataFrame
    ) -> float:
        """获取执行价格"""
        if instrument not in price_data.index:
            return 0.0

        price_col = self.config.execution_price
        if price_col not in price_data.columns:
            price_col = "close"

        value = pd.to_numeric(price_data.loc[instrument, price_col], errors="coerce")
        return float(value) if pd.notna(value) and np.isfinite(value) and value > 0 else 0.0

    @staticmethod
    def _get_valuation_price(
        instrument: str,
        price_data: pd.DataFrame,
        position: dict,
    ) -> float:
        if instrument in price_data.index and "close" in price_data.columns:
            value = pd.to_numeric(price_data.loc[instrument, "close"], errors="coerce")
            if pd.notna(value) and np.isfinite(value) and value > 0:
                position["last_price"] = float(value)
                return float(value)
        return float(position.get("last_price", position.get("avg_cost", 0.0)))

    def _execute_trade(
        self,
        instrument: str,
        target_vol: int,
        price: float,
        date: str,
        is_buy: bool,
        diff: float = None,
        max_volume: int | None = None,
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
            volume = int(amount / price / self.config.lot_size) * self.config.lot_size
            if max_volume is not None:
                volume = min(volume, max_volume)

            if volume < self.config.lot_size:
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
                volume = int(max_amount / price / self.config.lot_size) * self.config.lot_size
                if max_volume is not None:
                    volume = min(volume, max_volume)
                if volume < self.config.lot_size:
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
                self.positions[instrument]["last_price"] = price
            else:
                self.positions[instrument] = {
                    "volume": volume,
                    "avg_cost": price,
                    "last_price": price,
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
                realized_pnl=0.0,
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
                volume = min(
                    int(amount / price / self.config.lot_size) * self.config.lot_size,
                    current_vol,
                )
            else:
                volume = min(target_vol, current_vol)
            if max_volume is not None:
                volume = min(volume, max_volume)

            if volume < self.config.lot_size:
                return

            actual_amount = volume * price
            actual_cost = calculate_trade_cost(
                actual_amount, is_sell=True, config=self.config.cost_config
            )
            realized_pnl = actual_amount - actual_cost - current_pos["avg_cost"] * volume

            self.cash += actual_amount - actual_cost

            # 更新持仓
            remaining = current_vol - volume
            if remaining >= self.config.lot_size:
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
                realized_pnl=realized_pnl,
            )

    def _calculate_portfolio_value(self, price_data: pd.DataFrame) -> float:
        """计算当前组合市值"""
        positions_value = 0.0
        for inst, pos in self.positions.items():
            positions_value += pos["volume"] * self._get_valuation_price(inst, price_data, pos)

        return self.cash + positions_value

    def run(
        self,
        signals: Union[Dict[str, pd.Series], pd.DataFrame],
        price_data: Union[Dict[str, pd.DataFrame], pd.DataFrame],
        dates: List[str] = None,
        tradability: TradabilityPanel | pd.DataFrame | None = None,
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
            price_dict = {}
            for key, frame in price_data.items():
                copied = frame.copy()
                copied.index = copied.index.astype(str)
                copied.index.name = "instrument"
                price_dict[str(key)] = copied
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
                    price_dict[date_str].index = price_dict[date_str].index.astype(str)
                    price_dict[date_str].index.name = "instrument"
            else:
                # 普通 DataFrame 格式: index=instrument
                # 假设所有价格数据适用于所有日期
                price_dict = {}
                for date in signal_dict.keys():
                    price_dict[date] = price_data.copy()
                    # 确保 index 是字符串
                    price_dict[date].index = price_dict[date].index.astype(str)
                    price_dict[date].index.name = "instrument"

        if not price_dict:
            raise ValueError("price_data contains no trading dates")

        # 获取交易日期。即使信号只在调仓日出现，也应按所有价格日计算净值。
        if dates is not None:
            trade_dates = [str(d) for d in dates]
        else:
            trade_dates = sorted(price_dict.keys() or signal_dict.keys())

        # 添加/计算 pct_change。缺失时使用跨日收盘价，首日没有前值则保持 NaN，
        # 由交易约束逻辑跳过，而不是默认伪造成 0%。
        previous_close: dict[str, float] = {}
        for date in trade_dates:
            if date in price_dict:
                frame = price_dict[date].copy()
                if "pct_change" not in frame.columns:
                    frame["pct_change"] = np.nan
                for instrument in frame.index:
                    close = frame.loc[instrument, "close"] if "close" in frame else np.nan
                    if pd.isna(frame.loc[instrument, "pct_change"]):
                        previous = previous_close.get(instrument)
                        if previous and pd.notna(close):
                            frame.loc[instrument, "pct_change"] = (float(close) / previous - 1) * 100
                    if pd.notna(close):
                        previous_close[instrument] = float(close)
                price_dict[date] = frame

        if tradability is None:
            tradability_panel = build_tradability_panel(
                pd.concat(
                    [
                        frame.reset_index().assign(datetime=date)
                        for date, frame in price_dict.items()
                    ],
                    ignore_index=False,
                ).set_index(["datetime", "instrument"])
            )
        elif isinstance(tradability, TradabilityPanel):
            tradability_panel = tradability
        else:
            tradability_panel = TradabilityPanel(tradability)

        # 将决策日信号映射到实际执行日。
        effective_signals: Dict[str, Dict[str, float]] = {}
        for signal_date, weights in signal_dict.items():
            eligible_dates = [item for item in trade_dates if item >= signal_date]
            if not eligible_dates:
                continue
            decision_index = trade_dates.index(eligible_dates[0])
            execution_index = decision_index + self.config.execution_delay_days
            if execution_index < len(trade_dates):
                effective_signals[trade_dates[execution_index]] = weights

        # 主循环
        for date in trade_dates:
            # 获取当日价格数据
            if date not in price_dict:
                continue

            date_price = price_dict[date]

            # 执行调仓
            if date in effective_signals and effective_signals[date]:
                target_weights = pd.Series(effective_signals[date])
                try:
                    tradability_day = tradability_panel.frame.xs(date, level="datetime")
                except KeyError:
                    tradability_day = None
                self.update_positions(target_weights, date_price, date, tradability=tradability_day)

            # 计算当日市值并记录
            positions_value = 0.0
            for inst, pos in self.positions.items():
                positions_value += pos["volume"] * self._get_valuation_price(
                    inst, date_price, pos
                )

            total_equity = self.cash + positions_value

            # 构建持仓 DataFrame
            if self.positions:
                positions_list = []
                for inst, pos in self.positions.items():
                    current_price = self._get_valuation_price(inst, date_price, pos)
                    if current_price > 0:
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
            realized = pd.to_numeric(
                trades_df.get("realized_pnl", pd.Series(dtype=float)), errors="coerce"
            ).dropna()
            profit = realized[realized > 0].sum()
            loss = abs(realized[realized < 0].sum())
            profit_loss_ratio = float(profit / loss) if loss > 0 else 0.0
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
            "total_cost": float(trades_df.get("cost", pd.Series(dtype=float)).sum()),
            "turnover": float(trades_df.get("amount", pd.Series(dtype=float)).sum()),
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
