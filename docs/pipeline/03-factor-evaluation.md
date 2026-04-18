# 因子评估 (Factor Evaluation)

## 文档目的

描述因子评估的指标体系、CLI 命令和评估流程，帮助识别有效因子。

---

## 评估指标体系

```mermaid
flowchart TB
    subgraph METRICS["评估指标"]
        IC[IC<br/>Pearson相关系数]
        RankIC[RankIC<br/>Spearman秩相关]
        IC_IR[IC_IR<br/>IC稳定性比率]
        RankIC_IR[RankIC_IR<br/>RankIC稳定性比率]
        LS[LS_Sharpe<br/>多空收益夏普]
        WR[WinRate<br/>胜率]
    end

    subgraph INTERPRET["解读"]
        G[Good<br/>IR > 0.5]
        M[Medium<br/>0.3 < IR < 0.5]
        B[Bad<br/>IR < 0.3]
    end

    IC --> RankIC_IR
    RankIC --> RankIC_IR
    IC_IR --> INTERPRET
    RankIC_IR --> INTERPRET
```

---

## 指标详解

### 1. IC (Information Coefficient)

```
IC = Pearson(pred, label)
```

| 指标 | 说明 | 参考阈值 |
|------|------|---------|
| 公式 | 预测值与未来收益的皮尔逊相关系数 | - |
| 含义 | 衡量因子线性预测能力 | - |
| 优秀 | > 0.10 | 顶级因子 |
| 良好 | 0.05 ~ 0.10 | 可用因子 |
| 一般 | 0.03 ~ 0.05 | 待优化 |
| 无效 | < 0.03 | 建议剔除 |

### 2. RankIC (Rank Information Coefficient)

```
RankIC = Spearman(pred, label)
```

| 指标 | 说明 | 参考阈值 |
|------|------|---------|
| 公式 | 预测值与未来收益的斯皮尔曼秩相关 | - |
| 含义 | 衡量因子单调预测能力，对异常值稳健 | - |
| 优秀 | > 0.10 | 顶级因子 |
| 良好 | 0.05 ~ 0.10 | 可用因子 |
| 一般 | 0.03 ~ 0.05 | 待优化 |
| 无效 | < 0.03 | 建议剔除 |

### 3. IC_IR (IC Information Ratio)

```
IC_IR = mean(IC) / std(IC)
```

| 指标 | 说明 | 参考阈值 |
|------|------|---------|
| 公式 | IC 均值除以标准差 | - |
| 含义 | IC 的稳定性，比 IC 更重要 | - |
| 优秀 | > 0.5 | 稳定有效 |
| 良好 | 0.3 ~ 0.5 | 较稳定 |
| 一般 | 0.1 ~ 0.3 | 稳定性差 |
| 无效 | < 0.1 | 建议剔除 |

### 4. RankIC_IR (RankIC Information Ratio)

```
RankIC_IR = mean(RankIC) / std(RankIC)
```

| 指标 | 说明 | 参考阈值 |
|------|------|---------|
| 公式 | RankIC 均值除以标准差 | **默认评估标准** |
| 含义 | 秩相关稳定性，最重要的指标 | - |
| 优秀 | > 0.5 | 稳定有效 |
| 良好 | 0.3 ~ 0.5 | 较稳定 |
| 一般 | 0.1 ~ 0.3 | 稳定性差 |
| 无效 | < 0.1 | 建议剔除 |

### 5. LS_Sharpe (Long-Short Sharpe)

```
LS_Sharpe = Sharpe(top_decile - bottom_decile)
```

| 指标 | 说明 | 参考阈值 |
|------|------|---------|
| 公式 | 多空组合收益的夏普比率 | - |
| 含义 | 多空策略的收益风险比 | - |
| 优秀 | > 1.0 | 极佳 |
| 良好 | 0.5 ~ 1.0 | 可用 |
| 一般 | 0.2 ~ 0.5 | 待优化 |
| 无效 | < 0.2 | 建议剔除 |

### 6. WinRate (胜率)

```
WinRate = count(IC > 0) / count(total IC)
```

| 指标 | 说明 | 参考阈值 |
|------|------|---------|
| 公式 | IC 为正的天数占比 | - |
| 含义 | 因子方向一致性 | - |
| 优秀 | > 60% | 方向稳定 |
| 良好 | 55% ~ 60% | 可接受 |
| 一般 | 50% ~ 55% | 不稳定 |
| 无效 | < 50% | 方向错误 |

---

## 评估指标对比

| 指标 | 公式 | 对异常值 | 稳定性 | 预测能力 |
|------|------|----------|--------|----------|
| IC | Pearson | 敏感 | 中 | 线性 |
| RankIC | Spearman | 稳健 | 中 | 单调 |
| IC_IR | mean/std | 敏感 | 高 | 线性 |
| **RankIC_IR** | mean/std | 稳健 | **高** | **单调** |
| LS_Sharpe | 收益/风险 | 敏感 | 高 | 综合 |
| WinRate | count | 稳健 | 中 | 方向 |

