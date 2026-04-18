# QuantEdge 因子库

## 概览

| 属性 | 值 |
|------|-----|
| 来源 | `trading_system/factors/quant_edge.py` |
| 因子总数 | ~50（含窗口变体） |
| 设计理念 | 进阶量化因子：行为金融 + 风险异象 + 残差分析 |
| 核心特点 | 残差因子化、市场中性化、行为偏差捕捉 |
| 数据依赖 | OHLCV + amount（成交额）+ 可选 market_index |

QuantEdge（QuantEdge Generator）是第三代因子体系，聚焦于传统量价因子难以捕捉的行为异象与风险异象。

> **命名说明**: QuantEdge 原名 `NewFactorGroups`，已统一更名为 `QuantEdgeGenerator`，代表进阶边缘因子。

---

## 快速开始

```python
from trading_system.factors.quant_edge import QuantEdgeGenerator

# price_df: MultiIndex (date, instrument)
# 可选: market_index 用于计算市场残差
gen = QuantEdgeGenerator(price_df, market_index=mkt_df)
factors = gen.compute_all()
```

---

## 因子分类详解

### Part A: 残差因子 (Residual Factors)

核心思想：剥离市场/行业系统性风险后，获取纯粹的股票特异性收益。

#### A1: 残差反转 (Residual Reversal)

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| RES_REV_3 | 3日市场残差均值（负向） | 3 |
| RES_REV_5 | 5日市场残差均值（负向） | 5 |
| RES_REV_10 | 10日市场残差均值（负向） | 10 |

**公式**:
```
beta_t = cov(stock_ret, mkt_ret) / var(mkt_ret)
residual_t = stock_ret_t - beta_t * mkt_ret_t
RES_REV_N = -mean(residual_t-N:t)
```

**解读**: 去市场后的短期反转。若无 market_index，则简化为负滚动收益率（纯反转）。

---

#### A2: 残差动量 (Residual Momentum)

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| RES_MOM_10 | 10日残差累计收益 | 10 |
| RES_MOM_20 | 20日残差累计收益 | 20 |
| RES_MOM_60 | 60日残差累计收益 | 60 |

**解读**: 市场中性后的趋势强度，排除大盘涨跌干扰。

---

#### A3: 跳跃残差动量 (Skip Residual Momentum)

| 因子名 | 描述 | 参数 |
|--------|------|------|
| RES_MOM_SKIP1_20 | 跳过1日后的20日残差动量 | skip=1, window=20 |
| RES_MOM_SKIP5_60 | 跳过5日后的60日残差动量 | skip=5, window=60 |

**用途**: 跳过短期反转最强的交易日，排除噪音，增强信号纯净度。

---

#### A4: 行业中性和反转 (Industry Neutral Reversal)

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| IND_NEUTRAL_REV_5 | 5日行业中性反转（横截面中位数代理） | 5 |
| IND_NEUTRAL_REV_10 | 10日行业中性反转 | 10 |

**解读**: 用横截面收益率中位数替代行业均值，消除市场整体涨跌影响后的个股反转。

---

### Part B: 非流动性因子 (Liquidity / Illiquidity)

流动性是 A 股最重要的风险因子之一。

#### B1: Amihud 非流动性 (Amihud Illiquidity)

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| AMIHUD_5 | 5日 Amihud 非流动性均值 | 5 |
| AMIHUD_10 | 10日 Amihud 非流动性均值 | 10 |
| AMIHUD_20 | 20日 Amihud 非流动性均值 | 20 |

**公式**:
```
AMIHUD = mean(|ret_t| / amount_t)
```
衡量单位成交额对价格的影响，高值表示流动性差。

---

#### B2: 标准化非流动性 (Standardized Illiquidity)

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| ILLIQ_Z_20 | 20日非流动性 Z-score | 20 |
| ILLIQ_Z_60 | 60日非流动性 Z-score | 60 |

**公式**:
```
ILLIQ_Z_N = (illiq_t - mean(illiq_t-N:t)) / std(illiq_t-N:t)
```

---

#### B3: 成交额因子 (Trading Amount)

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| LOG_AMOUNT_20 | 20日日均成交额对数 | 20 |
| DOLLAR_VOL_20 | 20日美元成交量均值（成交额代理） | 20 |

