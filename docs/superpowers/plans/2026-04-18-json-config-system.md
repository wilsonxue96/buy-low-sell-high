# JSON 配置系统实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 添加 JSON 配置文件支持，实现因子、模型、策略、回测参数的统一配置管理

**Architecture:** 新增 ConfigLoader 和 BacktestConfig 数据类，修改 run_backtest.py 支持 --config 参数，配置文件默认路径 configs/best.json

**Tech Stack:** Python dataclass, json, argparse, pytest

---

## 文件变更

| 文件 | 操作 | 说明 |
|------|------|------|
| `trading_system/backtest_config.py` | 新增 | 配置数据类 |
| `trading_system/config_loader.py` | 新增 | 配置加载器 |
| `configs/best.json` | 新增 | 最佳配置模板 |
| `run_backtest.py` | 修改 | 支持 --config 参数 |
| `tests/unit/test_config_loader.py` | 新增 | 配置加载器测试 |
| `tests/unit/test_backtest_config.py` | 新增 | 配置数据类测试 |

---

## Task 1: 创建 BacktestConfig 数据类

**Files:**
- Create: `trading_system/backtest_config.py`
- Test: `tests/unit/test_backtest_config.py`

- [ ] **Step 1: 创建测试文件并写测试**

```python
# tests/unit/test_backtest_config.py
"""Unit tests for BacktestConfig dataclass."""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import pytest
from trading_system.backtest_config import BacktestConfig


class TestBacktestConfig:
    def test_from_dict_complete(self):
        config = BacktestConfig.from_dict({
            "factor": {"type": "custom", "params": {}},
            "model": {"type": "lgbm", "params": {"n_estimators": 200}},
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
        })
        assert config.factor_type == "custom"
        assert config.model_type == "lgbm"
        assert config.model_params["n_estimators"] == 200
        assert config.strategy_type == "weekly_top5"
        assert config.top_n == 5
        assert config.initial_capital == 10000000

    def test_from_dict_missing_backtest(self):
        with pytest.raises(ValueError, match="Missing required section"):
            BacktestConfig.from_dict({})

    def test_to_dict(self):
        config = BacktestConfig(
            factor_type="custom",
            model_type="lgbm",
            top_n=5,
            train_start="2021-01-01",
            train_end="2023-12-31",
            test_start="2024-01-01",
            test_end="2024-12-31",
            initial_capital=10000000,
        )
        d = config.to_dict()
        assert d["factor"]["type"] == "custom"
        assert d["strategy"]["top_n"] == 5
```

- [ ] **Step 2: 运行测试验证失败**

Run: `pytest tests/unit/test_backtest_config.py -v`
Expected: FAIL - module not found

- [ ] **Step 3: 创建 BacktestConfig 数据类**

