# A股量化全流程系统构建计划

## 任务概述
构建完整的 A 股量化全流程系统，目标策略：CSI300 + LGBM + Weekly Top 5

## ✅ 已完成模块 (v4.2)

### 数据层
- ✅ AkShare 数据采集
- ✅ 本地 CSV 数据存储
- ✅ Qlib 二进制数据

### 因子层
- ✅ Alpha158 (158因子，qlib内置)
- ✅ AlphaPulse (78因子，动量/波动率/量价)
- ✅ QuantEdge (36因子，残差/流动性/异质风险)
- ✅ RSRS (阻力支撑因子)
- ✅ 因子评估、筛选、去冗余

### 模型层
- ✅ LGBM 回归/排序训练
- ✅ Feature importance
- ✅ 模型存储与加载

### 策略层
- ✅ weekly_top5 策略
- ✅ 行业约束、最大持有期、风险开关

### 回测层
- ✅ T+1 约束
- ✅ 涨跌停过滤
- ✅ 滑点、手续费、印花税

### 实验编排
- ✅ 统一入口 `run_backtest.py`
- ✅ 参数化配置 `--factor/--model/--strategy/--top-n`
- ✅ 实验存储 `experiment_store/`
- ✅ 报告生成 `report.md`
- ✅ **图表生成 `charts/` (PNG格式)**

---

## 目录结构

```
E:\CODE\trading\
├── run_backtest.py              # 统一回测入口
├── run_custom_factors_backtest.py # 自定义因子回测
│
├── trading_system/
│   ├── strategies/              # 策略
│   │   ├── base.py
│   │   ├── registry.py
│   │   └── weekly_top5.py
│   ├── backtest/                # 回测引擎
│   │   ├── engine.py
│   │   ├── cost.py
│   │   └── recorder.py
│   ├── factors/                 # 因子库
│   │   ├── alpha_pulse.py      # 78因子
│   │   ├── quant_edge.py       # 36因子
│   │   ├── rsrs.py
│   │   └── evaluator.py
│   ├── models/                 # 模型
│   │   └── ranker.py
│   └── ...
│
├── experiment_store/             # 统一实验存储
│   ├── latest/                  # 最新实验
│   ├── reports/                # 历史报告
│   └── run_YYYYMMDD_HHMMSS/    # 每次实验
│       ├── config.json
│       ├── model.pkl
│       ├── report.md
│       └── ...
│
├── cli/                         # CLI 命令
│   ├── experiment.py
│   ├── train.py
│   └── factor.py
│
└── tests/                       # 测试
    ├── unit/
    └── integration/
```

---

## 使用说明

### 基本回测（一条命令）

```bash
# 默认配置：自定义因子 + LGBM + weekly_top5
python run_backtest.py

# 指定因子
python run_backtest.py --factor alpha158
python run_backtest.py --factor custom         # 默认
python run_backtest.py --factor custom_combo

# 指定持仓数
python run_backtest.py --top-n 10
```

### 实验管理

```bash
# 列出实验
ls experiment_store/run_*/

# 查看最新报告
cat experiment_store/latest/report.md
```

---

## 成功标准

1. ✅ `python run_backtest.py` 可跑通全流程
2. ✅ 支持 `--factor {alpha158/custom/custom_combo}`
3. ✅ 支持 `--top-n N` 调整持仓数量
4. ✅ 每次实验结果保存到 `experiment_store/run_YYYYMMDD_HHMMSS/`
5. ✅ 生成完整 `report.md`
6. ✅ 98个测试全部通过

---

## 回测结果（2024全年）

| 配置 | 年化收益 | Sharpe | 最大回撤 |
|------|----------|--------|----------|
| alpha158 (158因子) | 12.28% | 0.17 | -35.08% |
| custom (114因子) | 30.83% | 0.70 | -20.86% |
| custom_combo (272因子) | 37.47% | 0.86 | -20.95% |

**推荐配置：`python run_backtest.py`（默认使用 custom 因子）**