---

#### B4: 换手率稳定性 (Turnover Stability)

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| CV_TURN_20 | 换手率变异系数 = std(turn) / mean(turn) | 20 |
| TURN_PERSIST_20 | 换手率变化1阶自相关 | 20 |

**解读**:
- CV_TURN 高：换手率波动剧烈，投机性强
- TURN_PERSIST 高：换手率变化具有持续性

---

#### B5: 价格冲击因子 (Price Impact)

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| TURN_DIVERGENCE_5 | 5日收益率-换手率变化背离 | 5 |
| TURN_DIVERGENCE_20 | 20日收益率-换手率变化背离 | 20 |
| ILLIQ_X_RET_5 | 非流动性×收益率交互项 | 5 |
| ILLIQ_X_RET_20 | 非流动性×收益率交互项 | 20 |
| TURN_REV_PRESSURE_5 | 换手率反转压力 = -Δturn × mean(ret) | 5 |
| TURN_REV_PRESSURE_20 | 换手率反转压力 | 20 |

---

### Part C: 特异风险因子 (Idiosyncratic Risk)

#### C1: 特异波动率 (Idiosyncratic Volatility)

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| IVOL_20 | 20日特异波动率（市场残差std） | 20 |
| IVOL_60 | 60日特异波动率 | 60 |

**公式**:
```
beta_t = cov(ret, mkt_ret) / var(mkt_ret)
residual_t = ret_t - beta_t * mkt_ret_t
IVOL_N = std(residual_t-N:t)
```

**解读**: A 股"彩票效应"显著，高 IVOL 股票往往未来收益为负。

---

#### C2: 残差波动率 (Residual Volatility)

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| RESID_VOL_20 | 20日残差波动率（偏离滚动均值） | 20 |
| RESID_VOL_60 | 60日残差波动率 | 60 |

**解读**: 不依赖市场数据，仅计算收益率偏离自身均值的程度。

---

#### C3: Beta 因子 (Beta Factors)

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| BETA_60 | 60日市场 Beta | 60 |
| BETA_120 | 120日市场 Beta | 120 |

**解读**: 高 Beta 股票在牛市中弹性大，熊市中回撤也大。

---

#### C4: 下行风险因子 (Downside Risk)

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| DOWNSIDE_BETA_60 | 60日下行 Beta（仅市场下跌时） | 60 |
| SEMI_VOL_DOWN_20 | 20日下行半方差（负收益std） | 20 |
| SEMI_VOL_UP_20 | 20日上行半方差（正收益std） | 20 |

**解读**:
- 下行 Beta 衡量股票在市场下跌时的敏感性
- 半方差比整体标准差更精确地衡量下行风险

---

#### C5: 波动率偏度 (Volatility Skewness)

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| SKEW_RET_20 | 20日收益率偏度 | 20 |
| SKEW_RET_60 | 60日收益率偏度 | 60 |
| COSKEW_PROXY_20 | 20日协偏度代理 = E[(ret-mean)^3] / var^1.5 | 20 |
| COSKEW_PROXY_60 | 60日协偏度代理 | 60 |

**解读**: 负偏度（左侧厚尾）是"黑天鹅"风险的预警，高负偏度股票需谨慎。

---

### Part D: 行为因子 (Behavioral Factors)

#### D1: 最大收益因子 (Maximum Return)

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| MAXRET_5 | 5日内最大单日收益率 | 5 |
| MAXRET_20 | 20日内最大单日收益率 | 20 |

**解读**: 高 MAXRET 代表"彩票型"股票（暴涨暴跌），投资者过度追逐。高 MAXRET 往往预示未来反转。

---

#### D2: 显著性收益率因子 (Salient Return)

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| STR_20 | 20日收益平方和 = Σ(ret²) | 20 |
| STR_60 | 60日收益平方和 | 60 |

**公式**:
```
STR_N = Σ_{t-N}^{t} ret²
```

**解读**: 衡量价格在窗口内的"戏剧性"波动程度，高 STR 表示股价波动剧烈。

---

#### D3: 显著性交易量因子 (Salient Volume)

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| STV_20 | 20日成交量变异系数 | 20 |
| STV_60 | 60日成交量变异系数 | 60 |

