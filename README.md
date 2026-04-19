# A股量化信号平台 v4.2

基于 Qlib 的 A 股横截面股票排序系统，支持因子选择、模型训练、回测的完整流程。

## 快速开始

**[QUICK_START.md](QUICK_START.md)** — 5分钟上手指南，按操作顺序介绍。

```bash
# 1. 环境检查
conda activate trading
python -m cli.env

# 2. 一键回测（推荐）
python run_backtest.py

# 3. 查看结果
cat experiment_store/latest/report.md
```

## 系统架构

```
数据层 → 因子层 → 模型层 → 策略层 → 回测层 → 报告层
```

| 组件 | 说明 |
|------|------|
| **因子** | AlphaPulse+QuantEdge (114) / Alpha158 (158) / 组合 (272) |
| **模型** | LGBM 回归 |
| **策略** | weekly_top5 (周频精选5只) |
| **回测** | T+1、涨跌停、滑点、手续费 |

## 常用命令

| 场景 | 命令 |
|------|------|
| 回测（默认配置） | `python run_backtest.py` |
| 持仓 10 只 | `python run_backtest.py --top-n 10` |
| 查看历史实验 | `python -m cli.experiment list` |

## 回测结果（2024年测试集）

| 配置 | 年化收益 | Sharpe | 最大回撤 |
|------|----------|--------|----------|
| **custom** | **67.79%** | **1.67** | **-14.17%** |

推荐 `--factor custom`（默认配置）。

## 文档目录

| 文档 | 说明 |
|------|------|
| [QUICK_START.md](QUICK_START.md) | **5分钟快速启动** |
| [docs/index.md](docs/index.md) | 完整文档索引 |
| [docs/pipeline/overview.md](docs/pipeline/overview.md) | Pipeline 流程详解 |
| [docs/cli/index.md](docs/cli/index.md) | CLI 命令参考 |

## 版本历史

| 版本 | 说明 |
|------|------|
| 1.x-3.x | 初始版本，模型池 |
| 4.0 | 精简截面模型，数据扩展 |
| 4.1 | 全链路打通 |
| **4.2** | 参数化配置，实验统一存储 |

## 工作目录

```
E:\CODE\trading\
├── run_backtest.py          # 核心回测入口
├── configs/best.json        # 默认配置
├── experiment_store/         # 实验结果存储
└── docs/                    # 完整文档
```

数据路径：`C:\Users\Wilson\.qlib\qlib_data\cn_data`
