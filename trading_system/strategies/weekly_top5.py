"""
Weekly Top 5 策略

CSI300 + LGBM 周频精选策略：
- 周二主调仓，每周五轻调仓
- 持仓 5 只，等权
- 买入：模型分数前 5%
- 持有：分数维持前 25%
- 卖出：掉出阈值/替代/最长持有期/风险退出
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Dict, List, Set, Tuple
from datetime import datetime
import pandas as pd
import numpy as np

from .base import StrategyBase, StrategyConfig
from .registry import register_strategy


@dataclass
class WeeklyTop5Config(StrategyConfig):
    """Weekly Top 5 策略配置"""
    name: str = "weekly_top5"
    universe: str = "csi300"
    target_n: int = 5

    # 调仓日
    rebalance_day: str = "Tuesday"
    light_rebalance_day: str = "Friday"

    # 选股阈值
    entry_rank_pct: float = 0.05      # 进入前 5%
    hold_rank_pct: float = 0.25       # 持有需维持前 25%

    # 风控
    max_holding_days: int = 10        # 最长持有期
    single_stock_weight_cap: float = 0.22  # 单只上限 22%
    cash_buffer: float = 0.05          # 现金预留 5%

    # 流动性
    min_avg_amount: float = 5000_0000  # 日均成交额 5 亿
    min_listed_days: int = 120        # 上市满 120 天

    # 行业约束
    industry_cap: int = 1             # 同 L1 行业最多 1 只

    # 风险开关
    enable_risk_overlay: bool = True


@register_strategy("weekly_top5")
class WeeklyTop5Strategy(StrategyBase):
    """Weekly Top 5 精选策略"""

    def __init__(
        self,
        config: WeeklyTop5Config,
        model=None,
        factor_store=None,
    ):
        # Deprecated arguments are accepted for old callers but are not
        # retained: strategies are downstream of model prediction only.
        super().__init__(config, model=model, factor_store=factor_store)
        self.config: WeeklyTop5Config = config

        # 持仓状态
        self.holding_days: Dict[str, int] = {}  # {instrument: days held}
        self.current_positions: Dict[str, float] = {}  # {instrument: weight}
        self.last_rebalance: Optional[str] = None  # 上次调仓日期

        # 已持仓的 L1 行业记录
        self.held_industries: Set[str] = set()

    def is_rebalance_day(self, date: str) -> bool:
        """判断是否为调仓日"""
        dt = pd.Timestamp(date)
        weekday = dt.day_name()
        return weekday in [self.config.rebalance_day, self.config.light_rebalance_day]

    def is_heavy_rebalance(self, date: str) -> bool:
        """判断是否为主调仓日"""
        dt = pd.Timestamp(date)
        return dt.day_name() == self.config.rebalance_day

    def filter_tradable(
        self,
        predictions: pd.Series,
        price_data: Optional[pd.DataFrame] = None,
    ) -> pd.Series:
        """
        过滤不可交易股票

        Args:
            predictions: 模型预测分数
            price_data: 包含 close, volume, amount 等的 DataFrame
                       index=(datetime, instrument)

        Returns:
            可交易的预测分数
        """
        result = predictions.copy()

        # 如果没有价格数据，只按基础条件过滤
        if price_data is None or price_data.empty:
            return result.dropna()

        # The runner passes a point-in-time flat slice.  Keep support for the
        # legacy full panel at this boundary, but never use the final date of
        # a full panel when evaluating an earlier decision date.
        if isinstance(price_data.index, pd.MultiIndex):
            latest_date = price_data.index.get_level_values("datetime").max()
            price_day = price_data.xs(latest_date, level="datetime")
        else:
            price_day = price_data

        # 1. 排除停牌 (close 为 0 或 NaN)
        valid = price_day["close"] > 0
        result = result[result.index.isin(price_day.index[valid])]

        # 2. 排除成交额不足的股票
        if "amount" in price_day.columns:
            valid_amount = price_day["amount"] >= self.config.min_avg_amount
            result = result[result.index.isin(price_day.index[valid_amount])]

        # 3. 排除涨跌停（无法买入）
        if "pct_change" in price_day.columns:
            # 涨停 (>9.9%) 不可买入，跌停 (<-9.9%) 不可卖出
            # 我们标记可买但保留在候选中
            pass  # 在调仓时再判断

        return result.dropna()

    def apply_industry_constraint(
        self,
        candidates: pd.Series,
        industry_data: Optional[pd.Series] = None,
    ) -> pd.Series:
        """
        应用行业约束：同 L1 行业最多 1 只

        Args:
            candidates: 候选股票分数 (index=instrument)
            industry_data: 行业信息 (index=instrument, value=L1 industry)

        Returns:
            满足约束的候选
        """
        if industry_data is None or industry_data.empty:
            return candidates

        result = candidates.copy()
        # 对候选股票按分数排序
        sorted_candidates = result.sort_values(ascending=False)

        selected = {}
        selected_industries: Dict[str, int] = {}

        for inst, score in sorted_candidates.items():
            if len(selected) >= self.config.target_n:
                break

            inst_industry = industry_data.get(inst)
            if inst_industry is None:
                # 没有行业信息，默认可选
                inst_industry = "__UNKNOWN__"

            # 检查行业约束
            industry_count = selected_industries.get(inst_industry, 0)
            if industry_count < self.config.industry_cap:
                selected[inst] = score
                selected_industries[inst_industry] = industry_count + 1

        return pd.Series(selected, name="score").sort_values(ascending=False)

    def select_stocks(
        self,
        predictions: pd.Series,
        price_data: Optional[pd.DataFrame] = None,
        industry_data: Optional[pd.Series] = None,
        is_heavy: bool = True,
    ) -> pd.Series:
        """
        选股核心逻辑

        Args:
            predictions: 全池预测分数
            price_data: 价格/成交量数据
            industry_data: 行业数据
            is_heavy: 是否为主调仓日

        Returns:
            目标持仓权重
        """
        # Step 1: 过滤不可交易
        tradable = self.filter_tradable(predictions, price_data)

        if tradable.empty:
            return pd.Series(dtype=float)

        # Step 2: 计算排名
        n_total = len(tradable)
        tradable = tradable.sort_values(ascending=False)

        # Step 3: 分离已持仓和新候选
        held = tradable[tradable.index.isin(self.current_positions.keys())]
        new_candidates = tradable[~tradable.index.isin(self.current_positions.keys())]

        selected = {}

        # Step 4: 优先保留已持仓（如果分数仍在阈值内）
        hold_threshold = int(n_total * self.config.hold_rank_pct)

        for inst in list(self.current_positions.keys()):
            rank = list(tradable.index).index(inst) + 1 if inst in tradable.index else n_total + 1

            # 检查是否需要卖出
            should_sell = False
            sell_reason = ""

            if inst not in tradable.index:
                # 不在候选中，卖出
                should_sell = True
                sell_reason = "not_in_universe"
            elif rank > hold_threshold:
                # 分数掉出持有阈值
                should_sell = True
                sell_reason = f"rank_dropped({rank}/{n_total})"
            elif self.holding_days.get(inst, 0) >= self.config.max_holding_days:
                # 达到最长持有期
                should_sell = True
                sell_reason = "max_holding_days"
            else:
                # 继续持有
                selected[inst] = tradable[inst]

            if should_sell and inst in self.holding_days:
                del self.holding_days[inst]

        # Step 5: 选择新股票填满目标数量
        target_count = self.config.target_n
        current_count = len(selected)

        if current_count < target_count:
            slots = target_count - current_count

            # 应用行业约束
            constrained = self.apply_industry_constraint(new_candidates, industry_data)

            # 选择前 N 个
            for inst in constrained.head(slots).index:
                selected[inst] = constrained[inst]
                self.holding_days[inst] = 0  # 新建持仓

        # Step 6: 计算权重
        if not selected:
            return pd.Series(dtype=float)

        base_weight = (1 - self.config.cash_buffer) / len(selected)
        base_weight = min(base_weight, self.config.single_stock_weight_cap)

        weights = {inst: min(base_weight, self.config.single_stock_weight_cap)
                   for inst in selected}

        self.current_positions = weights

        return pd.Series(weights, name="weight")

    def generate_target_weights(
        self,
        date: str,
        predictions: pd.Series,
        price_data: Optional[pd.DataFrame] = None,
        industry_data: Optional[pd.Series] = None,
    ) -> pd.Series:
        """
        生成调仓信号（策略基类接口实现）

        Args:
            date: 交易日期
            predictions: 模型预测分数
            price_data: 价格/成交量数据
            industry_data: 行业数据

        Returns:
            目标持仓权重
        """
        # 更新已有持仓的天数
        for inst in list(self.holding_days.keys()):
            if inst in self.current_positions:
                self.holding_days[inst] += 1
            elif inst in self.holding_days:
                del self.holding_days[inst]

        # Signals are target weights, so on non-rebalance days the strategy
        # must keep the current portfolio instead of silently selecting a new
        # portfolio every day.
        if not self.is_rebalance_day(date):
            return pd.Series(self.current_positions, name="weight", dtype=float)

        # 判断调仓类型
        is_heavy = self.is_heavy_rebalance(date)

        # 生成选股信号
        target_weights = self.select_stocks(
            predictions=predictions,
            price_data=price_data,
            industry_data=industry_data,
            is_heavy=is_heavy,
        )

        self.last_rebalance = date

        return target_weights

    def get_current_positions(self) -> Dict[str, float]:
        """获取当前持仓"""
        return self.current_positions.copy()

    def get_holding_info(self) -> pd.DataFrame:
        """获取持仓详情"""
        if not self.current_positions:
            return pd.DataFrame()

        data = []
        for inst, weight in self.current_positions.items():
            data.append({
                "instrument": inst,
                "weight": weight,
                "holding_days": self.holding_days.get(inst, 0),
            })
        return pd.DataFrame(data)


# ============================================================================
# 风险开关模块
# ============================================================================

@dataclass
class RiskOverlay:
    """市场风险开关"""

    # 仓位映射
    POSITION_FULL = 1.0      # 满仓
    POSITION_NEUTRAL = 0.5  # 中性
    POSITION_DEFENSIVE = 0.2  # 防守

    def __init__(self, ma_short: int = 20, ma_long: int = 60):
        self.ma_short = ma_short
        self.ma_long = ma_long

    def get_market_state(self, index_data: pd.DataFrame) -> str:
        """
        判断市场状态

        Args:
            index_data: 指数数据 (index=datetime, columns=[close])

        Returns:
            "bull" | "neutral" | "bear"
        """
        if index_data.empty or len(index_data) < self.ma_long:
            return "neutral"

        latest = index_data.iloc[-1]["close"]

        # 计算移动平均
        ma_s = index_data["close"].rolling(self.ma_short).mean().iloc[-1]
        ma_l = index_data["close"].rolling(self.ma_long).mean().iloc[-1]

        if ma_s > ma_l and latest > ma_s:
            return "bull"
        elif ma_s < ma_l or latest < ma_l:
            return "bear"
        return "neutral"

    def get_position_ratio(self, market_state: str) -> float:
        """根据市场状态返回仓位比例"""
        state_map = {
            "bull": self.POSITION_FULL,
            "neutral": self.POSITION_NEUTRAL,
            "bear": self.POSITION_DEFENSIVE,
        }
        return state_map.get(market_state, self.POSITION_NEUTRAL)

    def apply_risk_overlay(
        self,
        target_weights: pd.Series,
        index_data: pd.DataFrame,
    ) -> pd.Series:
        """应用风险开关到目标权重"""
        state = self.get_market_state(index_data)
        ratio = self.get_position_ratio(state)

        if ratio < 1.0:
            # 降低仓位，等比例缩减
            adjusted = target_weights * ratio
            # 剩余仓位分配给现金
            remaining = 1 - ratio
            return adjusted

        return target_weights
