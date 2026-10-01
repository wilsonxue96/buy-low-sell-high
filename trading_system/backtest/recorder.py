"""
回测记录器 - 记录回测过程的各类数据

用于记录净值曲线、持仓历史、交易明细等回测数据，
最终可转换为 pandas DataFrame 进行分析和可视化。
"""

from dataclasses import dataclass, field
from typing import Dict, List

import pandas as pd


@dataclass
class BacktestRecorder:
    """回测记录器

    记录策略回测过程中的关键数据，包括：
    - 净值曲线：每日总权益、持仓市值、现金
    - 持仓历史：每日持仓明细
    - 交易记录：每笔交易的执行情况

    Attributes:
        equity_curve: 净值曲线记录列表
        positions_history: 持仓历史记录列表
        trades: 交易记录列表
    """

    equity_curve: List[Dict] = field(default_factory=list)
    positions_history: List[Dict] = field(default_factory=list)
    trades: List[Dict] = field(default_factory=list)
    constraint_events: List[Dict] = field(default_factory=list)

    def record_equity(
        self,
        date: str,
        equity: float,
        positions_value: float,
        cash: float,
    ) -> None:
        """记录每日权益数据

        Args:
            date: 日期 (YYYYMMDD)
            equity: 总权益
            positions_value: 持仓市值
            cash: 可用资金
        """
        self.equity_curve.append(
            {
                "date": date,
                "equity": equity,
                "positions_value": positions_value,
                "cash": cash,
            }
        )

    def record_position(
        self, date: str, positions: pd.DataFrame
    ) -> None:
        """记录每日持仓

        Args:
            date: 日期 (YYYYMMDD)
            positions: 持仓 DataFrame，包含 instrument, volume, value 等列
        """
        if positions is not None and len(positions) > 0:
            positions_copy = positions.copy()
            positions_copy["date"] = date
            self.positions_history.append(
                positions_copy.to_dict("records")
            )

    def record_trade(
        self,
        date: str,
        instrument: str,
        action: str,
        price: float,
        volume: int,
        amount: float,
        cost: float,
        realized_pnl: float = 0.0,
    ) -> None:
        """记录交易

        Args:
            date: 交易日期 (YYYYMMDD)
            instrument: 股票代码
            action: 交易动作 ("buy" 或 "sell")
            price: 成交价格
            volume: 成交量
            amount: 成交金额
            cost: 交易成本
        """
        self.trades.append(
            {
                "date": date,
                "instrument": instrument,
                "action": action,
                "price": price,
                "volume": volume,
                "amount": amount,
                "cost": cost,
                "realized_pnl": realized_pnl,
            }
        )

    def record_constraint(
        self,
        date: str,
        instrument: str,
        action: str,
        reason: str,
    ) -> None:
        """Record a rejected or constrained order for auditability."""
        self.constraint_events.append({
            "date": date,
            "instrument": instrument,
            "action": action,
            "reason": reason,
        })

    def to_dataframes(self) -> Dict[str, pd.DataFrame]:
        """转换为 pandas DataFrame

        将记录的所有数据转换为 DataFrame 格式，方便后续分析。

        Returns:
            包含以下 DataFrame 的字典:
            - equity_curve: 净值曲线
            - positions: 持仓历史
            - trades: 交易记录
        """
        result = {}

        if self.equity_curve:
            result["equity_curve"] = pd.DataFrame(self.equity_curve)
        else:
            result["equity_curve"] = pd.DataFrame(
                columns=["date", "equity", "positions_value", "cash"]
            )

        if self.trades:
            result["trades"] = pd.DataFrame(self.trades)
        else:
            result["trades"] = pd.DataFrame(
                columns=[
                    "date",
                    "instrument",
                    "action",
                    "price",
                    "volume",
                    "amount",
                    "cost",
                    "realized_pnl",
                ]
            )

        # 持仓历史需要展平
        if self.positions_history:
            flat_positions = []
            for date_positions in self.positions_history:
                for pos in date_positions:
                    flat_positions.append(pos)
            result["positions"] = pd.DataFrame(flat_positions)
        else:
            result["positions"] = pd.DataFrame()

        result["constraint_events"] = pd.DataFrame(
            self.constraint_events,
            columns=["date", "instrument", "action", "reason"],
        )

        return result

    def clear(self) -> None:
        """清空所有记录"""
        self.equity_curve.clear()
        self.positions_history.clear()
        self.trades.clear()
        self.constraint_events.clear()
