# A股量化信号平台 v4.2

基于 Qlib 的 A 股横截面股票排序系统，支持因子选择、模型训练、回测的完整流程。

---

## 系统架构

```
数据层 → 因子层 → 模型层 → 策略层 → 回测层 → 报告层
```

### 核心组件

| 组件 | 说明 |
|------|------|
| **因子** | Alpha158 (158) / AlphaPulse+QuantEdge (114) / 自定义组合 |
| **模型** | LGBM (回归/排序) |
| **策略** | weekly_top5 (周频精选5只) |
| **回测** | T+1、涨跌停、滑点、手续费 |
| **存储** | experiment_store/ 统一管理 |

---

## 快速开始

### 1. 环境检查
```bash
conda activate trading
python -m cli.env
```

### 2. 回测（一条命令完成全流程）

```bash
# 使用默认配置（加载 configs/best.json）
python run_backtest.py

# 指定配置文件
python run_backtest.py --config my_config.json

# 保存当前配置
python run_backtest.py --factor alpha158 --save-config backup.json

# 命令行参数覆盖配置文件
python run_backtest.py --factor custom_combo --top-n 10
```

### 配置文件格式

```json
{
  "version": 1,
  "factor": {"type": "custom", "params": {}},
  "model": {
    "type": "lgbm",
    "params": {"n_estimators": 200, "learning_rate": 0.05}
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

### 3. 查看结果

```bash
# 列出所有实验
ls experiment_store/run_*/

# 查看最新实验报告
cat experiment_store/latest/report.md

# 查看净值曲线
cat experiment_store/latest/equity_curve.csv
```

---

## 参数说明

### 配置文件参数 (`configs/best.json`)

| 参数 | 说明 |
|------|------|
| `factor.type` | 因子类型：`alpha158` / `custom` / `custom_combo` |
| `model.params` | LGBM 超参数 |
| `strategy.top_n` | 持仓数量 |
| `backtest.train_start/end` | 训练区间 |
| `backtest.test_start/end` | 测试区间 |
| `backtest.initial_capital` | 初始资金 |

### 命令行参数

| 参数 | 说明 |
|------|------|
| `--config`, `-c` | 配置文件路径（默认：`configs/best.json`） |
| `--factor`, `-f` | 覆盖配置的因子类型 |
| `--top-n`, `-n` | 覆盖配置的持仓数量 |
| `--train-start/end` | 覆盖配置的区间 |
| `--save-config` | 保存当前配置到文件 |

---

## 存储结构

```
configs/                       # JSON 配置文件
├── best.json                  # 最佳配置模板（默认）

experiment_store/
├── latest/                    # 最新实验软链接
├── reports/                   # 所有报告（历史报告统一存放）
└── run_YYYYMMDD_HHMMSS/    # 每次实验
    ├── config.json           # 实验配置（自动保存）
    ├── model.pkl            # 训练模型
    ├── factor_list.txt      # 因子列表
    ├── signals.csv          # 调仓信号
    ├── trades.csv           # 交易记录
    ├── equity_curve.csv     # 净值曲线
    ├── charts/              # 图表（PNG）
    │   ├── equity_curve.png
    │   ├── monthly_returns.png
    │   └── performance_summary.png
    └── report.md            # 实验报告
```

---

## 回测结果对比

| 因子配置 | 年化收益 | Sharpe | 最大回撤 |
|----------|----------|--------|----------|
| Alpha158 (158) | 12.28% | 0.17 | -35.08% |
| **Custom (114)** | **30.83%** | **0.70** | **-20.86%** |
| Custom Combo (272) | ~37% | ~0.85 | ~-21% |

**推荐使用 `--factor custom`（默认配置）**

---

## CLI 命令参考

```bash
# 因子评估
python -m cli.factor eval --market csi300

# 模型训练
python -m cli.train cross-sectional --label 5

# 实验编排
python -m cli.experiment run --strategy weekly_top5
python -m cli.experiment list
python -m cli.experiment show --run-id run_20260418_120000
```

---

## 文档

| 文档 | 说明 |
|------|------|
| [QUICK_START.md](./QUICK_START.md) | 5分钟快速启动 |
| [docs/index.md](./docs/index.md) | 完整文档索引 |
| [docs/api/config.md](./docs/api/config.md) | 配置系统详解 |

---

## 版本历史

| 版本 | 说明 |
|------|------|
| 1.x-3.x | 初始版本，模型池 |
| 4.0 | 精简截面模型，数据扩展 |
| 4.1 | 全链路打通 |
| **4.2** | 参数化配置，实验统一存储 |

---

## 工作目录

所有命令在 `E:\CODE\trading\` 下执行。

数据路径：`C:\Users\Wilson\.qlib\qlib_data\cn_data`