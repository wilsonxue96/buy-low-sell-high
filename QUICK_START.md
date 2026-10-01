# T3 日常交易快速开始

本文按实际操作顺序说明：新账户建账、收盘后选股与生成计划、次日开盘检查、成交回填，以及无订单或出现撤单时怎么处理。命令需在项目根目录运行。

T3 使用 CSI300 日线，因子为 Alpha158 + AMIHUD20 + IVOL20，模型为已交付的三种子 LightGBM。系统只生成交易计划和账本，不连接券商、不自动下单。所有计划都标为 `NEXT_TRADING_OPEN`。

## 先认识会用到的文件

| 路径 | 用途 |
|---|---|
| `model_store/t3_final/` | 已交付的最终评分模型，无需日常重训 |
| `runtime/t3/state.json` | 账户现金、持仓、cohort 和待成交订单状态 |
| `runtime/t3/benchmark.csv` | `update-data` 下载的 CSI300 指数数据 |
| `runtime/t3/YYYY-MM-DD/` | 快速脚本按交易日保存的评分、计划、开盘检查和成交模板 |

`runtime/` 是本地运行数据，不要删除 `state.json`，否则 T3 会丢失账户状态。

## 场景一：第一次使用，建立空仓账户

在 Qlib 与原始日线目录准备好后，先更新一个已完整收盘的交易日，再建账。初始化日期填写该交易日前一个实际交易日：

```bash
conda activate trade

python -m cli.t3 update-data --date <已收盘交易日>
python -m cli.t3 init --date <前一交易日> --cash 10000000
python -m cli.t3 status
```

例如账户初始资金是 50 万元，就将 `--cash 10000000` 改成 `--cash 500000`。`init` 只运行一次；如果 `runtime/t3/state.json` 已存在，不要再次初始化。

初始化会读取 Qlib 交易日历，恢复 T3 自 2021 年首个锚点开始的双周节奏。若缺少日历或日期不是交易日，初始化会报错；请先更新数据并检查日期。

> 这套 `init` 方式从现金空仓开始。若要把已有券商持仓接入，不能把持仓忽略后直接按空仓建账；需先整理持仓和 T3 cohort 归属。撤单后的恢复方式见“场景五”。

## 场景二：每天收盘后，一条命令跑完更新、选股和计划

推荐使用新快速脚本。它按顺序更新行情与 CSI300 指数、生成当日评分、依据账户状态生成下一开盘计划：

```bash
python scripts/t3/quick.py close --date <今日已收盘交易日>
```

默认账户是 `runtime/t3/state.json`，输出在 `runtime/t3/<交易日>/`，例如：

- `scores_<交易日>.csv`：当日全截面模型评分与排名。
- `plan_<交易日>.json`：计划详情。
- `plan_<交易日>.csv`：便于查看或另存的订单表。

如果券商或行情软件提供真实未复权收盘价，建议用它给交易数量定价：

```bash
python scripts/t3/quick.py close --date <今日已收盘交易日> \
  --prices <券商收盘价.csv>
```

如果中间漏跑了若干个交易日，可用 `--previous-date` 指定本次交易日前一个实际交易日，避免用过期账本日期判断周锚点。若账本仍有上一份计划的待处理订单，必须先完成开盘检查和成交回填；快速脚本会在下载数据前阻止继续：

```bash
python scripts/t3/quick.py close --date <今日已收盘交易日> \
  --previous-date <前一实际交易日>
```

价格 CSV 至少包含 `date,symbol,close`。快速脚本每次都会先更新数据；只要更新或评分失败，就会停止，不会继续生成计划。

### 多账户或特殊交易周

不同账户用不同状态文件：

```bash
python scripts/t3/quick.py close --date <交易日> \
  --state runtime/t3/account_b.json
```

默认锚点是每周第一个周二及之后交易日，再按双周节奏刷新。若交易所确认某周只有周一开市，在当天收盘计划时加 `--force-anchor`：

```bash
python scripts/t3/quick.py close --date <周一交易日> --force-anchor
```

## 场景三：看计划并确认这天是否需要交易

打开当天的 `plan_<交易日>.csv` 或 `.json`。关注 `side`、`symbol`、`quantity`、`reason` 和 `execution`：

