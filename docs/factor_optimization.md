# 因子优化指南 (v4.1)

## 总览

A 股市场有效因子评估表明：Alpha158 全部 158 个因子的平均 RankIC_IR 仅为 -0.014，没有任何因子达到 IC IR > 0.3 的行业标准。因此需要系统性的因子发掘、筛选和优化流程。

---

## 一、架构概览

```
factor_store/          # 因子结果缓存目录（自动管理）
├── latest/            # 最新一次运行的副本
├── run_20260405_103022/
│   ├── metrics.csv         # 全部因子的 IC/RankIC/IR 指标
│   ├── metadata.json       # 运行参数（market/时间范围/因子数）
│   ├── selected.csv        # 筛选后的有效因子（可选）
│   ├── dropped.csv         # 被淘汰的因子（可选）
│   └── factor_list.txt     # 纯文本因子列表

model_store/           # 模型训练结果缓存
├── latest/
├── run_20260405_103022/
│   ├── results.csv           # 各模型的评分对比
│   ├── metadata.json         # 训练配置
│   └── factor_source.txt     # 使用的因子集来源

log/                   # 所有运行的详细日志
├── factor_eval_20260405_103022.log
├── factor_mine_...
├── pipeline_full_...
└── ...

reports/               # 可读性报告（CSV + Markdown 格式）
```

**核心设计原则：** 每一步独立可执行，中间结果自动保存到 `factor_store/`，后续步骤可直接调用缓存而不重复计算。

---

## 二、独立操作：因子发掘

### 2.1 评估所有因子

计算全部 158 个因子的 IC、RankIC、LS Sharpe 等指标，自动保存到 `factor_store/` 和 `reports/`。

```bash
# 默认参数（CSI300，1日收益，2016-2023）
python -m cli.factor eval

# 指定股票池
python -m cli.factor eval --market csi300

# 多日收益标签（5日，信噪比更高）
python -m cli.factor eval --label-days 5

# 自定义训练集时间范围
python -m cli.factor eval --train-start 2016-06-01 --train-end 2023-12-29

# 组合参数
python -m cli.factor eval --market csi300 --label-days 5 --train-end 2024-12-31
```

**期望输出：**

```
============================================================
Factor Evaluation  market=csi300  label_days=1
============================================================
  >> Loading Alpha158 dataset
     Factors: 158
     Samples: 1234567
     Trading days: 1845
  >> Computing IC/RankIC/LS metrics
  >> Top 10 factors by RankIC_IR
  ---+-+-------+--------+--------+---------+------------
  #  |  Factor              |  RankIC_IR   |  RankIC_mean  |  IC_mean  |  LS_Sharpe
  ---+-+-------+--------+--------+---------+------------
  1  |  LOW0                |  0.1523      |  0.0042       |  0.0038   |  0.1432
  2  |  MIN5                |  0.1234      |  0.0035       |  0.0031   |  0.1201
  ...
  >> Summary
     Positive IC: 71/158 (44.9%)
     RankIC_IR >= 0.1: 6
     Mean RankIC: 0.001933
     Saved to: E:\CODE\trading\factor_store\run_20260405_103022
     CSV report: E:\CODE\trading\reports\factor_eval_20260405_103022.csv
```

**输出文件：**
- `factor_store/run_YYYYMMDD_HHMMSS/` — 本次运行的完整结果
- `reports/factor_eval_YYYYMMDD_HHMMSS.csv` — 所有因子的完整指标表
- `log/factor_eval_YYYYMMDD_HHMMSS.log` — 详细日志

---

### 2.2 查看历史运行

查看 `factor_store/` 中所有已保存的因子评估记录。

```bash
# 列出所有记录
python -m cli.factor list
```

**期望输出：**

```
============================================================
Factor Evaluation Runs
============================================================
  ------------------------------------+--------+---------+---------------------+-
  Run                                |  Market  |  Factors  |  Created            |
  ------------------------------------+--------+---------+---------------------+-
  run_20260405_103022                 |  csi300  |  158      |  2026-04-05T10:30:22  |  *
  run_20260405_092015                 |  csi300  |  158      |  2026-04-05T09:20:15  |
  ------------------------------------+--------+---------+---------------------+-
```

带 `*` 标记的是最新一次运行。

---

### 2.3 因子筛选（独立执行）

从最新的因子评估结果中，根据阈值规则筛选因子。

```bash
# 使用默认阈值筛选
python -m cli.factor select

# 同时生成反向因子（将表现稳定为负的因子取反）
python -m cli.factor select --flip
```

**期望输出：**

