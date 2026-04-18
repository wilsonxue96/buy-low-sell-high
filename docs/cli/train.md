# train - 模型训练

截面选股模型训练和对比工具，支持多种机器学习模型。

## 命令

### 截面选股训练

使用 CSI300 数据集训练模型：

```bash
python -m cli.train cross-sectional --dataset alpha158
python -m cli.train cross-sectional --gpu
python -m cli.train cross-sectional --label 5
```

### 模型对比

对比所有可用模型：

```bash
python -m cli.train compare
python -m cli.train compare --gpu --report
```

## 参数

### cross-sectional 子命令

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--gpu` | 启用 GPU 加速 | False |
| `--label` 或 `--label-days` | 预测 N 天后收益 | 1 |
| `--eval` | 评估指标 | rank_ic_ir |
| `--output` | 模型输出路径 | ./model.pkl |
| `--report` | 生成 CSV/Markdown 报告 | False |
| `--report-dir` | 报告输出目录 | ./reports |

### compare 子命令

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--gpu` | 启用 GPU 加速 | False |
| `--label` 或 `--label-days` | 预测 N 天后收益 | 1 |
| `--eval` | 评估指标 | rank_ic_ir |
| `--output` | 模型输出路径 | ./model.pkl |
| `--report` | 生成 CSV/Markdown 报告 | False |
| `--report-dir` | 报告输出目录 | ./reports |

## 评估指标选项

| 值 | 说明 |
|------|------|
| `ic` | 信息系数均值 |
| `ic_ir` | IC 夏普比率 |
| `rank_ic` | 排名 IC 均值 |
| `rank_ic_ir` | 排名 IC 夏普比率（默认） |
| `mse` | 均方误差 |

## 模型池

### 树模型

| 模型 | 说明 |
|------|------|
| LGBM | LightGBM，lr=0.05, depth=8, leaves=210 |
| XGB | XGBoost，lr=0.05, depth=8 |
| CatBoost | CatBoost，lr=0.05, depth=8, iters=200 |
| HistGB | HistGradientBoosting，lr=0.05, depth=8 |
| DoubleEnsemble | 双 ensemble，models=3, epochs=100 |

### 线性模型

| 模型 | 说明 |
|------|------|
| Linear | OLS 线性回归 |

### 深度学习模型

| 模型 | 说明 |
|------|------|
| MLP | 多层感知机，layers=(256,128), epochs=200 |
| ALSTM | Attention LSTM，hidden=64, layers=2 |
| LSTM | 长短期记忆网络，hidden=64, layers=2 |
| GRU | 门控循环单元，hidden=64, layers=2 |
| TCN | 时序卷积网络 |
| Transformer | Transformer |
| Localformer | Local Transformer |
| GATs | 图注意力网络 |
| AdaRNN | 自适应 RNN |
| ADD | Attention-based Deep DL |
| SFM | Fourier Transformation |
| TabNet | TabNet 可解释网络 |
| IGMTF | Interacting GMC |

### 集成模型

| 模型 | 说明 |
|------|------|
| Ensemble | Softmax 加权集成 |

## 输出示例

### cross-sectional

```
============================================================
        Cross-Sectional Training
============================================================

  Label: 1-day return
  GPU: False
  Eval metric: rank_ic_ir

  Training LGBM model...
  Training time: 45.2s

  Model saved: ./model.pkl
  Best model: LGBM
  Score: 0.4567
  RankIC: 0.0823
```

### compare

```
============================================================
        Model Comparison
============================================================

  Training all models...
  Training [1/18] LGBM... OK (45.2s)
  Training [2/18] XGB... OK (52.1s)
  Training [3/18] CatBoost... OK (61.3s)
  ...

  ============================================================
  All Models
  ============================================================
  --------------------------------------------------
  Model           Type     Score    RankIC   RankIC_IR  Time
  LGBM*           Tree     0.4567   0.0823   0.8234     45.2s
  XGB              Tree     0.4321   0.0789   0.7891     52.1s
  CatBoost         Tree     0.4156   0.0756   0.7456     61.3s
  HistGB           Tree     0.3987   0.0723   0.7012     38.9s
  DoubleEnsemble   Tree     0.3765   0.0689   0.6789     89.2s
  MLP              DL      0.3456   0.0634   0.6234     123.4s
  ...
  --------------------------------------------------
  Report saved: reports/model_scores_20260418_150000.csv
  Report saved: reports/model_scores_20260418_150000.md
```

### 报告输出

CSV 文件格式：

```csv
model,type,params,score,ic,ic_ir,rank_ic,rank_ic_ir,time_s,status
LGBM,Tree,lr=0.05 depth=8 leaves=210,0.4567,0.0765,0.7891,0.0823,0.8234,45.2,OK
XGB,Tree,lr=0.05 depth=8 hist,0.4321,0.0734,0.7567,0.0789,0.7891,52.1,OK
...
```

Markdown 文件包含按 score 降序排列的表格，最佳模型用 `*` 标记。

## 常见问题

**GPU 不可用**

深度学习模型需要 CUDA 环境：

```bash
python -m cli.train compare --gpu  # 如无 GPU 自动回退到 CPU
```

**训练时间过长**

- 使用树模型替代深度学习模型
- 减少 `--label` 天数
- 使用 `--report` 生成报告后查看各模型耗时

**模型选择**

如只需单个模型，使用 cross-sectional；如需对比所有模型并选择最优，使用 compare。
