# CLAUDE.md

> **Current decision (2026-10-01):** The project owner selected T3 `C1_BREACH_ONLY_GUARD` as the final strategy architecture. Round 3 S8 remains FAIL because the frozen guard detects a breach from the official close and fills at that same close; live deployment remains blocked and production aliases are unchanged. This file's `weekly_top5` / `custom` configuration examples are legacy compatibility guidance, not the final strategy. See [final selection](docs/strategy/final-stage-selection.md).

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目概述

A 股量化信号平台 v4.2，基于 Qlib 的横截面股票排序系统，支持因子选择、模型训练、回测的完整流程。

## 常用命令

### 回测（核心命令）
```bash
# 默认加载 configs/best.json 配置
python run_backtest.py

# 指定配置文件
python run_backtest.py --config path/to/config.json

# 保存当前配置为 JSON
python run_backtest.py --factor alpha158 --save-config my_config.json

# 命令行参数覆盖配置文件
python run_backtest.py --factor custom_combo --top-n 10
```

### 配置文件格式 (`configs/best.json`)

```json
{
  "version": 1,
  "factor": {"type": "custom"},
  "model": {"type": "lgbm", "params": {"n_estimators": 200}},
  "strategy": {"type": "weekly_top5", "top_n": 5},
  "backtest": {
    "train_start": "2021-01-01", "test_end": "2024-12-31",
    "initial_capital": 10000000
  }
}
```

### 测试
```bash
# 运行所有测试
python -m pytest tests/ -v

# 运行单个测试文件
python -m pytest tests/unit/test_config_loader.py -v

# 运行特定测试
python -m pytest tests/unit/test_config_loader.py::TestConfigLoader::test_load_valid_config -v
```

### CLI 命令
```bash
# 环境检查
python -m cli.env

# 因子评估
python -m cli.factor eval --market csi300

# 模型训练
python -m cli.train cross-sectional --label 5

# 实验管理
python -m cli.experiment list
python -m cli.experiment show --run-id run_20260418_120000
```

## 架构

### 数据流
```
数据层 → 因子层 → 模型层 → 策略层 → 回测层 → 报告层
```

### 核心模块

| 模块 | 路径 | 说明 |
|------|------|------|
| 配置系统 | `trading_system/config_loader.py` | JSON 配置加载与校验 |
| 配置数据类 | `trading_system/backtest_config.py` | 统一配置数据结构 |
| 回测引擎 | `trading_system/backtest/engine.py` | T+1、涨跌停、滑点、费用 |
| 策略 | `trading_system/strategies/weekly_top5.py` | 周频精选5只 |
| 因子库 | `trading_system/factors/` | AlphaPulse, QuantEdge, RSRS |
| 模型 | `trading_system/models/ranker.py` | LGBM 回归/排序 |

### 实验存储结构

```
experiment_store/
├── latest/                    # 最新实验（符号链接）
├── reports/                   # 历史报告统一存放
└── run_YYYYMMDD_HHMMSS/       # 每次实验
    ├── config.json             # 实验配置（自动保存）
    ├── model.pkl               # 训练模型
    ├── factor_list.txt        # 因子列表
    ├── signals.csv             # 调仓信号
    ├── trades.csv              # 交易记录
    ├── equity_curve.csv        # 净值曲线
    ├── charts/                 # 图表（PNG）
    │   ├── equity_curve.png
    │   ├── monthly_returns.png
    │   └── performance_summary.png
    └── report.md               # 实验报告
```

### 因子配置

| 参数 | 因子数 | 说明 |
|------|--------|------|
| `alpha158` | 158 | Qlib 标准因子 |
| `custom` | 114 | AlphaPulse(78) + QuantEdge(36)（**默认，最佳**） |
| `custom_combo` | 272 | Alpha158 + 自定义组合 |

## 关键路径常量

在 `trading_system/common.py` 中定义：
- `PROJECT_ROOT` — 项目根目录
- `EXPERIMENT_STORE` — 实验输出目录（包含 `latest/` 和 `run_YYYYMMDD_HHMMSS/` 子目录）
- `FACTOR_STORE` — 因子缓存目录
- `MODEL_STORE` — 模型缓存目录
- `LOG_DIR` — 日志目录

## 注意事项

1. **环境**：`conda activate trade`
2. **qlib 数据**：`C:\Users\Wilson\.qlib\qlib_data\cn_data`
3. **快速参考**：[QUICK_START.md](./QUICK_START.md) — 5分钟上手指南

## 回测结果（2024年测试集）

| 配置 | 年化收益 | Sharpe | 最大回撤 |
|------|----------|--------|----------|
| **custom** | **67.79%** | **1.67** | **-14.17%** |

以上回测结果和 `--factor custom` 推荐是 2026-04 的历史说明，不是当前策略/因子晋级决定。当前最终策略选择及启用状态以 [docs/strategy/final-stage-selection.md](docs/strategy/final-stage-selection.md) 为准；本文旧命令示例不得用于推断生产 alias 已更改。
