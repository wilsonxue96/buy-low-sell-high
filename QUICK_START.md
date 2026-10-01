# T3 快速开始

在项目根目录执行，日期均为交易日，收盘数据确认完整后生成计划。

```bash
conda activate trade
# 已交付 model_store/t3_final；仅在要重训时运行：python -m cli.t3 train
python -m cli.t3 update-data --date <今日>
python -m cli.t3 init --date <前一交易日> --cash 10000000
python -m cli.t3 score --date <今日> --output runtime/t3/scores.csv
python -m cli.t3 plan --date <今日> --scores runtime/t3/scores.csv --output runtime/t3/plan.json
```

下一交易日开盘后，根据实际成交情况制作 CSV，再回填：

```bash
python -m cli.t3 check-open --date <下一交易日> \
  --quotes runtime/t3/open_quotes.csv --output runtime/t3/open_checked.csv
python -m cli.t3 reconcile --date <下一交易日> --fills runtime/t3/fills.csv
python -m cli.t3 status
```

`plan.json` 与 `plan.csv` 是待执行建议，无券商下单功能。成交 CSV 的每一行必须按计划顺序填写 `side,symbol,quantity,price,status,reason`；`status` 为 `FILLED` 或 `CANCELLED`。含撤单的状态会暂停自动计划，需按 [操作手册](docs/cli/t3.md) 核对后恢复。

历史 T3 风险减仓同收盘成交的 S8 门槛为 FAIL；当前指令在收盘后形成，最早用于下一交易时段。详见 [最终策略选择记录](docs/strategy/final-stage-selection.md)。
