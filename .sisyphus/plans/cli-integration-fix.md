# CLI 接入修复计划

## TL;DR

> **Quick Summary**: 将已修复的研究层逻辑（数据质量闸门、label_expr、rank_ic_with_details、阈值化交易、模型 metadata、RF 训练日志）完整接入 3 个 CLI 模块（automl_train / automl_predict / automl_backtest），修复 rank_ic_eval 日内对齐，统一 score 解释规则。
>
> **Deliverables**:
> - `cli/automl_train.py` — 质量闸门、label_expr/market 参数、metadata 保存、compare 增强
> - `cli/automl_predict.py` — 阈值化 score 解释、metadata 加载、统一推荐文案
> - `cli/automl_backtest.py` — 阈值化交易、metadata 加载
> - `model_trainer.py` — rank_ic_eval 对齐修复、RF 训练日志增强
> - `trading_system/qlib_setup.py` — 已有 label_expr 支持（已验证）
>
> **Estimated Effort**: Medium (8 phases, sequential)

---

## Context

### Original Request
用户更新了 task.md，指出已修复的研究层逻辑尚未完整接入 CLI 入口，导致"脚本层口径"和"CLI 层口径"不一致。8 个 Phase 需要修复。

### Research Findings
- `cli/automl_train.py` 的 `cmd_train`/`cmd_compare`/`cmd_single` 直接调用 `create_alpha158_dataset()` 不传 label_expr/market
- `cli/automl_predict.py` 和 `cli/automl_backtest.py` 使用 `score > 0 => BUY` 简单规则
- `model_trainer.py` 的 `rank_ic_eval()` 已改为按日分组，但每日 pred/label 没有二次交集对齐
- 模型保存为裸 pickle，无 metadata
- `RFModel.fit()` 日志不足

---

## Work Objectives

### Core Objective
让 CLI 入口与研究层修复成果完全对齐，统一所有口径。

### Definition of Done
- [ ] 所有 8 个 Phase 修改完成
- [ ] 每个 Phase 有独立验收命令
- [ ] 所有修改向后兼容

---

## Execution Strategy

```
Phase 1: 数据质量闸门接入 CLI (automl_train.py)
    ↓
Phase 2: CLI 显式支持 label_expr/market (automl_train.py)
    ↓
Phase 3: rank_ic_eval 日内对齐修复 (model_trainer.py)
    ↓
Phase 4: compare 输出增强 (automl_train.py)
    ↓
Phase 5: 模型 metadata 保存/加载 (automl_train.py + automl_predict.py + automl_backtest.py)
    ↓
Phase 6: 统一 score 解释规则 (automl_predict.py + automl_backtest.py)
    ↓
Phase 7: 增强 RF 训练日志 (model_trainer.py)
    ↓
Phase 8: 修帮助文案 (all CLI files)
```

---

## TODOs

- [ ] 1. Phase 1: 数据质量闸门接入 CLI
  - `cli/automl_train.py`: 在 `cmd_train`/`cmd_compare`/`cmd_single` 创建 dataset 后调用 `assess_dataset_quality()`
  - 导入 `from check_alpha158_quality import assess_dataset_quality`
  - FAIL 时打印 issues 并 return 1，WARN 时打印 warnings 继续
  - 日志: clean_samples, feature_nan_rate, label_std, median_corr, PASS/FAIL
  - **Acceptance**: `python -m cli.automl_train train` 在坏数据上直接失败

- [ ] 2. Phase 2: CLI 显式支持 label_expr/market
  - `cli/automl_train.py`: `p_train`/`p_single`/`p_compare` 新增 `--label-expr` 和 `--market` 参数
  - 默认 None，日志打印"Label expr: (default)" 或 "Label expr: Ref($close, -5)/..."
  - 传入 `create_alpha158_dataset(label_expr=..., market=...)`
  - **Acceptance**: `python -m cli.automl_train train --label-expr "Ref($close, -5)/Ref($open, -1) - 1" --market csi300`

