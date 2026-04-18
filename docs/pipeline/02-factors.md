# 因子生成 (Factors)

## 文档目的

描述系统中集成的四套因子体系，以及因子命名规范和生成方法。

---

## 四套因子体系概览

```mermaid
flowchart TB
    subgraph FACTOR_SYSTEMS["因子体系"]
        A[Alpha158<br/>158个截面特征]
        B[AlphaPulse<br/>市场脉冲特征]
        C[QuantEdge<br/>量化边缘特征]
        D[RSRS<br/>阻力支撑特征]
    end

    subgraph OUTPUT["输出"]
        E[因子 DataFrame<br/>MultiIndex]
    end

    A --> E
    B --> E
    C --> E
    D --> E
```

### 因子体系对比

| 体系 | 因子数 | 类型 | 数据集类型 |
|------|--------|------|------------|
| **Alpha158** | 158 | 截面技术特征 | DatasetH |
| **AlphaPulse** | ~60 | 市场脉冲特征 | DatasetH |
| **QuantEdge** | ~40 | 量化边缘特征 | DatasetH |
| **RSRS** | ~20 | 阻力支撑特征 | DatasetH |

---

## Alpha158 因子库

### 概述

Alpha158 是基于截面统计的技术因子库，包含 158 个特征：

| 类别 | 因子数 | 示例 |
|------|--------|------|
| 价格动量 | 20 | ROC5, ROC10, MOM5 |
| 波动率 | 15 | VOLAT20, STD20, ATR |
| 成交量 | 20 | TURN5, TURN20, VOL_MA |
| 价格形态 | 18 | HT_DCPERIOD, LINEARREG |
| 均线族 | 15 | MA5, MA10, MA20 |
| 相对价格 | 10 | HIGH, LOW, QUANTILE |
| ... | ... | ... |

### Alpha158 详细分类

```mermaid
flowchart LR
    subgraph PRICES["价格类 63个"]
        P1[Momentum<br/>动量类]
        P2[Reversal<br/>反转类]
        P3[Trend<br/>趋势类]
        P4[Volatility<br/>波动类]
    end

    subgraph VOLUME["成交量类 35个"]
        V1[Turnover<br/>换手类]
        V2[Volume MA<br/>量均线类]
        V3[Correlations<br/>相关类]
    end

    subgraph STATS["统计类 40个"]
        S1[Regression<br/>回归类]
        S2[Quantile<br/>分位数类]
        S3[Rank<br/>排序类]
    end

    subgraph OTHER["其他类 20个"]
        O1[Time Series<br/>时序类]
        O2[Custom<br/>自定义类]
    end
```

---

## AlphaPulse 因子库

市场情绪与脉冲特征：

| 类别 | 因子数 | 说明 |
|------|--------|------|
| 隔夜收益 | 5 | ON_RET, ON_VOL |
| 日内收益 | 6 | ID_RET_30, ID_RET_60 |
| 波动脉冲 | 8 | AMPLITUDE, VOL_SPIKE |
| 量价背离 | 10 | PPCORR, VOL_PRICE_DIV |
| 市场情绪 | 15 | SENTIMENT_BUY, SENTIMENT_SELL |
| 资金流向 | 16 | MF_RATIO, MF_DIRECTION |

---

## QuantEdge 因子库

量化边缘特征库：

| 类别 | 因子数 | 说明 |
|------|--------|------|
| 超买超卖 | 8 | RSI, KDJ, MACD |
| 布林带 | 6 | BOLL_UPPER, BOLL_LOWER |
| SAR | 4 | SAR_TREND, SAR_REVERSAL |
| 通道突破 | 8 | DONCHIAN, KC_UPPER |
| 随机指标 | 6 | STOCH_K, STOCH_D |
| 乖离率 | 8 | BIAS5, BIAS10, BIAS20 |

---

## RSRS 阻力支撑因子

阻力支撑相关特征：

| 类别 | 因子数 | 说明 |
|------|--------|------|
| RSRS Score | 4 | 不同窗口的阻力支撑评分 |
| N日突破 | 4 | 5/10/20/60日突破信号 |
| 支撑强度 | 6 | 不同周期的支撑强度 |
| 阻力强度 | 6 | 不同周期的阻力强度 |

