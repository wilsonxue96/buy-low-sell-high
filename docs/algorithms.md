# 算法说明 (v4.0)

## 1. 特征工程 — Alpha158

Alpha158 是 Qlib 内置的 158 个技术因子，分为以下几类：

### 1.1 K 线形态因子 (9 个)

| 因子 | 公式 | 含义 |
|------|------|------|
| KMID | (close - open) / close | 实体长度比率 |
| KLEN | (high - low) / close | 振幅比率 |
| KMID2 | (close - open) / (high - low + eps) | 实体/振幅 |
| KUP | (high - max(open, close)) / close | 上影线比率 |
| KUP2 | (high - max(open, close)) / (high - low + eps) | 上影线/振幅 |
| KLOW | (min(open, close) - low) / close | 下影线比率 |
| KLOW2 | (min(open, close) - low) / (high - low + eps) | 下影线/振幅 |
| KSFT | (2*close - high - low) / close | 收盘价位置 |
| KSFT2 | (2*close - high - low) / (high - low + eps) | 收盘价/振幅 |

### 1.2 价格比率因子 (60+ 个)

- **ROC (Rate of Change)**: ROC5, ROC10, ROC20, ROC30, ROC60 — N 日收益率
- **MA (Moving Average)**: MA5, MA10, MA20, MA60 — 收盘价与 N 日均线的比率
- **STD (Standard Deviation)**: STD5, STD10, STD20 — N 日波动率

### 1.3 成交量因子 (30+ 个)

- VOLUME 比率、AMOUNT 比率
- 量价相关性 CORR
- 涨跌天数 CNT

### 1.4 特征处理

```python
learn_processors = [
    {"class": "DropnaLabel"},  # 去除 label 为 NaN 的样本
]
```

## 2. 标签设计 (Label)

### 默认标签 (Alpha158)

Qlib Alpha158 默认的 label 为次日收益。

### 自定义标签

```python
from trading_system.config import cross_sectional_config

# 5 日收益标签
task = cross_sectional_config(label_days=5)
# Label: Ref($close, -5) / Ref($close, -1) - 1

# 10 日收益标签
task = cross_sectional_config(label_days=10)
# Label: Ref($close, -10) / Ref($close, -1) - 1
```

## 3. 模型池

### GBDT 系列（Alpha158 数据集）

#### LightGBM
- **原理**：基于直方图的梯度提升树，leaf-wise 生长策略
- **优势**：训练速度快，内存占用低
- **参数**：lr=0.05, depth=8, leaves=210
- **实测 IC**: 0.0045（噪声级别）

#### XGBoost
- **原理**：精确贪心算法的梯度提升树
- **优势**：正则化防止过拟合，二阶泰勒展开
- **参数**：lr=0.05, depth=8, tree_method=hist
- **实测 IC**: 0.0126

#### CatBoost
- **原理**：有序 boosting + 类别特征编码
- **优势**：自动处理类别特征，预测精度高
- **参数**：iterations=200, lr=0.05, depth=8
- **实测 IC**: 0.0051

#### HistGradientBoosting
- **原理**：sklearn 的直方图 GBDT 实现
- **优势**：无需额外依赖，支持缺失值
- **参数**：max_iter=200, lr=0.05, max_depth=8
- **实测 IC**: 0.0192（最佳 Tree 模型）

### 深度学习模型（Alpha158 数据集）

#### TabNet
- **原理**：深度表格模型，注意力特征选择
- **参数**：vbs=128, epochs=100
- **实测 IC**: -0.0038

#### MLP / DoubleEnsemble / Linear
- **状态**：训练失败（NaN 发散 / 空数据 / qlib bug）

### 时序深度学习模型（Alpha360 数据集）

#### ALSTM（最佳模型）
- **原理**：带有注意力机制的 LSTM，自动聚焦重要时间步
- **参数**：hidden=64, layers=2, epochs=200
- **实测 IC**: **0.0309**（IC IR=0.2181）— 唯一跨入可用门槛的模型
- **训练时间**：1700.8s

#### GRU
- **原理**：门控循环单元，参数少于 LSTM
- **参数**：hidden=64, layers=2, epochs=200
- **实测 IC**: 0.0145
- **训练时间**：925.9s

#### LSTM
- **原理**：标准长短期记忆网络
- **参数**：hidden=64, layers=2, epochs=200
- **实测 IC**: -0.0046
- **训练时间**：1552.0s

#### 不可用模型
TCN, Transformer, Localformer, GATs, AdaRNN, ADD, SFM, IGMTF — 均因 qlib 库级兼容性问题在 `model.fit()` 阶段立即崩溃（<3s），与数据无关，需 qlib 库级修复。

## 4. 评估指标

### 4.1 IC (Information Coefficient)

```python
IC = Pearson(pred, label)
```

预测值与实际收益率的 Pearson 相关系数。

