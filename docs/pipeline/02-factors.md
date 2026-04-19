# 因子生成 (Factors)

## 三种因子配置

| 因子类型 | 因子数 | 说明 |
|----------|--------|------|
| `custom` | 114 | AlphaPulse(78) + QuantEdge(36)（**默认，最佳**） |
| `alpha158` | 158 | Qlib 标准因子 |
| `custom_combo` | 272 | Alpha158 + 自定义组合 |

---

## AlphaPulse 因子库

位于 `trading_system/factors/alpha_pulse.py`，包含 78 个 A 股特色因子：

| 类别 | 因子数 | 示例 |
|------|--------|------|
| 隔夜收益 | 6 | ON_RET, ON_VOL |
| 日内收益 | 6 | ID_RET_30, ID_RET_60 |
| 波动脉冲 | 8 | AMPLITUDE, VOL_SPIKE |
| 量价背离 | 10 | PPCORR, VOL_PRICE_DIV |
| 资金流向 | 12 | MF_RATIO, MF_DIRECTION |
| 均线偏离 | 8 | MADIST, PRICE_POS |
| 换手率 | 10 | TURN, TURN_MA, TURN_Z |
| 动量 | 10 | MOM5, MOM10, MOM20 |

### 计算方法

```python
from trading_system.factors.alpha_pulse import AlphaPulseGenerator

gen = AlphaPulseGenerator(data, use_turnover=False)
factors = gen.compute_all(flip_negative=True, include_rsrs=False)
```

---

## QuantEdge 因子库

位于 `trading_system/factors/quant_edge.py`，包含 36 个量化边缘因子：

| 类别 | 因子数 | 示例 |
|------|--------|------|
| 超买超卖 | 8 | RSI, KDJ, MACD |
| 布林带 | 6 | BOLL_UPPER, BOLL_LOWER |
| 通道突破 | 8 | DONCHIAN, KC_UPPER |
| 乖离率 | 8 | BIAS5, BIAS10, BIAS20 |
| 随机指标 | 6 | STOCH_K, STOCH_D |

### 计算方法

```python
from trading_system.factors.quant_edge import QuantEdgeGenerator

gen = QuantEdgeGenerator(data)
factors = gen.compute_all()
```

---

## Alpha158 因子库

Qlib 内置的 158 个截面技术因子：

```python
from trading_system.qlib_setup import init_qlib, create_alpha158_dataset

init_qlib()
dataset = create_alpha158_dataset(task)
df = dataset.prepare("train", col_set=["feature"])
```

> ⚠️ Alpha158 与当前回测系统存在兼容性问题，建议使用 `custom` 或 `custom_combo` 配置。

---

## 因子命名规范

格式：**PREFIX[_SUFFIX[_WINDOW]]**

| 因子名 | 含义 | 说明 |
|--------|------|------|
| MOM5 | Momentum 5日 | 5日动量 |
| VOLAT20 | Volatility 20日 | 20日波动率 |
| TURN_Z_20 | Turnover Z-score | 换手率标准化 |
| ON_RET | Overnight Return | 隔夜收益率 |
| RSI14 | RSI 14日 | 相对强弱指数 |

---

## 相关文档

- [概览](./overview.md) — Pipeline 完整流程
- [03-因子评估](./03-factor-evaluation.md) — 评估指标
- [因子列表](../factors/factor-list.md) — 完整因子清单