- [ ] 3. Phase 3: rank_ic_eval 日内对齐修复
  - `model_trainer.py`: 修改 `rank_ic_eval()` 和 `rank_ic_with_details()`
  - 对每个 datetime: 先取 p_group, l_group, 再做 `common_day = p_group.index.intersection(l_group.index)`
  - 用 `p_day = p_group.loc[common_day]`, `l_day = l_group.loc[common_day]`
  - 确保传入 spearmanr 的两个向量长度一致、索引顺序一致
  - **Acceptance**: `python -m cli.automl_train compare --eval rank_ic` 无错位评估

- [ ] 4. Phase 4: compare 输出增强
  - `cli/automl_train.py` 的 `cmd_compare`: 如果 `args.eval == "rank_ic"` 使用 `rank_ic_with_details()`
  - 输出: Mean Rank IC / Days / IR / Time
  - 非 rank_ic 保持原有输出
  - 失败模型显示 N/A
  - **Acceptance**: `python -m cli.automl_train compare --eval rank_ic` 输出增强表格

- [ ] 5. Phase 5: 模型 metadata 保存/加载
  - `cli/automl_train.py`: 保存为 `{"model": model_obj, "model_name": ..., "task_type": ..., "market": ..., "label_expr": ..., "eval_method": ..., "train_start": ..., "train_end": ..., "valid_start": ..., "valid_end": ..., "test_start": ..., "test_end": ..., "created_at": ...}`
  - `cli/automl_predict.py` 和 `cli/automl_backtest.py`: 加载时兼容旧版（直接 pickle.load 是模型对象）和新版（dict 含 "model" key）
  - 加载后打印 metadata 摘要
  - 语义不匹配时 warning
  - **Acceptance**: 新旧模型文件均可读取

- [ ] 6. Phase 6: 统一 score 解释规则
  - `cli/automl_predict.py`: `cmd_stock`/`cmd_rank`/`cmd_signal` 不再用 `score > 0 => BUY`
  - 新增 `--buy-threshold`/`--sell-threshold` 参数（默认 0.001/-0.001）
  - 统一推荐文案: score > buy_threshold*2 => Strong Buy, > buy_threshold => Buy, < sell_threshold*2 => Strong Sell, < sell_threshold => Sell, else Hold
  - `cli/automl_backtest.py`: `run_single_stock_backtest()` 引入 buy_threshold/sell_threshold/min_hold_days 参数
  - 新增 CLI 参数 `--buy-threshold`/`--sell-threshold`/`--min-hold-days`
  - **Acceptance**: `automl_predict` 和 `automl_backtest` 不再用零阈值

- [ ] 7. Phase 7: 增强 RF 训练日志
  - `model_trainer.py` 的 `RFModel.fit()`: 分阶段日志
  - 读取训练集耗时、数据预处理耗时（y 转 numpy, NaN mask, 有效样本数, 特征维度）、模型初始化耗时、fit 耗时、总耗时
  - fit 参数打印: n_estimators, max_depth, min_samples_leaf, n_jobs
  - 超过 30 秒打印提醒
  - 训练后打印 "model fitted successfully"
  - **Acceptance**: RF 训练日志明显更详细

- [ ] 8. Phase 8: 修帮助文案
  - `cli/automl_train.py`: 修正 `stock 600519` 示例（stock 是位置参数）
  - `cli/automl_predict.py`: 修正 `stock --stock 600519` 为 `stock 600519`
  - `cli/automl_backtest.py`: `weekly` 标注为 "ranking preview"
  - **Acceptance**: `--help` 中示例与真实参数一致

---

## Success Criteria

### Verification Commands
```bash
# Phase 1
python -m cli.automl_train train

# Phase 2
python -m cli.automl_train train --label-expr "Ref($close, -5)/Ref($open, -1) - 1" --market csi300

# Phase 3
python -m cli.automl_train compare --eval rank_ic

# Phase 4
python -m cli.automl_train compare --eval rank_ic

# Phase 5
python -m cli.automl_train train --save-model && python -m cli.automl_predict stock 600519

# Phase 6
python -m cli.automl_backtest stock 600519 --buy-threshold 0.003 --sell-threshold -0.003 --min-hold-days 3

# Phase 7
python -m cli.automl_train compare

# Phase 8
python -m cli.automl_train --help
python -m cli.automl_predict --help
python -m cli.automl_backtest --help
```