```
============================================================
Factor Selection
============================================================
  >> Loading latest factor evaluation
     Loaded run: E:\CODE\trading\factor_store\run_20260405_103022
     Total factors: 158
  >> Applying screening rules

==================================================
Factor Selection Summary
==================================================
  Total factors:      158
  Selected:           85 (53.8%)
    - By candidate:   10
    - By borderline:  75
  Dropped:            73 (46.2%)
    - Direct drop:    50
    - Weak drop:      15
    - Double negative:8
==================================================
  >> Checking for flip candidates
     Flip candidates: 20
       LOW0: RankIC_IR=-0.0832
       MIN5: RankIC_IR=-0.0654
       ...
     Saved to: E:\CODE\trading\factor_store\run_20260405_103025
     Selected factors: 105
```

**输出文件：**
- `factor_store/run_YYYYMMDD_HHMMSS/selected.csv` — 筛选后的因子
- `factor_store/run_YYYYMMDD_HHMMSS/dropped.csv` — 淘汰的因子

---

### 2.4 因子去冗余（独立执行）

计算因子横截面相关性，去除高度重复的因子。

```bash
# 默认相关性阈值 0.85
python -m cli.factor dedup

# 自定义阈值（更严格）
python -m cli.factor dedup --threshold 0.7
```

**期望输出：**

```
============================================================
Factor Dedup  threshold=0.85
============================================================
  >> Loading latest factor evaluation
     Loaded run: E:\CODE\trading\factor_store\run_20260405_103022
     Total factors: 158
  >> Loading Alpha158 dataset for correlation matrix
  >> Computing correlation-based deduplication
     Kept: 45/158
     Dropped: 113
  >> Top correlation clusters
  ---+----------+-------+----------+----------+-------------
     Survivor       |  Dropped     |  Corr  |  Survivor_IR  |  Dropped_IR
  ---+----------+-------+----------+----------+-------------
     MIN5           |  MIN10       |  0.952 |  0.1234       |  0.1156
     ROC5           |  ROC10       |  0.913 |  0.0987       |  0.0876
     ...
     Saved to: E:\CODE\trading\factor_store\run_20260405_103028
```

---

### 2.5 一键因子发掘（完整流水线）

一次性完成：评估 → 筛选 → 翻转 → 去冗余 → 保存。

```bash
# 一行命令走完全部流程
python -m cli.factor mine

# 包含反向因子
python -m cli.factor mine --flip

# 多日收益标签 + 反向因子
python -m cli.factor mine --label-days 5 --flip

# 自定义时间范围
python -m cli.factor mine --train-start 2016-06-01 --train-end 2024-12-31
```

**期望输出（节选）：**

```
============================================================
Full Factor Mining Pipeline  market=csi300
============================================================
  >> Step 1: Loading Alpha158 dataset
     Factors: 158
     Days: 1845
  >> Step 2: Evaluating all factors
     Evaluated: 158
     Positive IC: 71/158
     Best: LOW0 (RankIC_IR=0.1523)
  >> Step 3: Screening factors
     ...（筛选摘要）...
  >> Step 4: Checking for flip candidates
     Flip candidates: 20
  >> Step 5: Deduplication
     Core factors: 32

============================================================
Final Result
============================================================
     Original factors: 158
     Selected (after screening): 85
     Final (after dedup): 32
     Saved to: E:\CODE\trading\factor_store\run_20260405_103035
     CSV: E:\CODE\trading\reports\factor_mine_20260405_103035.csv
  >> Step 6: Final factor list
    1. LOW0                 RankIC_IR=0.1523  RankIC=0.0042  IC=0.0038
    2. MIN5                 RankIC_IR=0.1234  RankIC=0.0035  IC=0.0031
    3. QTLD5                RankIC_IR=0.1123  RankIC=0.0028  IC=0.0025
    ...
   32. MA20                 RankIC_IR=0.0567  RankIC=0.0015  IC=0.0012
```

最终得到 **32 个核心因子**（示例数字），而非原来的 158 个。

---

## 三、独立操作：模型训练

### 3.1 直接使用缓存因子训练

如果已经运行过因子评估，模型训练会自动利用缓存结果。

```bash
# 使用默认配置 + 缓存因子
python -m cli.pipeline train

# GPU 加速 + 5 日收益
python -m cli.pipeline train --gpu --label 5

# 指定评估指标
python -m cli.pipeline train --eval rank_ic_ir
```

**期望输出（节选）：**

