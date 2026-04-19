# JSON 配置系统设计方案

## 概述

为 A 股量化信号平台添加 JSON 配置文件支持，实现因子、模型、策略、回测参数的统一配置管理。

## 背景

当前系统配置分散在命令行参数和代码硬编码中：
- 因子/策略：通过 `--factor` 等参数指定
- 模型参数：代码中硬编码
- 回测参数：`BacktestConfig` 类硬编码

## 需求

| 需求 | 描述 |
|------|------|
| R1 | 支持 JSON 配置文件定义完整参数 |
| R2 | 默认加载 `configs/best.json` |
| R3 | 支持命令行指定配置文件 `--config` |
| R4 | 实验运行自动保存配置到 `experiment_store/run_xxx/config.json` |
| R5 | 参数校验与错误提示 |
| R6 | 广泛单元测试保证鲁棒性 |

## 配置结构

```json
{
  "version": 1,
  "factor": {
    "type": "custom",
    "params": {}
  },
  "model": {
    "type": "lgbm",
    "params": {
      "n_estimators": 200,
      "learning_rate": 0.05,
      "max_depth": 8,
      "num_leaves": 31,
      "min_child_samples": 20,
      "subsample": 0.8,
      "colsample_bytree": 0.8,
      "reg_alpha": 0.1,
      "reg_lambda": 1.0
    }
  },
  "strategy": {
    "type": "weekly_top5",
    "top_n": 5,
    "rebalance_day": "tue"
  },
  "backtest": {
    "train_start": "2021-01-01",
    "train_end": "2023-12-31",
    "test_start": "2024-01-01",
    "test_end": "2024-12-31",
    "initial_capital": 10000000,
    "commission_rate": 0.0003,
    "slippage": 0.0001
  }
}
```

## 字段说明

### factor

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| type | string | 是 | 因子类型：`alpha158` / `custom` / `custom_combo` |

### model

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| type | string | 是 | 模型类型：`lgbm` |
| params | object | 是 | LightGBM 超参数 |

**params 字段**：

| 字段 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| n_estimators | int | 200 | 迭代次数 |
| learning_rate | float | 0.05 | 学习率 |
| max_depth | int | 8 | 最大深度 |
| num_leaves | int | 31 | 叶节点数 |
| min_child_samples | int | 20 | 最小子样本数 |
| subsample | float | 0.8 | 行采样比例 |
| colsample_bytree | float | 0.8 | 列采样比例 |
| reg_alpha | float | 0.1 | L1 正则化 |
| reg_lambda | float | 1.0 | L2 正则化 |

### strategy

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| type | string | 是 | 策略类型：`weekly_top5` |
| top_n | int | 是 | 持仓数量 |
| rebalance_day | string | 否 | 调仓日：`mon`/`tue`/`wed`/`thu`/`fri`，默认 `tue` |

### backtest

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| train_start | string | 是 | 训练集开始日期 (YYYY-MM-DD) |
| train_end | string | 是 | 训练集结束日期 |
| test_start | string | 是 | 测试集开始日期 |
| test_end | string | 是 | 测试集结束日期 |
| initial_capital | int | 是 | 初始资金 |
| commission_rate | float | 是 | 佣金费率 |
| slippage | float | 是 | 滑点 |

## 架构设计

```
┌─────────────────────────────────────────────────────────────────┐
│                        run_backtest.py                           │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────────────┐  │
│  │ --config    │    │ --factor    │    │ --factor custom      │  │
│  │  (可选)     │    │  (可选)     │    │  (命令行覆盖)       │  │
│  └──────┬──────┘    └──────┬──────┘    └──────────┬──────────┘  │
│         │                  │                      │              │
│         └──────────────────┼──────────────────────┘              │
│                            ▼                                      │
│                   ┌─────────────────┐                            │
│                   │   ConfigLoader  │                            │
│                   │  (优先级合并)   │                            │
│                   └────────┬────────┘                            │
│                            ▼                                      │
│         ┌──────────────────┼──────────────────┐                │
│         ▼                  ▼                  ▼                │
│   load_factors()     train_lgbm()      create_strategy()       │
│         │                  │                  │                │
│         └──────────────────┼──────────────────┘                │
│                            ▼                                      │
│                   BacktestEngine                                 │
│                            │                                      │
│                            ▼                                      │
│              experiment_store/run_xxx/config.json                │
│              (实验时自动保存)                                     │
└─────────────────────────────────────────────────────────────────┘
```

## 模块设计

### 1. ConfigLoader (`trading_system/config_loader.py`)

**职责**：
- 加载 JSON 配置文件
- 合并命令行参数覆盖
- 验证配置完整性
- 生成默认配置模板

**API**：

