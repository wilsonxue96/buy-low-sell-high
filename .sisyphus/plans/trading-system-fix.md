# 量化信号平台修复计划

## TL;DR

> **Quick Summary**: 修复A股量化选股系统中5个关键问题：标签定义对齐、Rank IC评估修正、信号/执行日期对齐、数据质量闸门、单股降噪交易。
> 
> **Deliverables**:
> - `trading_system/qlib_setup.py` - 支持自定义 label_expr
> - `weekly_ranking_system.py` - 标签传入 + 日期对齐修复
> - `model_trainer.py` - 横截面 Rank IC + IR 指标
> - `check_alpha158_quality.py` - 可复用质量评估函数
> - `single_stock_system.py` - 阈值交易 + 最短持有期
> 
> **Estimated Effort**: Medium (5 phases, sequential)
> **Parallel Execution**: NO - phases must be done sequentially
> **Critical Path**: Phase 1 → Phase 2 → Phase 3 → Phase 4 → Phase 5

---

## Context

### Original Request
用户要求分阶段修复量化信号平台，解决以下核心问题：
1. `weekly_ranking_system.py` 中定义了 `LABEL_EXPR` 但未传入 `create_alpha158_dataset()`
2. `rank_ic_eval()` 是全样本 Spearman，不是标准的按日横截面 Rank IC
3. 信号日期与执行日期可能同日，存在前视偏差
4. 数据质量不达标时训练仍继续
5. 单股系统 `score > 0` 就买，噪声交易过多

### Interview Summary
无 - 任务已通过 task.md 明确定义。

### Research Findings
- `create_alpha158_dataset()` 当前不支持 `label_expr` 参数，Alpha158 handler 内部使用默认 label
- `rank_ic_eval()` 直接对全样本做 `spearmanr`，未按 datetime 分组
- `build_prediction_dict()` 用同一天日期做 key，策略中 `date_str in self.predictions` 可能导致同日信号同日交易
- `check_alpha158_quality.py` 已有完整质量检查逻辑但未抽成可复用函数
- `single_stock_system.py` 的 Backtrader 策略中 `score > 0` 买入无条件

---

## Work Objectives

### Core Objective
修复5个关键问题，使训练目标、验证指标、回测执行严格一致。

### Concrete Deliverables
- 修改 `trading_system/qlib_setup.py` 支持 label_expr
- 修改 `weekly_ranking_system.py` 传入 LABEL_EXPR + 修复日期对齐
- 修改 `model_trainer.py` 的 rank_ic_eval 为按日横截面
- 抽取 `check_alpha158_quality.py` 为可复用函数 + 接入训练闸门
- 修改 `single_stock_system.py` 增加阈值和最短持有期

### Definition of Done
- [ ] 所有5个Phase修改完成
- [ ] 每个Phase有独立验收命令
- [ ] result.md 记录所有修改和验证结果

### Must Have
- 最小必要修改，不大重构
- 保留原有 CLI 使用方式
- 所有新增逻辑有注释和日志
- 不引入新重量级依赖

### Must NOT Have (Guardrails)
- 不伪造收益提升数据
- 不跳过验收步骤
- 不硬编码结果
- 不混多个阶段

---

## Verification Strategy

### Test Decision
- **Infrastructure exists**: NO (项目无测试框架)
- **Automated tests**: None (每个Phase通过运行脚本验证)
- **Framework**: 直接运行 Python 脚本
- **Agent-Executed QA**: ALWAYS (mandatory for all tasks)

### QA Policy
每个Phase通过运行对应脚本验证，保存输出到 `.sisyphus/evidence/` 目录。

---

## Execution Strategy

### Sequential Execution (5 Phases)

```
Phase 1: 标签对齐 (qlib_setup.py + weekly_ranking_system.py + check_alpha158_quality.py)
    ↓
Phase 2: Rank IC 修复 (model_trainer.py + weekly_ranking_system.py)
    ↓
Phase 3: 日期对齐 (weekly_ranking_system.py)
    ↓
Phase 4: 数据质量闸门 (check_alpha158_quality.py + weekly_ranking_system.py)
    ↓
Phase 5: 单股降噪 (single_stock_system.py)
```