```
============================================================
Model Training  label=1  gpu=False
============================================================
  >> Checking factor cache
     Latest factor run: run_20260405_103022
     Factors: 158
     Market: csi300
     Created: 2026-04-05T10:30:22
  >> Using factor set: run_20260405_103022
  >> Starting training
  ...（模型训练过程）...
  >> Saving model run metadata
     Saved to: E:\CODE\trading\model_store\run_20260405_113045
```

---

## 四、端到端流水线：因子 → 训练一步到位

### 4.1 `full` 命令

一条命令完成：因子评估 → 筛选 → 去冗余 → 模型训练 → 结果保存。

```bash
# 一键到底
python -m cli.pipeline full

# 完整参数
python -m cli.pipeline full --label 5 --gpu --flip --market csi300

# 自定义时间范围
python -m cli.pipeline full --train-start 2016-06-01 --train-end 2024-12-31 --label 5
```

**期望输出（节选）：**

```
============================================================
Full Pipeline  label=1  gpu=False
============================================================
============================================================
PHASE 1: Factor Evaluation
============================================================
  >> Loading Alpha158 dataset
     Factors: 158
     Days: 1845
  >> Evaluating factors
     Evaluated: 158
     Positive IC: 71/158
     Best: LOW0 (RankIC_IR=0.1523)
============================================================
PHASE 2: Factor Selection & Dedup
============================================================
  ...（筛选 + 去冗余结果）...
     Final factors: 32
     Factor store: E:\CODE\trading\factor_store\run_...
============================================================
PHASE 3: Model Training
============================================================
  >> Starting training with full Alpha158 features
     Note: Best 32 factors saved for reference
  ...（训练过程）...
  >> Saving model run
     Model store: E:\CODE\trading\model_store\run_...
============================================================
Pipeline Complete
============================================================
  ---+----------+------+--------+--------+--------
     Best Model   |  Type   |  Score   |  RankIC  |  Time
  ---+----------+------+--------+--------+--------
     ALSTM        |  DL     |  0.0309  |  0.0285  |  1700.1s
     HistGB       |  Tree   |  0.0192  |  0.0156  |  120.3s
     ...
     Best model: ALSTM
     Best Score: 0.0309
     RankIC: 0.0285
     Factors saved: E:\CODE\trading\factor_store\run_...
     Model saved: E:\CODE\trading\model_store\run_...
     Summary: E:\CODE\trading\reports\pipeline_summary_YYYYMMDD.csv
```

### 4.2 查看缓存状态

```bash
python -m cli.pipeline show
```

**期望输出：**

```
============================================================
Cached Resources Status
============================================================
  >> Factor Store
     Latest factor run: run_20260405_103022
     Factors: 158
     Market: csi300
     Created: 2026-04-05T10:30:22
  >> Model Store
     Latest model run: run_20260405_113045
     Models: 12
     Created: 2026-04-05T11:30:45
  >> Disk Usage
     factor_store: 512 KB
     model_store: 2048 KB
     log: 421 KB
     reports: 64 KB
```

---

## 五、快速参考：完整工作流

假设你刚拿到数据，第一次运行：

```bash
# 第一步：检查环境
python -m cli.env

# 第二步：下载数据（首次）
python -m cli.data full --pool csi300

# 第三步：因子发掘（独立运行，结果自动缓存）
python -m cli.factor mine --flip

# 第四步：模型训练（使用缓存的因子结果）
python -m cli.pipeline train --gpu

# 或第三步+第四步合并为一条命令
python -m cli.pipeline full --gpu --flip

# 第五步：查看最新信号
python -m cli.predict rank --top 20
```

如果要尝试不同参数（无需重新评估因子）：

```bash
# 查看历史因子评估
python -m cli.factor list

# 重新训练（使用缓存因子，更快）
python -m cli.pipeline train --label 5
python -m cli.pipeline train --label 10

# 查看缓存状态
python -m cli.pipeline show
```

---

## 六、模块结构（代码层）

```
trading_system/
├── common.py              # 公共工具：日志、目录管理、表格输出
├── factor_store.py        # 因子结果缓存（保存/加载/列出运行）
├── model_store.py         # 模型结果缓存（保存/加载/列出运行）
├── factors/
│   ├── evaluator.py       # 因子评估引擎（IC/RankIC/LS 指标计算）
│   ├── selector.py        # 因子筛选器（阈值筛选）
│   ├── flipper.py         # 反向因子处理器（-factor）
│   ├── dedup.py           # 因子去冗余（相关性压缩）
│   ├── family.py          # 家族白名单/黑名单
│   ├── preprocess.py      # 因子预处理（winsorize/zscore/中性化）
│   └── custom_factors.py  # 自定义因子（动量/波动/量价/均线）

cli/
├── factor.py              # 因子 CLI（eval/select/dedup/list/mine）
├── pipeline.py            # 端到端管线 CLI（full/train/show）
├── train.py               # 传统训练 CLI（向后兼容）
└── predict.py             # 预测 CLI（向后兼容）

factor_store/              # 自动管理的因子缓存目录
model_store/               # 自动管理的模型缓存目录
log/                       # 统一日志目录
reports/                   # 可读性报告目录
```