- **IC > 0**：预测方向正确
- **IC < 0**：预测方向反了
- **IC = 0**：完全随机

### 4.2 Rank IC

```python
Rank IC = Spearman(pred, label)
```

预测排名与实际排名的 Spearman 秩相关系数，对异常值不敏感。

### 4.3 IC IR (IC Information Ratio)

```python
IC IR = mean(daily_IC) / std(daily_IC)
```

IC 的信息比率 = 日均 IC / IC 标准差。衡量 IC 的稳定性，越高越可靠。
- **IC IR > 0.5**：较好
- **IC IR > 1.0**：优秀

> **行业参考标准**: IC > 0.10 优秀，IC 0.03-0.10 可用，IC < 0.02 噪声。当前最佳模型 ALSTM 的 IC=0.0309，刚达到可用门槛的 30.9%。

### 4.4 Rank IC IR (Rank IC Information Ratio)

```python
Rank IC IR = mean(daily_Rank IC) / std(daily_Rank IC)
```

Rank IC 的信息比率。**模型选择的默认评估指标**，综合考虑预测能力和稳定性，对异常值不敏感。

### 4.5 MSE

```python
MSE = -mean((pred - label)^2)  # 返回负 MSE，越大越好
```

均方误差取负。用于回归精度衡量。

### 4.6 模型排序与选择

训练时同时计算全部 5 个指标，用户通过 `--eval` 参数选择使用哪个指标排序并挑选最佳模型：

```bash
--eval ic            # 按 IC 排序（默认均值）
--eval ic_ir         # 按 IC IR 排序（稳定性调整后）
--eval rank_ic       # 按 Rank IC 排序
--eval rank_ic_ir    # 按 Rank IC IR 排序（默认推荐）
--eval mse           # 按 MSE 排序
```

无论选择哪个指标作为主评估标准，训练输出表格始终同时显示 **IC、IC IR、Rank IC、RankIC IR** 四项指标，方便全面对比。

## 5. 因子评估

Alpha158 包含 158 个技术因子，但并非所有因子都具有预测能力。`trading_system/factor_eval.py` 提供了完整的因子质量评估模块：

### 评估指标

| 指标 | 说明 |
|------|------|
| **IC (Pearson)** | 每日截面 Pearson 相关系数，衡量因子值与未来收益的线性相关 |
| **RankIC (Spearman)** | 每日截面 Spearman 秩相关，对异常值稳健 |
| **IC IR** | 日均 IC / 标准差，衡量 IC 稳定性 |
| **IC t-stat / p-value** | 对 IC 均值的显著性 t 检验 |
| **IC Win Rate** | IC > 0 的交易日比例 |
| **LS Sharpe** | 多空组合 (top vs bottom decile) 的 Sharpe 比率 |
| **valid_ratio** | 因子非 NaN 样本占比 |

### 使用方式

```bash
# 评估所有因子
python evaluate_factors.py

# 自定义参数
python evaluate_factors.py --market csi300 --label-days 5 --train-end 2024-12-31
```

### 2026-04 评估摘要 (CSI300, 1日收益)

| 统计 | 值 |
|------|-----|
| 总因子数 | 158 |
| 正 IC 因子 | 71 (44.9%) |
| 5% 显著 | 80 (50.6%) |
| High RankIC_IR (>=0.3) | 0 |
| Medium RankIC_IR (0.1-0.3) | 6 |

**Top 5 因子 (RankIC_IR)**: LOW0 (0.15), MIN5 (0.12), QTLD5 (0.11), QTLD10 (0.11), MIN10 (0.10)

> **结论**: Alpha158 因子的整体预测能力极低，平均 RankIC 仅约 0.002，最高 RankIC_IR 为 0.15。这印证了 A 股市场的弱有效性和因子衰减特征。模型层面的信号（如 ALSTM IC=0.031）主要来自因子组合而非单一因子。

## 6. 集成学习

当多个模型训练完成后，系统自动构建集成模型：

1. **筛选**：只保留 IC > 0 的模型
2. **加权**：使用 softmax 加权 `w_i = exp(IC_i * 100) / sum(exp(IC_j * 100))`
3. **预测**：`ensemble_pred = sum(w_i * model_i_pred)`
4. **选择**：如果集成 score > 最佳单模型 score，则使用集成模型

## 6. 时间划分

| 集合 | 时间范围 | 用途 |
|------|---------|------|
| Train | 2016-01-04 ~ 2022-12-30 | 训练模型 (~280 只股票 × 2400+ 行) |
| Valid | 2023-01-03 ~ 2024-12-31 | 选择最佳模型 |
| Test  | 2025-01-02 ~ 2026-12-31 | 生成预测信号 |

数据从 2016 年开始，覆盖约 10 年的 A 股交易数据（截至 2026-03-26）。注意：训练结束于 2022-12-30，中间有约 3 年数据间隙用于验证/测试。
