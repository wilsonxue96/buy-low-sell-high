# 完整因子清单

本文档列出交易系统中所有可用因子，按字母排序。因子来源标注如下：

- **[A158]** — Alpha158（Qlib 内置）
- **[AP]** — AlphaPulse（`trading_system/factors/alpha_pulse.py`）
- **[QE]** — QuantEdge（`trading_system/factors/quant_edge.py`）
- **[RS]** — RSRS（`trading_system/factors/rsrs.py`）

---

## A

| 因子名 | 来源 | 描述 |
|--------|------|------|
| ABD | A158 | 均线偏离度（收盘价 / MA_n - 1） |
| AMIHUD_5 | QE | 5日 Amihud 非流动性 = mean(\|ret\| / amount) |
| AMIHUD_10 | QE | 10日 Amihud 非流动性 |
| AMIHUD_20 | QE | 20日 Amihud 非流动性 |
| AMPRANGE5 | AP | 5日振幅均值 = mean((high-low)/close_shift) |
| AMPRANGE10 | AP | 10日振幅均值 |
| AMPRANGE20 | AP | 20日振幅均值 |
| AMT_PER_SHARE | AP | 每股成交额 = amount / outstanding_share |
| AMT_PS_Z10 | AP | 10日每股成交额 Z-score |
| AMT_PS_Z20 | AP | 20日每股成交额 Z-score |
| AMT_RAW | A158 | 成交额原始变化率 |
| AMTn | A158 | N日成交额移动平均 |
| BIAS | A158 | 乖离率 = (close - MA) / MA |
| BETA_60 | QE | 60日市场 Beta（协方差/市场方差） |
| BETA_120 | QE | 120日市场 Beta |

---

## B–C

| 因子名 | 来源 | 描述 |
|--------|------|------|
| CLOSE_ABOVE_MA5 | AP | 收盘价在5日均线上方（布尔） |
| CLOSE_ABOVE_MA20 | AP | 收盘价在20日均线上方（布尔） |
| COSKEW_PROXY_20 | QE | 20日协偏度代理 |
| COSKEW_PROXY_60 | QE | 60日协偏度代理 |
| CV_TURN_20 | QE | 20日换手率变异系数 = std(turn) / mean(turn) |

---

## D

| 因子名 | 来源 | 描述 |
|--------|------|------|
| DAY_SPLIT | AP | 日收益分解 = ON_RET + ID_RET（等同于日收益率） |
| DIST_HIGH_10 | AP | 10日最高价偏离 = close / high10 - 1 |
| DIST_HIGH_20 | AP | 20日最高价偏离 |
| DIST_HIGH_60 | AP | 60日最高价偏离 |
| DIST_LOW_10 | AP | 10日最低价偏离 = close / low10 - 1 |
| DIST_LOW_20 | AP | 20日最低价偏离 |
| DIST_LOW_60 | AP | 60日最低价偏离 |
| DOLLAR_VOL_20 | QE | 20日美元成交量均值（成交额代理） |
| DOWNRATIO5 | AP | 5日下行波动率 / 全波动率 |
| DOWNRATIO10 | AP | 10日下行波动率 / 全波动率 |
| DOWNRATIO20 | AP | 20日下行波动率 / 全波动率 |
| DOWNSIDE_BETA_60 | QE | 60日下行 Beta（仅市场下跌时） |
| DOWNVOL5 | AP | 5日下行波动率（仅负收益） |
| DOWNVOL10 | AP | 10日下行波动率 |
| DOWNVOL20 | AP | 20日下行波动率 |

---

## G–H

| 因子名 | 来源 | 描述 |
|--------|------|------|
| GOLDEN_REV | AP | 昼夜分离反转 = -ON_RET + 0.618×(-ID_RET) |
| HIGHLOW | A158 | 高低价差率 = (high - low) / close_shift_1 |
| HL_RATIO_10 | AP | 10日高低价差比 |
| HL_RATIO_20 | AP | 20日高低价差比 |
| HL_RATIO_60 | AP | 60日高低价差比 |

