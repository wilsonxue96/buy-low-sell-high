# A股量化信号平台 v4.2

基于 Qlib 的 A 股横截面股票排序系统，支持因子选择、模型训练、回测的完整流程。

## 快速开始

**[QUICK_START.md](QUICK_START.md)** — 5分钟上手指南，按操作顺序介绍。

```bash
# 1. 环境检查
conda activate trade
python -m cli.env

# 2. 统一产物与运行入口
python -m cli --help

# 3. 查看新 artifact 运行
python -m cli run list --status completed

# 4. 需要回放时使用固定 backtest artifact ID
python -m cli run replay <backtest_run_id>
```

## 系统架构

```
数据层 → 因子层 → 模型层 → 策略层 → 回测层 → 报告层
```

| 组件 | 说明 |
|------|------|
| **因子** | Alpha158 / AlphaPulse / QuantEdge / 组合（以正式实验报告为准） |
| **模型** | LGBM 回归 |
| **最终选定策略** | T3 `C1_BREACH_ONLY_GUARD`（E1 replacement-only + breach-only 集中度减仓） |
| **回测** | T+1、涨跌停、滑点、手续费 |

### 当前策略决策（2026-10-01）

项目负责人选择 T3 作为最终策略架构。该选择不代表它已通过全部实盘门槛：Round 3 的 S8 因“收盘确认超限后按同一收盘价成交”而失败，生产 alias 未变，实盘启用仍受 S8 阻塞。T3 的严格 2–4 单/月目标为 FAIL；已记录 Stage-1 风险控制活动例外。详情见[最终策略选择记录](docs/strategy/final-stage-selection.md)。

## 常用命令

| 场景 | 命令 |
|------|------|
| 统一运行/产物查询 | `python -m cli run list` |
| alias 解析为固定 artifact ID | `python -m cli artifact resolve <alias>` |
| 分数生成策略目标权重 | `python -m cli pipeline strategy --prediction-run-id <id>` |
| 目标权重执行回测 | `python -m cli pipeline backtest --strategy-run-id <id> --prices prices.pkl` |
| 校验产物 | `python -m cli artifact verify <run_id>` |
| 回放回测 | `python -m cli run replay <run_id>` |
| 旧链路回测（兼容验证） | `python run_backtest.py` |
| 旧实验查询（兼容层） | `python -m cli.experiment list` |

## 历史回测结果（待按正式协议复核）

| 配置 | 年化收益 | Sharpe | 最大回撤 |
|------|----------|--------|----------|
| custom | 历史结果待复核 | 历史结果待复核 | 历史结果待复核 |

当前正式因子有效性结论是 `Alpha158-only` 作为默认研究基线；Pulse、QuantEdge 和全量自定义组合暂列 research。旧 `run_backtest.py` 和 `cli.factor/pipeline/train` 仅保留用于兼容验证，不能据此更新生产默认。

## 文档目录

| 文档 | 说明 |
|------|------|
| [QUICK_START.md](QUICK_START.md) | **5分钟快速启动** |
| [docs/index.md](docs/index.md) | 完整文档索引 |
| [docs/strategy/final-stage-selection.md](docs/strategy/final-stage-selection.md) | **最终策略选择、门槛与启用状态** |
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
