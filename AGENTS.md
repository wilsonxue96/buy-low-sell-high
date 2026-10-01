# AGENTS.md — Trading System Agent Guidelines

Python quantitative trading system using Qlib + LightGBM for A-share cross-sectional ranking.

Current daily default: T3 via `python -m cli.t3`. Read `docs/cli/t3.md` before changing operational decisions. Historical `run_backtest.py`, `cli.train`, and `cli.predict` are research compatibility paths. The frozen same-close C1 backtest failed S8; the daily workflow emits next-open instructions and has no broker connector.

---

## 1. Build / Test Commands

### Running Tests
```bash
pytest                                    # All tests
pytest tests/unit/test_config.py              # Single test file
pytest tests/unit/test_config.py::TestTaskConfig::test_defaults  # Single test method
pytest -k "config"                      # Tests matching pattern
pytest -v -v --tb=long                # Verbose with full traceback
pytest --cov=trading_system             # With coverage
pytest -x                             # Stop on first failure
pytest -n auto                        # Parallel (requires pytest-xdist)
```

### Running Scripts
```bash
python compare_lgbm.py                 # Compare Alpha158 vs AlphaPulse
python compare_lgbm_with_rsrs.py      # Compare with RSRS factors
python compare_factors.py               # Compare factor performance
python -m cli.factor mine --market csi300     # CLI: factor mining
python -m cli.pipeline train --objective lambdarank  # CLI: training
python scripts/rsrs/run_rsrs_eval.py --phase 1  # RSRS evaluation
python evaluate_new_factors.py         # Evaluate new factor libraries
```

### Qlib Data
```bash
# Data is stored in C:/Users/Wilson/.qlib/qlib_data/cn_data
# Initialize Qlib before running scripts that use it:
from trading_system.qlib_setup import init_qlib
init_qlib()
```

---

## 2. Code Style Guidelines

### Imports (three groups, blank line between)
```python
# 1. Standard library
import os
import sys
from datetime import datetime
from typing import Optional, Dict, Any

# 2. Third-party
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

# 3. Local (relative within trading_system)
from .config import TaskConfig
from .factors.evaluator import FactorEvaluator
```

### Formatting
- **4-space indentation** (no tabs)
- **Max line length: ~100 characters**
- Use **f-strings**: `f"Score: {score:.6f}"`
- Trailing commas in multi-line structures
- `from __future__ import annotations` for forward references

### Type Hints
- Use on **all function signatures and class attributes**
- Use `typing.Optional`, `typing.Dict`, `typing.Any`
- Use `# type: ignore[import-not-found]` sparingly for Qlib imports

### Naming Conventions
| Element | Convention | Example |
|---------|-----------|---------|
| Modules | snake_case.py | `model_trainer.py` |
| Classes | PascalCase | `TrainPipeline` |
| Functions | snake_case | `cross_sectional_config` |
| Constants | UPPER_SNAKE_CASE | `TRAIN_START` |
| Variables | snake_case | `best_score` |

### Dataclasses & Configuration
```python
from dataclasses import dataclass
from enum import Enum

@dataclass
class TaskConfig:
    train_start: str = "2021-01-01"
    n_estimators: int = 100

class TaskType(Enum):
    CROSS_SECTIONAL = "cross_sectional"
```

### Error Handling
- Use **specific exceptions**: `FileNotFoundError`, `RuntimeError`
- Wrap external calls (Qlib, model training) in try/except:
```python
try:
    train_df = dataset.prepare("train", col_set="feature")
except Exception as e:
    print(f"Warning: Could not load train data: {e}")
```
- **Fail fast** with `raise RuntimeError(...)` for unrecoverable states

---

## 3. Logging & Debugging

### Logging Pattern
```python
LOG_DIR = os.path.join(os.path.dirname(__file__), "log")
os.makedirs(LOG_DIR, exist_ok=True)

def log(msg):
    ts = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    line = f"[{ts}] {msg}"
    print(line)
    with open(os.path.join(LOG_DIR, f"log_{datetime.now().strftime('%Y%m%d')}.log"), 'a') as f:
        f.write(line + '\n')
```

### Debugging Workflow
1. Check logs in `log/` directory first
2. Check results in `reports/`
3. Run specific tests: `pytest tests/unit/test_*.py::TestClass::test_method`

