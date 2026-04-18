# 因子选择 (Factor Selection)

## 文档目的

描述因子筛选的规则体系、CLI 命令和选择策略，帮助从大量候选因子中选出有效因子。

---

## 筛选规则体系

```mermaid
flowchart TB
    subgraph INPUT["输入"]
        A[全部因子<br/>158个]
    end

    subgraph RULES["筛选规则"]
        B[候选因子<br/>RankIC_IR > 0.3]
        C[边界因子<br/>0.1 < IR < 0.3]
        D[无效因子<br/>IR <= 0.1]
    end

    subgraph PROCESS["处理"]
        E[反向因子<br/>负向因子翻转]
        F[双重负向<br/>剔除]
        G[家族约束<br/>同族保留最优]
    end

    subgraph OUTPUT["输出"]
        H[有效因子集<br/>30-50个]
    end

    A --> B
    A --> C
    A --> D
    B --> H
    C --> E
    E --> F
    E --> G
    F --> H
    G --> H
```

---

## 选择规则详解

### 规则 1: 候选因子 (Candidate)

```
RankIC_IR >= 0.3 → 直接入选
```

| 条件 | 操作 | 说明 |
|------|------|------|
| RankIC_IR >= 0.3 | 直接入选 | 强有效因子 |
| RankIC_mean >= 0.005 | 辅助条件 | 高预测能力 |

### 规则 2: 边界因子 (Borderline)

```
0.1 <= RankIC_IR < 0.3 → 进入候选池
```

| 条件 | 操作 | 说明 |
|------|------|------|
| 0.1 <= IR < 0.3 | 待定 | 需进一步分析 |
| RankIC_mean > 0 | 保留 | 方向正确 |
| IC_WinRate > 55% | 加分 | 稳定性好 |

### 规则 3: 无效因子 (Drop)

```
RankIC_IR < 0.1 → 直接淘汰
```

| 条件 | 操作 | 说明 |
|------|------|------|
| RankIC_IR < 0.1 | 直接淘汰 | 稳定性差 |
| IC < 0 | 标记 | 方向错误 |
| 双重负向 | 剔除 | 剔除翻转后仍负的 |

### 规则 4: 反向因子 (Flip)

```
负向因子取反 → 可能变为有效因子
```

| 原因子 IR | 翻转后 IR | 操作 |
|-----------|-----------|------|
| -0.08 | +0.08 | 保留翻转版本 |
| -0.03 | +0.02 | 边界 |
| < -0.10 | < +0.05 | 剔除 |

---

## 选择策略

### 策略 1: 保守策略

```python
# 严格筛选
criteria = {
    "rankic_ir_min": 0.5,      # 高门槛
    "rankic_mean_min": 0.005,  # 高预测
    "win_rate_min": 60,        # 高胜率
}
```

| 策略 | 因子数 | 风险 | 收益 |
|------|--------|------|------|
| 保守 | 10-20 | 低 | 中 |
| 平衡 | 30-50 | 中 | 高 |
| 激进 | 50-80 | 高 | 中 |

### 策略 2: 平衡策略 (推荐)

```python
# 平衡筛选
criteria = {
    "rankic_ir_min": 0.3,      # 中等门槛
    "rankic_mean_min": 0.002,  # 中等预测
    "win_rate_min": 55,        # 中等胜率
}
```

### 策略 3: 激进策略

```python
# 宽松筛选
criteria = {
    "rankic_ir_min": 0.1,      # 低门槛
    "rankic_mean_min": 0.001,  # 低预测
    "win_rate_min": 50,        # 低胜率
}
```

---

## CLI 命令

### 筛选因子

```bash
# 使用默认阈值筛选
python -m cli.factor select

# 同时生成反向因子
python -m cli.factor select --flip

# 自定义阈值
python -m cli.factor select --ir-threshold 0.5 --win-rate 60

# 加载指定评估结果
python -m cli.factor select --run run_20260405_103022
```

### 组合参数

```bash
# 翻转 + 宽松阈值
python -m cli.factor select --flip --ir-threshold 0.2

# 保守筛选
python -m cli.factor select --mode conservative

# 输出详细日志
python -m cli.factor select --verbose
```

