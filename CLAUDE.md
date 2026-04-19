# CLAUDE.md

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
python run_backtest.py --save-config my_config.json

# 命令行参数覆盖配置文件（保持向后兼容）
python run_backtest.py --factor alpha158 --top-n 10
python run_backtest.py --factor custom_combo
```

### 配置文件格式

配置文件 `configs/best.json` 结构：
```json
{
  "version": 1,
  "factor": {"type": "custom", "params": {}},
  "model": {
    "type": "lgbm",
    "params": {
      "n_estimators": 200,
      "learning_rate": 0.05,
      "max_depth": 8
    }
  },
  "strategy": {"type": "weekly_top5", "top_n": 5},
  "backtest": {
    "train_start": "2021-01-01",
    "train_end": "2023-12-31",
    "test_start": "2024-01-01",
    "test_end": "2024-12-31",
    "initial_capital": 10000000
  }
}
```

### 测试
```bash
# 运行所有测试
python -m pytest tests/ -v

# 运行单个测试文件
python -m pytest tests/unit/test_strategies.py -v

# 带详细输出
python -m pytest tests/ -v --tb=short
```

### CLI 命令
```bash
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

### 配置与实验存储结构
```
configs/                       # JSON 配置文件
├── best.json                  # 最佳配置模板（默认）

experiment_store/
├── latest/                    # 最新实验软链接
├── reports/                   # 历史报告
├── run_YYYYMMDD_HHMMSS/       # 每次实验
    ├── config.json            # 实验配置（自动保存）
    ├── model.pkl              # 训练模型
    ├── report.md              # 实验报告
    ├── equity_curve.csv       # 净值曲线
    ├── trades.csv             # 交易记录
    ├── signals.csv            # 交易信号
    ├── factor_list.txt        # 因子列表
    └── charts/                # PNG 图表
        ├── equity_curve.png
        ├── monthly_returns.png
        └── performance_summary.png
```

### 因子配置

| 参数 | 因子数 | 说明 |
|------|--------|------|
| `alpha158` | 158 | Qlib 标准因子 |
| `custom` | 114 | AlphaPulse(78) + QuantEdge(36)（**默认，最佳**） |
| `custom_combo` | 272 | Alpha158 + 自定义组合 |

## 关键路径常量

在 `trading_system/common.py` 中定义：
- `PROJECT_ROOT` - 项目根目录
- `EXPERIMENT_STORE` - 实验存储目录
- `FACTOR_STORE` - 因子存储目录
- `MODEL_STORE` - 模型存储目录

## 注意事项

1. **Windows 环境**：`conda activate trading` 环境名
2. **qlib 数据路径**：`C:\Users\Wilson\.qlib\qlib_data\cn_data`
3. **默认因子配置**：`custom`（AlphaPulse+QuantEdge）表现最佳
4. **回测区间**：默认 2024-01-01 ~ 2024-12-31
5. **配置文件**：支持 JSON 格式，默认 `configs/best.json`，支持 `--config` 指定其他文件

## 回测结果参考

| 配置 | 年化收益 | Sharpe | 最大回撤 |
|------|----------|--------|----------|
| alpha158 | 12.28% | 0.17 | -35.08% |
| custom | 30.83% | 0.70 | -20.86% |
| custom_combo | 37.47% | 0.86 | -20.95% |