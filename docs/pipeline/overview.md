# T3 流水线概览

```text
更新 CSI300 股票与指数日线
        ↓
Alpha158 + AMIHUD20 + IVOL20
        ↓
冻结参数 LightGBM 三种子最终模型 → 每日完整排名
        ↓
双周周二 Top5 双 cohort + 每月 2 次替换预算
        ↓
收盘集中度检查 → 下一开盘待执行指令
        ↓
成交回填 → 现金、持仓、cohort 账本
```

日常 CLI、输入格式及异常流程见 [T3 操作手册](../cli/t3.md)。历史选型与 S8 审计见 [最终策略选择记录](../strategy/final-stage-selection.md)。历史 `run_backtest.py`、`cli.pipeline` 与通用策略注册表属于研究接口，不负责 T3 每日订单。

当前模型由已冻结因子矩阵最终拟合。因子使用现有 Qlib/Challenger 接口，模型使用独立目录，T3 规则集中在 `trading_system/t3_daily.py`。更换任一层都需要新的输入产物与验证，原始历史实验文件不变。