### Agent Dispatch Summary
- **Phase 1**: 1 task → `quick`
- **Phase 2**: 1 task → `quick`
- **Phase 3**: 1 task → `quick`
- **Phase 4**: 1 task → `quick`
- **Phase 5**: 1 task → `quick`
- **Verification**: 1 task → `quick` (运行所有验证 + 写 result.md)

---

## TODOs

- [ ] 1. Phase 1: 修复标签定义对齐

  **What to do**:
  - 修改 `trading_system/qlib_setup.py` 的 `create_alpha158_dataset()` 函数：
    - 新增 `label_expr: Optional[str] = None` 参数
    - 当 `label_expr` 不为 None 时，在 `data_handler_config` 中添加 `"label": [label_expr]`
    - 更新 docstring 说明新参数
  - 修改 `weekly_ranking_system.py` 的 `prepare_dataset()` 函数：
    - 在调用 `create_alpha158_dataset()` 时传入 `label_expr=LABEL_EXPR`
    - 日志中打印"实际生效的 label_expr: {LABEL_EXPR}"
    - 在创建 dataset 后，抽样打印 label 统计（均值、标准差）确认是5日收益率而非默认label
  - 修改 `check_alpha158_quality.py`：
    - 增加 `--label-expr` 可选 CLI 参数
    - 如果传入则使用该 label_expr 创建 dataset

  **Must NOT do**:
  - 不修改 Alpha158 handler 内部实现
  - 不改变其他调用方的行为（label_expr 默认为 None）

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO
  - **Parallel Group**: Sequential (Phase 1 first)
  - **Blocks**: Phase 2, 3, 4, 5
  - **Blocked By**: None

  **References**:
  - `trading_system/qlib_setup.py:107-191` - create_alpha158_dataset() 当前实现，需添加 label_expr 参数
  - `weekly_ranking_system.py:40` - LABEL_EXPR 定义处
  - `weekly_ranking_system.py:50-76` - prepare_dataset() 需传入 label_expr
  - `single_stock_system.py:79-91` - create_single_stock_dataset() 已有 label_expr 用法参考
  - `check_alpha158_quality.py:56-68` - dataset 创建处需支持 label_expr

  **Acceptance Criteria**:
  - [ ] 运行 `python weekly_ranking_system.py` 时，日志中打印"实际生效的 label_expr: Ref($close, -5)/Ref($open, -1) - 1"
  - [ ] 日志中能看到训练/验证/测试区间
  - [ ] dataset 创建后抽样打印 label 统计，确认非默认 label

  **QA Scenarios**:

  ```
  Scenario: Phase 1 - 验证 label_expr 正确传入
    Tool: Bash (python)
    Preconditions: conda activate trading, cd E:\CODE\trading
    Steps:
      1. 运行 python weekly_ranking_system.py 2>&1 | head -30
      2. 检查输出中包含 "实际生效的 label_expr"
      3. 检查输出中包含 "Ref($close, -5)/Ref($open, -1) - 1"
    Expected Result: 日志中明确显示 label_expr 已传入
    Evidence: .sisyphus/evidence/phase1-label-expr.txt
  ```

  **Commit**: YES (groups with 1)
  - Message: `fix(phase1): align label_expr definition with dataset creation`

---

