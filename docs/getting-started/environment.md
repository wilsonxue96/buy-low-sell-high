# 环境配置

## Conda 环境

**环境名**：`trading`

```bash
conda create -n trading python=3.9
conda activate trading
```

## 核心依赖

```bash
# Core
pip install qlib pandas numpy

# Models
pip install lightgbm scipy

# Data
pip install akshare
```

## 数据存储

Qlib 数据路径：`C:\Users\Wilson\.qlib\qlib_data\cn_data`

首次运行 `run_backtest.py` 时自动初始化。

## 验证环境

```bash
conda activate trading
python -m cli.env
```

## 常见问题

详见 [faq.md](./faq.md)
