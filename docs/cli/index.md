# 命令行入口

## 最终 T3 每日操作

| 场景 | 命令 |
|---|---|
| 更新股票与指数数据 | `python -m cli.t3 update-data --date YYYY-MM-DD` |
| 从冻结矩阵训练最终模型 | `python -m cli.t3 train` |
| 每日生成评分 | `python -m cli.t3 score --date YYYY-MM-DD --output scores.csv` |
| 收盘后判断买卖 | `python -m cli.t3 plan --date YYYY-MM-DD --scores scores.csv --output plan.json` |
| 开盘检查交易约束 | `python -m cli.t3 check-open --date YYYY-MM-DD --quotes quotes.csv --output checked.csv` |
| 下一交易日记录成交 | `python -m cli.t3 reconcile --date YYYY-MM-DD --fills fills.csv` |
| 查看账本 | `python -m cli.t3 status` |

参数、文件格式与异常处理见 [T3 操作手册](t3.md)。

## 研究与历史兼容

`python -m cli --help` 提供因子、模型、策略及不可变产物接口。`cli.factor`、`cli.train`、`cli.predict` 和 `cli.experiment` 仍可复查旧研究，但它们的默认模型与策略不会替代 T3 日常入口。研究产物保持在 `experiment_store/` 与 `artifact_store/`。