> **推荐**: 以 **RankIC_IR** 为主要评估标准，辅以 RankIC_mean 和 WinRate。

---

## CLI 命令

### 评估所有因子

```bash
# 默认参数 (CSI300, 1日收益, 2016-2024)
python -m cli.factor eval

# 指定股票池
python -m cli.factor eval --market csi300

# 多日收益标签 (信噪比更高)
python -m cli.factor eval --label-days 5

# 自定义时间范围
python -m cli.factor eval --train-start 2016-06-01 --train-end 2024-12-31
```

### 组合参数

```bash
# CSI300 + 5日收益 + 自定义时间
python -m cli.factor eval --market csi300 --label-days 5 --train-end 2024-12-31

# 输出详细日志
python -m cli.factor eval --verbose
```

---

## 命令行参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--market` | 股票池 | csi300 |
| `--label-days` | 收益标签天数 | 1 |
| `--train-start` | 训练开始日期 | 2016-01-04 |
| `--train-end` | 训练结束日期 | 2024-12-31 |
| `--factor-set` | 因子集 | alpha158 |
| `--verbose` | 输出详细日志 | False |

---

## 评估流程

```mermaid
flowchart TB
    A[加载 Qlib 数据] --> B[计算因子值]
    B --> C[计算未来收益标签]
    C --> D[按日计算 IC/RankIC]
    D --> E[汇总统计指标]
    E --> F[排序输出结果]
    F --> G[保存到 factor_store]
    G --> H[生成 CSV 报告]
```

### 流程详解

1. **数据加载**: 从 Qlib 加载指定股票池的因子和价格数据
2. **标签计算**: 计算未来 N 日收益率作为 label
3. **日度 IC**: 按每个交易日计算 IC 和 RankIC
4. **汇总统计**: 计算 mean, std, IR 等指标
5. **结果排序**: 按 RankIC_IR 降序排列
6. **保存输出**: 保存到 factor_store 和 reports

---

## 输出示例

```
============================================================
Factor Evaluation  market=csi300  label_days=1
============================================================
  >> Loading Alpha158 dataset
     Factors: 158
     Samples: 1234567
     Trading days: 1845
  >> Computing IC/RankIC/LS metrics
  >> Top 10 factors by RankIC_IR
  ---+-+-------+--------+--------+---------+------------
  #  |  Factor              |  RankIC_IR   |  RankIC_mean  |  IC_mean  |  LS_Sharpe
  ---+-+-------+--------+--------+---------+------------
  1  |  LOW0                |  0.1523      |  0.0042       |  0.0038   |  0.1432
  2  |  MIN5                |  0.1234      |  0.0035       |  0.0031   |  0.1201
  3  |  QTLD5               |  0.1123      |  0.0028       |  0.0025   |  0.1105
  ...
  >> Summary
     Positive IC: 71/158 (44.9%)
     RankIC_IR >= 0.1: 6
     Mean RankIC: 0.001933
     Saved to: E:\CODE\trading\factor_store\run_20260418_150000
     CSV report: E:\CODE\trading\reports\factor_eval_20260418_150000.csv
```

---

## 输出文件

| 文件 | 路径 | 说明 |
|------|------|------|
| metrics.csv | factor_store/ | 所有因子的 IC/RankIC/IR 指标 |
| metadata.json | factor_store/ | 运行参数（市场/时间范围/因子数） |
| selected.csv | factor_store/ | 筛选后的有效因子（可选） |
| dropped.csv | factor_store/ | 被淘汰的因子（可选） |
| factor_list.txt | factor_store/ | 纯文本因子列表 |

---

## 当前现状

根据最新评估结果：

| 指标 | Alpha158 平均 | 最高值 |
|------|---------------|--------|
| IC_mean | 0.0012 | 0.0085 |
| RankIC_mean | 0.0019 | 0.0065 |
| IC_IR | -0.008 | 0.18 |
| **RankIC_IR** | **-0.014** | **0.15** |

> **分析**: A 股市场弱有效性导致因子衰减显著，IC 整体偏低。需要系统性筛选和优化。

---

## 注意事项

### 1. 评估时间

完整评估 158 个因子约需：
- CPU: 5-10 分钟
- GPU: 2-3 分钟

### 2. 数据质量

确保数据质量良好后再评估：
```bash
# 检查数据完整性
python -m cli.data check --pool csi300
```

### 3. 阈值选择

| 场景 | RankIC_IR 阈值 |
|------|---------------|
| 保守 | 0.5 |
| 平衡 | 0.3 |
| 激进 | 0.1 |

### 4. 多标签评估

建议同时评估多个标签：
```bash
python -m cli.factor eval --label-days 1
python -m cli.factor eval --label-days 5
python -m cli.factor eval --label-days 10
```

---

## 相关文档

- [概览](./overview.md) - Pipeline 完整流程
- [04-因子选择](./04-factor-selection.md) - 筛选规则
- [05-去重与预处理](./05-dedup.md) - 去重算法
- [因子优化指南](../factor_optimization.md) - 完整因子评估流程
