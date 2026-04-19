# 模型

## 当前实现

当前仅支持 **LGBM 回归**模型，训练和预测集成在 `run_backtest.py` 中。

---

## LGBM 参数

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `n_estimators` | 200 | 树的数量 |
| `learning_rate` | 0.05 | 学习率 |
| `max_depth` | 8 | 最大深度 |
| `num_leaves` | 31 | 叶子节点数 |
| `min_child_samples` | 20 | 最小样本数 |
| `subsample` | 0.8 | 行采样比例 |
| `colsample_bytree` | 0.8 | 列采样比例 |
| `random_state` | 42 | 随机种子 |

---

## 相关文档

- [06-模型训练](../pipeline/06-training.md) — 训练流程
