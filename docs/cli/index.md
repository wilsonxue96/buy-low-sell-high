# CLI 命令参考

A 股量化信号系统的命令行接口（CLI）提供了一套完整的工具，用于管理环境、数据、因子和模型训练。

## 入口

所有 CLI 命令均通过 `python -m cli.<module>` 格式调用：

```bash
conda activate trading
```

## 子命令概览

| 模块 | 说明 |
|------|------|
| [env](env.md) | 环境检查：Python 版本、依赖包、Qlib 初始化状态 |
| [data](data.md) | 数据管理：下载、更新、转换、二进制转换 |
| [factor](factor.md) | 因子操作：评估、筛选、去重、挖掘 |
| [train](train.md) | 模型训练：截面选股、模型对比 |
| [predict](predict.md) | 预测：排名、信号生成 |
| [pipeline](pipeline.md) | 流水线：一站式执行完整流程 |

## 通用参数说明

大部分命令支持以下通用参数（具体参数见各模块文档）：

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--gpu` | 启用 GPU 加速（深度学习模型） | False |
| `--label N` | 预测 N 天后的收益 | 1 |
| `--output PATH` | 指定输出文件路径 | 模块相关 |
| `--pool POOL` | 股票池（如 csi300, etf） | csi300,etf |

## 输出目录

CLI 运行产生的报告和模型文件保存在以下目录：

- **logs/**: 运行日志
- **reports/**: 评估报告、CSV 报告
- **factor_store/**: 因子评估结果
- **model_store/**: 模型训练结果

## 使用流程

典型的一站式使用流程：

```bash
# 1. 环境检查
python -m cli.env

# 2. 数据下载（首次使用）
python -m cli.data full --pool csi300

# 3. 因子评估
python -m cli.factor eval --market csi300

# 4. 因子筛选和去重
python -m cli.factor select
python -m cli.factor dedup --threshold 0.85

# 5. 模型训练
python -m cli.train cross-sectional

# 6. 预测
python -m cli.predict rank --top 20
python -m cli.predict signal
```

或使用一站式 pipeline：

```bash
# 一站式执行完整流程
python -m cli.pipeline full --market csi300
```