---

## 命令行参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--flip` | 生成反向因子 | False |
| `--ir-threshold` | RankIC_IR 阈值 | 0.3 |
| `--win-rate` | 最低胜率 | 55% |
| `--run` | 指定评估运行 ID | latest |
| `--mode` | 筛选模式 | balanced |
| `--verbose` | 详细日志 | False |

### 筛选模式

| 模式 | IR 阈值 | 胜率阈值 | 预期因子数 |
|------|---------|----------|------------|
| conservative | 0.5 | 60% | 10-20 |
| **balanced** | 0.3 | 55% | 30-50 |
| aggressive | 0.1 | 50% | 50-80 |

---

## 筛选流程

```mermaid
flowchart TB
    A[加载因子评估结果] --> B[应用 IR 阈值]
    B --> C{RankIC_IR >= 0.3?}
    C -->|是| D[直接入选]
    C -->|否| E{0.1 <= IR < 0.3?}
    E -->|是| F[进入候选池]
    E -->|否| G[直接淘汰]
    F --> H{IC_WinRate >= 55%?}
    H -->|是| I[保留]
    H -->|否| J[淘汰]
    D --> K[检查反向因子]
    I --> K
    J --> L[标记淘汰]
    K --> M{翻转后有效?}
    M -->|是| N[保留翻转版本]
    M -->|否| L
    D --> O[家族去重]
    N --> O
    O --> P[最终因子集]
```

---

## 输出示例

```
============================================================
Factor Selection
============================================================
  >> Loading latest factor evaluation
     Loaded run: E:\CODE\trading\factor_store\run_20260418_150000
     Total factors: 158
  >> Applying screening rules

==================================================
Factor Selection Summary
==================================================
  Total factors:      158
  Selected:           85 (53.8%)
    - By candidate:   10
    - By borderline:  75
  Dropped:            73 (46.2%)
    - Direct drop:    50
    - Weak drop:      15
    - Double negative:8
============================================================
  >> Checking for flip candidates
     Flip candidates: 20
       LOW0: RankIC_IR=-0.0832
       MIN5: RankIC_IR=-0.0654
       ...
     Saved to: E:\CODE\trading\factor_store\run_20260418_151500
     Selected factors: 105
```

---

## 输出文件

| 文件 | 说明 |
|------|------|
| selected.csv | 筛选后的有效因子 |
| dropped.csv | 被淘汰的因子 |
| flipped.csv | 反向因子映射 |
| selection_summary.json | 筛选统计摘要 |

---

## 家族约束

同类因子只保留最优：

| 家族 | 候选因子 | 保留数 | 说明 |
|------|----------|--------|------|
| ROC | ROC3/5/10/20 | 2 | 保留 IR 最高 |
| MA | MA5/10/20/60 | 3 | 保留 IR 最高 |
| TURN | TURN5/10/20 | 2 | 保留 IR 最高 |
| VOLAT | VOLAT5/10/20 | 2 | 保留 IR 最高 |

---

## 注意事项

### 1. 阈值敏感性

```
RankIC_IR 阈值与因子数关系:
  0.5 → 10-15 个因子
  0.3 → 30-50 个因子  ← 推荐
  0.2 → 50-70 个因子
  0.1 → 80-100 个因子
```

### 2. 翻转风险

翻转因子需要满足：
- 原因子 IR < 0（负向）
- 翻转后 IR > 0.1（正向）
- 翻转后 WinRate > 50%

### 3. 定期重评

建议每月重新评估因子有效性：
```bash
# 重新评估
python -m cli.factor eval

# 重新筛选
python -m cli.factor select
```

### 4. 多标签筛选

建议对多个标签分别筛选后取交集：
```bash
python -m cli.factor select --label-days 1
python -m cli.factor select --label-days 5
# 取交集作为最终因子集
```

---

## 相关文档

- [概览](./overview.md) - Pipeline 完整流程
- [03-因子评估](./03-factor-evaluation.md) - 评估指标
- [05-去重与预处理](./05-dedup.md) - 去重算法
- [因子优化指南](../factor_optimization.md) - 完整筛选流程