---

## I–K

| 因子名 | 来源 | 描述 |
|--------|------|------|
| ID_REV | AP | 日内反转 = -ID_RET |
| ID_RET | AP | 日内收益率 = close(t) / open(t) - 1 |
| IMAX_n | A158 | N日最大收益占比 |
| ILLIQ_X_RET_5 | QE | 5日非流动性×收益率交互项 |
| ILLIQ_X_RET_20 | QE | 20日非流动性×收益率交互项 |
| ILLIQ_Z_20 | QE | 20日标准化非流动性 Z-score |
| ILLIQ_Z_60 | QE | 60日标准化非流动性 Z-score |
| IMIN_n | A158 | N日最小收益占比 |
| IND_NEUTRAL_REV_5 | QE | 5日行业中性和反转（横截面中位数代理） |
| IND_NEUTRAL_REV_10 | QE | 10日行业中性和反转 |
| INTRADAY_RANGE | AP | 日内振幅 = (high - low) / close |
| IVOL_20 | QE | 20日特异波动率（市场残差 std） |
| IVOL_60 | QE | 60日特异波动率 |
| KCLOSE | A158 | K线收盘位置 = (close - low) / (high - low) |
| KLEN | A158 | K线实体长度 = \|close - open\| / close_shift_1 |
| KMID | A158 | K线中点位置 = (high + low) / 2 / close_shift_1 - 1 |
| KOPEN | A158 | K线开盘位置 = (open - low) / (high - low) |
| KSKEW | A158 | K线偏度 = (close - open) / (high - low) |
| KTURN | A158 | K线换手因子 |
| KUP | A158 | K线上影线比例 = (high - max(open, close)) / close_shift_1 |
| KDOW | A158 | K线下影线比例 = (min(open, close) - low) / close_shift_1 |

---

## L–M

| 因子名 | 来源 | 描述 |
|--------|------|------|
| LOG_AMOUNT_20 | QE | 20日日均成交额对数 |
| LOTTERY_SCORE_20 | QE | 20日彩票因子 = max_ret × vol × (-min(skew, 0)) |
| LOW0 | A158 | 当日最低价偏移（Alpha158 中的最优因子） |

---

## M（续）

| 因子名 | 来源 | 描述 |
|--------|------|------|
| MA_5 | A158 | 5日收盘价移动平均 |
| MA_10 | A158 | 10日收盘价移动平均 |
| MA_20 | A158 | 20日收盘价移动平均 |
| MA_30 | A158 | 30日收盘价移动平均 |
| MA_60 | A158 | 60日收盘价移动平均 |
| MA5_MA20 | AP | 均线金叉信号 = MA5 / MA20 - 1 |
| MA10_MA60 | AP | MA10 / MA60 - 1 |
| MADIST5 | AP | 5日均线偏离 = close / MA5 - 1 |
| MADIST10 | AP | 10日均线偏离 |
| MADIST20 | AP | 20日均线偏离 |
| MADIST60 | AP | 60日均线偏离 |
| MAXRET_5 | QE | 5日内最大单日收益率 |
| MAXRET_20 | QE | 20日内最大单日收益率 |
| MIN5 | A158 | 5日最低价偏移 |
| MOM3 | AP | 3日收益率（动量） |
| MOM5 | AP | 5日收益率（动量） |
| MOM10 | AP | 10日收益率（动量） |
| MOM20 | AP | 20日收益率（动量） |
| MOM_ACC_3_10 | AP | 动量加速 = MOM3 - MOM10 |
| MOM_ACC_5_20 | AP | 动量加速 = MOM5 - MOM20 |

---

## O–P

