"""Tests for ConfigLoader configuration loading module."""

import json
import tempfile
import pytest
from trading_system.config_loader import ConfigLoader, ConfigValidationError, BacktestConfig


class TestConfigLoader:
    @pytest.fixture
    def valid_config_path(self):
        """Create a temporary valid config file."""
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
        """Test loading a valid configuration file."""
        loader = ConfigLoader(valid_config_path)
        config = loader.load()
        assert config.factor_type == "custom"
        assert config.top_n == 5

    def test_file_not_found(self):
        """Test that FileNotFoundError is raised for non-existent file."""
        loader = ConfigLoader("/nonexistent/path/config.json")
        with pytest.raises(FileNotFoundError, match="Config file not found"):
            loader.load()

    def test_invalid_json(self):
        """Test that ConfigValidationError is raised for invalid JSON."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            f.write("{ invalid json }")
            path = f.name
        loader = ConfigLoader(path)
        with pytest.raises(ConfigValidationError, match="Invalid JSON"):
            loader.load()

    def test_missing_required_section(self):
        """Test that ConfigValidationError is raised for missing required sections."""
        config = {"factor": {"type": "custom"}}
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump(config, f)
            path = f.name
        loader = ConfigLoader(path)
        with pytest.raises(ConfigValidationError, match="Missing required section"):
            loader.load()


class TestConfigValidation:
    """Tests for configuration validation."""

    def test_validate_complete_config(self):
        """Test that a complete valid config has no errors."""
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
        """Test that missing backtest section produces error."""
        errors = ConfigLoader.validate({})
        assert any("backtest" in e.lower() for e in errors)

    def test_validate_invalid_factor_type(self):
        """Test that invalid factor type produces error."""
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
    """Tests for default configuration template."""

    def test_get_default_template(self):
        """Test that default template contains required sections."""
        template = ConfigLoader.get_default_template()
        assert template["version"] == 1
        assert "factor" in template
        assert "model" in template
        assert "strategy" in template
        assert "backtest" in template

    def test_template_is_valid(self):
        """Test that default template passes validation."""
        template = ConfigLoader.get_default_template()
        errors = ConfigLoader.validate(template)
        assert errors == []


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
        assert any("initial_capital" in e.lower() for e in errors)

    def test_save_and_load_template(self, tmp_path):
        """测试保存和加载模板"""
        template_path = tmp_path / "test_config.json"
        ConfigLoader.save_template(str(template_path))

        loader = ConfigLoader(str(template_path))
        config = loader.load()
        assert config.factor_type == "custom"
        assert config.model_type == "lgbm"
