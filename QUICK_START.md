# 快速开始 (v4.0)

## 5 分钟上手

### 1. 检查环境

```bash
python -m cli.env
```

### 2. 下载数据

```bash
python -m cli.data full
```

### 3. 训练模型

```bash
python -m cli.train cross-sectional
```

### 4. 查看选股信号

```bash
python -m cli.predict rank --top 20
```

## 日常流程

```bash
python -m cli.data update
python -m cli.train cross-sectional
python -m cli.predict rank
```

## 因子优化

### 评估所有 Alpha158 因子

```bash
python evaluate_factors.py
```

### 运行因子优化流水线（筛选 + 翻转变换 + 去冗余）

```bash
python evaluate_factors_v2.py --all
```

### 运行 A/B/C 因子实验

```bash
python run_factor_experiments.py
```

详见 `docs/factor_optimization.md`。

## 高级用法

### 使用 N 日收益标签（更高信噪比）

```python
from trading_system.config import cross_sectional_config
from trading_system.pipeline import train

task = cross_sectional_config(label_days=5)
artifact = train(task)
```

### GPU 加速

```bash
python -m cli.train cross-sectional --gpu
```

## 完整命令参考

详见 `docs/cli.md`。