```python
class ConfigLoader:
    def __init__(self, config_path: str | None = None):
        """初始化，加载配置文件"""

    def load(self) -> BacktestConfig:
        """返回合并后的完整配置"""

    @staticmethod
    def validate(config: dict) -> list[str]:
        """验证配置，返回错误列表，空列表表示通过"""

    @staticmethod
    def get_default_template() -> dict:
        """返回默认配置模板"""

    @staticmethod
    def save_template(path: str) -> None:
        """保存默认配置模板到文件"""
```

**优先级规则**：
1. 命令行参数 > JSON 配置文件
2. JSON 配置文件 > 默认值

### 2. BacktestConfig (`trading_system/backtest_config.py`)

**职责**：
- 统一的配置数据结构
- 类型安全的配置访问

```python
@dataclass
class BacktestConfig:
    factor_type: str
    factor_params: dict
    model_type: str
    model_params: dict
    strategy_type: str
    strategy_params: dict
    train_start: str
    train_end: str
    test_start: str
    test_end: str
    initial_capital: int
    commission_rate: float
    slippage: float
```

### 3. run_backtest.py 修改

**新增参数**：

| 参数 | 说明 |
|------|------|
| `--config`, `-c` | 配置文件路径，默认 `configs/best.json` |
| `--factor` | 覆盖配置文件中的因子类型 |
| `--model-params` | 以 JSON 字符串覆盖模型参数 |
| `--save-config` | 保存当前配置到指定路径 |

**行为变化**：
- 无 `--config` 时：读取 `configs/best.json`
- `configs/best.json` 不存在：报错退出
- `--config path.json`：读取指定文件
- 实验运行时：自动保存配置到 `experiment_store/run_xxx/config.json`

## 错误处理

| 错误场景 | 处理方式 |
|----------|----------|
| 配置文件不存在 | 报错：`Config file not found: {path}` |
| JSON 解析失败 | 报错：`Invalid JSON in config file` |
| 缺少必填字段 | 报错：`Missing required field: {field}` |
| 字段类型错误 | 报错：`Invalid type for {field}: expected {type}, got {actual}` |
| 未知字段 | 警告：`Unknown field: {field} (ignored)` |

## 文件变更

| 文件 | 操作 | 说明 |
|------|------|------|
| `configs/best.json` | 新增 | 最佳配置模板 |
| `trading_system/config_loader.py` | 新增 | 配置加载器 |
| `trading_system/backtest_config.py` | 新增 | 配置数据类 |
| `run_backtest.py` | 修改 | 支持 `--config` 参数 |
| `tests/unit/test_config_loader.py` | 新增 | 配置加载器测试 |
| `tests/unit/test_backtest_config.py` | 新增 | 配置数据类测试 |

## 测试策略

### 单元测试覆盖

| 测试场景 | 测试内容 |
|----------|----------|
| 正常加载 | 正确 JSON → 正确解析 |
| 文件不存在 | 友好错误信息 |
| JSON 格式错误 | 报错提示 |
| 缺少必填字段 | 字段级别错误提示 |
| 字段类型错误 | 类型校验 |
| 命令行覆盖 | 参数优先级正确 |
| 默认模板生成 | 包含所有字段 |
| 配置保存 | roundtrip 测试 |

### 边界测试

| 场景 | 测试内容 |
|------|----------|
| 空对象 `{}` | 全部使用默认值？或报错？ |
| 嵌套深层次 | 解析正确 |
| 超大数值 | 不溢出 |
| 特殊字符路径 | 正确处理 |
| 符号链接 | 正确解析目标文件 |

### 集成测试

| 测试场景 | 测试内容 |
|----------|----------|
| 完整回测流程 | 使用配置文件的完整回测 |
| 实验配置保存 | 回测后 config.json 存在且正确 |
| 命令行覆盖 | `--factor` 覆盖配置文件 |

## 兼容性

- 保持现有命令行参数兼容
- 现有 `run_backtest.py --factor custom` 行为不变
- 实验报告结构不变

## 实现状态

| 需求 | 状态 | 说明 |
|------|------|------|
| R1 JSON 配置文件 | ✅ 已完成 | `configs/best.json` |
| R2 默认加载 | ✅ 已完成 | `ConfigLoader` 默认路径 |
| R3 命令行指定 | ✅ 已完成 | `--config` 参数 |
| R4 自动保存 | ✅ 已完成 | 实验目录 `config.json` |
| R5 参数校验 | ✅ 已完成 | `ConfigLoader.validate()` |
| R6 单元测试 | ✅ 已完成 | 19 个测试用例 |

### 提交记录

| 提交 | 描述 |
|------|------|
| `45f197b` | feat: BacktestConfig 数据类 |
| `b420a67` | feat: ConfigLoader 配置加载器 |
| `bc363f0` | fix: 修复导入问题 |
| `0045fbd` | feat: configs/best.json 模板 |
| `ede031c` | feat: run_backtest.py 支持 --config |
| `d196218` | test: 边界测试 |
