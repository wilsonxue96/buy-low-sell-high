# 快速开始 v4.1

## 5分钟上手

### 1. 激活环境

```bash
conda activate trading
```

### 2. 检查环境

```bash
python -m cli.env
```

### 3. 下载数据（首次运行）

```bash
python -m cli.data full --pool csi300
```

### 4. 评估因子（可选）

```bash
python evaluate_factors.py
```

### 5. 训练模型

```bash
python -m cli.train cross-sectional
```

### 6. 查看选股信号

```bash
python -m cli.predict rank --top 20
```

---

## 每日工作流程

```bash
# 增量更新数据
python -m cli.data update

# 重新训练
python -m cli.train cross-sectional

# 查看信号
python -m cli.predict rank
```

---

## 常用选项

### GPU加速

```bash
python -m cli.train cross-sectional --gpu
```

### 指定模型

```bash
python -m cli.train cross-sectional --models LGBM XGB CatBoost
```

### 1日标签（不推荐，A股T+1限制）

```bash
python -m cli.train cross-sectional --label-days 1
```

---

## 更多信息

- 完整CLI命令：见 [docs/cli.md](./docs/cli.md)
- 环境配置：见 [docs/getting-started/environment.md](./docs/getting-started/environment.md)
- 因子优化：见 [docs/factor_optimization.md](./docs/factor_optimization.md)