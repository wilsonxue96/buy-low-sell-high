# 最终阶段策略选择记录

> 决策日期：2026-10-01  
> 决策来源：项目负责人明确选择 T3 作为最终策略  
> 适用范围：当前项目策略文档与阶段决策

## 最终选择

```text
STRATEGY_PROGRAM_STATUS = RESEARCH_CLOSED_NO_DEPLOYABLE_STRATEGY
StageTradingStrategy_v1 = T3_C1_BREACH_ONLY_CONCENTRATION_GUARD
STRATEGY_SELECTION_STATUS = USER_SELECTED_FINAL_ARCHITECTURE
STAGE1_RISK_CONTROL_ACTIVITY_EXCEPTION = TRUE
STRICT_2_4_ORDER_TARGET = FAIL
LIVE_DEPLOYMENT_READINESS = BLOCKED_BY_S8
DAILY_INSTRUCTION_WORKFLOW = AVAILABLE_NEXT_OPEN_UNBACKTESTED
```

T3 是最终选定的策略架构。该选择记录了项目负责人的最终决定；它没有改写 Round 3 已经完成的候选门槛审计。

## 资格与启用状态

Round 3 的审计确认 T3 通过 S1–S7 和 E1–E3，但 S8 失败：冻结实现根据官方收盘价确认集中度超限后，又按同一收盘价成交，产物中没有盘前触发或更晚可执行成交的时间戳。因此：

```text
ROUND3_GATE_RESULT_T3_S8 = FAIL
ROUND3_GATE_RESULT = NO_CANDIDATE_PASSED_ALL_HARD_GATES
PRODUCTION_ALIAS_CHANGED = FALSE
```

`STRATEGY_PROGRAM_STATUS` 继续表达 Round 3 的门槛结论；`StageTradingStrategy_v1` 表达负责人在该轮结束后的最终架构选择。策略选择与交易启用状态分开记录。本页不会把 S8 标成通过、宣称已可实盘执行，或自动改变生产 alias。Round 3 报告和门槛矩阵是原始审计记录；本页是其后的负责人选择补充。

现已提供 [T3 日常操作流程](../cli/t3.md)：收盘后确认数据、评分与集中度，生成下一交易日开盘待执行指令，下一交易时段回填实际成交。该流程修正操作时序，但尚未以这一新执行时点重做收益回测；历史门槛状态与原始实验数值保持不变。最终拟合模型也不同于逐年 OOF 模型，不得把下方历史收益视为日常模型的验证收益。

## 冻结策略定义

T3 使用 C1 breach-only concentration guard，即在 E1 replacement-only 执行基线上增加超限减仓：

- 预测：`training_window_concept_drift_v3_20260822_124946`，预测哈希 `f7836e43274d7790f477cf39bd55d38802ad22e33e16a1a3c9cfd976c13daa54`。
- 因子库：Alpha158 + AMIHUD20 + IVOL20。
- 模型：LightGBM Regression，`max_depth=6`、`num_leaves=31`，EXPANDING，seeds `[17, 42, 2026]`。
- 标签：`close(t+5)/close(t)-1`；基准替换订单在下一开盘执行，T+1，整手 100 股。
- 基础结构：周二锚定、每两周刷新一次，两个重叠四周 Top5 cohort；replacement-only 权重自然漂移，每自然月最多 2 个自主替换决策。
- 基础执行：基准替换订单下一开盘执行，T+1，整手 100 股；不做目标权重、sleeve 或现金归一化再平衡。
- 风险限制：单名 25%，Top3 50%；只在收盘估值确认 breach 后减仓，不再分配减仓资金，所得现金保留为现金；不加 deadband。
- 冻结回测成本：佣金 `0.0003`，最低佣金 CNY 5，卖出印花税 `0.001`，滑点 `0.001`。
- 历史评估：2021-01-01 至 2025-12-31，静态 CSI300 面板。
- 名义价格过滤：历史及实时未复权价格状态均为 `BLOCKED`；不以复权价替代。

本选择通过 Path B 活动例外：稳态月订单均值 5.355932、中位数 4；自主替换决策均值 1.881356、月最大 2；超过每月 4 笔基线的订单均为集中度风险减仓；无常规再平衡。严格历史 2–4 目标仍记录为 FAIL。例外只覆盖订单活动门槛，不豁免 S8。

## Round 3 指标摘要

| 指标 | T3 结果 |
|---|---:|
| 年化净收益 | 47.3708% |
| Net Sharpe | 1.756090 |
| 最大回撤 | -23.3904% |
| 正收益年份 | 5/5 |
| 年换手 | 3.945913 |
| Cost Drag | 0.129451 |
| 最大单名 / 平均 Top3 / 最大 Top3 | 24.9993% / 45.9099% / 50.7489% |
| 平均 / 中位 / P90 / 最大现金比率 | 22.8713% / 25.5185% / 31.6996% / 100% |

风险减仓共 94 笔，毛收入 CNY 19,298,016.89，减仓成本 CNY 44,414.76，净收入 CNY 19,253,602.13 留在现金中。最差集中度日期为 2024-02-05，最大持仓 SZ300979 为 25.00%，Top3 为 47.43%，现金比率为 29.72%。`MICRO_TRIM_CHATTER = TRUE`。

## 研究与运行治理

- 研究轮次已用尽：`RESEARCH_ROUNDS_USED=3`、`RESEARCH_ROUNDS_REMAINING=0`、`NO_ROUND4_ALLOWED=TRUE`。不得据此启动新的研究轮。
- T3 源实验：`experiment_store/breach_only_concentration_guard_v1_20260903_001814`。
- Round 3 门槛审计：[最终报告](../../experiment_store/final_program_closure_v1_20260930_002142/report.md)、[最终门槛矩阵](../../experiment_store/final_program_closure_v1_20260930_002142/final_gate_matrix.csv)、[选择与关闭状态](../../experiment_store/final_program_closure_v1_20260930_002142/final_strategy_selection.json)。这些原始审计文件保持不变。
- 日常操作手册、状态账本、最终模型与下一开盘指令已建立；无券商下单接口。新时序的收益资格和生产 alias 晋级仍需另行验证。
