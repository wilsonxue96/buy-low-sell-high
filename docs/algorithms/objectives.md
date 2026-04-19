# 优化目标

当前仅支持 **回归（Regression）** 目标，使用 MSE 作为损失函数。

---

## 配置

```python
model = LGBMRegressor(
    objective="regression",
    n_estimators=200,
    learning_rate=0.05,
)
```

---

## 相关文档

- [06-模型训练](../pipeline/06-training.md) — 训练配置
