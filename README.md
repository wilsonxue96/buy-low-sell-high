# T3 A 股每日选股与交易计划

本项目最终选择 T3：CSI300 股票池，`Alpha158 + AMIHUD20 + IVOL20`，LightGBM 回归三种子评分，双周周二刷新两个重叠的 Top5 cohort，每自然月最多两次自主替换。持仓自然漂移；单股超过 25% 或前三大合计超过 50% 时，仅生成减仓指令。

**日常入口：`python -m cli.t3`。** 它更新数据、生成排名、判断买卖、记录成交；不连接券商，也不提交订单。收盘后形成的指令标记为 `NEXT_TRADING_OPEN`。历史 T3 回测的同收盘风险成交存在 S8 时序缺陷，不能把其收益直接视作当前日常流程的收益。

实际日常场景的分步指南见 [QUICK_START.md](QUICK_START.md)；`scripts/t3/quick.py close` 可一条命令完成收盘后更新、评分与计划，`open-check` 可检查开盘行情并生成成交回填模板。

## 首次准备

```bash
conda activate trade
python -m cli.t3 update-data --date <首次运行交易日>
python -m cli.t3 init --date <前一交易日> --cash 10000000
```

已交付的 `model_store/t3_final/` 可直接评分。重训命令 `python -m cli.t3 train` 使用冻结因子矩阵、标签、参数与最后一轮 W0 选树数；重训需要本地保留历史 `frozen_factor_matrix.pkl` 与 `frozen_labels.pkl`。首次建账日必须是第一次收盘计划之前的交易日，建账时从已更新的 Qlib 日历恢复冻结双周周期。首次更新已完成时，无需当日再重复更新。

## 每个交易日

```bash
python -m cli.t3 update-data --date <YYYY-MM-DD>
python -m cli.t3 score --date <YYYY-MM-DD> --output runtime/t3/scores.csv
python -m cli.t3 plan --date <YYYY-MM-DD> --scores runtime/t3/scores.csv --output runtime/t3/plan.json
python -m cli.t3 status
```

`plan` 输出 JSON 和同名 CSV。无交易日会生成空订单。若前一日有待执行单，先按 [日常操作手册](docs/cli/t3.md) 回填成交或撤单，再生成新的收盘计划。订单里的 `reference_close` 仅用于事前估算，不能当成实际成交价。

下一交易日开盘可用 `python -m cli.t3 check-open --date <YYYY-MM-DD> --quotes <open_quotes.csv> --output <checked.csv>` 检查停牌、涨跌停、T+1 和现金。

## 改变因子、模型或策略

- 因子：`score --features <factor-panel.pkl>` 接收索引为 `(date,symbol)` 的因子面板；默认调用原有 Alpha158 和 Challenger 因子接口。
- 模型：`score --model <model-dir>` 接收含 `metadata.json` 和 LightGBM 模型文件的目录；`train --source <frozen-run>` 可生成另一版本。
- 策略：T3 参数集中在 `trading_system.t3_daily.T3Policy`。通用研究策略注册表仍在 `trading_system/strategies/`，通过 `python -m cli pipeline strategy --strategy ...` 使用。研究替代方案不会自动改变 T3 日常入口。

详细命令、成交 CSV 格式、停牌与异常处理见 [T3 操作手册](docs/cli/t3.md)。研究与历史审计见 [最终策略选择记录](docs/strategy/final-stage-selection.md)。