---

## 七、评估指标参考

| 指标 | 公式 | 含义 | 参考阈值 |
|------|------|------|---------|
| IC | Pearson(pred, label) | 因子值与未来收益的相关 | > 0.10 优秀 |
| RankIC | Spearman(pred, label) | 秩相关，对异常值稳健 | > 0.10 优秀 |
| IC IR | mean(IC)/std(IC) | 稳定性 | > 0.5 较好 |
| RankIC IR | mean(RankIC)/std(RankIC) | 秩相关稳定性 | **默认评估标准** |
| IC Win Rate | IC > 0 的比例 | 方向一致性 | > 55% 较好 |
| LS Sharpe | top10-bottom10 Sharpe | 多空收益风险调整 | > 0.5 较好 |
| valid_ratio | 非 NaN 比例 | 数据覆盖率 | > 0.8 可接受 |

> **现状**: Alpha158 全因子平均 RankIC_IR ≈ -0.014，最高仅 0.15。A 股市场弱有效性导致因子衰减显著。

---

## 八、自定义因子

如何添加新的自定义因子并在统一流程中使用：

```python
# 1. 定义新因子模块
from trading_system.factors.custom_factors import CustomFactorGenerator

gen = CustomFactorGenerator(price_df)  # price_df 含 OHLCVA 列
new_factors = gen.compute_all()  # 返回 MultiIndex DataFrame

# 2. 在代码中与 Alpha158 合并
import pandas as pd
combined = pd.concat([alpha158_df, new_factors], axis=1)

# 3. 调用统一评估
from trading_system.factors.evaluator import FactorEvaluator
evaluator = FactorEvaluator(combined, label_series)
metrics = evaluator.evaluate()
```

也可以通过 `mine` 命令的 `--flip` 参数启用反向因子，自动创建 `_flipped` 版本。

### CustomFactors 因子库 (v2.0+)

当前 CustomFactors 包含以下因子家族：

| 家族 | 因子数 | 说明 |
|------|--------|------|
| **动量因子** | 6 | MOM3/5/10/20, MOM_ACC |
| **波动率因子** | 12 | VOLAT, DOWNVOL, AMPRANGE, DOWNRATIO |
| **量价协同** | 13 | PV_COOP, VPCORR, VOLZ, VOLMA |
| **相对强度** | 3 | RS5/10/20 |
| **均线偏离** | 10 | MADIST, MA5_MA20, CLOSE_ABOVE_MA |
| **A股特色** | 24 | 隔夜/日内因子 (ON_RET, ID_RET, GOLDEN_REV) |
| **换手率** | 15 | TURN, TURN_MA, TURN_STD, TURN_Z, TURN_CHG |
| **高低价** | 15 | PRICE_POS, DIST_HIGH, DIST_LOW, HL_RATIO (新增) |
| **合计** | ~102 | 含因子翻转优化 |

### 因子翻转优化 (A 股特有)

A 股市场存在显著的短期反转效应，以下因子需要取反才能获得正向 alpha：

```python
# 自动翻转（compute_all 默认开启）
gen = CustomFactorGenerator(price_df, use_turnover=True)
factors = gen.compute_all(flip_negative=True)  # 默认 True

# 翻转的因子：MOM*, MADIST*, RS*, VOLAT*, DOWNVOL*, AMPRANGE*
```

**理论依据**：
- A 股散户占比高 → 短期反转效应强
- T+1 制度抑制动量，强化反转
- 参考：Kang, Liu, Ni (2002)《Contrarian and Momentum in China Stock Market》

---

## 九、测试

```bash
# 全部测试
pytest tests/

# 因子相关测试
pytest tests/unit/test_factor_evaluator.py
pytest tests/unit/test_factor_selector.py
pytest tests/unit/test_flipper.py
pytest tests/unit/test_dedup.py
pytest tests/unit/test_preprocess.py
pytest tests/unit/test_custom_factors.py

# 集成测试
pytest tests/integration/test_factor_pipeline.py

# 全部（70 tests）
pytest tests/ -v
```