| 因子名 | 来源 | 描述 |
|--------|------|------|
| ON_ABS_MEAN5 | AP | 5日隔夜收益率绝对值均值 |
| ON_ABS_MEAN10 | AP | 10日隔夜收益率绝对值均值 |
| ON_ABS_MEAN20 | AP | 20日隔夜收益率绝对值均值 |
| ON_GAP_ABS | AP | 隔夜跳空绝对值 |
| ON_GAP_ZSCORE | AP | 隔夜跳空 Z-score（20日） |
| ON_ID_INTERACT | AP | 隔夜×日内收益交互项 |
| ON_ID_RATIO | AP | 隔夜/日内收益率比值 |
| ON_MEAN5 | AP | 5日隔夜收益率均值 |
| ON_MEAN10 | AP | 10日隔夜收益率均值 |
| ON_MEAN20 | AP | 20日隔夜收益率均值 |
| ON_RET | AP | 隔夜收益率 = open(t) / close(t-1) - 1 |
| ON_SIGN | AP | 隔夜收益率方向（±1） |
| ON_STD5 | AP | 5日隔夜收益率标准差 |
| ON_STD10 | AP | 10日隔夜收益率标准差 |
| ON_STD20 | AP | 20日隔夜收益率标准差 |
| ON_SUM5 | AP | 5日隔夜收益率累计和 |
| ON_SUM10 | AP | 10日隔夜收益率累计和 |
| ON_SUM20 | AP | 20日隔夜收益率累计和 |
| PRICE_EFF_10 | AP | 10日价格效率 = std(price_pos) |
| PRICE_EFF_20 | AP | 20日价格效率 |
| PRICE_POS_10 | AP | 10日价格位置 = (close - low10) / (high10 - low10) |
| PRICE_POS_20 | AP | 20日价格位置 |
| PRICE_POS_60 | AP | 60日价格位置 |
| PV_COOP | AP | 量价协同 = mean(ret) × mean(vol_chg) |

---

## Q–R

| 因子名 | 来源 | 描述 |
|--------|------|------|
| QTLD_n | A158 | N日收益率分位数（离散度） |
| QTLSU_n | A158 | N日上行分位数 |
| QTLDO_n | A158 | N日下行分位数 |
| ROCn | A158 | 收益率变化率 = close(n天后) / close(n天前) - 1 |
| REF(close, n) | A158 | N日前收盘价（滞后） |
| RESID_VOL_20 | QE | 20日残差波动率（偏离滚动均值） |
| RESID_VOL_60 | QE | 60日残差波动率 |
| RES_MOM_10 | QE | 10日残差累计收益（市场中性动量） |
| RES_MOM_20 | QE | 20日残差累计收益 |
| RES_MOM_60 | QE | 60日残差累计收益 |
| RES_MOM_SKIP1_20 | QE | 跳过1日后的20日残差动量 |
| RES_MOM_SKIP5_60 | QE | 跳过5日后的60日残差动量 |
| RES_REV_3 | QE | 3日市场残差均值（负向 = 反转） |
| RES_REV_5 | QE | 5日市场残差均值（负向） |
| RES_REV_10 | QE | 10日市场残差均值（负向） |
| RET_SKEW_20 | QE | 20日收益率偏度 |
| RET_SKEW_60 | QE | 60日收益率偏度 |
| ROC5/10/20/30/60 | A158 | 收益率变化率 |
| ROk_n | A158 | N日相对强弱变动（横截面 rank） |
| RSl_n | A158 | N日相对强弱指数 = sum(ret>0) / N |
| RSRANK5 | AP | 5日横截面收益率排名百分位 |
| RSRANK10 | AP | 10日横截面收益率排名百分位 |
| RSRANK20 | AP | 20日横截面收益率排名百分位 |
| RSMEDDEV5 | AP | 5日偏离横截面中位数 |
| RSMEDDEV10 | AP | 10日偏离横截面中位数 |
| RSMEDDEV20 | AP | 20日偏离横截面中位数 |
| RS5 | AP | 5日累计收益率（翻转后 = 反转） |
| RS10 | AP | 10日累计收益率 |
| RS20 | AP | 20日累计收益率 |
| RSRS_BETA_18 | RS | 18日高低价回归斜率（β） |
| RSRS_R2_18 | RS | 18日回归 R² |