- [ ] 2. Phase 2: 横截面 Rank IC 评估修复

  **What to do**:
  - 修改 `model_trainer.py` 的 `rank_ic_eval()` 函数：
    - 输入仍为 `pred: pd.Series, label: pd.Series`，MultiIndex 包含 datetime 和 instrument
    - 对齐公共索引，去除 NaN
    - 按 `datetime` 分组（`groupby(level="datetime")`）
    - 每天样本数 < 3 则跳过
    - 当日 pred 或 label std 为 0 则跳过
    - 对每个交易日计算 `spearmanr`
    - 返回日度 Rank IC 的均值
  - 新增 `rank_ic_with_details()` 函数：
    - 返回 dict: `{"mean_rank_ic": float, "rank_ic_std": float, "rank_ic_ir": float, "valid_days": int, "daily_ics": list}`
    - `rank_ic_ir = mean_rank_ic / rank_ic_std` (信息比率)
  - 修改 `weekly_ranking_system.py` 的模型比较表：
    - 至少显示 Mean Rank IC
    - 同时显示 valid_days 和 IR

  **Must NOT do**:
  - 不修改 mse_eval 和 ic_eval 函数
  - 不改变 train_and_select_best 的接口（仍用单一 score 选模型）

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO
  - **Parallel Group**: Sequential (Phase 2)
  - **Blocks**: Phase 3
  - **Blocked By**: Phase 1

  **References**:
  - `model_trainer.py:503-515` - 当前 rank_ic_eval() 全样本 spearmanr 实现
  - `model_trainer.py:530-599` - train_and_select_best() 使用 eval_func
  - `weekly_ranking_system.py:89-104` - 模型比较表打印逻辑

  **Acceptance Criteria**:
  - [ ] 新 rank_ic_eval() 不再对全样本直接做 Spearman
  - [ ] 返回值为按日横截面 Rank IC 均值
  - [ ] 模型比较表显示 Mean Rank IC + valid_days + IR
  - [ ] 模型选择逻辑正常工作不报错

  **QA Scenarios**:

  ```
  Scenario: Phase 2 - 验证横截面 Rank IC 计算
    Tool: Bash (python)
    Preconditions: conda activate trading, cd E:\CODE\trading
    Steps:
      1. 运行 python model_trainer.py --eval rank_ic 2>&1 | tee .sisyphus/evidence/phase2-rank-ic.txt
      2. 检查输出中包含 "Mean Rank IC" 或类似横截面统计
      3. 检查输出中包含 "valid_days" 或有效交易日数
    Expected Result: 日志显示按日分组的 Rank IC 统计
    Evidence: .sisyphus/evidence/phase2-rank-ic.txt
  ```

  **Commit**: YES (groups with 2)
  - Message: `fix(phase2): implement cross-sectional daily Rank IC evaluation`

---

- [ ] 3. Phase 3: 信号日期与执行日期对齐修复

  **What to do**:
  - 修改 `weekly_ranking_system.py` 的 `build_prediction_dict()` 函数：
    - 当前逻辑：`date_str = pd.Timestamp(dt).strftime("%Y-%m-%d")` 直接用预测日期做 key
    - 修改为：信号日期 T 的预测用于 T+1 交易日执行
    - 新增辅助函数 `get_execution_date(signal_date_str)` 返回下一个交易日
    - 在 pred_dict 中使用 execution_date 作为 key
  - 修改 `WeeklyRankStrategy` 的 `next()` 方法：
    - 日志中打印"score date"和"execution date"
    - 确保不会把某日信号用于同日成交
  - 在代码注释中明确说明为什么这样处理时序

  **Must NOT do**:
  - 不改变周一买周五卖的核心策略逻辑
  - 不修改 Backtrader 的数据加载逻辑

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO
  - **Parallel Group**: Sequential (Phase 3)
  - **Blocks**: Phase 4
  - **Blocked By**: Phase 2

  **References**:
  - `weekly_ranking_system.py:135-180` - build_prediction_dict() 当前逻辑
  - `weekly_ranking_system.py:187-258` - WeeklyRankStrategy 策略类
  - `weekly_ranking_system.py:205-258` - next() 方法中使用 date_str 查找 predictions

  **Acceptance Criteria**:
  - [ ] 回测日志中能看到"信号日期"和"执行日期"
  - [ ] 不再出现同日信号同日交易
  - [ ] 回测可正常运行
  - [ ] 代码注释说明时序处理原因

  **QA Scenarios**:

  ```
  Scenario: Phase 3 - 验证信号/执行日期错开
    Tool: Bash (python)
    Preconditions: conda activate trading, cd E:\CODE\trading
    Steps:
      1. 运行 python weekly_ranking_system.py 2>&1 | tee .sisyphus/evidence/phase3-date-alignment.txt
      2. 检查 trade log 中能看到 signal date 和 execution date
      3. 确认不存在同日信号同日交易的情况
    Expected Result: 日志中信号日期和执行日期不同
    Evidence: .sisyphus/evidence/phase3-date-alignment.txt
  ```

  **Commit**: YES (groups with 3)
  - Message: `fix(phase3): align signal date with execution date to avoid look-ahead bias`

