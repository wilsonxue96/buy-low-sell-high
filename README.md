# A股量化信号平台 v4.1

基于 Qlib 的 A 股横截面股票排序系统，支持 20+ 模型自动寻优。

---

## 系统架构

```mermaid
flowchart LR
    subgraph Data["数据层"]
        A[AkShare] --> B[CSV]
        B --> C[Qlib Binary]
    end

    subgraph Features["因子层"]
        C --> D[Alpha158]
        C --> E[AlphaPulse]
        C --> F[QuantEdge]
        C --> G[RSRS]
        D & E & F & G --> H[Factor Evaluation]
    end

    subgraph Models["模型层"]
        H --> I[Feature Selection]
        I --> J[GBDT: LGBM/XGB/CatBoost]
        I --> K[LSTM/GRU]
        I --> L[MLP/MLPMixer]
        J & K & L --> M[Model Pool]
    end

    subgraph Output["输出层"]
        M --> N[Rank Prediction]
        M --> O[Signal Output]
    end
```

---

## 文档导航

| 文档 | 说明 |
|------|------|
| [QUICK_START.md](./QUICK_START.md) | 5分钟快速启动指南 |
| [docs/getting-started/environment.md](./docs/getting-started/environment.md) | 环境配置详解 |
| [docs/getting-started/faq.md](./docs/getting-started/faq.md) | 常见问题解答 |
| [docs/index.md](./docs/index.md) | 文档索引 |
| [docs/cli/index.md](./docs/cli/index.md) | CLI 命令参考 |
| [docs/pipeline/overview.md](./docs/pipeline/overview.md) | Pipeline 概览 |
| [docs/algorithms/models.md](./docs/algorithms/models.md) | 模型池说明 |
| [docs/factors/index.md](./docs/factors/index.md) | 因子体系概览 |
| [docs/pipeline/03-factor-evaluation.md](./docs/pipeline/03-factor-evaluation.md) | 因子评估 |
| [docs/pipeline/05-dedup.md](./docs/pipeline/05-dedup.md) | 去重与预处理 |

---

## 快速开始

```bash
# 1. 检查环境
conda activate trading
python -m cli.env

# 2. 下载数据（首次运行，从2016年至今）
python -m cli.data full --pool csi300

# 3. 训练模型
python -m cli.train cross-sectional

# 4. 查看选股信号
python -m cli.predict rank --top 20
```

---

## 每日工作流程

```bash
# 激活环境
conda activate trading

# 增量更新数据（每日运行）
python -m cli.data update

# 重新训练模型
python -m cli.train cross-sectional

# 查看最新信号
python -m cli.predict rank --top 30
```

---

## 核心因子库

| 因子类别 | 说明 | 核心因子 |
|----------|------|----------|
| **Alpha158** | Qlib 标准特征，158维 | 动量/波动率/量价 |
| **AlphaPulse** | 一阶因子，动量/波动率/量价协同 | MOM10, VOLZ20, PV_COOP |
| **QuantEdge** | 二阶因子，残差/流动性/异质风险 | RESID_20, ILLIQ_Z_60 |
| **RSRS** | 技术面阻力支撑 | RSRS_20, RSRS_60 |
| **AlphaPulse** | A股专用，动量/波动率/换手率 | ON_RET, ID_RET, TURN_Z |

---

## 版本历史

| 版本 | 说明 |
|------|------|
| 1.x | 初始版本，分散脚本 |
| 2.x | 模块化重构，CLI接口 |
| 3.x | 统一框架，10模型池，自动集成 |
| 4.0 | 精简为纯截面模型，数据扩展至2016年 |
| **4.1** | 数据重建（含amount/vwap），DL模型修复，全链路打通 |

---

## 工作目录

所有命令默认在 `E:\CODE\trading\` 目录下执行。

数据存储路径：`C:\Users\Wilson\.qlib\qlib_data\cn_data`