# RSRS 阻力支撑评级系统

## 概览

| 属性 | 值 |
|------|-----|
| 来源 | `trading_system/factors/rsrs.py` |
| 因子总数 | ~15（含窗口变体和交互因子） |
| 设计理念 | 基于高低价线性关系的阻力支撑强度 |
| 核心思想 | 高价与低价的回归斜率反映支撑/阻力强度 |
| 数据要求 | 至少 high 和 low 列（MultiIndex） |

RSRS（Resistance Support Relative Strength）是技术分析导向的因子体系，源自光大证券的技术分析框架，通过高低价回归斜率捕捉股票的支撑阻力强度。

---

## 原理说明

### 核心思想

对每只股票、每个交易日，取过去 N 日的每日最高价（high）和最低价（low），进行 OLS 线性回归：

```
high_t = α + β × low_t + ε_t
```

其中 β 即为 RSRS 的核心指标。

### 指标解读

| 指标 | 含义 | 信号逻辑 |
|------|------|----------|
| **β > 1** | 低价涨得快，高价涨得更快 | 上升趋势中，支撑强于阻力 |
| **β < 1** | 低价涨得慢，高价涨得快 | 上升趋势中，阻力强于支撑 |
| **β ≈ 1** | 高低价同步变化 | 中性，无明显趋势 |
| **β 上升** | 支撑相对增强 | 偏多 |
| **β 下降** | 阻力相对增强 | 偏空 |

### 数学定义

```
β = cov(high, low) / var(low)
R² = β² × var(low) / var(high)
```

- **β**：回归斜率，衡量低点到高点的弹性关系
- **R²**：回归拟合优度，衡量高低价的线性关系强度

---

## 因子详解

### 基础因子（Raw RSRS）

| 因子名 | 描述 | 参数 |
|--------|------|------|
| RSRS_BETA_18 | 18日高低价回归斜率（β） | N=18 |
| RSRS_R2_18 | 18日回归 R² | N=18 |

### 标准化因子（Z-Score）

对 β 进行 Z-score 标准化，消除个股间基线差异：

```
RSRS_Z_N_M = (β_t - mean(β_{t-M:t-1})) / std(β_{t-M:t-1})
```

| 因子名 | 描述 | 参数 |
|--------|------|------|
| RSRS_Z_18_600 | β的Z分数（短期窗口18，长期基准600） | N=18, M=600 |
| RSRS_Z_16_300 | β的Z分数（稳健参数） | N=16, M=300 |
| RSRS_Z_20_500 | β的Z分数（稳健参数） | N=20, M=500 |

### 标准化得分（Standardized Score）

| 因子名 | 描述 | 公式 |
|--------|------|------|
| RSRSN_18_600 | 标准化得分 = Z × R² | RSRS_Z × R² |
| RSRSN_16_300 | 标准化得分（稳健参数） | RSRS_Z × R² |
| RSRSN_20_500 | 标准化得分（稳健参数） | RSRS_Z × R² |

> R² 的加入削弱了低拟合度时的虚假 β，增强因子稳健性。

### 右偏修正因子（Right-Skew Corrected）

| 因子名 | 描述 | 公式 |
|--------|------|------|
| RSRS_RIGHT_18_600 | 右偏修正 = Z × β × R² | RSRS_Z × β × R² |
| RSRS_RIGHT_16_300 | 右偏修正（稳健参数） | RSRS_Z × β × R² |
| RSRS_RIGHT_20_500 | 右偏修正（稳健参数） | RSRS_Z × β × R² |

右偏修正在 Z-score 中额外乘以 β，保留 β 方向的绝对信息（而不仅是偏离）。

### 参数组说明

| 参数组 | N（回归窗口） | M（Z-score基准窗口） | 用途 |
|--------|---------------|---------------------|------|
| **Primary** | 18 | 600 | 主力参数，平衡短期信号与长期基准 |
| **Robustness-1** | 16 | 300 | 更短基准，信号更灵敏 |
| **Robustness-2** | 20 | 500 | 更长回归窗口，平滑噪音 |

---

## 交互因子

RSRS 与 AlphaPulse 因子联动产生交互因子，捕捉共振效应：

| 交互因子名 | 公式 | 逻辑 |
|------------|------|------|
| RSRSN_18_600_X_PRICE_POS_20 | RSRSN × 价格位置 | 支撑强 + 价格接近低点 → 强买入信号 |
| RSRSN_18_600_X_TURN_Z_20 | RSRSN × 换手率Z | 支撑强 + 换手率异常 → 趋势确认 |
| RSRSN_18_600_X_DIST_HIGH_60 | RSRSN × 偏离最高价 | 支撑强 + 远离高点 → 上涨空间大 |
| RSRS_RIGHT_18_600_X_GOLDEN_REV | RSRS_RIGHT × 昼夜反转 | 支撑强 + 反转信号 → 双重确认 |

