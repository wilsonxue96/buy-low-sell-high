"""Configuration loading and validation module.

This module provides ConfigLoader for loading JSON configuration files
and validating them against the expected schema.
"""

import json
import os
from pathlib import Path
from typing import Any, Optional

from .backtest_config import BacktestConfig

# Valid configuration options
VALID_FACTOR_TYPES = {"alpha158", "custom", "custom_combo"}
VALID_MODEL_TYPES = {"lgbm"}
VALID_STRATEGY_TYPES = {"weekly_top5"}
DEFAULT_CONFIG_PATH = "configs/best.json"


class ConfigValidationError(Exception):
    """Exception raised when configuration validation fails."""

    pass


class ConfigLoader:
    """Configuration loader with validation support.

    Loads JSON configuration files and converts them to BacktestConfig objects.

    Usage:
        loader = ConfigLoader("configs/my_config.json")
        config = loader.load()
    """

    def __init__(self, config_path: Optional[str] = None):
        """Initialize ConfigLoader.

        Args:
            config_path: Path to configuration file. Defaults to "configs/best.json".
        """
        self.config_path = config_path or DEFAULT_CONFIG_PATH

    def load(self) -> BacktestConfig:
        """Load and validate configuration from file.

        Returns:
            BacktestConfig: Validated configuration object.

        Raises:
            FileNotFoundError: If config file does not exist.
            ConfigValidationError: If config is invalid JSON or fails validation.
        """
        if not os.path.exists(self.config_path):
            raise FileNotFoundError(f"Config file not found: {self.config_path}")

        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                config = json.load(f)
        except json.JSONDecodeError as e:
            raise ConfigValidationError(f"Invalid JSON in config file: {e}")

        # Validate configuration
        errors = self.validate(config)
        if errors:
            raise ConfigValidationError(f"Configuration validation failed: {'; '.join(errors)}")

        return self._parse_config(config)

    @staticmethod
    def validate(config: dict) -> list[str]:
        """Validate configuration dictionary.

        Args:
            config: Configuration dictionary to validate.

        Returns:
            List of validation error messages. Empty list if valid.
        """
        errors = []

        # Check required sections
        required_sections = ["factor", "model", "strategy", "backtest"]
        for section in required_sections:
            if section not in config:
                errors.append(f"Missing required section: {section}")

        # If basic structure is missing, return early
        if errors:
            return errors

        # Validate factor type
        if "factor" in config:
            factor = config["factor"]
            if not isinstance(factor, dict):
                errors.append("factor must be a dictionary")
            elif "type" in factor and factor["type"] not in VALID_FACTOR_TYPES:
                errors.append(
                    f"Invalid factor type: {factor['type']}. "
                    f"Valid types: {', '.join(VALID_FACTOR_TYPES)}"
                )

        # Validate model type
        if "model" in config:
            model = config["model"]
            if not isinstance(model, dict):
                errors.append("model must be a dictionary")
            elif "type" in model and model["type"] not in VALID_MODEL_TYPES:
                errors.append(
                    f"Invalid model type: {model['type']}. "
                    f"Valid types: {', '.join(VALID_MODEL_TYPES)}"
                )

        # Validate strategy type
        if "strategy" in config:
            strategy = config["strategy"]
            if not isinstance(strategy, dict):
                errors.append("strategy must be a dictionary")
            elif "type" in strategy and strategy["type"] not in VALID_STRATEGY_TYPES:
                errors.append(
                    f"Invalid strategy type: {strategy['type']}. "
                    f"Valid types: {', '.join(VALID_STRATEGY_TYPES)}"
                )

        # Validate backtest section
        if "backtest" in config:
            backtest = config["backtest"]
            if not isinstance(backtest, dict):
                errors.append("backtest must be a dictionary")
            else:
                required_backtest_fields = [
                    "train_start",
                    "train_end",
                    "test_start",
                    "test_end",
                    "initial_capital",
                    "commission_rate",
                    "slippage",
                ]
                for field in required_backtest_fields:
                    if field not in backtest:
                        errors.append(f"Missing backtest field: {field}")

                # Validate initial_capital is numeric
                if "initial_capital" in backtest:
                    ic = backtest["initial_capital"]
                    if not isinstance(ic, (int, float)) or (isinstance(ic, float) and ic != ic):
                        errors.append("initial_capital must be a valid number")

        return errors

    @staticmethod
    def get_default_template() -> dict:
        """Get default configuration template.

        Returns:
            Dictionary containing default configuration template.
        """
        from .backtest_config import BacktestConfig
        template = BacktestConfig.get_default_template()
        template["version"] = 1
        return template

    @staticmethod
    def save_template(path: str) -> None:
        """Save default template to file.

        Args:
            path: Path where template should be saved.
        """
        template = ConfigLoader.get_default_template()
        # Ensure directory exists
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(template, f, indent=4)

    def _parse_config(self, config: dict) -> BacktestConfig:
        """Parse configuration dictionary into BacktestConfig.

        Args:
            config: Validated configuration dictionary.

        Returns:
            BacktestConfig object.
        """
        factor = config.get("factor", {})
        model = config.get("model", {})
        strategy = config.get("strategy", {})
        backtest = config.get("backtest", {})

        return BacktestConfig(
            factor_type=factor.get("type", "custom"),
            factor_params=factor.get("params", {}),
            model_type=model.get("type", "lgbm"),
            model_params=model.get("params", {}),
            strategy_type=strategy.get("type", "weekly_top5"),
            top_n=strategy.get("top_n", 5),
            train_start=backtest.get("train_start", "2021-01-01"),
            train_end=backtest.get("train_end", "2023-12-31"),
            test_start=backtest.get("test_start", "2024-01-01"),
            test_end=backtest.get("test_end", "2024-12-31"),
            initial_capital=backtest.get("initial_capital", 10000000),
            commission_rate=backtest.get("commission_rate", 0.0003),
            slippage=backtest.get("slippage", 0.0001),
        )
