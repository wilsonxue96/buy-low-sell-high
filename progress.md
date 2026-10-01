# 进度日志

## 2026-10-01 最终策略决策

- 项目负责人选择 T3 `C1_BREACH_ONLY_GUARD` 作为最终策略架构；规范记录见 [最终策略选择](docs/strategy/final-stage-selection.md)。
- 原 Round 3 S8 结果保持 FAIL：收盘确认集中度 breach 后按同一收盘价成交。策略已选定，实盘启用仍 BLOCKED；生产 alias 未更改。
- T3 使用 Stage-1 风险控制活动例外，严格 2–4 单/月目标仍为 FAIL。研究计划已关闭，不启动 Round 4。
- 下面的 2026-04-18 项目记录保留为历史状态，不代表当前配置或策略建议。

## 2026-04-18 v4.2 完成 ✅

### 本次更新

#### 1. 参数化配置支持 ✅
- 修改 `run_backtest.py` 支持 `--factor/--model/--strategy/--top-n` 参数
- 默认使用最佳配置：`custom` 因子 + LGBM + weekly_top5
- 因子选项：`alpha158` (158) / `custom` (114) / `custom_combo` (272)

#### 2. 统一报告与实验存储 ✅
- 将 `reports/` 移动到 `experiment_store/reports/`
- 更新 `trading_system/common.py` 中的路径常量
- 所有实验结果统一存储在 `experiment_store/run_YYYYMMDD_HHMMSS/`

#### 3. 测试通过 ✅
- 98个测试全部通过
- 功能测试：`python run_backtest.py --factor custom` 成功

### 统一回测命令

```bash
# 使用默认配置（最佳）
python run_backtest.py

# 指定因子
python run_backtest.py --factor alpha158
python run_backtest.py --factor custom
python run_backtest.py --factor custom_combo

# 持仓数量
python run_backtest.py --top-n 10
```

### 回测结果对比

| 配置 | 年化收益 | Sharpe | 最大回撤 | 因子数 |
|------|----------|--------|----------|--------|
| alpha158 | 12.28% | 0.17 | -35.08% | 158 |
| **custom** | **30.83%** | **0.70** | **-20.86%** | 114 |
| custom_combo | 37.47% | 0.86 | -20.95% | 272 |

---

## 历史进度

### 2026-04-18 (下午) LGBM 回测集成

- 修改 `run_backtest.py` 使用真实 LGBM 模型
- 添加 `load_model_and_predict()` 函数
- 修复日期格式和 JSON 序列化问题

### 2026-04-18 (上午) 完整系统构建

- 5个 Subagent 完成各模块
- 98个测试全部通过
- 全链路打通：数据 → 因子 → 模型 → 策略 → 回测 → 报告

---

## 文档更新

- ✅ README.md - 重新编写，包含快速开始和参数说明
- ✅ task_plan.md - 更新为最新状态
- ✅ progress.md - 本文件

---

## 待优化（非阻塞）

- [ ] 因子组合优化（超参数调优）
- [ ] 多策略支持（不止 weekly_top5）
- [ ] 实时信号推送
