# 研究发现

## 2026-10-01 最终策略状态

- 最终策略架构由项目负责人选择为 T3 `C1_BREACH_ONLY_GUARD`；冻结配置和指标见[最终策略选择记录](docs/strategy/final-stage-selection.md)。
- Round 3 研究门槛结果不变：T3 的 S8 因收盘后确认 breach 并按同一收盘价成交而 FAIL；实盘启用状态 BLOCKED，生产 alias 未更新。
- 本文件其余策略规则、AGENTS.md 中的最佳因子摘要和早期系统发现是历史材料，不应覆盖上述最终策略决定。

## 项目结构分析

### 现有架构
```
trading_system/
├── factors/           # AlphaPulse, QuantEdge, RSRS, evaluator, selector, dedup
├── models/            # ranker.py (LGBM ranking)
├── pipeline.py        # 训练管道
├── config.py          # TaskConfig, time_config
├── factor_store.py    # 因子结果存储
├── model_store.py     # 模型结果存储
├── common.py          # 日志、目录配置
└── qlib_setup.py      # Qlib 初始化

cli/
├── pipeline.py        # pipeline full/train/show 命令
├── train.py
├── predict.py
└── ...
```

### 关键配置
- TaskConfig: 统一任务配置
- time_config: TRAIN_START="2016-06-01", VALID_END="2024-12-31"
- EvalMetric: IC, IC_IR, RANK_IC, RANK_IC_IR

### 已验证最佳配置 (AGENTS.md)
- 训练: 2021-01-01 to 2023-12-31
- 验证: 2024-01-01 to 2024-12-31
- 最佳组合: Alpha158 + AlphaPulse + QuantEdge
- RankIC ~0.032

---

## 任务书关键要求

### 策略规则
1. 股票池: CSI300
2. 调仓: 周二主调仓, 周五轻调仓
3. 持仓: 5 只, 等权 (20% 每只)
4. 买入: 模型分数前 5%, 可交易过滤
5. 持有: 分数维持前 25%
6. 卖出: 分数掉出阈值 / 替代 / 最长持有期 / 风险退出

### 回测约束
- A 股 T+1
- 涨跌停约束
- 滑点
- 手续费
- 印花税 (卖出端)
- T+1 开盘执行

### 实验存储结构
```
experiment_store/
├── latest/
├── run_YYYYMMDD_HHMMSS/
│   ├── config.json
│   ├── predictions.parquet
│   ├── positions.parquet
│   ├── trades.parquet
│   ├── report.md
│   └── performance.csv
```

---

## 技术选型决策

### 策略框架
- 使用 pandas.DataFrame 表示每日持仓
- 使用 dataclass 定义策略配置
- 策略输出: target_positions (每日目标持仓)

### 回测引擎
- 使用事件驱动 vs 向量化? → **向量化** (更简单高效)
- 记录器: positions, trades, equity_curve
- 费用: 固定滑点比例 + 手续费 + 印花税

### 实验管理
- 使用 run_id 标识实验
- latest 链接指向最新实验
- 支持 replay 任意历史实验
