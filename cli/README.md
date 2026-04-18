# 实验编排 CLI

实验编排 CLI 是量化交易系统的统一入口，用于管理实验的完整生命周期。

## 功能

- **run**: 运行完整实验流程（数据加载 → 因子准备 → 模型预测 → 策略生成 → 回测 → 报告）
- **list**: 列出所有历史实验
- **show**: 显示实验详情
- **latest**: 显示最新实验
- **replay**: 回放历史实验

## 使用方法

### 运行实验

```bash
# 基本运行
python -m cli.experiment run --strategy weekly_top5

# 指定参数
python -m cli.experiment run \
    --strategy weekly_top5 \
    --model lgbm_regression \
    --market csi300 \
    --train-start 2021-01-01 \
    --train-end 2024-12-31 \
    --backtest-start 2023-01-01 \
    --backtest-end 2024-12-31 \
    --initial-capital 10000000
```

### 参数说明

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `--strategy` | weekly_top5 | 策略类型：weekly_top5, weekly_top20 |
| `--factor-set` | latest | 因子集：latest, alpha158, alpha158_plus_custom |
| `--model` | lgbm_regression | 模型类型：lgbm_regression, lgbm_ranking |
| `--market` | csi300 | 股票池 |
| `--train-start` | 2021-01-01 | 训练开始日期 |
| `--train-end` | 2024-12-31 | 训练结束日期 |
| `--backtest-start` | 2023-01-01 | 回测开始日期 |
| `--backtest-end` | 2024-12-31 | 回测结束日期 |
| `--initial-capital` | 10000000 | 初始资金 |

### 列出实验

```bash
python -m cli.experiment list
```

### 显示实验详情

```bash
# 显示最新实验
python -m cli.experiment latest

# 显示指定实验
python -m cli.experiment show --run-id run_20260418_120000
```

### 回放实验

```bash
python -m cli.experiment replay --run-id run_20260418_120000
```

## 目录结构

```
experiment_store/
├── latest/                      # 最新实验（符号链接或副本）
├── run_20260418_120000/          # 时间戳命名的实验目录
│   ├── config.json               # 实验配置
│   ├── metadata.json             # 实验元数据
│   ├── report.md                 # 实验报告
│   └── report_summary.json       # 报告摘要
└── run_20260418_150000/
    └── ...
```

## 实验报告

报告包含以下章节：

1. **执行摘要**: 展示实验配置参数
2. **因子分析**: 展示因子评估指标
3. **模型训练**: 展示模型训练结果
4. **策略生成**: 展示策略生成结果
5. **回测分析**: 展示回测绩效指标（年化收益、Sharpe、最大回撤等）
6. **实验结果**: 实验结果汇总

## 依赖模块

- `trading_system.common`: 日志和目录管理
- `trading_system.factor_store`: 因子加载
- `trading_system.model_store`: 模型加载
- `trading_system.report_generator`: 报告生成
- `trading_system.pipeline`: 策略和回测执行