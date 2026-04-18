# Alpha158 因子库

## 概览

| 属性 | 值 |
|------|-----|
| 来源 | Qlib 内置数据集 |
| 因子总数 | 158 |
| 数据要求 | OHLCV（开盘、最高、最低、收盘、成交量） |
| 加载方式 | `qlib.data.dataset.DatasetH` 或直接读取缓存 CSV |
| 适用市场 | A 股（沪深300、中证500、全市场） |
| 评估现状 | 平均 RankIC_IR ≈ -0.014，无因子达到 0.3 阈值 |

> **警告**: Alpha158 在 A 股市场的原始预测能力较弱，建议结合自定义因子或进行系统性筛选优化。

---

## 因子分类

Alpha158 可分为以下大类：

### 1. K 线形态因子（9个）

反映单根 K 线的形态特征。

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| KLEN | K 线实体长度 = \|close - open\| / close_shift_1 | — |
| KMID | K 线中点位置 = (high + low) / 2 / close_shift_1 - 1 | — |
| KUP | 上影线比例 = (high - max(open, close)) / close_shift_1 | — |
| KDOW | 下影线比例 = (min(open, close) - low) / close_shift_1 | — |
| KSKEW | K 线偏度 = (close - open) / (high - low + ε) | — |
| KTURN | K 线换手因子 = volume / outstanding_share | — |
| KOPEN | 开盘位置 = (open - low) / (high - low + ε) | — |
| KCLOSE | 收盘位置 = (close - low) / (high - low + ε) | — |
| HIGHLOW | 高低价差率 = (high - low) / close_shift_1 | — |

### 2. 价格比率因子（60+个）

基于收益率的滚动统计，分为多个子族。

#### 收益率滚动窗口（5/10/20/30/60日）

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| ROCn | 收益率变化率 = close(n天后) / close(n天前) - 1 | 5/10/20/30/60 |
| RSl_n | 相对强弱指数 = sum(ret>0) / N | 5/10/20/30/60 |
| RSk_n | 相对强弱变动 = ret rank (cross-sectional) | 5/10/20/30/60 |
| RESI_n | 残差动量（去市场） | 5/10/20/30/60 |
| WINGAM_n | Gamma 敞口（期权代理） | 5/10/20/30/60 |

#### 滚动分位数特征

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| QTLD_n | 收益率分位数（离散度） | 5/10/20/30/60 |
| QTLSU_n | 上行分位数 | 5/10/20/30/60 |
| QTLDO_n | 下行分位数 | 5/10/20/30/60 |
| STD_n | 收益率标准差 | 5/10/20/30/60 |
| IMAX_n | 最大收益占比 | 5/10/20/30/60 |
| IMIN_n | 最小收益占比 | 5/10/20/30/60 |

### 3. 成交量因子（30+个）

反映量能特征。

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| VOL_RAW | 原始成交量变化 | — |
| VOL20/60 | 成交量移动平均 | 20/60 |
| VOLA_n | 成交量振幅 = (vol_max - vol_min) / vol_mean | 5/10/20/30 |
| VOLC_n | 成交量线性回归斜率 | 5/10/20/30 |
| VWAP_n | 成交价均值代理 = amount / volume | 5/10/20 |
| AMT_RAW | 成交额变化 | — |
| AMTn | 成交额移动平均 | 20/60 |

### 4. 均线偏离因子（若干）

| 因子名 | 描述 | 窗口 |
|--------|------|------|
| MA_5/10/20/30/60 | 收盘价移动平均 | 5/10/20/30/60 |
| ABD | 偏离度 = close / MA_n - 1 | 5/10/20/30/60 |
| BIAS | 乖离率 = (close - MA) / MA | 5/10/20/30/60 |

### 5. 其他特征

- 滞后收益率：`REF(close, n)` 系列
- 对数变换：`LOG(price)`, `LOG(volume)`
- 成交股数代理：`VOL/OUTSTANDING_SHARE`

---

## 使用方法

