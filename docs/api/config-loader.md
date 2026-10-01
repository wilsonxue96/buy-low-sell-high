# JSON 配置加载器 (ConfigLoader)

> 当前版本: v4.2 | 模块: `trading_system.config_loader`

> 本页的 `weekly_top5` JSON 是 ConfigLoader 的通用/历史接口示例，不是当前最终策略配置。项目负责人已选择 T3 `C1_BREACH_ONLY_GUARD`；该实验架构的 S8 时序门槛仍 FAIL，生产默认和 alias 均未更改。见[最终策略选择记录](../strategy/final-stage-selection.md)。

---

## 概览

配置加载器支持通过 JSON 文件配置回测参数，替代命令行参数或代码硬编码。

```python
from trading_system.config_loader import ConfigLoader

# 加载默认配置 (configs/best.json)
loader = ConfigLoader()
config = loader.load()

# 加载指定配置
loader = ConfigLoader("my_config.json")
config = loader.load()
```

---

## 配置文件格式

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

---

## 字段说明

### factor

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| type | string | 是 | 因子类型：`alpha158` / `custom` / `custom_combo` |
| params | object | 否 | 额外因子参数（预留） |

### model

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| type | string | 是 | 模型类型：`lgbm` |
| params | object | 否 | LightGBM 超参数 |

### strategy

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| type | string | 是 | 策略类型：`weekly_top5` |
| top_n | int | 是 | 持仓数量 |
| rebalance_day | string | 否 | 调仓日：`tue`（默认） |

### backtest

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| train_start | string | 是 | 训练集开始日期 |
| train_end | string | 是 | 训练集结束日期 |
| test_start | string | 是 | 测试集开始日期 |
| test_end | string | 是 | 测试集结束日期 |
| initial_capital | number | 是 | 初始资金 |
| commission_rate | number | 是 | 佣金费率 |
| slippage | number | 是 | 滑点 |

---

## ConfigLoader 类

### 构造函数

```python
ConfigLoader(config_path: str | None = None)
```

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| config_path | string | `configs/best.json` | 配置文件路径 |

### load()

加载并验证配置文件。

```python
def load(self) -> BacktestConfig
```

**返回值**: `BacktestConfig` 对象

**异常**:
- `FileNotFoundError`: 配置文件不存在
- `ConfigValidationError`: JSON 格式错误或验证失败

### validate()

静态方法，验证配置字典。

```python
@staticmethod
def validate(config: dict) -> list[str]
```

**参数**: 配置字典

**返回值**: 错误列表，空列表表示通过

### get_default_template()

获取默认配置模板。

```python
@staticmethod
def get_default_template() -> dict
```

### save_template()

保存默认模板到文件。

```python
@staticmethod
def save_template(path: str) -> None
```

---

## BacktestConfig 类

配置数据类，通过 `BacktestConfig.from_dict()` 从配置字典创建。

### from_dict()

```python
@classmethod
def from_dict(cls, config: dict) -> "BacktestConfig"
```

### to_dict()

```python
def to_dict(self) -> dict
```

### get_default_template()

```python
@staticmethod
def get_default_template() -> dict
```

---

## 使用示例

### 加载配置

```python
from trading_system.config_loader import ConfigLoader

loader = ConfigLoader()  # 默认 configs/best.json
config = loader.load()

print(f"Factor: {config.factor_type}")
print(f"Top N: {config.top_n}")
print(f"Model params: {config.model_params}")
```

### 验证配置

```python
from trading_system.config_loader import ConfigLoader

config = {
    "factor": {"type": "custom"},
    "model": {"type": "lgbm", "params": {}},
    "strategy": {"type": "weekly_top5", "top_n": 5},
    "backtest": {
        "train_start": "2021-01-01",
        "train_end": "2023-12-31",
        "test_start": "2024-01-01",
        "test_end": "2024-12-31",
        "initial_capital": 10000000,
        "commission_rate": 0.0003,
        "slippage": 0.0001,
    }
}

errors = ConfigLoader.validate(config)
if errors:
    print("Config errors:")
    for e in errors:
        print(f"  - {e}")
else:
    print("Config is valid!")
```

### 生成配置模板

```python
from trading_system.config_loader import ConfigLoader

# 获取模板
template = ConfigLoader.get_default_template()

# 保存到文件
ConfigLoader.save_template("my_config.json")
```

---

## 命令行使用

```bash
# 使用默认配置 (configs/best.json)
python run_backtest.py

# 指定配置文件
python run_backtest.py --config my_config.json

# 命令行参数覆盖配置文件
python run_backtest.py --factor alpha158 --top-n 10

# 保存当前配置
python run_backtest.py --save-config backup.json
```

---

## 优先级规则

1. **命令行参数** > **JSON 配置文件**
2. **JSON 配置文件** > **默认值**

示例：
```bash
# 使用 my_config.json，但覆盖 top_n 为 10
python run_backtest.py --config my_config.json --top-n 10
```