---

- [ ] 4. Phase 4: 训练前数据质量闸门

  **What to do**:
  - 从 `check_alpha158_quality.py` 抽取可复用函数 `assess_dataset_quality()`：
    - 参数: dataset, segment="train", 可选阈值参数
    - 返回: `{"ok": bool, "issues": [str], "warnings": [str], "metrics": dict}`
    - 检查项: train clean samples, feature NaN rate, label std, median correlation
    - 阈值: samples < 10000 => fail, NaN > 0.5 => fail, label_std < 0.005 => fail, median_corr < 0.01 => fail
  - 修改 `weekly_ranking_system.py`：
    - 在训练前调用 `assess_dataset_quality()`
    - 当出现 critical issues 时抛错终止训练
    - 当只有 warnings 时打印 warning 但继续
  - 保留 `check_alpha158_quality.py` 的独立运行能力

  **Must NOT do**:
  - 不删除 check_alpha158_quality.py 的现有功能
  - 不改变阈值逻辑（复用现有阈值）

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO
  - **Parallel Group**: Sequential (Phase 4)
  - **Blocks**: Phase 5
  - **Blocked By**: Phase 3

  **References**:
  - `check_alpha158_quality.py:80-164` - 质量检查逻辑（需抽取为函数）
  - `check_alpha158_quality.py:200-226` - 阈值判断逻辑
  - `weekly_ranking_system.py:79-104` - train_models() 前需插入质量检查

  **Acceptance Criteria**:
  - [ ] assess_dataset_quality() 函数可从其他模块导入
  - [ ] 数据不达标时训练终止并打印失败原因
  - [ ] 只有 warning 时训练继续但打印 warning
  - [ ] check_alpha158_quality.py 仍可独立运行

  **QA Scenarios**:

  ```
  Scenario: Phase 4 - 验证数据质量闸门
    Tool: Bash (python)
    Preconditions: conda activate trading, cd E:\CODE\trading
    Steps:
      1. 运行 python check_alpha158_quality.py 2>&1 | tee .sisyphus/evidence/phase4-quality-check.txt
      2. 确认脚本正常输出质量检查结果
      3. 验证 assess_dataset_quality 函数可被导入
    Expected Result: 质量检查正常输出，函数可复用
    Evidence: .sisyphus/evidence/phase4-quality-check.txt
  ```

  **Commit**: YES (groups with 4)
  - Message: `feat(phase4): add pre-training data quality gate`

---

- [ ] 5. Phase 5: 降低单股系统噪声交易

  **What to do**:
  - 修改 `single_stock_system.py`：
    - 新增 CLI 参数: `--buy-threshold` (默认 0.001), `--sell-threshold` (默认 -0.001), `--min-hold-days` (默认 2)
    - 修改 `AutoMLTimingStrategy` 类：
      - 新增 params: buy_threshold, sell_threshold, min_hold_days
      - 买入条件: `score > buy_threshold` (而非 `score > 0`)
      - 卖出条件: `score < sell_threshold` (而非 `score < 0`)
      - 新增持仓天数跟踪，持有期 < min_hold_days 时不卖出（除非 score 极低）
    - 回测日志增加:
      - 信号值
      - 当前持仓天数
      - 触发买卖的原因
    - 统计结果增加:
      - total trades
      - average holding days
      - trade win rate (已有)

  **Must NOT do**:
  - 不改分类模型
  - 不改变单股系统基本运行流程
  - 不破坏现有 CLI 参数

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO
  - **Parallel Group**: Sequential (Phase 5)
  - **Blocks**: None
  - **Blocked By**: Phase 4

  **References**:
  - `single_stock_system.py:113-141` - AutoMLTimingStrategy 类
  - `single_stock_system.py:130-141` - next() 方法中 score > 0 / score < 0 逻辑
  - `single_stock_system.py:167-182` - CLI 参数定义
  - `single_stock_system.py:93-165` - run_backtest() 函数

  **Acceptance Criteria**:
  - [ ] 默认策略不再是 score > 0 就买
  - [ ] CLI 可调整阈值和最短持有期
  - [ ] 回测输出显示交易次数、平均持有天数
  - [ ] 不破坏现有运行流程

  **QA Scenarios**:

  ```
  Scenario: Phase 5 - 验证阈值交易
    Tool: Bash (python)
    Preconditions: conda activate trading, cd E:\CODE\trading
    Steps:
      1. 运行 python single_stock_system.py 600519 2>&1 | tee .sisyphus/evidence/phase5-noise-reduction.txt
      2. 检查输出中包含 buy_threshold, sell_threshold, min_hold_days 信息
      3. 检查交易次数相比之前减少或持有行为更稳定
    Expected Result: 默认阈值生效，交易行为更稳健
    Evidence: .sisyphus/evidence/phase5-noise-reduction.txt
  ```

  **Commit**: YES (groups with 5)
  - Message: `feat(phase5): reduce noise trading with thresholds and min hold period`

