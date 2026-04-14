# A 股量化信号平台 (v4.1)

统一框架版 — AutoML 截面选股，Qlib Alpha158 特征工程 + 4 模型池寻优。

## 快速开始

```bash
# 1. 检查环境
python -m cli.env

# 2. 下载数据（首次，从 2016 年至今）
python -m cli.data full --pool csi300

# 3. 训练模型
python -m cli.train cross-sectional

# 4. 查看选股信号
python -m cli.predict rank --top 20
```

## 日常流程

```bash
# 增量更新数据
python -m cli.data update

# 重新训练模型
python -m cli.train cross-sectional

# 查看最新信号
python -m cli.predict rank
```

## 高级用法

### 5 日收益标签（更高信噪比，默认）

由于 A 股 T+1 制度，默认使用 5 日收益标签以获得更高信噪比。

```bash
# 默认即为 5 日标签
python -m cli.train cross-sectional

# 如需 1 日标签（不推荐，A 股 T+1 限制）
python -m cli.train cross-sectional --label-days 1
```

### A 股专用因子 (CustomFactors)

项目实现了针对 A 股市场特性的自定义因子，弥补 Alpha158 在 A 股的不足：

| 因子类别 | 说明 | 核心因子 |
|----------|------|----------|
| **隔夜收益因子** | T+1 制度下独特的隔夜/日内收益分解 | ON_RET, ID_RET, GOLDEN_REV |
| **动量因子** | 短期/中期动量及加速度 | MOM5, MOM20, MOM_ACC |
| **波动率因子** | 已实现波动率、下行波动率 | VOLAT20, DOWNVOL20 |
| **量价协同因子** | 价量关系、换手率 | PV_COOP, VOLZ20 |

因子通过 `CustomFactorGenerator` 计算，可与 Alpha158 特征联合使用。

```python
from trading_system.factors.custom_factors import CustomFactorGenerator

generator = CustomFactorGenerator(price_df)  # OHLCV DataFrame
custom_factors = generator.compute_all()
```

### GPU 加速训练

```bash
python -m cli.train cross-sectional --gpu
```

### 指定模型子集

```python
from trading_system.config import cross_sectional_config

task = cross_sectional_config(
    model_pool=["LGBM", "XGB", "CatBoost"],
    eval_metric="rank_ic",
)
```

### 因子评估

评估 Alpha158 全部 158 个因子的预测能力（IC / RankIC / IC IR / 多空收益等）。

```bash
# 默认参数（CSI300，5日收益标签 - 适配 A 股 T+1）
python evaluate_factors.py

# 自定义参数
python evaluate_factors.py --market csi300 --label-days 5 --train-end 2024-12-31

# 1 日标签（不推荐）
python evaluate_factors.py --label-days 1
```

报告输出在 `reports/factor_eval_*.csv` 和 `reports/factor_eval_*.md`。

## 数据范围

数据默认从 **2016** 年起，覆盖约 10 年以上的 A 股交易数据。

## 完整命令参考

详见 `docs/cli.md`。

## 架构说明

详见 `docs/architecture.md`。

## 算法说明

详见 `docs/algorithms.md`。

## 版本历史

| 版本 | 说明 |
|------|------|
| 1.x | 初始版本，分散脚本 |
| 2.x | 模块化重构，CLI 接口 |
| 3.x | 统一框架 + 10 模型池 + 自动集成 |
| 4.0 | 精简为纯截面模型训练：策略/回测模块全部移除，数据扩展至 2016 年 |
| **4.1** | **数据重建（含 amount/vwap），DL 模型修复，训练流程全链路打通** |
