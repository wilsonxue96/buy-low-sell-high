# Pipeline v3.0 - A股横截面排序训练流水线

## 概述

本项目已升级为完整的横截面排序训练流水线，支持：

1. **因子来源控制**: 训练真正使用筛选后的因子集
2. **ranking 目标函数**: lambdarank / rank_xendcg
3. **预处理集成**: winsorize, z-score, 市值/行业中性化
4. **状态依赖翻转**: 基于市场状态的条件翻转
5. **两阶段去冗余**: 相关性 + 增量贡献
6. **组合层评估**: Long-Short Spread, NDCG@K

## 快速开始

### 1. 全量流水线 (factor mining → dedup → train)

```bash
# 基本全量流水线
python -m cli.pipeline full

# 带 ranking 目标
python -m cli.pipeline full --objective lambdarank --rank-bins 5

# 带两阶段去冗余
python -m cli.pipeline full --dedup-mode corr_incremental

# 带预处理 + ranking
python -m cli.pipeline full --preprocess --objective rank_xendcg
```

### 2. 独立训练 (使用已缓存因子)

```bash
# 使用最新因子集 + regression (默认)
python -m cli.pipeline train

# 使用最新因子集 + ranking
python -m cli.pipeline train --objective lambdarank

# 使用自定义因子列表
python -m cli.pipeline train --factor-source custom --factors MOM5 TURN_MA10

# 开启预处理
python -m cli.pipeline train --preprocess
```

### 3. 因子评估 (单独运行)

```bash
# 评估所有因子
python -m cli.factor eval

# 筛选因子
python -m cli.factor select --flip

# 去冗余
python -m cli.factor dedup

# 全量 pipeline (eval → select → dedup)
python -m cli.factor mine --flip
```

## 命令行参数说明

### 训练参数 (train / full 共享)

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--objective` | LGBM目标: regression/lambdarank/rank_xendcg | regression |
| `--rank-bins` | ranking标签的档位数 | 5 |
| `--factor-source` | 特征来源: latest/selected/custom | None |
| `--preprocess` | 启用预处理 | False |
| `--no-winsorize` | 禁用winsorize | - |
| `--no-zscore` | 禁用z-score | - |
| `--no-neutralize-size` | 禁用市值中性化 | - |
| `--no-neutralize-industry` | 禁用行业中性化 | - |

### 完整流水线参数 (full 独有)

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--dedup-mode` | 去冗余模式: corr/corr_incremental | corr |
| `--dedup-threshold` | 相关系数阈值 | 0.85 |
| `--flip` | 创建翻转因子版本 | False |
| `--with-interactions` | 包含交互因子 | False |

## 推荐实验矩阵

### Baseline
```bash
# Alpha158 + regression
python -m cli.pipeline full --objective regression

# CustomFactors + regression
python -m cli.pipeline full --objective regression --factor-source latest
```

### 目标函数对比
```bash
# lambdarank
python -m cli.pipeline full --objective lambdarank

# rank_xendcg
python -m cli.pipeline full --objective rank_xendcg
```

### 预处理对比
```bash
# 无预处理 + ranking
python -m cli.pipeline full --objective lambdarank --no-winsorize --no-zscore

# 有预处理 + ranking
python -m cli.pipeline full --objective lambdarank --preprocess
```

### 去冗余对比
```bash
# 相关性去冗余
python -m cli.pipeline full --dedup-mode corr

# 两阶段去冗余
python -m cli.pipeline full --dedup-mode corr_incremental
```

## 核心改进说明

### 1. 因子来源控制

训练时不再默认使用全量 Alpha158，而是：
- 优先从 factor_store 加载最近一次 eval/select/dedup 后的因子集
- 支持通过 `--factor-source` 指定来源
- 支持通过 `--factors` 指定自定义因子列表
- 日志明确打印实际使用的特征数量

### 2. Ranking 目标函数

- **lambdarank**:  pairwise ranking
- **rank_xendcg**: listwise ranking
- 自动按交易日分组构建训练样本
- 将未来收益离散化为若干档位作为排序标签
- 输出 NDCG@5/10/20, RankIC, RankIC_IR 等指标

### 3. 预处理集成

默认开启的预处理步骤：
- winsorize: MAD-based 异常值裁剪
- zscore: 每日横截面 z-score 标准化
- neutralize_market_cap: 市值回归残差
- neutralize_industry: 行业均值中性化

### 4. 状态依赖翻转

新增 `factors/state.py` 模块，支持：
- 市场趋势状态: up / down / sideways
- 波动状态: high_vol / low_vol
- 换手状态: high_turnover / low_turnover
- 不同状态应用不同翻转规则

### 5. 两阶段去冗余

- Stage 1: 相关性去冗余 (与原 FactorDedup 相同)
- Stage 2: 增量贡献筛选 (基于 RankIC_IR 排序，逐步添加)

### 6. 组合层评估

新增指标：
- Long-Short Spread: top decile - bottom decile
- NDCG@k: 排序质量评估

## 输出结果

训练完成后，日志会显示：

```
============================================================
  FACTOR SOURCE RESOLUTION
============================================================
  [Pipeline] Training with SELECTED FACTORS: 87
  [Pipeline] Factor source: factor_store (selected)

============================================================
  PREPROCESSING
============================================================
  [Pipeline] Preprocessing: winsorize=True, zscore=True, ...
  
============================================================
  RANKING MODE ENABLED
============================================================
  Objective: lambdarank
  Rank bins: 5

  Ranking Model Results:
    IC: 0.0234, IC_IR: 0.4567
    RankIC: 0.0312, RankIC_IR: 0.6234
    NDCG@10: 0.4521
    Long-Short Spread: 0.0123
```

## 目录结构

```
E:\CODE\trading\
├── trading_system/
│   ├── factors/
│   │   ├── state.py           # 状态依赖翻转
│   │   ├── dedup.py           # 两阶段去冗余
│   │   ├── preprocess.py      # 预处理
│   │   └── ...
│   ├── models/
│   │   └── ranker.py          # Ranking 模型
│   ├── pipeline.py            # 训练流水线
│   └── config.py              # 配置
├── cli/
│   ├── pipeline.py            # CLI 入口
│   └── factor.py              # 因子操作 CLI
├── reports/                   # 评估报告
└── log/                       # 日志
```

## 注意事项

1. 首次运行建议使用小规模数据测试: `--train-start 2020-01-01 --train-end 2021-12-31`
2. ranking 目标需要更长的训练时间，建议 GPU 加速
3. 预处理会增加训练时间约 10-20%
4. 两阶段去冗余比单阶段更保守，保留因子更少