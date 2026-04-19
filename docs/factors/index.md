# 因子库概览

## 因子体系

| 因子库 | 位置 | 因子数 | 主要类别 |
|--------|------|--------|----------|
| **AlphaPulse** | `trading_system/factors/alpha_pulse.py` | 78 | 动量、波动率、量价、换手率、A 股特色 |
| **QuantEdge** | `trading_system/factors/quant_edge.py` | 36 | 残差因子、非流动性、特异风险、行为因子 |
| **Alpha158** | Qlib 内置 | 158 | K 线形态、价格比率、成交量、分位数 |

> **推荐**: `custom` 配置（AlphaPulse + QuantEdge），已在 2024 年测试集上验证有效。

---

## 命名规范

格式：**PREFIX[_SUFFIX[_WINDOW]]**

### 常见前缀

| 前缀 | 含义 | 示例 |
|------|------|------|
| MOM | 动量 | MOM5, MOM20 |
| VOLAT | 历史波动率 | VOLAT20 |
| TURN | 换手率 | TURN, TURN_MA20 |
| ON_RET | 隔夜收益率 | ON_RET |
| ID_RET | 日内收益率 | ID_RET_30 |
| RSRS | 阻力支撑 | RSRSN |
| BETA | 市场 Beta | BETA_60 |
| RSI | 相对强弱指数 | RSI14 |
| KDJ | KDJ 指标 | KDJ_K, KDJ_D |

---

## 使用方法

### 在回测中使用

通过 `run_backtest.py` 的 `--factor` 参数指定：

```bash
python run_backtest.py --factor custom        # AlphaPulse + QuantEdge (114)
python run_backtest.py --factor alpha158      # Alpha158 (158)
python run_backtest.py --factor custom_combo  # 全部 (272)
```

### 直接计算

```python
from trading_system.factors.alpha_pulse import AlphaPulseGenerator
from trading_system.factors.quant_edge import QuantEdgeGenerator

# AlphaPulse
alpha_pulse = AlphaPulseGenerator(data)
factors = alpha_pulse.compute_all(flip_negative=True)

# QuantEdge
quant_edge = QuantEdgeGenerator(data)
factors = quant_edge.compute_all()
```

---

## 文档索引

- [AlphaPulse](./alpha-pulse.md) — 自定义 A 股特色因子
- [QuantEdge](./quant-edge.md) — 量化边缘因子
- [Alpha158](./alpha158.md) — Qlib 内置 158 因子
- [RSRS](./rsrs.md) — 阻力支撑评级
- [完整因子清单](./factor-list.md) — 全部因子索引
