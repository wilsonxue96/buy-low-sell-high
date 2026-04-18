# AlphaPulse 因子库

## 概览

| 属性 | 值 |
|------|-----|
| 来源 | `trading_system/factors/alpha_pulse.py` |
| 因子总数 | ~100（含窗口变体） |
| 设计理念 | 专为 A 股市场优化的特色因子 |
| 核心特点 | T+1 制度适配、隔夜/日内分离、换手率族 |
| 自动翻转 | 默认对动量/波动率因子取反（A股反转效应） |

AlphaPulse（AlphaPulse Generator）是第二代自有因子体系，基于 Alpha158 的实践经验，针对 A 股散户主导、T+1 制度等特征设计。

> **命名说明**: AlphaPulse 原名 `CustomFactors`，已统一更名为 `AlphaPulseGenerator`，以区分于其他自定义因子库。

---

## 快速开始

```python
from trading_system.factors.alpha_pulse import AlphaPulseGenerator

# price_df: MultiIndex (date, instrument)
# 必需列: open, close, high, low, volume, amount
# 可选列: turnover, outstanding_share
gen = AlphaPulseGenerator(price_df, use_turnover=True)
factors = gen.compute_all(flip_negative=True, include_rsrs=False)
```

---

## 因子分类详解

### 1. 动量因子 (Momentum)

A股市场短期反转效应显著，动量因子默认取反。

| 因子名 | 描述 | 窗口 | 翻转 |
|--------|------|------|------|
| MOM3 | 3日收益率（动量） | 3 | ✅ |
| MOM5 | 5日收益率（动量） | 5 | ✅ |
| MOM10 | 10日收益率（动量） | 10 | ✅ |
| MOM20 | 20日收益率（动量） | 20 | ✅ |
| MOM_ACC_5_20 | 动量加速：MOM5 - MOM20 | — | ✅ |
| MOM_ACC_3_10 | 动量加速：MOM3 - MOM10 | — | ✅ |

**公式**:
```
MOM_N = close(t) / close(t-N) - 1
MOM_ACC_N_M = MOM_N - MOM_M
```

**解读**: 动量加速因子衡量短期动量相对于中期动量的变化，正值表示动量正在聚集。

---

### 2. 波动率因子 (Volatility)

| 因子名 | 描述 | 窗口 | 翻转 |
|--------|------|------|------|
| VOLAT5 | 5日历史波动率 | 5 | ✅ |
| VOLAT10 | 10日历史波动率 | 10 | ✅ |
| VOLAT20 | 20日历史波动率 | 20 | ✅ |
| DOWNVOL5 | 5日下行波动率（仅负收益） | 5 | ✅ |
| DOWNVOL10 | 10日下行波动率 | 10 | ✅ |
| DOWNVOL20 | 20日下行波动率 | 20 | ✅ |
| AMPRANGE5 | 5日振幅均值 = mean((high-low)/close_shift) | 5 | ✅ |
| AMPRANGE10 | 10日振幅均值 | 10 | ✅ |
| AMPRANGE20 | 20日振幅均值 | 20 | ✅ |
| DOWNRATIO5 | 下行波动率 / 全波动率 | 5 | ✅ |
| DOWNRATIO10 | 下行波动率 / 全波动率 | 10 | ✅ |
| DOWNRATIO20 | 下行波动率 / 全波动率 | 20 | ✅ |

**公式**:
```
VOLAT_N = std(ret[t-N:t])
DOWNVOL_N = std(ret[t-N:t] where ret < 0)
AMPRANGE_N = mean((high_t - low_t) / close_{t-1})
DOWNRATIO_N = DOWNVOL_N / VOLAT_N
```

**解读**:
- 下行波动率仅考虑负收益，高值表示下行风险大
- 下行比率接近1表示波动几乎全由下跌贡献
- 振幅因子捕捉日内波动范围

---

### 3. 量价相关因子 (Volume-Price Cooperation)

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| PV_COOP | 量价协同指标 = mean(ret) * mean(vol_chg) | 5 |
| VPCORR5 | 5日量价相关性 | 5 |
| VPCORR10 | 10日量价相关性 | 10 |
| VPCORR20 | 20日量价相关性 | 20 |
| VOLZ5 | 5日成交量 Z-score | 5 |
| VOLZ10 | 10日成交量 Z-score | 10 |
| VOLZ20 | 20日成交量 Z-score | 20 |
| VOLMA5 | 5日成交量变化率均值 | 5 |
| VOLMA10 | 10日成交量变化率均值 | 10 |
| VOLMA20 | 20日成交量变化率均值 | 20 |
| VOL_UP_PRICE_UP | 放量上涨信号（布尔） | — |
| VOL_DOWN_PRICE_UP | 缩量上涨信号（布尔） | — |

**公式**:
```
VPCORR_N = corr(ret.rolling(N), vol_chg.rolling(N))
VOLZ_N = (volume - mean(volume.rolling(N))) / std(volume.rolling(N))
PV_COOP = mean(ret.rolling(5)) * mean(vol_chg.rolling(5))
```