---

## 使用方法

### 1. 独立计算 RSRS

```python
from trading_system.factors.rsrs import RSRSFactorGenerator

gen = RSRSFactorGenerator(price_df)
rsrs_factors = gen.compute_all()
```

### 2. 在 AlphaPulse 中集成

```python
from trading_system.factors.alpha_pulse import AlphaPulseGenerator

gen = AlphaPulseGenerator(price_df, use_turnover=True)
factors = gen.compute_all(flip_negative=True, include_rsrs=True)
# 自动包含 RSRS 全部因子 + 交互因子
```

### 3. 计算交互因子

```python
from trading_system.factors.rsrs import RSRSFactorGenerator

gen = RSRSFactorGenerator(price_df)
rsrs_df = gen.compute_all()

# 已有其他因子 DataFrame
# 计算交互因子
interactions = gen.compute_interactions(other_factors)
combined = pd.concat([rsrs_df, interactions], axis=1)
```

### 4. 在模型中使用

```python
# 选择核心 RSRS 因子
core_rsrs = rsrs_df[['RSRSN_18_600', 'RSRS_RIGHT_18_600']]
```

---

## 指标含义速查表

| RSRSN 值 | 含义 | 建议 |
|----------|------|------|
| > 2.0 | 极强支撑，显著上升趋势 | 偏多 |
| 1.0 ~ 2.0 | 较强支撑 | 中性偏多 |
| -1.0 ~ 1.0 | 中性区间 | 观望 |
| -2.0 ~ -1.0 | 较强阻力 | 中性偏空 |
| < -2.0 | 极强阻力，显著下降趋势 | 偏空 |

> 上述阈值仅供参考，实际使用需根据市场回测确定。

---

## 计算细节

### 向量化计算

RSRS 采用全向量化 pandas rolling 操作：

```python
# Beta: cov(high, low) / var(low)
h_mean = high.rolling(N).mean()
l_mean = low.rolling(N).mean()
cov_hl = ((high - h_mean) * (low - l_mean)).rolling(N).sum() / (N-1)
l_var = low.rolling(N).var()
beta = cov_hl / l_var

# R²: β² × var(low) / var(high)
r2 = (beta ** 2) * l_var / high.rolling(N).var()
r2 = r2.clip(0.0, 1.0)  # 限制在 [0, 1]
```

### Z-score 计算

```python
def _zscore_group(s, m):
    mean_hist = s.rolling(m, min_periods=int(m * 0.5)).mean()
    std_hist = s.rolling(m, min_periods=int(m * 0.5)).std()
    return (s - mean_hist) / std_hist.replace(0, np.nan)

z = beta.groupby(level=1, group_keys=False).apply(_zscore_group)
```

- 按股票（level=1）分组计算，保证跨股票独立性
- `min_periods = m * 0.5`：允许一半有效数据即计算，避免冷启动

---

## 优缺点分析

### 优点

- **技术分析有效**: 基于经典支撑阻力理论
- **信息含量独特**: 与传统量价因子相关性低
- **A 股适配**: 对 A 股涨跌停、高波动特征有较好捕捉
- **交互增强**: 与其他因子组合可产生共振信号

### 缺点

- **计算量适中**: 需要每只股票、每日滚动回归（N×M次）
- **参数敏感**: N 和 M 的选择对结果影响较大
- **市场依赖**: 牛市/熊市中 β 分布差异显著
- **不适合极短窗口**: N=18 已是最短推荐

---

## 与其他因子库的关系

RSRS 属于**技术面辅助因子**，建议与基本面/量化因子组合使用：

| 组合 | 效果 |
|------|------|
| RSRS + AlphaPulse 换手率族 | 量价共振 |
| RSRS + QuantEdge 残差因子 | 市场中性化趋势确认 |
| RSRS + QuantEdge IVOL | 趋势 + 风险过滤 |

---

## 参考文献

- 光大证券：技术分析 RSRS 评级系统
- 国信证券：基于阻力支撑的选股研究
- 中信建投：RSRS 指标在 A 股择时中的应用

---

## 相关文档

- [因子概览](./index.md)
- [因子优化指南](../factor_optimization.md)
- [AlphaPulse 因子库](./alpha-pulse.md)
- [QuantEdge 因子库](./quant-edge.md)