---

## RSRS（续）

| 因子名 | 来源 | 描述 |
|--------|------|------|
| RSRSN_16_300 | RS | 标准化得分（N=16, M=300）= Z × R² |
| RSRSN_18_600 | RS | 标准化得分（N=18, M=600）= Z × R² |
| RSRSN_20_500 | RS | 标准化得分（N=20, M=500）= Z × R² |
| RSRS_RIGHT_16_300 | RS | 右偏修正 = Z × β × R²（N=16, M=300）|
| RSRS_RIGHT_18_600 | RS | 右偏修正（N=18, M=600）|
| RSRS_RIGHT_20_500 | RS | 右偏修正（N=20, M=500）|
| RSRS_Z_16_300 | RS | β的Z分数（N=16, M=300）|
| RSRS_Z_18_600 | RS | β的Z分数（N=18, M=600）|
| RSRS_Z_20_500 | RS | β的Z分数（N=20, M=500）|
| RSRSN_18_600_X_DIST_HIGH_60 | RS | RSRSN × 60日偏离最高价 |
| RSRSN_18_600_X_PRICE_POS_20 | RS | RSRSN × 20日价格位置 |
| RSRSN_18_600_X_TURN_Z_20 | RS | RSRSN × 20日换手率Z |
| RSRS_RIGHT_18_600_X_GOLDEN_REV | RS | RSRS_RIGHT × 昼夜反转 |

---

## S

| 因子名 | 来源 | 描述 |
|--------|------|------|
| SEMI_VOL_DOWN_20 | QE | 20日下行半方差（负收益 std） |
| SEMI_VOL_UP_20 | QE | 20日上行半方差（正收益 std） |
| SKEW_RET_20 | QE | 20日收益率偏度 |
| SKEW_RET_60 | QE | 60日收益率偏度 |
| STD_n | A158 | N日收益率标准差 |
| STR_20 | QE | 20日收益平方和 = Σ(ret²) |
| STR_60 | QE | 60日收益平方和 |
| STV_20 | QE | 20日成交量变异系数 |
| STV_60 | QE | 60日成交量变异系数 |

---

## T

| 因子名 | 来源 | 描述 |
|--------|------|------|
| TURN | AP | 原始换手率（小数形式，如0.05=5%）|
| TURN_ABV_10 | AP | 换手率 > 10%（布尔）|
| TURN_ABV_20 | AP | 换手率 > 20%（布尔）|
| TURN_ABV_30 | AP | 换手率 > 30%（布尔）|
| TURN_CHG5 | AP | 5日换手率变化率 |
| TURN_CHG10 | AP | 10日换手率变化率 |
| TURN_CHG20 | AP | 20日换手率变化率 |
| TURN_DIVERGENCE_5 | QE | 5日收益率-换手率变化背离 |
| TURN_DIVERGENCE_20 | QE | 20日收益率-换手率变化背离 |
| TURN_MA5 | AP | 5日换手率移动平均 |
| TURN_MA10 | AP | 10日换手率移动平均 |
| TURN_MA20 | AP | 20日换手率移动平均 |
| TURN_MA60 | AP | 60日换手率移动平均 |
| TURN_PCT | AP | 换手率百分比形式 |
| TURN_PERSIST_20 | QE | 20日换手率变化1阶自相关 |
| TURN_Q20 | AP | 20日换手率分位数（近似）|
| TURN_REV_PRESSURE_5 | QE | 5日换手率反转压力 |
| TURN_REV_PRESSURE_20 | QE | 20日换手率反转压力 |
| TURN_STD5 | AP | 5日换手率标准差 |
| TURN_STD10 | AP | 10日换手率标准差 |
| TURN_STD20 | AP | 20日换手率标准差 |
| TURN_Z10 | AP | 10日换手率 Z-score |
| TURN_Z20 | AP | 20日换手率 Z-score |

