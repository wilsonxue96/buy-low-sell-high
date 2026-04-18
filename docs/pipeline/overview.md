# Pipeline 概览 (Overview)

## 文档目的

本文档描述 A 股横截面排序训练系统的完整 Pipeline，从数据获取到预测输出的全流程。

---

## 完整 Pipeline 流程图

```mermaid
flowchart TB
    subgraph DATA["数据层"]
        A[AkShare CSI300<br/>日线数据]
        B[CSV 原始数据]
        C[Qlib 二进制格式<br/>~/.qlib/qlib_data/cn_data]
    end

    subgraph FACTOR["因子层"]
        D[Alpha158<br/>158个截面特征]
        E[AlphaPulse<br/>市场脉冲特征]
        F[QuantEdge<br/>量化边缘特征]
        G[RSRS<br/>阻力支撑特征]
    end

    subgraph EVAL["因子评估"]
        H[因子评估<br/>IC/RankIC/IR]
        I[因子筛选<br/>RankIC_IR > 0.3]
        J[相关性去重<br/>corr < 0.85]
    end

    subgraph PREPROCESS["预处理"]
        K[Winsorize<br/>MAD异常值裁剪]
        L[Z-Score<br/>横截面标准化]
        M[中性化<br/>市值/行业]
    end

    subgraph TRAIN["模型层"]
        N[Train Set<br/>2016-2022]
        O[Valid Set<br/>2023-2024]
        P[Test Set<br/>2025-2026]
    end

    subgraph MODEL["模型池"]
        Q[GBDT<br/>LGBM/XGB/CatBoost/HistGB]
        R[DL<br/>TabNet/MLP/DoubleEnsemble]
        S[Linear<br/>OLS回归]
    end

    subgraph OUTPUT["输出"]
        T[预测信号<br/>score ranking]
        U[Top-N<br/>股票排名]
    end

    A --> B
    B --> C
    C --> D
    C --> E
    C --> F
    C --> G
    D --> H
    E --> H
    F --> H
    G --> H
    H --> I
    I --> J
    J --> K
    K --> L
    L --> M
    M --> N
    M --> O
    M --> P
    N --> Q
    N --> R
    N --> S
    O --> Q
    O --> R
    O --> S
    Q --> T
    R --> T
    S --> T
    T --> U
```

---

## 各环节关系说明

| 环节 | 输入 | 输出 | 依赖 |
|------|------|------|------|
| **数据获取** | AkShare API | CSV 文件 | - |
| **格式转换** | CSV | Qlib 二进制 | pandas |
| **因子生成** | Qlib 数据 | 因子 DataFrame | Alpha158/... |
| **因子评估** | 因子值 | IC/RankIC/IR | label |
| **因子筛选** | 评估结果 | 有效因子列表 | threshold |
| **因子去重** | 相关性矩阵 | 去重后因子集 | corr threshold |
| **预处理** | 原始因子 | 标准化因子 | winsorize/zscore |
| **模型训练** | 特征+标签 | 模型文件 | train set |
| **模型验证** | 模型+验证集 | 最佳模型 | valid set |
| **预测排名** | 模型+测试集 | 股票排名 | test set |

---

## 数据流向图

```mermaid
flowchart LR
    subgraph INPUT["输入"]
        RAW[原始行情数据<br/>OHLCV + amount]
    end

    subgraph STAGE1["阶段1: 数据准备"]
        DL[下载<br/>AkShare]
        CV[转换<br/>CSV → Qlib]
    end

    subgraph STAGE2["阶段2: 因子工程"]
        FG[因子生成<br/>多套因子体系]
        FE[因子评估<br/>指标计算]
        FS[因子筛选<br/>阈值过滤]
        FD[因子去重<br/>相关性压缩]
    end

    subgraph STAGE3["阶段3: 模型训练"]
        PP[预处理<br/>标准化/中性化]
        TR[训练<br/>GBDT/DL/Linear]
        VA[验证<br/>最佳模型选择]
    end

    subgraph STAGE4["阶段4: 预测输出"]
        PR[预测<br/>截面打分]
        RK[排名<br/>Top-N 输出]
        RP[报告<br/>指标汇总]
    end

    RAW --> DL
    DL --> CV
    CV --> FG
    FG --> FE
    FE --> FS
    FS --> FD
    FD --> PP
    PP --> TR
    TR --> VA
    VA --> PR
    PR --> RK
    RK --> RP
```

---

## 时间切分

| 数据集 | 时间范围 | 用途 |
|--------|----------|------|
| **Train** | 2016-01-04 ~ 2022-12-30 | 模型参数学习 |
| **Valid** | 2023-01-03 ~ 2024-12-31 | 超参调优/模型选择 |
| **Test** | 2025-01-02 ~ 2026-12-31 | 最终预测评估 |

---

## CLI 命令速查

```bash
# 1. 数据获取
python -m cli.data full --pool csi300

# 2. 因子评估
python -m cli.factor eval

# 3. 因子筛选
python -m cli.factor select

# 4. 因子去重
python -m cli.factor dedup

# 5. 一键因子发掘
python -m cli.factor mine --flip

# 6. 模型训练
python -m cli.train cross-sectional

# 7. 预测排名
python -m cli.predict rank
```

---

## 相关文档

- [01-数据获取与转换](./01-data.md) - 数据来源与CLI命令
- [02-因子生成](./02-factors.md) - 四套因子体系
- [03-因子评估](./03-factor-evaluation.md) - 评估指标详解
- [04-因子选择](./04-factor-selection.md) - 筛选规则
- [05-去重与预处理](./05-dedup.md) - 去重算法与预处理
- [06-模型训练](./06-training.md) - 训练配置
- [07-预测与排名](./07-prediction.md) - 输出格式
