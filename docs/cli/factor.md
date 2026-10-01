# factor - 研究因子接口

当前 T3 默认因子为 Alpha158 + AMIHUD20 + IVOL20。日常更换因子输入使用 `python -m cli.t3 score --features <factor-panel.pkl>`；下文旧因子评估命令保留作研究接口，参见 [操作手册](t3.md)。

因子评估、筛选、去重和挖掘工具，支持 Alpha158 因子库的全流程管理。

## 命令

### 评估因子

评估所有 Alpha158 因子，生成 IC/RankIC/LS 指标：

```bash
python -m cli.factor eval --market csi300
```

### 筛选因子

从最新评估结果中筛选因子：

```bash
python -m cli.factor select
python -m cli.factor select --flip
```

### 去重因子

对因子进行相关性去重：

```bash
python -m cli.factor dedup --threshold 0.85
```

### 列出评估记录

列出所有因子评估记录：

```bash
python -m cli.factor list
```

### 一站式挖掘

完整流程：评估 → 筛选 → 翻转 → 去重：

```bash
python -m cli.factor mine --market csi300
python -m cli.factor mine --flip
```

## 参数

### eval 子命令

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--market` | 市场/股票池 | csi300 |
| `--train-start` | 训练集开始日期 | 2016-06-01 |
| `--train-end` | 训练集结束日期 | 2023-12-29 |
| `--label-days` | 预测天数 | 1 |

### select 子命令

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--flip` | 同时创建负 IC 因子的翻转版本 | False |

### dedup 子命令

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--threshold` | 相关系数阈值（超过此值去重） | 0.85 |
| `--market` | 市场/股票池 | csi300 |
| `--train-start` | 训练集开始日期 | 2016-06-01 |
| `--train-end` | 训练集结束日期 | 2023-12-29 |

### mine 子命令

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--market` | 市场/股票池 | csi300 |
| `--train-start` | 训练集开始日期 | 2016-06-01 |
| `--train-end` | 训练集结束日期 | 2023-12-29 |
| `--label-days` | 预测天数 | 1 |
| `--flip` | 创建翻转因子版本 | False |

### list 子命令

无参数。

## 子命令说明

### eval（评估）

对 Alpha158 因子的 158 个特征进行全面评估，计算以下指标：

| 指标 | 说明 |
|------|------|
| IC_mean | 信息系数均值 |
| IC_IR | IC 夏普比率 |
| RankIC_mean | 排名 IC 均值 |
| RankIC_IR | 排名 IC 夏普比率 |
| LS_Sharpe | Long-Short 夏普比率 |

### select（筛选）

根据预设规则筛选因子，包括：

- IC 均值为正
- RankIC_IR >= 0.1
- 非冗余因子

`--flip` 参数会将负 IC 因子的方向翻转，创建新版本。

### dedup（去重）

基于相关性矩阵，去除高度相关的冗余因子：

1. 计算因子间的相关系数矩阵
2. 保留 whitelist（前 20 个最优因子）
3. 高于阈值的冗余因子被移除

### mine（挖掘）

一站式执行完整因子挖掘流程：

1. 加载 Alpha158 数据集
2. 评估全部因子
3. 筛选有效因子
4. 检测翻转候选
5. 相关性去重
6. 保存结果

### list（列表）

显示 factor_store 中所有评估记录：

| 字段 | 说明 |
|------|------|
| Run | 评估记录名称 |
| Market | 市场/股票池 |
| Factors | 因子数量 |
| Created | 创建时间 |
| * | 最新记录标记 |

## 输出示例

### eval

```
============================================================
  Factor Evaluation  market=csi300  label_days=1
============================================================

  [Step 1] Loading Alpha158 dataset
    Result: Factors=158, Samples=1952, Trading days=244

  [Step 2] Computing IC/RankIC/LS metrics
  [Step 3] Top 10 factors by RankIC_IR
  --------------------------------------------------
  #     Factor            RankIC_IR  RankIC_mean  IC_mean  LS_Sharpe
  1     revenue_yoy_ratio   0.8234     0.0456        0.0389   1.2345
  2     roa_annual         0.7891     0.0432        0.0367   1.1234
  ...

  [Step 4] Summary
    Result: Positive IC=142/158 (89.9%), RankIC_IR >= 0.1=87
    Result: Mean RankIC=0.023456
    Result: Saved to factor_store/20260418_143022
    Result: CSV report reports/factor_eval_20260418_143022.csv
```

### mine

```
============================================================
  Full Factor Mining Pipeline  market=csi300
============================================================

  Step 1: Loading Alpha158 dataset
    Result: Factors=158, Days=244

  Step 2: Evaluating all factors
    Result: Evaluated=158, Positive IC=142/158
    Result: Best=revenue_yoy_ratio (RankIC_IR=0.8234)

  Step 3: Screening factors
    Selected: 87/158 (after screening)
    ...

  Step 4: Checking for flip candidates
    Result: Flip candidates=16

  Step 5: Deduplication
    Result: Core factors=42

  ============================================================
  Final Result
  ============================================================
    Result: Original factors=158
    Result: Selected (after screening)=103
    Result: Final (after dedup)=42
    Result: Saved to factor_store/20260418_144500
    Result: CSV reports/factor_mine_20260418_144500.csv

  [Step 6] Final factor list
    1. revenue_yoy_ratio   RankIC_IR=0.8234  RankIC=0.0456  IC=0.0389
    2. roa_annual          RankIC_IR=0.7891  RankIC=0.0432  IC=0.0367
    ...
```

### list

```
============================================================
  Factor Evaluation Runs
============================================================
  --------------------------------------------------
  Run                      Market   Factors  Created
  20260418_144500          csi300   42       2026-04-18 14:45:00 *
  20260418_143022          csi300   158      2026-04-18 14:30:22
  --------------------------------------------------
```

## 与 pipeline 的关系

factor 命令专注于因子级别的操作，pipeline 命令则整合了因子挖掘和模型训练：

| 场景 | 推荐命令 |
|------|----------|
| 仅评估因子 | `python -m cli.factor eval` |
| 因子筛选和去重 | `python -m cli.factor mine` |
| 因子挖掘 + 模型训练 | `python -m cli.pipeline full` |
| 使用缓存因子训练 | `python -m cli.pipeline train` |

## 常见问题

**factor_store 为空**

需要先运行评估：

```bash
python -m cli.factor eval --market csi300
```

**去重阈值设置**

- 高阈值（0.9）：保留更多相似因子
- 低阈值（0.7）：更激进的去重，保留更少因子

```bash
python -m cli.factor dedup --threshold 0.7
```
