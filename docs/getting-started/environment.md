# 环境配置

## Conda 环境

**环境名**：`trading`

**Python版本**：>= 3.9

### 创建环境

```bash
conda create -n trading python=3.9
conda activate trading
```

### 依赖包

```bash
# Core
pip install qlib pandas numpy

# Data
pip install akshare

# Models
pip install lightgbm xgboost catboost

# Deep Learning
pip install torch torchvision torchaudio

# Evaluation
pip install scikit-learn

# Utilities
pip install pyyaml tqdm
```

---

## 数据存储

Qlib数据存储路径：`C:\Users\Wilson\.qlib\qlib_data\cn_data`

首次运行自动下载并转换为Qlib二进制格式。

---

## Windows特定配置

### GPU线程配置

如使用GPU训练，设置环境变量：

```bash
set OMP_NUM_THREADS=4
set MKL_NUM_THREADS=4
```

或在代码中：

```python
import os
os.environ["OMP_NUM_THREADS"] = "4"
os.environ["MKL_NUM_THREADS"] = "4"
```

### CUDA配置

确保安装了对应版本的CUDA和cuDNN：

```bash
pip install torch --index-url https://download.pytorch.org/whl/cu121
```

---

## 验证环境

```bash
conda activate trading
python -m cli.env
```

预期输出包含所有依赖包的版本信息。

---

## 常见问题

详见 [faq.md](./faq.md)

---

## 更多信息

- 快速开始：[QUICK_START.md](../QUICK_START.md)
- 文档索引：[../index.md](../index.md)