```python
# trading_system/backtest_config.py
"""配置数据类 - 统一的配置数据结构"""
from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class BacktestConfig:
    """回测配置数据类"""
    # 因子配置
    factor_type: str = "custom"
    factor_params: dict = field(default_factory=dict)

    # 模型配置
    model_type: str = "lgbm"
    model_params: dict = field(default_factory=lambda: {
        "n_estimators": 200,
        "learning_rate": 0.05,
        "max_depth": 8,
        "num_leaves": 31,
        "min_child_samples": 20,
        "subsample": 0.8,
        "colsample_bytree": 0.8,
        "reg_alpha": 0.1,
        "reg_lambda": 1.0,
    })

    # 策略配置
    strategy_type: str = "weekly_top5"
    top_n: int = 5
    rebalance_day: str = "tue"

    # 回测配置
    train_start: str = "2021-01-01"
    train_end: str = "2023-12-31"
    test_start: str = "2024-01-01"
    test_end: str = "2024-12-31"
    initial_capital: int = 10_000_000
    commission_rate: float = 0.0003
    slippage: float = 0.0001

    @classmethod
    def from_dict(cls, config: dict) -> "BacktestConfig":
        """从字典创建配置"""
        if "backtest" not in config:
            raise ValueError("Missing required section: backtest")

        bt = config["backtest"]
        factor = config.get("factor", {})
        model = config.get("model", {})
        strategy = config.get("strategy", {})

        return cls(
            factor_type=factor.get("type", "custom"),
            factor_params=factor.get("params", {}),
            model_type=model.get("type", "lgbm"),
            model_params=model.get("params", cls.model_params.default if hasattr(cls.model_params, 'default') else {
                "n_estimators": 200,
                "learning_rate": 0.05,
                "max_depth": 8,
            }),
            strategy_type=strategy.get("type", "weekly_top5"),
            top_n=strategy.get("top_n", 5),
            rebalance_day=strategy.get("rebalance_day", "tue"),
            train_start=bt.get("train_start", "2021-01-01"),
            train_end=bt.get("train_end", "2023-12-31"),
            test_start=bt.get("test_start", "2024-01-01"),
            test_end=bt.get("test_end", "2024-12-31"),
            initial_capital=bt.get("initial_capital", 10_000_000),
            commission_rate=bt.get("commission_rate", 0.0003),
            slippage=bt.get("slippage", 0.0001),
        )

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "version": 1,
            "factor": {
                "type": self.factor_type,
                "params": self.factor_params,
            },
            "model": {
                "type": self.model_type,
                "params": self.model_params,
            },
            "strategy": {
                "type": self.strategy_type,
                "top_n": self.top_n,
                "rebalance_day": self.rebalance_day,
            },
            "backtest": {
                "train_start": self.train_start,
                "train_end": self.train_end,
                "test_start": self.test_start,
                "test_end": self.test_end,
                "initial_capital": self.initial_capital,
                "commission_rate": self.commission_rate,
                "slippage": self.slippage,
            }
        }

    @staticmethod
    def get_default_template() -> dict:
        """返回默认配置模板"""
        return BacktestConfig().to_dict()
```

- [ ] **Step 4: 运行测试验证通过**

Run: `pytest tests/unit/test_backtest_config.py -v`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add trading_system/backtest_config.py tests/unit/test_backtest_config.py
git commit -m "feat: add BacktestConfig dataclass

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
```

---

## Task 2: 创建 ConfigLoader 配置加载器

**Files:**
- Create: `trading_system/config_loader.py`
- Test: `tests/unit/test_config_loader.py`

- [ ] **Step 1: 创建测试文件并写测试**

```python
# tests/unit/test_config_loader.py
"""Unit tests for ConfigLoader."""
import sys
import os
import json
import tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import pytest
from trading_system.config_loader import ConfigLoader, ConfigValidationError