**解读**:
- VPCORR 正值：价涨量增，趋势健康
- VPCORR 负值：价涨量跌，可能见顶
- VOLZ 高值：成交量异常放大

---

### 4. 相对强弱因子 (Relative Strength)

| 因子名 | 描述 | 窗口 | 翻转 |
|--------|------|------|------|
| RS5 | 5日累计收益率（横截面标准化后） | 5 | ✅ |
| RS10 | 10日累计收益率 | 10 | ✅ |
| RS20 | 20日累计收益率 | 20 | ✅ |
| RSRANK5 | 5日横截面收益率排名百分位 | 5 | — |
| RSRANK10 | 10日横截面收益率排名百分位 | 10 | — |
| RSRANK20 | 20日横截面收益率排名百分位 | 20 | — |
| RSMEDDEV5 | 5日偏离横截面中位数 | 5 | — |
| RSMEDDEV10 | 10日偏离横截面中位数 | 10 | — |
| RSMEDDEV20 | 20日偏离横截面中位数 | 20 | — |

**用法**:
```python
# 需要先调用 cross_sectional 方法添加横截面因子
gen = AlphaPulseGenerator(price_df)
factors = gen.compute_all()
factors = gen.compute_cross_sectional_rs(factors)
```

---

### 5. 均线偏离因子 (Moving Average Deviation)

| 因子名 | 描述 | 窗口 | 翻转 |
|--------|------|------|------|
| MADIST5 | 收盘价偏离5日均线程度 = close/MA5 - 1 | 5 | ✅ |
| MADIST10 | 偏离10日均线 | 10 | ✅ |
| MADIST20 | 偏离20日均线 | 20 | ✅ |
| MADIST60 | 偏离60日均线 | 60 | ✅ |
| MA5_MA20 | 均线金叉信号 = MA5/MA20 - 1 | — | ✅ |
| MA10_MA60 | MA10 / MA60 - 1 | — | ✅ |
| CLOSE_ABOVE_MA5 | 收盘价在MA5上方（布尔） | — | — |
| CLOSE_ABOVE_MA20 | 收盘价在MA20上方（布尔） | — | — |

**解读**:
- MADIST > 0：价格高于均线，看多
- MA5_MA20 > 0：金叉（短期均线在长期均线上方）
- CLOSE_ABOVE_MA20 = 1：技术面做多信号

---

### 6. A 股特色因子 (A-Share Specific)

#### 隔夜/日内收益率分解

A股实行 T+1 交易制度，隔夜持仓风险与日内交易风险分离：

| 因子名 | 描述 | 说明 |
|--------|------|------|
| ON_RET | 隔夜收益率 = open(t) / close(t-1) - 1 | 前收盘→今开盘 |
| ID_RET | 日内收益率 = close(t) / open(t) - 1 | 今开盘→今收盘 |
| GOLDEN_REV | 昼夜分离反转 = -ON_RET + 0.618*(-ID_RET) | 核心反转因子 |
| ON_SIGN | 隔夜收益率方向（±1） | — |
| ON_GAP_ABS | 隔夜跳空绝对值 | — |
| ON_ID_RATIO | 隔夜/日内收益率比值 | — |
| ON_ID_INTERACT | 隔夜×日内收益交互项 | — |
| ON_GAP_ZSCORE | 隔夜跳空 Z-score（20日） | — |
| ID_REV | 日内反转 = -ID_RET | — |
| DAY_SPLIT | 日收益分解 = ON_RET + ID_RET | 等于日收益率 |

**滚动统计（窗口 5/10/20）**：

| 因子名 | 描述 |
|--------|------|
| ON_MEAN5/10/20 | 隔夜收益率滚动均值 |
| ON_STD5/10/20 | 隔夜收益率滚动标准差 |
| ON_SUM5/10/20 | 隔夜收益率滚动累计和 |
| ON_ABS_MEAN5/10/20 | 隔夜收益率绝对值滚动均值 |

**公式**:
```
GOLDEN_REV = -ON_RET + 0.618 × (-ID_RET)
```
0.618 为黄金分割比，赋予日内反转略低的权重。

**解读**:
- ON_RET 负（隔夜下跌）→ 次日常常有正向 alpha
- ID_RET 正（日内上涨）→ 日内反转，做空动能积累
- GOLDEN_REV 综合捕捉 A 股特有的昼夜分离反转效应

**理论依据**:
- 华安证券：昼夜分离，隔夜跳空与日内反转选股因子
- 中信建投：逐鹿 Alpha 专题——隔夜-日内异象因子
- 广发证券：基于隔夜相关性的因子研究

---

### 7. 换手率因子 (Turnover)

