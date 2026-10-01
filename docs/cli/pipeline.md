# 流水线接口

最终 T3 每日流程使用独立状态型入口 `python -m cli.t3`，见 [操作手册](t3.md)。它按“数据 → 因子 → 最终模型评分 → cohort 决策与风险 → 下一开盘指令 → 成交回填”运行。

通用研究产物接口仍由 `python -m cli --help` 提供。`pipeline strategy --strategy ...` 保留更换研究策略的接口；`pipeline backtest` 和 `run replay` 处理研究回测。旧 `python -m cli.pipeline` 保留作历史兼容，不参与 T3 每日交易。