class TestConfigLoader:
    @pytest.fixture
    def valid_config_path(self):
        """创建临时有效配置文件"""
        config = {
            "version": 1,
            "factor": {"type": "custom", "params": {}},
            "model": {"type": "lgbm", "params": {"n_estimators": 200}},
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
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump(config, f)
            return f.name

    def test_load_valid_config(self, valid_config_path):
        loader = ConfigLoader(valid_config_path)
        config = loader.load()
        assert config.factor_type == "custom"
        assert config.top_n == 5

    def test_file_not_found(self):
        loader = ConfigLoader("/nonexistent/path/config.json")
        with pytest.raises(FileNotFoundError, match="Config file not found"):
            loader.load()

    def test_invalid_json(self):
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            f.write("{ invalid json }")
            path = f.name
        loader = ConfigLoader(path)
        with pytest.raises(ConfigValidationError, match="Invalid JSON"):
            loader.load()

    def test_missing_required_section(self):
        config = {"factor": {"type": "custom"}}
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump(config, f)
            path = f.name
        loader = ConfigLoader(path)
        with pytest.raises(ConfigValidationError, match="Missing required section"):
            loader.load()


class TestConfigValidation:
    def test_validate_complete_config(self):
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
        assert errors == []

    def test_validate_missing_backtest(self):
        errors = ConfigLoader.validate({})
        assert any("backtest" in e.lower() for e in errors)

    def test_validate_invalid_factor_type(self):
        config = {
            "factor": {"type": "invalid_type"},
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
        assert any("factor" in e.lower() for e in errors)


class TestDefaultTemplate:
    def test_get_default_template(self):
        template = ConfigLoader.get_default_template()
        assert template["version"] == 1
        assert "factor" in template
        assert "model" in template
        assert "strategy" in template
        assert "backtest" in template

    def test_template_is_valid(self):
        template = ConfigLoader.get_default_template()
        errors = ConfigLoader.validate(template)
        assert errors == []
```

- [ ] **Step 2: 运行测试验证失败**

Run: `pytest tests/unit/test_config_loader.py -v`
Expected: FAIL - module not found

- [ ] **Step 3: 创建 ConfigLoader**

```python
# trading_system/config_loader.py
"""配置加载器 - JSON 配置文件的加载、校验和合并"""
import json
import os
from pathlib import Path
from typing import Optional
from .backtest_config import BacktestConfig


class ConfigValidationError(Exception):
    """配置验证错误"""
    pass


class ConfigLoader:
    """配置加载器"""

    VALID_FACTOR_TYPES = {"alpha158", "custom", "custom_combo"}
    VALID_MODEL_TYPES = {"lgbm"}
    VALID_STRATEGY_TYPES = {"weekly_top5"}

    def __init__(self, config_path: Optional[str] = None):
        """
        初始化配置加载器

        Args:
            config_path: 配置文件路径，默认使用 configs/best.json
        """
        if config_path is None:
            config_path = "configs/best.json"
        self.config_path = Path(config_path)

    def load(self) -> BacktestConfig:
        """
        加载并解析配置文件

        Returns:
            BacktestConfig: 配置对象

        Raises:
            FileNotFoundError: 配置文件不存在
            ConfigValidationError: JSON 格式错误或验证失败
        """
        # 检查文件存在
        if not self.config_path.exists():
            raise FileNotFoundError(f"Config file not found: {self.config_path}")

        # 读取 JSON
        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
        except json.JSONDecodeError as e:
            raise ConfigValidationError(f"Invalid JSON in config file: {e}")

        # 验证配置
        errors = self.validate(config)
        if errors:
            raise ConfigValidationError(f"Config validation failed:\n" + "\n".join(f"  - {e}" for e in errors))

        # 转换为 BacktestConfig
        return BacktestConfig.from_dict(config)

    @staticmethod
    def validate(config: dict) -> list[str]:
        """
        验证配置完整性

        Args:
            config: 配置字典

        Returns:
            错误列表，空列表表示通过
        """
        errors = []

        # 检查必填 sections
        if "backtest" not in config:
            errors.append("Missing required section: backtest")
            return errors  # 后续检查需要 backtest 数据

        bt = config.get("backtest", {})

        # 验证因子类型
        factor = config.get("factor", {})
        factor_type = factor.get("type", "custom")
        if factor_type not in ConfigLoader.VALID_FACTOR_TYPES:
            errors.append(f"Invalid factor type: '{factor_type}'. Valid: {ConfigLoader.VALID_FACTOR_TYPES}")

        # 验证模型类型
        model = config.get("model", {})
        model_type = model.get("type", "lgbm")
        if model_type not in ConfigLoader.VALID_MODEL_TYPES:
            errors.append(f"Invalid model type: '{model_type}'. Valid: {ConfigLoader.VALID_MODEL_TYPES}")

        # 验证策略类型
        strategy = config.get("strategy", {})
        strategy_type = strategy.get("type", "weekly_top5")
        if strategy_type not in ConfigLoader.VALID_STRATEGY_TYPES:
            errors.append(f"Invalid strategy type: '{strategy_type}'. Valid: {ConfigLoader.VALID_STRATEGY_TYPES}")

        # 验证回测必填字段
        required_bt_fields = [
            "train_start", "train_end", "test_start", "test_end",
            "initial_capital", "commission_rate", "slippage"
        ]
        for field in required_bt_fields:
            if field not in bt:
                errors.append(f"Missing required field: backtest.{field}")

        # 验证数值类型
        if "initial_capital" in bt and not isinstance(bt["initial_capital"], (int, float)):
            errors.append(f"backtest.initial_capital must be numeric, got {type(bt['initial_capital']).__name__}")

        return errors

    @staticmethod
    def get_default_template() -> dict:
        """返回默认配置模板"""
        return BacktestConfig.get_default_template()

    @staticmethod
    def save_template(path: str) -> None:
        """保存默认配置模板到文件"""
        template = ConfigLoader.get_default_template()
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(template, f, indent=2, ensure_ascii=False)
```

- [ ] **Step 4: 运行测试验证通过**

Run: `pytest tests/unit/test_config_loader.py -v`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add trading_system/config_loader.py tests/unit/test_config_loader.py
git commit -m "feat: add ConfigLoader for JSON config loading and validation

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
```

---

## Task 3: 创建默认配置模板文件

**Files:**
- Create: `configs/best.json`

- [ ] **Step 1: 创建配置目录和文件**

```bash
mkdir -p configs
```

- [ ] **Step 2: 创建 best.json**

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

- [ ] **Step 3: 提交**

```bash
git add configs/best.json
git commit -m "feat: add default best.json config template

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
```

---

## Task 4: 修改 run_backtest.py 支持 --config 参数

**Files:**
- Modify: `run_backtest.py:1-490`

- [ ] **Step 1: 添加 import**

在 `from trading_system.backtest import BacktestEngine, BacktestConfig` 后添加：

```python
from trading_system.config_loader import ConfigLoader, ConfigValidationError
from trading_system.backtest_config import BacktestConfig as BacktestConfigDC
```

- [ ] **Step 2: 修改 argparse**

在现有参数后添加：

```python
    # 配置文件
    parser.add_argument("--config", "-c", type=str, default=None,
                        help="配置文件路径 (默认: configs/best.json)")
    parser.add_argument("--save-config", type=str, default=None,
                        help="保存当前配置到指定路径")
```

- [ ] **Step 3: 修改 main 函数逻辑**

替换 `args = parser.parse_args()` 后的逻辑：

```python
    args = parser.parse_args()

    # 加载配置
    try:
        if args.config:
            loader = ConfigLoader(args.config)
        else:
            loader = ConfigLoader()  # 默认 configs/best.json
        config = loader.load()
    except FileNotFoundError as e:
        print(f"ERROR: {e}")
        print("Please specify a config file with --config or create configs/best.json")
        return 1
    except ConfigValidationError as e:
        print(f"ERROR: {e}")
        return 1

    # 命令行参数覆盖配置
    if args.factor:
        config.factor_type = args.factor
    if args.top_n:
        config.top_n = args.top_n
    if args.train_start:
        config.train_start = args.train_start
    if args.train_end:
        config.train_end = args.train_end
    if args.test_start:
        config.test_start = args.test_start
    if args.test_end:
        config.test_end = args.test_end
    if args.capital:
        config.initial_capital = args.capital

    # 保存配置（如果指定）
    if args.save_config:
        config_dict = config.to_dict()
        with open(args.save_config, 'w', encoding='utf-8') as f:
            json.dump(config_dict, f, indent=2, ensure_ascii=False)
        print(f"Config saved to {args.save_config}")
```

- [ ] **Step 4: 更新 train_lgbm 使用配置参数**

找到 `train_lgbm` 函数，修改为接受参数：

```python
def train_lgbm(X_train, y_train, X_valid, y_valid, model_params: dict = None):
    """训练 LGBM 模型"""
    from lightgbm import LGBMRegressor

    if model_params is None:
        model_params = {}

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
    # 合并参数
    params = {**default_params, **model_params}

    model = LGBMRegressor(**params)
    model.fit(X_train, y_train, eval_set=[(X_valid, y_valid)], eval_metric='rmse')
    return model
```

- [ ] **Step 5: 更新 main 中调用 train_lgbm**

将 `model = train_lgbm(X_train, y_train, X_valid, y_valid)` 改为：

```python
    model = train_lgbm(X_train, y_train, X_valid, y_valid, config.model_params)
```

- [ ] **Step 6: 更新日志输出使用 config**

将所有 `args.xxx` 替换为 `config.xxx`：
- `args.factor` → `config.factor_type`
- `args.top_n` → `config.top_n`
- `args.train_start` → `config.train_start`
- 等等

- [ ] **Step 7: 运行测试**

Run: `pytest tests/unit/test_backtest_config.py tests/unit/test_config_loader.py -v`
Expected: PASS

- [ ] **Step 8: 提交**

```bash
git add run_backtest.py
git commit -m "feat: add --config parameter support to run_backtest.py

- Load config from JSON file (default: configs/best.json)
- Command line args can override config values
- Train LGBM with configurable model params

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
```

---

## Task 5: 添加更多边界测试

**Files:**
- Modify: `tests/unit/test_config_loader.py`

- [ ] **Step 1: 添加边界测试**

```python
class TestConfigLoaderEdgeCases:
    def test_empty_config(self):
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump({}, f)
            path = f.name
        loader = ConfigLoader(path)
        with pytest.raises(ConfigValidationError):
            loader.load()

    def test_config_with_unknown_fields(self):
        """未知字段应该被忽略（不报错）"""
        config = {
            "factor": {"type": "custom", "unknown_field": "ignored"},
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
        assert errors == []

    def test_empty_string_initial_capital(self):
        """initial_capital 不能是空字符串"""
        config = {
            "factor": {"type": "custom"},
            "model": {"type": "lgbm", "params": {}},
            "strategy": {"type": "weekly_top5", "top_n": 5},
            "backtest": {
                "train_start": "2021-01-01",
                "train_end": "2023-12-31",
                "test_start": "2024-01-01",
                "test_end": "2024-12-31",
                "initial_capital": "",
                "commission_rate": 0.0003,
                "slippage": 0.0001,
            }
        }
        errors = ConfigLoader.validate(config)
        assert any("numeric" in e.lower() for e in errors)

    def test_save_and_load_template(self, tmp_path):
        """测试保存和加载模板"""
        template_path = tmp_path / "test_config.json"
        ConfigLoader.save_template(str(template_path))

        loader = ConfigLoader(str(template_path))
        config = loader.load()
        assert config.factor_type == "custom"
        assert config.model_type == "lgbm"
```

- [ ] **Step 2: 运行所有测试**

Run: `pytest tests/unit/test_config_loader.py tests/unit/test_backtest_config.py -v`
Expected: PASS

- [ ] **Step 3: 提交**

```bash
git add tests/unit/test_config_loader.py
git commit -m "test: add edge case tests for ConfigLoader

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
```

---

## Task 6: 验证集成

**Files:**
- None (integration test)

- [ ] **Step 1: 运行完整测试套件**

Run: `python -m pytest tests/ -v --tb=short`
Expected: 所有测试通过

- [ ] **Step 2: 测试 --help 输出包含新参数**

Run: `python run_backtest.py --help`
Expected: 输出包含 --config 和 --save-config

- [ ] **Step 3: 测试 --save-config 功能**

Run: `python run_backtest.py --save-config test_output.json`
Expected: 生成 test_output.json

- [ ] **Step 4: 验证生成的配置文件**

检查 test_output.json 格式正确

- [ ] **Step 5: 清理测试文件**

```bash
rm -f test_output.json
```

- [ ] **Step 6: 提交**

```bash
git add -A
git commit -m "test: verify integration with full test suite

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
```

---

## 总结

| Task | 描述 | 测试 | 状态 |
|------|------|------|------|
| 1 | BacktestConfig 数据类 | 6 tests | ✅ 完成 |
| 2 | ConfigLoader 配置加载器 | 13 tests | ✅ 完成 |
| 3 | configs/best.json | 手动验证 | ✅ 完成 |
| 4 | run_backtest.py 修改 | 集成测试 | ✅ 完成 |
| 5 | 边界测试 | 4 tests | ✅ 完成 |
| 6 | 集成验证 | 全套测试 | ✅ 完成 |

**实际结果**：✅ 全部 19 测试通过

### 提交记录

| 提交 | 描述 |
|------|------|
| `45f197b` | feat: BacktestConfig 数据类 |
| `b420a67` | feat: ConfigLoader 配置加载器 |
| `bc363f0` | fix: 修复导入问题 |
| `0045fbd` | feat: configs/best.json 模板 |
| `ede031c` | feat: run_backtest.py 支持 --config |
| `d196218` | test: 边界测试 |

### 实现文件

```
trading_system/backtest_config.py   # 配置数据类
trading_system/config_loader.py     # 配置加载器
configs/best.json                  # 默认配置模板
tests/unit/test_backtest_config.py # 测试 (6个)
tests/unit/test_config_loader.py    # 测试 (13个)
```
