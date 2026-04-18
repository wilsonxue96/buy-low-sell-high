# 因子库概览

本目录包含交易系统使用的全部选股因子文档。

## 因子体系总览

| 因子库 | 来源 | 因子数 | 主要类别 |
|--------|------|--------|----------|
| **Alpha158** | Qlib 内置 | 158 | K线形态、价格比率、成交量、分位数 |
| **AlphaPulse** | 自定义 (`trading_system/factors/alpha_pulse.py`) | ~100 | 动量、波动率、量价、换手率、A股特色 |
| **QuantEdge** | 自定义 (`trading_system/factors/quant_edge.py`) | ~50 | 残差因子、非流动性、特异风险、行为因子 |
| **RSRS** | 自定义 (`trading_system/factors/rsrs.py`) | ~15 | 阻力支撑评级、交互因子 |

> **当前状态**: Alpha158 全因子平均 RankIC_IR ≈ -0.014，缺乏显著 alpha。推荐优先使用 AlphaPulse 和 QuantEdge 中的 A 股特色因子。

---

## 命名规范

所有因子遵循统一命名规范：**PREFIX[_SUFFIX[_WINDOW]]**

```
PREFIX        # 核心前缀（因子家族）
SUFFIX        # 可选子类别
WINDOW        # 窗口参数（通常为数字）
```

### 常见前缀含义

| 前缀 | 含义 | 示例 |
|------|------|------|
| `MOM` | 动量因子 | MOM5, MOM20 |
| `VOLAT` | 历史波动率 | VOLAT20 |
| `DOWNVOL` | 下行波动率 | DOWNVOL20 |
| `AMIHUD` | Amihud 非流动性 | AMIHUD20 |
| `ILLIQ_Z` | 标准化非流动性 | ILLIQ_Z_60 |
| `IVOL` | 特异波动率 | IVOL_20 |
| `BETA` | 市场 Beta | BETA_60 |
| `RSRS_*` | 阻力支撑因子 | RSRSN_18_600 |
| `TURN` | 换手率 | TURN, TURN_MA20 |
| `MADIST` | 均线偏离 | MADIST20 |
| `PV_COOP` | 量价协同 | — |
| `VPCORR` | 量价相关性 | VPCORR20 |
| `ON_RET` | 隔夜收益率 | — |
| `ID_RET` | 日内收益率 | — |
| `GOLDEN_REV` | 昼夜分离反转 | — |

### 命名示例

| 因子名 | 解读 |
|--------|------|
| `MOM5` | 5日动量（收益率） |
| `VOLAT20` | 20日历史波动率 |
| `TURN_Z_20` | 20日换手率 Z-score |
| `RSRSN_18_600` | RSRS 标准化得分，N=18，M=600 |
| `DIST_HIGH_60` | 60日最高价偏离度 |
| `ILLIQ_Z_60` | 60日标准化非流动性 |
| `BETA_120` | 120日市场 Beta |
| `AMPRANGE20` | 20日振幅均值 |
| `PRICE_POS_20` | 20日价格位置（0~1） |

---

## 如何选择因子体系

### 1. 快速启动（推荐新手）

使用默认的 AlphaPulse 因子集，已针对 A 股优化：

```python
from trading_system.factors.alpha_pulse import AlphaPulseGenerator

gen = AlphaPulseGenerator(price_df)
factors = gen.compute_all(flip_negative=True)  # 自动翻转负向因子
```

### 2. 完整因子池

合并 Alpha158 + AlphaPulse + QuantEdge + RSRS：

```python
from qlib.data.dataset import DatasetH
from trading_system.factors.alpha_pulse import AlphaPulseGenerator
from trading_system.factors.quant_edge import QuantEdgeGenerator
from trading_system.factors.rsrs import RSRSFactorGenerator

# Alpha158 由 Qlib DatasetH 自动提供
# 自定义因子
alpha_pulse = AlphaPulseGenerator(price_df).compute_all()
quant_edge = QuantEdgeGenerator(price_df).compute_all()
rsrs = RSRSFactorGenerator(price_df).compute_all()

# 合并
all_factors = pd.concat([alpha_pulse, quant_edge, rsrs], axis=1)
```

### 3. 因子评估流程

参考 [因子优化指南](../factor_optimization.md)：

```bash
# 完整流水线：评估 → 筛选 → 去冗余 → 模型训练
python -m cli.pipeline full --flip

# 仅评估因子
python -m cli.factor mine --flip
```

### 4. 因子选择建议

| 场景 | 推荐因子 |
|------|----------|
| 短期选股（1-5日） | AlphaPulse 换手率族、TURN_Z、ON_RET |
| 中期选股（5-20日） | AlphaPulse 动量族（已翻转）、QuantEdge 残差因子 |
| 长期配置（20-60日） | QuantEdge 特异风险族、BETA、IVOL |
| A 股特色 | AlphaPulse 隔夜/日内因子、GOLDEN_REV、RSRS |
| 流动性筛选 | AMIHUD、ILLIQ_Z、CV_TURN |

---

## 文档索引

- [Alpha158 因子库](./alpha158.md) — Qlib 内置 158 因子
- [AlphaPulse 因子库](./alpha-pulse.md) — 自定义 A 股特色因子
- [QuantEdge 因子库](./quant-edge.md) — 进阶行为与风险因子
- [RSRS 阻力支撑](./rsrs.md) — 阻力支撑评级系统
- [完整因子清单](./factor-list.md) — 全部因子索引

## 相关文档

- [因子优化指南](../factor_optimization.md) — 因子评估、筛选、去冗余流程
- [模型训练文档](../pipeline/) — 使用因子进行模型训练
