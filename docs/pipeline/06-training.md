# 模型训练

## 当前实现

当前仅支持 **LGBM 回归**模型，集成在 `run_backtest.py` 中，无需单独训练。

---

## LGBM 配置

```python
default_params = {
    "n_estimators": 200,
    "learning_rate": 0.05,
    "max_depth": 8,
    "num_leaves": 31,
    "min_child_samples": 20,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "random_state": 42,
    "n_jobs": -1,
    "verbose": -1,
}
```

---

## 训练流程

```python
# 1. 加载数据
df = load_market_data()
data = prepare_data_for_factors(df)

# 2. 加载因子
factors = load_factors(factor_type, data)

# 3. 切分数据集
train_mask = aligned_factors.index.get_level_values('date') <= "2023-12-31"
valid_mask = (aligned_factors.index.get_level_values('date') > "2023-01-01") & \
             (aligned_factors.index.get_level_values('date') <= "2023-12-31")

# 4. 训练模型
model = train_lgbm(X_train, y_train, X_valid, y_valid)
```

---

## 评估指标

| 指标 | 说明 |
|------|------|
| IC | 信息系数（Pearson 相关系数） |
| RankIC | 排名 IC（Spearman 相关系数） |
| RMSE | 均方根误差 |

---

## CLI 命令

通过 `run_backtest.py` 一并完成训练和回测：

```bash
# 默认训练
python run_backtest.py

# 自定义参数
python run_backtest.py --model lgbm --train-start 2020-01-01
```

> 模型保存在 `experiment_store/run_*/model.pkl`
