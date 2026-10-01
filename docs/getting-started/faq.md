# 常见问题

## 每天用哪个入口？

`python -m cli.t3`。按 [T3 操作手册](../cli/t3.md) 更新数据、生成评分与计划，下一交易日检查开盘约束并回填成交。

## 旧 `cli.predict` 排名能用于 T3 吗？

不能。它读取旧模型与旧因子配置。T3 使用 `python -m cli.t3 score` 和 `plan`。

## 为什么收盘后生成的是下一开盘指令？

官方收盘价确认风险超限时，无法再按同一收盘价成交。历史 T3 因这一点未通过 S8。当前操作流程只在随后可执行的交易时段处理指令，详见 [最终策略选择](../strategy/final-stage-selection.md)。

## 开盘停牌、涨跌停或卖出股数不足怎么办？

用 `check-open` 检查订单；阻塞单在成交回填中标为 `CANCELLED`。账本会暂停后续计划，按真实持仓和 cohort 快照恢复。详见 [操作手册](../cli/t3.md)。

## 环境是什么？

运行 `conda activate trade`，再执行 `python -m cli.t3 --help`。Qlib 默认数据目录由 `trading_system.config.data_config.QLIB_DIR` 指定。
