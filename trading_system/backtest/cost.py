"""
A 股交易费用计算

包含手续费、印花税、滑点等交易成本计算逻辑。
"""

from dataclasses import dataclass


@dataclass
class CostConfig:
    """费用配置

    定义 A 股交易的各种费用参数。

    Attributes:
        commission_rate: 手续费率 (默认 0.03%)
        stamp_tax_rate: 印花税率 (仅卖出时收取，默认 0.1%)
        slippage_rate: 滑点率 (默认 0.1%)
        min_commission: 最低佣金门槛 (默认 5元)
    """

    commission_rate: float = 0.0003  # 手续费 0.03%
    stamp_tax_rate: float = 0.001  # 印花税 0.1% (仅卖出)
    slippage_rate: float = 0.001  # 滑点 0.1%
    min_commission: float = 5.0  # 最低佣金


def calculate_trade_cost(
    turnover: float, is_sell: bool, config: CostConfig = None
) -> float:
    """计算单笔交易成本

    综合计算交易的手续费、印花税、滑点等成本。

    Args:
        turnover: 交易额 (成交金额)
        is_sell: 是否为卖出交易
        config: 费用配置对象，默认为标准 A 股配置

    Returns:
        成本金额 (元)

    Note:
        - 手续费 = max(交易额 * 佣金率, 最低佣金)
        - 印花税 = 交易额 * 印花税率 (仅卖出)
        - 滑点 = 交易额 * 滑点率
    """
    if config is None:
        config = CostConfig()

    # 佣金计算
    cost = turnover * config.commission_rate
    cost = max(cost, config.min_commission)

    # 印花税 (仅卖出收取)
    if is_sell:
        cost += turnover * config.stamp_tax_rate

    # 滑点损耗
    cost += turnover * config.slippage_rate

    return cost


def calculate_net_cost(
    turnover: float, is_sell: bool, config: CostConfig = None
) -> float:
    """计算交易净额成本

    返回实际扣款金额 (交易额 + 成本)。

    Args:
        turnover: 交易额
        is_sell: 是否为卖出
        config: 费用配置

    Returns:
        实际扣款金额
    """
    return turnover + calculate_trade_cost(turnover, is_sell, config)