---

## 4. Project Structure
```
trading_system/
├── factors/              # Factor definitions
│   ├── alpha_pulse.py   # AlphaPulseGenerator (first wave)
│   ├── quant_edge.py    # QuantEdgeGenerator (second wave)
│   ├── rsrs.py          # RSRS factor family
│   ├── evaluator.py     # Factor evaluation
│   ├── flipper.py       # Factor flipping
│   ├── dedup.py        # Deduplication
│   └── state.py        # Market state classification
├── models/             # Model implementations
├── pipeline.py         # Training pipeline
├── model_trainer.py    # Model training
├── qlib_setup.py      # Qlib initialization
└── config.py          # Configuration classes
cli/                   # CLI entry points
tests/                 # Test suite
reports/               # Evaluation results (CSV + Markdown)
log/                   # Execution logs
scripts/               # Utility scripts
```

---

## 5. Factor Library Names

### AlphaPulse (First Wave)
- Replaces: `CustomFactors`
- File: `trading_system/factors/alpha_pulse.py`
- Contains: Momentum, Volatility, Volume-Price Cooperation, Relative Strength, MA Deviation, A-share specific (overnight/intraday), Turnover

### QuantEdge (Second Wave)
- Replaces: `NewFactorGroups`
- File: `trading_system/factors/quant_edge.py`
- Contains: Residual, Liquidity/Illiquidity, Idiosyncratic Risk, Behavioral Salience, Fundamental (if data available)

### Usage
```python
# Recommended (new names)
from trading_system.factors.alpha_pulse import AlphaPulseGenerator
from trading_system.factors.quant_edge import QuantEdgeGenerator

# Backward compatible (old names still work)
from trading_system.factors.custom_factors import CustomFactorGenerator
from trading_system.factors.new_factor_groups import NewFactorGenerator
```

---

## 6. Key References

### Best Performing Factors
| Factor | RankIC_IR | Description |
|--------|----------|-------------|
| MADIST20 | 42.33 | MA deviation 20-day |
| GOLDEN_REV | 23.60 | A-share overnight/intraday split |
| MOM10 | 26.63 | 10-day momentum |
| IND_NEUTRAL_REV_10 | 0.15 | Industry neutral reversal |
| ILLIQ_Z_60 | 0.15 | Standardized illiquidity 60-day |
| SKEW_RET_60 | 0.15 | Return skewness 60-day |

### Important Notes
- **RSRS factors**: Good in single-factor evaluation but NOT effective in LGBM model
- **AlphaPulse alone can beat Alpha158+AlphaPulse+RSRS** in LGBM training
- **QuantEdge adds incremental value** when combined with AlphaPulse + Alpha158
- **Dedup is harmful** for AlphaPulse + QuantEdge combination - do NOT use
- Use `FactorEvaluator` from `trading_system.factors.evaluator` for factor analysis
- Results saved to `reports/*.csv`, logs saved to `log/*.log`

### Best LGBM Configuration
- Market: CSI300
- Training: 2021-01-01 to 2023-12-31
- Validation: 2024-01-01 to 2024-12-31
- Best combination: Alpha158 + AlphaPulse + QuantEdge (RankIC ~0.032)

### Final Stage Strategy Decision (2026-10-01)
- The project owner selected `T3_C1_BREACH_ONLY_CONCENTRATION_GUARD` as the final strategy architecture.
- Its frozen stack is Alpha158 + AMIHUD20 + IVOL20 with LightGBM Regression; see `docs/strategy/final-stage-selection.md` for the source run and exact metrics.
- Keep the Round 3 S8 result as FAIL: the guard observes a breach at the official close and fills at that same close. T3 is selected, but live deployment readiness remains BLOCKED by this execution-timing defect.
- `STAGE1_RISK_CONTROL_ACTIVITY_EXCEPTION = TRUE`; the strict 2–4 actual-orders/month target remains FAIL.
- Do not infer production promotion from this selection. Production aliases remain unchanged; the research program is closed with no Round 4.
- The older factor-performance table above is historical and does not define the current strategy stack.
- Operational code is `cli/t3.py`, `trading_system/t3_model.py`, and `trading_system/t3_daily.py`. It emits next-open instructions and records fills; it does not place broker orders. The historical S8 gate and new operational timing must not be conflated.
