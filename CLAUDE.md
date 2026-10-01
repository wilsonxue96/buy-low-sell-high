# 项目操作指引

当前最终策略为 T3。每日数据更新、评分、选股、买卖计划与成交回填使用 `python -m cli.t3`；命令和数据格式见 [T3 操作手册](docs/cli/t3.md)。

冻结历史 T3 回测的 S8 时序门槛为 FAIL：以收盘价检测超限后又以同一收盘价成交。当前操作代码在收盘后生成下一开盘指令，不复用该收益结论。研究与历史审计见 [最终策略选择记录](docs/strategy/final-stage-selection.md)。

`trading_system/t3_model.py` 管理最终模型训练与每日评分；`trading_system/t3_daily.py` 管理状态、双 cohort、替换预算及集中度判断；`cli/t3.py` 是操作入口。因子、模型、策略的通用研究注册表及历史实验仍保留，旧 `run_backtest.py` 和 `cli.train/predict/experiment` 不作为每日交易入口。

验证：`python -m pytest tests/unit/test_t3_daily.py tests/unit/test_t3_data_update.py`。完整测试：`python -m pytest tests/`。