**公式**:
```
STV_N = std(volume_rolling_N) / mean(volume_rolling_N)
```

---

#### D4: 彩票分数 (Lottery Score)

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| LOTTERY_SCORE_20 | 彩票因子 = max_ret × vol × (-min(skew, 0)) | 20 |

**公式**:
```
LOTTERY_SCORE = max(ret_rolling) × std(ret_rolling) × (-min(skew_ret, 0))
```

**解读**: 综合捕捉彩票型股票特征：
- max_ret 高：曾经暴涨
- vol 高：波动剧烈
- skew 负：左侧厚尾

三者共同构成"典型彩票股"。A 股市场中高彩票分数股票未来收益显著为负。

---

#### D5: 收益率偏度 (Return Skewness)

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| RET_SKEW_20 | 20日收益率偏度 | 20 |
| RET_SKEW_60 | 60日收益率偏度 | 60 |

**解读**: 正偏度（右尾厚）代表"小概率大涨"，投资者厌恶；负偏度代表"黑天鹅"风险。

---

### Part E: 基本面因子 (Fundamental Factors)

> ⚠️ 以下因子当前返回空字典，需要额外财务数据源。

| 因子名 | 描述 | 数据要求 |
|--------|------|----------|
| EP_N | 盈利收益率 = 1 / PE | PE 数据 |
| BP_N | 账面收益率 = 1 / PB | PB 数据 |
| ROA_N | 资产收益率 | 利润表 |
| ROE_N | 净资产收益率 | 杜邦分析 |
| ASSET_GROWTH_N | 资产增长率 | 资产负债表 |

---

## 辅助类：ResidualFactorCalculator

QuantEdge 提供了独立的残差因子计算器：

```python
from trading_system.factors.quant_edge import ResidualFactorCalculator

calc = ResidualFactorCalculator(price_df, market_index=mkt_ret)

# 计算 Beta
beta = calc.compute_beta(window=20)

# 计算残差收益
residual = calc.residual_return(window=20)

# 计算残差动量
res_mom = calc.residual_momentum(window=20)

# 行业中性和残差
industry_neutral = calc.industry_neutral_residual()
```

---

## 因子参数参考

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `price_df` | DataFrame | 必需 | MultiIndex (date, instrument)，含 OHLCVA |
| `market_index` | DataFrame | None | 市场指数 DataFrame（含 close 列） |
| `use_turnover` | bool | True | 是否计算换手率相关因子 |

---

## 核心文献参考

| 因子类 | 参考文献 |
|--------|----------|
| 残差因子 | Brennan, Cheng, Li (2012) "Institution-Independent Trading |
| Amihud | Amihud (2002) "Illiquidity and Stock Returns" |
| IVOL | Ang et al. (2006) "Idiosyncratic Risk and the Cross-Section" |
| MAXRET | Bali, Cakici, Whitelaw (2011) "Maxing Out" |
| LOTTERY | Kumar (2009) "Who Gambles in the Stock Market?" |
| 下行 Beta | Ang et al. (2006) "Downside Risk and Performance" |
| SKEW | Harvey & Siddique (2000) "Conditional Skewness" |

---

## 与其他因子库的关系

| 因子维度 | Alpha158 | AlphaPulse | QuantEdge |
|----------|----------|------------|-----------|
| 基础价格 | ✅ 大量 | ✅ | ✅ |
| 换手率/流动性 | 少量 | ✅ 丰富 | ✅ |
| 隔夜/日内 | ❌ | ✅ | ❌ |
| 残差/市场中性 | ❌ | ❌ | ✅ |
| 行为偏差 | ❌ | ❌ | ✅ |
| 下行风险 | 少量 | 少量 | ✅ 丰富 |

**推荐组合**:
```python
# 最佳实践：三个因子库组合
combined = pd.concat([alpha_pulse, quant_edge, rsrs], axis=1)
# Alpha158 可选择性加入，根据评估结果决定是否保留
```

---

## 相关文档

- [因子概览](./index.md)
- [因子优化指南](../factor_optimization.md)
- [AlphaPulse 因子库](./alpha-pulse.md)
- [RSRS 阻力支撑](./rsrs.md)