---

## 因子命名规范

### 格式: `PREFIX_WINDOW`

```
命名规则:
  PREFIX  - 因子类型缩写 (2-8字符)
  WINDOW  - 回看窗口期 (数字)
  SUFFIX  - 可选后缀 (_R, _L, _STD等)
```

### 示例

| 因子名 | 含义 | 说明 |
|--------|------|------|
| ROC5 | Rate of Change 5日 | 5日变化率 |
| MA10 | Moving Average 10日 | 10日均线 |
| VOLAT20 | Volatility 20日 | 20日波动率 |
| TURN5_R | Turnover 5日 Rank | 5日换手率排名 |
| RSI14 | Relative Strength 14日 | 14日RSI |
| BOLL_UPPER20 | Bollinger Upper 20日 | 20日布林上轨 |

### 常见前缀

| 前缀 | 含义 | 类别 |
|------|------|------|
| MA | Moving Average | 均线 |
| EMA | Exponential MA | 指数均线 |
| ROC | Rate of Change | 变化率 |
| MOM | Momentum | 动量 |
| VOLAT | Volatility | 波动率 |
| TURN | Turnover | 换手率 |
| STD | Standard Deviation | 标准差 |
| CORR | Correlation | 相关性 |
| RSV | Raw Stochastic Value | RSV |
| RSI | Relative Strength Index | RSI |
| KDJ_K | KDJ K值 | KDJ |
| BOLL | Bollinger Bands | 布林带 |

---

## 如何生成因子

### 1. 通过 Qlib Dataset 自动加载

```python
from qlib.data.dataset import DatasetH
from qlib.data.dataset.handler import Alpha158

# Alpha158 数据集
handler = Alpha158(
    instruments="csi300",
    start_time="2016-01-04",
    end_time="2024-12-31",
    fit_start_time="2016-01-04",
    fit_end_time="2022-12-30"
)

dataset = DatasetH(handler=handler)
df_train = dataset.prepare("train")
```

### 2. 自定义因子计算

```python
from trading_system.factors.custom_factors import CustomFactorGenerator

# 初始化
gen = CustomFactorGenerator(price_df)  # price_df 含 OHLCVA

# 计算全部自定义因子
factors = gen.compute_all(flip_negative=True)

# 计算特定类别
momentum = gen.compute_momentum(window=5)
turnover = gen.compute_turnover(window=10)
```

### 3. 通过 CLI 生成

```bash
# 生成 CSI300 的因子数据
python -m cli.factor gen --pool csi300

# 指定因子体系
python -m cli.factor gen --factor-set alpha158

# 输出到指定目录
python -m cli.factor gen --output ./factors/
```

---

## 因子存储

```
~/.qlib/qlib_data/cn_data/features/csi300/
├── alpha158/              # Alpha158 因子
│   ├── features.bin
│   └── metadata.json
├── alphapulse/            # AlphaPulse 因子
├── quantedge/             # QuantEdge 因子
└── rsrs/                  # RSRS 因子
```

---

## 注意事项

### 1. 因子数量

- **Alpha158**: 158 个因子（全部使用）
- **推荐筛选后**: 30-50 个有效因子

### 2. 因子质量

A 股市场有效因子评估结果：
- 平均 RankIC_IR ≈ -0.014
- 最高 RankIC_IR ≈ 0.15
- 建议阈值: RankIC_IR > 0.3

### 3. 数据依赖

所有因子依赖 Qlib 格式的基础行情数据：
```
close, open, high, low, volume, amount, vwap
```

### 4. 因子时效性

- 长期有效因子: MA, EMA, VOLAT
- 短期有效因子: ROC, TURN, RSI
- 建议定期重新评估因子有效性

---

## 相关文档

- [概览](./overview.md) - Pipeline 完整流程
- [03-因子评估](./03-factor-evaluation.md) - 评估指标
- [05-去重与预处理](./05-dedup.md) - 因子去重
- [因子优化指南](../factor_optimization.md) - 完整因子评估流程