A股换手率是最重要的量价因子之一：

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| TURN | 原始换手率（日频，小数形式如0.05=5%） | — |
| TURN_PCT | 换手率百分比形式 | — |
| TURN_MA5 | 5日换手率移动平均 | 5 |
| TURN_MA10 | 10日换手率移动平均 | 10 |
| TURN_MA20 | 20日换手率移动平均 | 20 |
| TURN_MA60 | 60日换手率移动平均 | 60 |
| TURN_STD5 | 5日换手率标准差 | 5 |
| TURN_STD10 | 10日换手率标准差 | 10 |
| TURN_STD20 | 20日换手率标准差 | 20 |
| TURN_Z10 | 10日换手率 Z-score | 10 |
| TURN_Z20 | 20日换手率 Z-score | 20 |
| TURN_CHG5 | 5日换手率变化率 | 5 |
| TURN_CHG10 | 10日换手率变化率 | 10 |
| TURN_CHG20 | 20日换手率变化率 | 20 |
| TURN_ABV_10 | 换手率>10%（布尔） | — |
| TURN_ABV_20 | 换手率>20%（布尔） | — |
| TURN_ABV_30 | 换手率>30%（布尔） | — |
| TURN_Q20 | 换手率分位数（近似） | 20 |

**成交额/成交量标准化因子**：

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| AMT_PER_SHARE | 成交额/总股本 | — |
| AMT_PS_Z10 | 每股成交额 Z-score | 10 |
| AMT_PS_Z20 | 每股成交额 Z-score | 20 |
| VOL_PER_SHARE | 成交量/总股本 | — |
| VOL_PS_Z10 | 每股成交量 Z-score | 10 |
| VOL_PS_Z20 | 每股成交量 Z-score | 20 |

**解读**:
- TURN_Z > 0：换手率高于历史均值，投机氛围浓
- TURN_CHG > 0：换手率上升，买卖活跃度提升
- TURN_ABV_20 = 1：换手率超过20%，可能存在散户炒作

---

### 8. 价格位置因子 (Price Position)

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| PRICE_POS_10 | 10日价格位置 = (close-low10) / (high10-low10) | 10 |
| PRICE_POS_20 | 20日价格位置 | 20 |
| PRICE_POS_60 | 60日价格位置 | 60 |
| DIST_HIGH_10 | 偏离10日最高 = close/high10 - 1 | 10 |
| DIST_HIGH_20 | 偏离20日最高 | 20 |
| DIST_HIGH_60 | 偏离60日最高 | 60 |
| DIST_LOW_10 | 偏离10日最低 = close/low10 - 1 | 10 |
| DIST_LOW_20 | 偏离20日最低 | 20 |
| DIST_LOW_60 | 偏离60日最低 | 60 |
| HL_RATIO_10 | 10日高低价差比 = mean(high-low) / mean(close) | 10 |
| HL_RATIO_20 | 20日高低价差比 | 20 |
| HL_RATIO_60 | 60日高低价差比 | 60 |
| INTRADAY_RANGE | 日内振幅 = (high-low) / close | — |
| PRICE_EFF_10 | 10日价格效率 = std(price_pos) | 10 |
| PRICE_EFF_20 | 20日价格效率 | 20 |

**解读**:
- PRICE_POS 接近0：价格接近窗口最低价（潜在"抄底"信号）
- PRICE_POS 接近1：价格接近窗口最高价（追高风险）
- DIST_HIGH 接近0：距离最高价很近
- PRICE_EFF 高值：价格在窗口内来回穿越，趋势不明

---

## 因子翻转说明

A股市场存在显著的短期反转效应，以下因子在 `compute_all(flip_negative=True)` 时会自动取反：

| 翻转模式 | 受影响因子 | 原因 |
|----------|------------|------|
| MOM* | MOM3, MOM5, MOM10, MOM20, MOM_ACC | A股短期反转强于动量 |
| MADIST* | MADIST5/10/20/60, MA5_MA20, MA10_MA60 | 偏离均线均值回归 |
| RS* | RS5, RS10, RS20 | 强者恒强效应弱 |
| VOLAT* | VOLAT5/10/20 | 低波动异象 |
| DOWNVOL* | DOWNVOL5/10/20 | 下行风险溢价 |
| AMPRANGE* | AMPRANGE5/10/20 | 振幅大→反转 |

**手动控制翻转**:
```python
# 不翻转（使用原始因子）
factors = gen.compute_all(flip_negative=False)

# 翻转（A股反转效应优化）
factors = gen.compute_all(flip_negative=True)
```

---

## 与 RSRS 因子联动

AlphaPulse 可在计算时一并输出 RSRS 因子：

```python
gen = AlphaPulseGenerator(price_df, use_turnover=True)
factors = gen.compute_all(flip_negative=True, include_rsrs=True)
# 包含 RSRS_BETA_18, RSRS_Z_18_600, RSRSN_18_600, RSRS_RIGHT_18_600 等
# 以及 RSRS 交互因子
```

---

## 因子参数参考

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `price_df` | DataFrame | 必需 | MultiIndex (date, instrument)，含 OHLCVA 列 |
| `use_turnover` | bool | True | 是否计算换手率因子（需要 turnover 列） |
| `flip_negative` | bool | True | 是否翻转负向因子 |
| `include_rsrs` | bool | False | 是否包含 RSRS 因子 |

---

## 相关文档

- [因子概览](./index.md)
- [因子优化指南](../factor_optimization.md)
- [RSRS 阻力支撑](./rsrs.md)
- [QuantEdge 因子库](./quant-edge.md)
