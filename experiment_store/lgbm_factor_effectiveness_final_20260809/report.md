# LGBM 因子有效性最终收尾报告

生成日期：2026-08-09  
最终默认：`Alpha158-only`

## 结论

按计划中的严格晋级门槛，没有一个自定义因子组合进入主库。生产侧继续使用 Alpha158-only；Pulse、QuantEdge 和全量自定义组合只保留为 research，不能据此更新 `factor_store/latest`，也不能据此修改策略或回测逻辑。

## 正式验证结果

以下结果来自每个组合独立运行的 3 个 seed（17/42/2026），每个 seed 5 个外层年份（2021--2025），5 日 purge，固定 regression 配置，800 棵树上限。增量是相对 Alpha158 的配对每日 OOF RankIC；区间为 20 个交易日 block bootstrap、2,000 次重采样。

| 组合 | 特征数 | OOF RankIC | 相对增量 | 95% CI | 正增量折数 | seed std | 最差年份 | 决策 |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Alpha158 + Pulse | 257 | 0.04019 | +0.00692 | [+0.00011, +0.01375] | 4/5 | 0.00081 | -0.00186 | research |
| Alpha158 + QuantEdge | 187 | 0.04109 | +0.00775 | [-0.00167, +0.01749] | 3/5 | 0.00109 | -0.00178 | research |
| Alpha158 + all custom | 287 | 0.04224 | +0.00890 | [-0.00132, +0.01957] | 4/5 | 0.00087 | -0.00731 | research |

Pulse 虽然通过平均增量、置信区间和 seed 稳定性检查，但增量过度集中在单个外层年份，未通过最终稳健性门槛。QuantEdge 和全量自定义组合的 bootstrap 下界跨 0；QuantEdge 只有 3/5 折为正，全量自定义组合的 2025 年增量为负。

## 完成度边界

- P0：完成，包含公式/rolling 隔离、标签与 purge、manifest、覆盖率和审计测试。
- P1：核心三种组合的正式 3 seed × 5 fold 结果完成；全量 A-F/N1/N2 矩阵没有全部完成。
- P2：已有产物是单 seed/低树数的预研结果，正式多 seed 家族消融未完成，不用于晋级。
- P3：只有 smoke 结果，正式 objective/预处理/容量/RSRS 稳健性未完成，不用于晋级。

因此，原计划不能标记为“所有条目已完成”；但主库的最终治理结论已经明确：Alpha158-only 是当前唯一默认选择。

## 数据限制与产物

实验使用静态本地股票面板；它不是 point-in-time CSI300 成分历史，因此结论不应表述为历史 CSI300 的无偏结论。实验只评估模型排序和因子增量，没有纳入策略收益、组合、交易成本或回测指标。

三个正式 seed 的原始 OOF 产物分别位于：

- `experiment_store/lgbm_factor_effectiveness_final_p1_alpha158_pulse_20260809_s17/`、`s42/`、`s2026/`
- `experiment_store/lgbm_factor_effectiveness_final_p1_alpha158_quant_edge_20260809_s17/`、`s42/`、`s2026/`
- `experiment_store/lgbm_factor_effectiveness_final_p1_alpha158_all_custom_20260809_s17/`、`s42/`、`s2026/`

最终决策表：`final_decision.csv`。
