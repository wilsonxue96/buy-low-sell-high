# 因子—模型—策略解耦架构收尾清单

> 目标：正式主链路 100% 使用新架构；历史脚本保留为明确标注的 legacy，不要求全部重写。
>
> 状态：执行中（2026-08-15）

> 当前业务策略选择：项目负责人于 2026-10-01 选定 T3 `C1_BREACH_ONLY_GUARD`。这是策略选择记录，不代表它已经通过 S8 或接入生产；当前启用状态和原始门槛见[最终策略选择记录](../strategy/final-stage-selection.md)。

## P0：统一正式主链路

- [x] 确定唯一正式链路：
  `DataSnapshot → FactorLibraryArtifact → FactorMatrixArtifact → ModelRunArtifact → PredictionArtifact/ScorePanel → StrategyRunArtifact/TargetWeightPanel → BacktestRunArtifact`
- [x] 提供统一正式 CLI 入口，并支持按 artifact ID 执行 strategy、backtest 和 replay 阶段。
- [x] README、QUICK_START 和 pipeline 文档只推荐正式入口。
- [ ] 正式流程不得隐式调用旧 `factor_store`、`model_store` 或旧实验目录。

## P1：完成策略层解耦

- [x] 策略不持有模型或因子存储，只消费 `ScorePanel` 和 point-in-time 市场数据。
- [x] `TargetWeightPanel` 作为正式策略输出；旧 `generate_signals` 仅作为兼容适配层。
- [x] registry 能通过 `StrategySpec` 创建策略。
- [x] 至少两个策略可复用同一个 `PredictionArtifact`。

## P2：统一训练和预测特征契约

- [x] 训练真实消费指定 `FactorMatrixArtifact`，不只记录 selected factors。
- [x] 模型保存并校验 factor library/matrix、snapshot、特征顺序/hash、预处理 hash、标签和切分定义。
- [x] 预测使用训练阶段相同的 `FeatureProvider` 和 preprocessing contract。
- [x] 特征缺失、顺序/hash/preprocessing 不一致时立即失败。

## P3：移除正式链路中的隐式 `latest`

- [x] 正式运行只传递不可变 artifact ID。
- [x] alias 只在启动时解析，并把实际 ID 写入 manifest。
- [x] `latest` 仅用于展示或 legacy 兼容；生产 alias 只能显式 promote。

## P4：统一 CLI 生命周期

- [ ] 支持 factor-library、train、predict、strategy、backtest、replay、inspect、promote 的完整 artifact-ID 工作流；当前已覆盖 strategy、backtest、replay、inspect、promote。
- [x] 每次运行记录状态、时间、PID/错误信息；仅 verified completed 产物可作为下游输入。
- [x] replay 只读取历史 manifest 和固定父产物 ID。

## P5：Legacy 边界治理

- [ ] 列出根目录脚本、旧 CLI、旧 factor/model store 入口并标记 `legacy-supported`、`research-only`、`deprecated` 或 `remove-later`。
- [x] legacy 入口打印非正式基准提示，不更新生产 alias、不覆盖新 artifact store、不伪装成可回放 artifact。
- [x] README 不再把 legacy 入口作为推荐用法。

## P6：端到端验收

- [x] 小时间区间/小股票池跑通数据快照、因子库、模型、预测、两个策略和回测。
- [x] 两个策略复用同一预测；backtest replay 的父 ID、hash、成交和净值一致。
- [ ] 提供不依赖大规模 Qlib 的默认 smoke test，以及可手动执行的 Qlib smoke test。

## P7：必要测试

- [x] 因子库顺序、未注册因子、实际 selected factors、特征不一致、预处理不一致均有失败测试。
- [x] `ScorePanel` 不能直接传入回测；非法目标权重和损坏 artifact 被拒绝。
- [x] OOF index 必须一致；alias 解析后 replay 不依赖当前 alias。
- [x] 全部单元测试通过。

## 完成定义

- [ ] README 只有一条正式主链路。
- [ ] 正式链路没有隐式 `latest`。
- [ ] 策略不持有模型或因子存储。
- [ ] 模型和预测共享严格特征契约。
- [ ] 分数、目标权重和成交完全分离。
- [ ] legacy 边界明确，真实小型端到端测试和 replay 通过。

不在本次收尾范围：重写所有历史实验脚本、删除全部兼容代码、新增因子或优化收益、实时交易接入、把大规模 Qlib 训练加入默认单元测试。