---

## V

| 因子名 | 来源 | 描述 |
|--------|------|------|
| VOL_RAW | A158 | 原始成交量变化率 |
| VOL20 | A158 | 20日成交量移动平均 |
| VOL60 | A158 | 60日成交量移动平均 |
| VOLA_n | A158 | N日成交量振幅 = (vol_max - vol_min) / vol_mean |
| VOLC_n | A158 | N日成交量线性回归斜率 |
| VOL_DOWN_PRICE_UP | AP | 缩量上涨信号（布尔） |
| VOLMA5 | AP | 5日成交量变化率均值 |
| VOLMA10 | AP | 10日成交量变化率均值 |
| VOLMA20 | AP | 20日成交量变化率均值 |
| VOL_PER_SHARE | AP | 每股成交量 = volume / outstanding_share |
| VOL_PS_Z10 | AP | 10日每股成交量 Z-score |
| VOL_PS_Z20 | AP | 20日每股成交量 Z-score |
| VOL_UP_PRICE_UP | AP | 放量上涨信号（布尔） |
| VOLAT5 | AP | 5日历史波动率 |
| VOLAT10 | AP | 10日历史波动率 |
| VOLAT20 | AP | 20日历史波动率 |
| VPCORR5 | AP | 5日量价相关性 |
| VPCORR10 | AP | 10日量价相关性 |
| VPCORR20 | AP | 20日量价相关性 |
| VWAP_n | A158 | N日成交价均值代理 = amount / volume |
| VOLZ5 | AP | 5日成交量 Z-score |
| VOLZ10 | AP | 10日成交量 Z-score |
| VOLZ20 | AP | 20日成交量 Z-score |

---

## W–Z

| 因子名 | 来源 | 描述 |
|--------|------|------|
| WINGAM_n | A158 | N日 Gamma 敞口（期权代理）|

---

## 统计汇总

| 来源 | 因子数（估算） | 备注 |
|------|--------------|------|
| Alpha158 | 158 | Qlib 内置，含窗口变体约200+ |
| AlphaPulse | ~100 | 含换手率、隔夜/日内 |
| QuantEdge | ~50 | 含残差、行为因子 |
| RSRS | ~15 | 含交互因子 |
| **合计** | **~320+** | 去重后约 200+ 独立因子 |

---

## 使用建议

### 短期选股（1-5日）

| 推荐因子 | 来源 | 原因 |
|----------|------|------|
| TURN_Z_20 | AP | 换手率异常 |
| ON_RET | AP | 隔夜跳空 |
| GOLDEN_REV | AP | 昼夜反转 |
| TURN_ABV_20 | AP | 高换手率 |

### 中期选股（5-20日）

| 推荐因子 | 来源 | 原因 |
|----------|------|------|
| RES_REV_5 | QE | 市场中性反转 |
| RSRSN_18_600 | RS | 阻力支撑强度 |
| IVOL_20 | QE | 特异波动率 |

### 长期选股（20-60日）

| 推荐因子 | 来源 | 原因 |
|----------|------|------|
| BETA_120 | QE | 长期市场敏感性 |
| IVOL_60 | QE | 长期特异风险 |
| LOTTERY_SCORE_20 | QE | 彩票效应 |

---

## 相关文档

- [因子概览](./index.md)
- [Alpha158 因子库](./alpha158.md)
- [AlphaPulse 因子库](./alpha-pulse.md)
- [QuantEdge 因子库](./quant-edge.md)
- [RSRS 阻力支撑](./rsrs.md)
- [因子优化指南](../factor_optimization.md)