---

- [ ] 6. 运行所有验证并生成 result.md

  **What to do**:
  - 依次运行每个 Phase 的验证命令
  - 捕获所有输出
  - 生成 result.md 文件，包含：
    - 每个 Phase 的变更摘要
    - 原因说明
    - 验收命令
    - 验收结果（关键日志）
    - 风险与后续
    - 最终总结（根因分析、口径修复 vs alpha 优化、当前限制、下一步建议）

  **Must NOT do**:
  - 不伪造结果
  - 如果数据不达标，如实记录

  **Recommended Agent Profile**:
  - **Category**: `quick`
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO
  - **Parallel Group**: Sequential (final step)
  - **Blocks**: None
  - **Blocked By**: Phase 1-5

  **References**:
  - `task.md:475-535` - 每个 Phase 的输出格式要求和最终交付要求

  **Acceptance Criteria**:
  - [ ] result.md 文件生成在 E:\CODE\trading\result.md
  - [ ] 包含所有 5 个 Phase 的完整输出
  - [ ] 包含最终总结

  **QA Scenarios**:

  ```
  Scenario: 验证 result.md 完整性
    Tool: Bash
    Preconditions: All phases completed
    Steps:
      1. 检查 result.md 文件存在
      2. 检查包含 "Phase 1" 到 "Phase 5" 所有章节
      3. 检查包含最终总结
    Expected Result: result.md 完整包含所有要求内容
    Evidence: .sisyphus/evidence/result-completeness.txt
  ```

  **Commit**: YES
  - Message: `docs: add result.md with all phase verification results`

---

## Final Verification Wave (MANDATORY)

- [ ] F1. **Plan Compliance Audit** — `oracle`
- [ ] F2. **Code Quality Review** — `unspecified-high`
- [ ] F3. **Real Manual QA** — `unspecified-high`
- [ ] F4. **Scope Fidelity Check** — `deep`

---

## Commit Strategy

- **1**: `fix(phase1): align label_expr definition with dataset creation` — qlib_setup.py, weekly_ranking_system.py, check_alpha158_quality.py
- **2**: `fix(phase2): implement cross-sectional daily Rank IC evaluation` — model_trainer.py, weekly_ranking_system.py
- **3**: `fix(phase3): align signal date with execution date` — weekly_ranking_system.py
- **4**: `feat(phase4): add pre-training data quality gate` — check_alpha158_quality.py, weekly_ranking_system.py
- **5**: `feat(phase5): reduce noise trading with thresholds` — single_stock_system.py
- **6**: `docs: add result.md with verification results` — result.md

---

## Success Criteria

### Verification Commands
```bash
# Phase 1
python weekly_ranking_system.py 2>&1 | head -30  # 应显示 label_expr

# Phase 2
python model_trainer.py --eval rank_ic  # 应显示横截面 Rank IC

# Phase 3
python weekly_ranking_system.py  # trade log 应显示 signal/execution date

# Phase 4
python check_alpha158_quality.py  # 应输出质量检查结果

# Phase 5
python single_stock_system.py 600519  # 应使用阈值交易
```

### Final Checklist
- [ ] 标签定义对齐（Phase 1）
- [ ] 横截面 Rank IC（Phase 2）
- [ ] 信号/执行日期对齐（Phase 3）
- [ ] 数据质量闸门（Phase 4）
- [ ] 单股降噪交易（Phase 5）
- [ ] result.md 完整输出