- `execution` 应为 `NEXT_TRADING_OPEN`，代表下一交易时段的计划。
- `INITIALIZATION_BUY` 是建立首个 Top5 cohort 的买入计划。
- `DISCRETIONARY_REPLACEMENT_SELL/BUY` 是按月替换预算批准的成对换股；替换买单的计划数量是 0，开盘时按实际卖出净款再算可买整手。
- `RISK_TRIM_SINGLE_NAME`、`RISK_TRIM_TOP3` 是收盘后发现集中度超限而产生的减仓计划，卖出所得保留为现金。
- CSV 只有表头或 JSON 的 `orders` 为空，表示当天没有待处理订单。不要为它制作成交文件或运行 `reconcile`，次日照常运行收盘流程。

T3 每两周刷新两个重叠的 Top5 cohort，每自然月最多自主替换两次；非刷新日仍会检查集中度。快速脚本每天生成评分，策略只在对应刷新锚点使用排名。

## 场景四：下一交易日开盘，检查停牌、涨跌停和 T+1

从行情或券商导出开盘快照，至少包含：

```text
date,symbol,open,limit_up,limit_down,suspended,sellable_quantity
```

运行开盘检查，并生成成交回填模板：

```bash
python scripts/t3/quick.py open-check \
  --signal-date <产生计划的交易日> \
  --date <下一交易日> \
  --quotes <开盘行情.csv>
```

输出在信号日目录：`open_checked_<下一交易日>.csv` 和 `fills_<下一交易日>_template.csv`。检查结果会说明订单可执行或被阻塞，阻塞原因包括停牌、涨跌停、可卖数量不足和现金不足。配对替换买单依赖卖单实际成交；按真实开盘成交和可用资金确认最终数量。

开盘检查只做校验，不会替你成交。若行情快照缺少计划中的持仓股或候选股，检查会阻止该单；不要用过期价格补齐。

## 场景五：成交后回填；订单被拒或撤销时恢复

打开 `fills_<下一交易日>_template.csv`，按券商实际结果编辑：

- `side`、`symbol`、`reason` 和行顺序要与计划一致。
- `quantity`、`price` 填实际成交数量和价格。
- `status` 对实际成交填 `FILLED`，未成交/撤销填 `CANCELLED`；模板中的 `REVIEW` 必须逐行改成其中一个值。
- 可选 `fee` 列填写该笔实际总费用；留空时使用 T3 冻结费率估算。
- 替换买单数量不能超过卖出净款可负担的整手数。

保存后回填并查看账本：

```bash
python -m cli.t3 reconcile --date <实际成交日> \
  --fills runtime/t3/<信号日>/fills_<实际成交日>_template.csv
python -m cli.t3 status
```

只要有一笔撤单，系统会设置 `needs_review=true` 并暂停下一次自动计划，因为部分成交可能改变 cohort 持仓归属。不要继续运行 `close`。先用券商实际现金和持仓核对，再准备：

- `positions.csv`：列为 `symbol,quantity`。
- `cohorts.json`：最多两个 cohort；每个包含 `id`、`start`、五个 `symbols` 和对应 `quantities`。所有 cohort 股数合计必须与 `positions.csv` 完全一致。

确认后运行：

```bash
python -m cli.t3 recover \
  --positions <positions.csv> \
  --cohorts <cohorts.json> \
  --cash <券商实际可用现金>
python -m cli.t3 status
```

## 场景六：更新已完成，但想单独重跑评分或计划

如果数据已经更新，可分开调用 CLI。收盘计划使用最新状态；如果有未回填订单，系统会拒绝生成下一份计划：

```bash
python -m cli.t3 score --date <交易日> \
  --output runtime/t3/<交易日>/scores.csv

python -m cli.t3 plan --date <交易日> \
  --scores runtime/t3/<交易日>/scores.csv \
  --output runtime/t3/<交易日>/plan.json
```

评分日期必须晚于模型训练截止日。不要将 `--verification-only` 生成的历史分数用于交易；计划命令会拒绝这种文件。

## 场景七：查看模型或历史回测

最终模型已交付，日常不需要重训。研究接口与历史回测说明分别见 [T3 操作手册](docs/cli/t3.md) 和 [最终策略选择记录](docs/strategy/final-stage-selection.md)。历史版 T3 的集中度减仓曾按同日收盘价成交，S8 未通过；新流程使用下一开盘指令，其历史收益尚未重跑验证。
