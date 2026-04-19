# 文档索引

## 快速导航

| 文档 | 用途 |
|------|------|
| [QUICK_START.md](../QUICK_START.md) | 5分钟快速启动 |
| [getting-started/environment.md](./getting-started/environment.md) | 环境配置详解 |
| [getting-started/faq.md](./getting-started/faq.md) | 常见问题解答 |

---

## 核心流程（按工作流组织）

| 文档 | 用途 |
|------|------|
| [pipeline/overview.md](./pipeline/overview.md) | 完整 Pipeline 概览 |
| [pipeline/01-data.md](./pipeline/01-data.md) | 数据获取与转换 |
| [pipeline/02-factors.md](./pipeline/02-factors.md) | 因子生成 |
| [pipeline/03-factor-evaluation.md](./pipeline/03-factor-evaluation.md) | 因子评估 |
| [pipeline/04-factor-selection.md](./pipeline/04-factor-selection.md) | 因子选择 |
| [pipeline/05-dedup.md](./pipeline/05-dedup.md) | 去重与预处理 |
| [pipeline/06-training.md](./pipeline/06-training.md) | 模型训练 |
| [pipeline/07-prediction.md](./pipeline/07-prediction.md) | 预测与排名 |

---

## CLI 参考

| 文档 | 用途 |
|------|------|
| [cli/index.md](./cli/index.md) | CLI 概览 |
| [cli/env.md](./cli/env.md) | 环境检查 |
| [cli/data.md](./cli/data.md) | 数据命令 |
| [cli/factor.md](./cli/factor.md) | 因子命令 |
| [cli/train.md](./cli/train.md) | 训练命令 |
| [cli/predict.md](./cli/predict.md) | 预测命令 |
| [cli/pipeline.md](./cli/pipeline.md) | 流水线命令 |

---

## 因子体系

| 文档 | 用途 |
|------|------|
| [factors/index.md](./factors/index.md) | 因子概览与命名规范 |
| [factors/alpha158.md](./factors/alpha158.md) | Alpha158（Qlib 内置） |
| [factors/alpha-pulse.md](./factors/alpha-pulse.md) | AlphaPulse（约 100 个） |
| [factors/quant-edge.md](./factors/quant-edge.md) | QuantEdge（约 50 个） |
| [factors/rsrs.md](./factors/rsrs.md) | RSRS 阻力支撑 |
| [factors/factor-list.md](./factors/factor-list.md) | 完整因子清单 |

---

## 算法与 API

| 文档 | 用途 |
|------|------|
| [algorithms/models.md](./algorithms/models.md) | 模型池（20+ 模型） |
| [algorithms/objectives.md](./algorithms/objectives.md) | 优化目标 |
| [algorithms/metrics.md](./algorithms/metrics.md) | 评估指标 |
| [algorithms/time-splits.md](./algorithms/time-splits.md) | 时间切分 |
| [api/config.md](./api/config.md) | TaskConfig 配置系统 |
| [api/config-loader.md](./api/config-loader.md) | JSON 配置文件加载器 |
| [api/pipeline.md](./api/pipeline.md) | Pipeline API |
| [api/model-trainer.md](./api/model-trainer.md) | 模型训练器 |
| [api/factor-store.md](./api/factor-store.md) | 因子存储 |

---

## 其他

| 文档 | 用途 |
|------|------|
| [testing.md](./testing.md) | 测试指南 |
| [changelog.md](./changelog.md) | 版本变更记录 |

---

## 文档结构

```
E:\CODE\trading\
├── README.md              # 项目总览
├── QUICK_START.md         # 5分钟快速开始
├── docs/
│   ├── index.md           # 本文档
│   ├── getting-started/   # 🆕 新手入门
│   │   ├── environment.md # 环境配置
│   │   └── faq.md         # 常见问题
│   ├── pipeline/          # 🆕 核心流程
│   │   ├── overview.md    # Pipeline 概览
│   │   ├── 01-data.md     # 数据获取
│   │   ├── 02-factors.md  # 因子生成
│   │   ├── 03-factor-evaluation.md  # 因子评估
│   │   ├── 04-factor-selection.md    # 因子选择
│   │   ├── 05-dedup.md    # 去重预处理
│   │   ├── 06-training.md # 模型训练
│   │   └── 07-prediction.md  # 预测排名
│   ├── factors/           # 🆕 因子体系
│   │   ├── index.md       # 因子概览
│   │   ├── alpha158.md    # Alpha158
│   │   ├── alpha-pulse.md # AlphaPulse
│   │   ├── quant-edge.md  # QuantEdge
│   │   ├── rsrs.md        # RSRS
│   │   └── factor-list.md # 因子清单
│   ├── cli/                # 🆕 CLI 参考
│   │   ├── index.md       # CLI 概览
│   │   ├── env.md         # env 命令
│   │   ├── data.md        # data 命令
│   │   ├── factor.md      # factor 命令
│   │   ├── train.md       # train 命令
│   │   ├── predict.md     # predict 命令
│   │   └── pipeline.md    # pipeline 命令
│   ├── algorithms/        # 🆕 算法参考
│   │   ├── models.md      # 模型池
│   │   ├── objectives.md  # 优化目标
│   │   ├── metrics.md     # 评估指标
│   │   └── time-splits.md # 时间切分
│   ├── api/                # 🆕 API 参考
│   │   ├── config.md      # 配置系统
│   │   ├── pipeline.md    # Pipeline API
│   │   ├── model-trainer.md  # 模型训练器
│   │   └── factor-store.md   # 因子存储
│   ├── testing.md         # 测试指南
│   └── changelog.md       # 版本变更记录
└── reports/               # 评估报告
```

---

## 相关资源

- Qlib 文档：https://qlib.readthedocs.io
- 项目源码：`E:\CODE\trading\trading_system\`
