# 快速开始 v4.2

> **当前策略决定（2026-10-01）：** 项目负责人已选择 T3 `C1_BREACH_ONLY_GUARD` 作为最终策略架构。S8 执行时序门槛仍为 FAIL，因此当前记录为“已选定、未具备实盘启用资格”；本指南中的通用 CLI 和 `weekly_top5` 示例不会运行 T3，也不会更改生产 alias。查看[最终策略选择记录](docs/strategy/final-stage-selection.md)。

## 操作流程

按以下顺序执行：环境检查 → 数据更新 → artifact 生命周期查询/校验 → 固定 ID 回放。

---

## 第一步：环境检查

```bash
conda activate trade
python -m cli.env
```

确认 qlib 数据路径正常即可。

---

## 第二步：数据更新（可选）

如果数据已存在，跳过此步。

```bash
# 首次安装：下载全量历史数据（约 2400+ 交易日）
python -m cli.data full --pool csi300

# 日常使用：增量更新最新交易日数据
python -m cli.data update --pool csi300
```

---

## 第三步：统一产物入口

```bash
python -m cli --help
python -m cli run list

# 已有预测产物时，生成策略目标权重
python -m cli pipeline strategy --prediction-run-id <prediction_run_id>

# 使用显式价格面板执行回测
python -m cli pipeline backtest \
  --strategy-run-id <strategy_run_id> \
  --prices prices.pkl
```

生命周期、artifact 校验、比较、回放和 legacy 清单统一从 `python -m cli` 进入。

## 第四步：旧链路回测（仅兼容验证）

`run_backtest.py` 是历史兼容入口。它当前仍可运行，但因标签、切分和执行链路正在迁移，输出不能作为正式因子/模型研究基准。

运行时会打印 `LEGACY WORKFLOW` 提示；它不会更新新 artifact store 的生产 alias。

```bash
python run_backtest.py
```

### 历史因子配置（待复核）

| 参数 | 因子数 | 说明 |
|------|--------|------|
| `custom` | 114 | AlphaPulse + QuantEdge（历史配置，待正式协议复核） |
| `alpha158` | 158 | Qlib 标准因子（存在兼容性问题） |
| `custom_combo` | 272 | Alpha158 + 自定义组合（存在兼容性问题） |

### 示例

```bash
# 使用历史默认因子（仅兼容验证）
python run_backtest.py

# 持仓 10 只
python run_backtest.py --top-n 10

# 自定义时间范围
python run_backtest.py --train-start 2020-01-01 --test-end 2024-06-30
```

---

## 第四步：查看结果

```bash
# 查看最新实验报告
cat experiment_store/latest/report.md

# 查看净值曲线
cat experiment_store/latest/equity_curve.csv

# 查看交易记录
cat experiment_store/latest/trades.csv

# 查看调仓信号
cat experiment_store/latest/signals.csv

# 列出所有实验
python -m cli.experiment list

# 查看指定实验详情
python -m cli.experiment show --run-id run_20260418_120000
```

---

## 日常使用

### 每日收盘后

```bash
# 1. 更新数据
python -m cli.data update --pool csi300

# 2. 重新回测
python run_backtest.py
```

### 调整持仓数量

```bash
# 持仓 10 只
python run_backtest.py --top-n 10

# 持仓 20 只
python run_backtest.py --top-n 20
```

### 保存当前配置

```bash
python run_backtest.py --factor custom --top-n 10 --save-config my_config.json
```

### 使用保存的配置

```bash
python run_backtest.py --config my_config.json
```

---

## 历史回测结果（待复核，不作为正式基准）

| 配置 | 年化收益 | Sharpe | 最大回撤 |
|------|----------|--------|----------|
| custom | 已归档，待按正式协议复核 | 已归档 | 已归档 |

---

## 完整文档

- [docs/index.md](docs/index.md) — 文档索引
- [docs/pipeline/overview.md](docs/pipeline/overview.md) — Pipeline 流程详解
- [docs/cli/index.md](docs/cli/index.md) — CLI 命令参考