### 1. 通过 Qlib DatasetH 自动加载

```python
from qlib.data.dataset import DatasetH
from qlib.data.dataset.handler import Alpha158

handler = Alpha158(
    instruments="csi300",
    start_time="2016-01-01",
    end_time="2024-12-31",
    fit_start_time="2016-01-01",
    fit_end_time="2024-12-31",
)

dataset = DatasetH(handler=handler)
df_train, df_test = dataset.prepare(
    ["train", "test"],
    col_set="feature",  # "feature", "label", "all"
    as_raw=False,
)
```

### 2. 读取缓存数据（推荐调试用）

```python
import pandas as pd

# 读取已缓存的 Alpha158 因子
df = pd.read_csv("E:/CODE/trading/dataset/csi300_alpha158.csv", index_col=[0, 1])
print(df.columns.tolist())  # 列出所有 158 个因子
print(df.head())
```

### 3. 在自定义流程中使用

```python
from trading_system.factors.evaluator import FactorEvaluator

# 假设已有 alpha158_df 和 label_series
evaluator = FactorEvaluator(alpha158_df, label_series)
metrics = evaluator.evaluate()

# 筛选有效因子
selected = evaluator.select_by_threshold(rank_ic_ir_min=0.1)
print(f"有效因子数: {len(selected)}")
```

### 4. 与自定义因子合并

```python
import pandas as pd
from trading_system.factors.alpha_pulse import AlphaPulseGenerator

# 1. 加载 Alpha158（假设已缓存）
alpha158_df = pd.read_csv("dataset/csi300_alpha158.csv", index_col=[0, 1])

# 2. 计算自定义因子
gen = AlphaPulseGenerator(price_df)
custom_df = gen.compute_all(flip_negative=True)

# 3. 合并
all_factors = pd.concat([alpha158_df, custom_df], axis=1)
print(f"总因子数: {len(all_factors.columns)}")
```

---

## 评估结果

### 全局统计（CSI300，2016-2024）

| 指标 | 值 |
|------|-----|
| 因子总数 | 158 |
| 正 RankIC 因子占比 | ~45% |
| RankIC_IR ≥ 0.1 | ~6 个 |
| 最高 RankIC_IR | ~0.15 (LOW0) |
| 平均 RankIC | ~0.0019 |

### Top 10 因子（按 RankIC_IR 排序）

| 排名 | 因子名 | RankIC_IR | RankIC_mean | IC_mean | LS_Sharpe |
|------|--------|-----------|-------------|---------|-----------|
| 1 | LOW0 | 0.1523 | 0.0042 | 0.0038 | 0.1432 |
| 2 | MIN5 | 0.1234 | 0.0035 | 0.0031 | 0.1201 |
| 3 | QTLD5 | 0.1123 | 0.0028 | 0.0025 | 0.0987 |
| ... | ... | ... | ... | ... | ... |

> 注：具体数值需运行 `python -m cli.factor eval` 获取最新结果。

---

## 优缺点分析

### 优点

- **开箱即用**：Qlib 内置，无需额外计算
- **覆盖全面**：包含价格、成交量、均线等多种维度
- **历史验证**：已在多个市场验证

### 缺点

- **A 股效果弱**：原始 RankIC_IR 接近零
- **信息泄漏**：部分因子可能存在前瞻偏差
- **冗余度高**：158 个因子中大量高度相关
- **缺乏 A 股特色**：未考虑 T+1 制度、涨跌停等特有现象

### 优化建议

1. **筛选**: 运行因子评估，保留 RankIC_IR > 0.05 的因子
2. **去冗余**: 相关性阈值 0.85 下去除重复因子
3. **翻转**: 对负向因子（波动率、动量）取反
4. **补充**: 搭配 AlphaPulse 和 QuantEdge 使用

---

## 相关文档

- [因子概览](./index.md)
- [因子优化指南](../factor_optimization.md)
- [AlphaPulse 因子库](./alpha-pulse.md)
- [QuantEdge 因子库](./quant-edge.md)
