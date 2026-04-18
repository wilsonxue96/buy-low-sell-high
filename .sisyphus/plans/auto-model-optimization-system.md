# Auto Model Optimization Quant Trading System

## TL;DR

> **Quick Summary**: Build 3 new Python scripts implementing AutoML model selection (LGBM/XGBoost/RandomForest) integrated with Backtrader for single-stock timing and weekly stock ranking systems.
>
> **Deliverables**:
> - `model_trainer.py` — AutoML trainer with model pool, validation-based best model selection
> - `single_stock_system.py` — Single stock (SH600519) timing with Backtrader backtest
> - `weekly_ranking_system.py` — CSI300 weekly ranking with Monday-buy-Friday-sell Backtrader strategy
> - `requirements.txt` — New dependencies (backtrader, xgboost, scikit-learn)
>
> **Estimated Effort**: Medium
> **Parallel Execution**: NO — sequential (trainer → single stock → weekly ranking, per task.md instruction)
> **Critical Path**: requirements.txt → model_trainer.py → single_stock_system.py → weekly_ranking_system.py

---

## Context

### Original Request
Build a dual-module quant trading system with automatic model optimization. The system must define a candidate model pool (LightGBM, XGBoost, RandomForest), train each, evaluate on validation set, and auto-select the best model for signal generation. Two sub-systems: single-stock timing (predict next-day return) and weekly stock ranking (predict 5-day return, Mon-buy-Fri-sell).

### Interview Summary
**Key Discussions**:
- Existing system uses only LightGBM via `trading_system/model.py` — new code is additive, not replacement
- Existing backtest is custom (NOT Backtrader) — Backtrader is entirely new
- Qlib binary data currently has only 2 trading days — data pipeline must run first
- Files go in project root as standalone scripts (per task.md)
- `model_trainer.py` must be built and tested first before the two systems (per task.md Section 5.3)

**Research Findings**:
- XGBModel: `qlib.contrib.model.xgboost.XGBModel` — accepts `**kwargs` for xgb.train params
- RandomForest: No Qlib built-in wrapper — must create custom class inheriting `qlib.model.base.Model`
- Single-stock dataset: Pass `instruments=["SH600519"]` directly in handler config (no instrument file needed)
- Prediction output: `pd.Series` with `MultiIndex([datetime, instrument])`
- Alpha158 may have degenerate features for single stock (rank features = constant) — acceptable for this use case

### Metis Review
**Identified Gaps** (addressed):
- Single-stock Alpha158 instrument handling: Use `instruments=["SH600519"]` list format in handler config
- Trading day holidays for Mon/Fri: Accept as known limitation (task.md doesn't require holiday-aware logic)
- Look-ahead bias: Signal on day T acts on day T+1 open — Backtrader strategy handles this naturally
- Hyperparameter tuning: OUT of scope — use fixed default params per model type
- Ensemble/stacking: OUT of scope — pick ONE best model only

---

## Work Objectives

### Core Objective
Create a reusable AutoML trainer module and two trading systems (single-stock timing + weekly ranking) that automatically select the best-performing model from a candidate pool using validation set evaluation.

### Concrete Deliverables
- `requirements.txt` — All new dependencies listed
- `model_trainer.py` — Model pool definition, training loop, validation evaluation, best model selection
- `single_stock_system.py` — End-to-end: data download → Qlib setup → AutoML → prediction → Backtrader backtest
- `weekly_ranking_system.py` — End-to-end: CSI300 data → AutoML (Rank IC) → weekly ranking → Backtrader strategy

### Definition of Done
- [ ] `python model_trainer.py` runs and prints model comparison table, returns best model
- [ ] `python single_stock_system.py` runs complete pipeline: download → train → predict → backtest → latest signal
- [ ] `python weekly_ranking_system.py` runs complete pipeline: download → train → predict → backtest → next week Top 3
- [ ] All scripts handle model failures gracefully (try-except per model)
- [ ] No changes to existing `trading_system/` or `cli/` modules

### Must Have
- Model pool with at least 3 candidates (LGBM, XGBoost, RandomForest)
- Auto-selection based on validation set performance (MSE/IC for timing, Rank IC for ranking)
- Error handling: try-except per model, skip failures, continue with remaining
- Backtrader integration for both systems
- Print model comparison scores
- Print latest prediction and trading recommendation

### Must NOT Have (Guardrails)
- No hyperparameter tuning (GridSearch, Optuna) — use fixed defaults
- No ensemble/stacking — pick ONE best model
- No modification of existing `trading_system/` or `cli/` files
- No visualization/chart generation — print results only
- No CLI argument parsing — hardcoded defaults for simplicity

---

## Verification Strategy

### Test Decision
- **Infrastructure exists**: YES (existing test framework at project level)
- **Automated tests**: None (per task.md — verification via execution)
- **Agent-Executed QA**: Run each script and verify output

### QA Policy
- Each task will be verified by running the script and checking output
- Evidence: terminal output captured to `.sisyphus/evidence/`

---

## Execution Strategy

### Sequential Execution (per task.md instruction)

```
Wave 1 (Foundation):
├── Task 1: Install dependencies + verify Qlib data
├── Task 2: Build model_trainer.py (AutoML core)
└── Task 3: Test model_trainer.py independently

Wave 2 (Single Stock System):
└── Task 4: Build single_stock_system.py (data → trainer → predict → Backtrader)

Wave 3 (Weekly Ranking System):
└── Task 5: Build weekly_ranking_system.py (CSI300 → trainer → ranking → Backtrader)

Wave FINAL:
└── Task 6: End-to-end verification of all 3 scripts
```

---

## TODOs

- [ ] 1. Install dependencies and verify Qlib data

  **What to do**:
  - Create `requirements.txt` in project root with: `backtrader>=1.9.76`, `xgboost>=1.7.0`, `scikit-learn>=1.0`
  - Verify these packages install in conda `trading` env: `pip install backtrader xgboost scikit-learn`
  - Verify Qlib binary data exists at `~/.qlib/qlib_data/cn_data/` — check calendar.txt has dates, check SH600519 features exist
  - If Qlib data is incomplete, note that `python -m cli.data full` must be run first

  **Must NOT do**:
  - Modify any existing Python files

  **Recommended Agent Profile**:
  - **Category**: `quick`
    - Reason: Simple dependency installation and data verification
  - **Skills**: []
  - **Skills Evaluated but Omitted**: None needed

  **Parallelization**:
  - **Can Run In Parallel**: NO
  - **Parallel Group**: Sequential (Task 1)
  - **Blocks**: Task 2
  - **Blocked By**: None

  **References**:
  **Pattern References**:
  - `trading_system/config.py:20-25` — `QLIB_DIR` path, verify data exists here
  - `cli/env.py` — Existing dependency check pattern (import each package, print version)

  **WHY Each Reference Matters**:
  - `config.py` — Know where Qlib data should be, verify it exists
  - `cli/env.py` — Follow same verification pattern for new dependencies

  **Acceptance Criteria**:
  - [ ] `requirements.txt` exists with backtrader, xgboost, scikit-learn
  - [ ] `pip install -r requirements.txt` succeeds in trading conda env
  - [ ] `python -c "import backtrader, xgboost, sklearn; print('OK')"` prints OK
  - [ ] Qlib data directory exists with calendar.txt and feature files

  **QA Scenarios**:

  ```
  Scenario: Dependencies install and import successfully
    Tool: Bash
    Preconditions: conda trading env activated
    Steps:
      1. pip install backtrader xgboost scikit-learn
      2. python -c "import backtrader as bt; import xgboost; from sklearn.ensemble import RandomForestRegressor; print('ALL OK')"
    Expected Result: Output contains "ALL OK"
    Failure Indicators: ImportError or ModuleNotFoundError
    Evidence: .sisyphus/evidence/task-1-deps.txt

  Scenario: Qlib data exists
    Tool: Bash
    Preconditions: Qlib data previously downloaded
    Steps:
      1. python -c "import os; d=os.path.expanduser('~/.qlib/qlib_data/cn_data'); print('calendar:', len(open(os.path.join(d,'calendars/day.txt')).readlines())); print('SH600519 exists:', os.path.exists(os.path.join(d,'features/SH600519/close.day.bin')))"
    Expected Result: calendar has >100 lines, SH600519 exists = True
    Failure Indicators: FileNotFoundError or empty calendar
    Evidence: .sisyphus/evidence/task-1-qlib-data.txt
  ```

  **Commit**: NO

---

- [x] 2. Build model_trainer.py (AutoML core)

  **What to do**:
  Create `model_trainer.py` in project root with:

  **2.1 Model Pool Definition**:
  ```python
  from qlib.contrib.model.gbdt import LGBModel
  from qlib.contrib.model.xgboost import XGBModel
  from qlib.model.base import Model
  from qlib.data.dataset.handler import DataHandlerLP
  import numpy as np
  import pandas as pd
  from sklearn.ensemble import RandomForestRegressor

  # Custom RandomForest wrapper for Qlib
  class RFModel(Model):
      def __init__(self, **kwargs):
          self._params = kwargs
          self.model = None

      def fit(self, dataset, reweighter=None):
          df_train, df_valid = dataset.prepare(
              ["train", "valid"],
              col_set=["feature", "label"],
              data_key=DataHandlerLP.DK_L,
          )
          x_train, y_train = df_train["feature"], df_train["label"]
          if y_train.values.ndim == 2 and y_train.values.shape[1] == 1:
              y_train = np.squeeze(y_train.values)
          self.model = RandomForestRegressor(**self._params)
          self.model.fit(x_train.values, y_train)
          return self

      def predict(self, dataset, segment="test"):
          if self.model is None:
              raise ValueError("Model not fitted!")
          x_test = dataset.prepare(segment, col_set="feature", data_key=DataHandlerLP.DK_I)
          return pd.Series(self.model.predict(x_test.values), index=x_test.index)
  ```

  **2.2 Model Pool Factory**:
  ```python
  def get_model_pool():
      """Return dict of {name: model_instance}"""
      return {
          "LightGBM": LGBModel(num_leaves=210, learning_rate=0.05, max_depth=8),
          "XGBoost": XGBModel(objective="reg:squarederror", eta=0.05, max_depth=8),
          "RandomForest": RFModel(n_estimators=100, max_depth=8, n_jobs=-1),
      }
  ```

  **2.3 Training & Evaluation Function**:
  ```python
  def train_and_select_best(dataset, eval_func, label_name="MSE"):
      """
      Train all models in pool, evaluate on validation set, return best.

      Args:
          dataset: Qlib DatasetH with train/valid/test segments
          eval_func: function(predictions, actual_labels) -> score (higher is better)
          label_name: name of metric for display

      Returns:
          (best_model, best_name, results_dict)
      """
      pool = get_model_pool()
      results = {}

      for name, model in pool.items():
          try:
              print(f"\n{'='*40}")
              print(f"Training {name}...")
              model.fit(dataset)
              pred = model.predict(dataset, segment="valid")

              # Get actual validation labels
              df_valid = dataset.prepare("valid", col_set="label", data_key=DataHandlerLP.DK_L)
              actual = df_valid.iloc[:, 0]  # first label column
              # Align indices
              common_idx = pred.index.intersection(actual.index)
              score = eval_func(pred.loc[common_idx], actual.loc[common_idx])

              results[name] = {"score": score, "model": model, "status": "OK"}
              print(f"  {name}: {label_name} = {score:.6f}")
          except Exception as e:
              results[name] = {"score": None, "model": None, "status": f"FAILED: {e}"}
              print(f"  {name}: FAILED — {e}")

      # Print comparison table
      print(f"\n{'='*60}")
      print(f"{'Model':<15} {'Status':<10} {label_name:<15}")
      print(f"{'-'*60}")
      for name, r in results.items():
          score_str = f"{r['score']:.6f}" if r['score'] is not None else "N/A"
          print(f"{name:<15} {r['status']:<10} {score_str:<15}")

      # Select best (highest score)
      valid_results = {k: v for k, v in results.items() if v["score"] is not None}
      if not valid_results:
          raise RuntimeError("All models failed to train. Check dependencies.")

      best_name = max(valid_results, key=lambda k: valid_results[k]["score"])
      best_model = valid_results[best_name]["model"]
      print(f"\nBest Model: {best_name} ({label_name}={valid_results[best_name]['score']:.6f})")

      return best_model, best_name, results
  ```

  **2.4 Evaluation Functions**:
  ```python
  from scipy.stats import pearsonr, spearmanr

  def mse_eval(pred, actual):
      """Negative MSE (so higher = better)"""
      return -np.mean((pred.values - actual.values) ** 2)

  def ic_eval(pred, actual):
      """Pearson IC (higher = better)"""
      corr, _ = pearsonr(pred.values, actual.values)
      return corr if not np.isnan(corr) else -999

  def rank_ic_eval(pred, actual):
      """Spearman Rank IC (higher = better)"""
      corr, _ = spearmanr(pred.values, actual.values)
      return corr if not np.isnan(corr) else -999
  ```

  **2.5 Main block for testing**:
  ```python
  if __name__ == "__main__":
      # Quick smoke test: train on single stock
      from trading_system.qlib_setup import init_qlib, create_alpha158_dataset
      init_qlib()

      dataset = create_alpha158_dataset(
          market="csi300",
          start_time="2018-01-01", end_time="2024-12-31",
          segments={
              "train": ("2018-01-01", "2022-12-31"),
              "valid": ("2023-01-01", "2023-12-31"),
              "test": ("2024-01-01", "2024-12-31"),
          }
      )

      best_model, best_name, results = train_and_select_best(dataset, mse_eval, "Neg MSE")
      print(f"\nSmoke test passed. Best: {best_name}")
  ```

  **Must NOT do**:
  - Add hyperparameter tuning (GridSearch, Optuna)
  - Create ensemble/stacking logic
  - Import from single_stock_system.py or weekly_ranking_system.py

  **Recommended Agent Profile**:
  - **Category**: `deep`
    - Reason: Core ML logic requiring understanding of Qlib model interfaces, sklearn wrapping, evaluation metrics
  - **Skills**: []
  - **Skills Evaluated but Omitted**: None needed

  **Parallelization**:
  - **Can Run In Parallel**: NO
  - **Parallel Group**: Sequential (Task 2)
  - **Blocks**: Task 3
  - **Blocked By**: Task 1

  **References**:
  **Pattern References**:
  - `trading_system/model.py:25-60` — StockPredictor training pattern (LGBModel.fit, pickle save)
  - `trading_system/qlib_setup.py:30-75` — create_alpha158_dataset() params and DatasetH construction
  - `trading_system/config.py:12-18` — TimeConfig date ranges (TRAIN/VALID/TEST splits)

  **API/Type References**:
  - `C:\Users\Wilson\.conda\envs\trading\lib\site-packages\qlib\contrib\model\gbdt.py:16-96` — LGBModel fit/predict interface
  - `C:\Users\Wilson\.conda\envs\trading\lib\site-packages\qlib\contrib\model\xgboost.py` — XGBModel (same interface as LGBModel)
  - `C:\Users\Wilson\.conda\envs\trading\lib\site-packages\qlib\model\base.py:30-70` — Model base class (fit/predict abstract)
  - `C:\Users\Wilson\.conda\envs\trading\lib\site-packages\qlib\contrib\model\linear.py:20-80` — sklearn wrapper pattern (fit uses dataset.prepare)

  **WHY Each Reference Matters**:
  - `model.py` — Shows exact LGBModel constructor params and fit() call pattern to reuse
  - `qlib_setup.py` — Shows how to create Alpha158 dataset with custom segments
  - `config.py` — Reference date ranges for train/valid/test
  - `gbdt.py` — Understand LGBModel.predict() returns pd.Series with MultiIndex
  - `xgboost.py` — XGBModel has identical interface to LGBModel
  - `base.py` — Model abstract class that RFModel must inherit from
  - `linear.py` — Working example of wrapping sklearn models for Qlib (dataset.prepare pattern)

  **Acceptance Criteria**:
  - [ ] `model_trainer.py` imports without error
  - [ ] `get_model_pool()` returns dict with 3 models (LGBM, XGB, RF)
  - [ ] `train_and_select_best()` trains all models with try-except, prints comparison table
  - [ ] RFModel class correctly wraps sklearn RandomForestRegressor
  - [ ] eval functions (mse_eval, ic_eval, rank_ic_eval) return correct scores

  **QA Scenarios**:

  ```
  Scenario: model_trainer imports and creates model pool
    Tool: Bash
    Preconditions: dependencies installed, Qlib data available
    Steps:
      1. python -c "from model_trainer import get_model_pool, train_and_select_best; pool = get_model_pool(); print(f'Models: {list(pool.keys())}')"
    Expected Result: Output "Models: ['LightGBM', 'XGBoost', 'RandomForest']"
    Failure Indicators: ImportError, AttributeError
    Evidence: .sisyphus/evidence/task-2-import.txt

  Scenario: Smoke test — train on CSI300 subset
    Tool: Bash
    Preconditions: Qlib data, dependencies installed
    Steps:
      1. python model_trainer.py
    Expected Result: Prints comparison table with scores, prints "Best Model: <name>"
    Failure Indicators: RuntimeError "All models failed", traceback
    Evidence: .sisyphus/evidence/task-2-smoke.txt
  ```

  **Commit**: YES
  - Message: `feat(automl): add model_trainer.py with AutoML model pool and selection`
  - Files: `model_trainer.py`

---

- [x] 3. Test model_trainer.py independently

  **What to do**:
  - Run `python model_trainer.py` smoke test (the `__main__` block)
  - Verify all 3 models train successfully (or at least 1 succeeds with error messages for failures)
  - Verify comparison table prints correctly
  - Verify best model is returned and can predict on test set
  - If any model fails due to missing package, install it or verify try-except catches it

  **Must NOT do**:
  - Modify model_trainer.py logic at this stage (only fix import errors)

  **Recommended Agent Profile**:
  - **Category**: `quick`
    - Reason: Simple execution and verification
  - **Skills**: []

  **Parallelization**:
  - **Can Run In Parallel**: NO
  - **Parallel Group**: Sequential (Task 3)
  - **Blocks**: Task 4
  - **Blocked By**: Task 2

  **References**:
  **Pattern References**:
  - `model_trainer.py` — The file just created in Task 2

  **Acceptance Criteria**:
  - [ ] `python model_trainer.py` completes without crash
  - [ ] At least one model trains successfully
  - [ ] Comparison table printed with scores
  - [ ] Best model returned and can `predict(dataset, segment="test")`

  **QA Scenarios**:

  ```
  Scenario: model_trainer.py smoke test passes
    Tool: Bash
    Preconditions: Task 2 complete, Qlib data available
    Steps:
      1. python model_trainer.py 2>&1
    Expected Result: Completes, prints table, prints "Smoke test passed. Best: <name>"
    Failure Indicators: Unhandled traceback, "All models failed"
    Evidence: .sisyphus/evidence/task-3-smoke-test.txt
  ```

  **Commit**: NO (verified in-place)

---

- [x] 4. Build single_stock_system.py

  **What to do**:
  Create `single_stock_system.py` in project root:

  **4.1 Data Download & Qlib Setup**:
  ```python
  import akshare as ak
  import pandas as pd
  import numpy as np
  import warnings
  warnings.filterwarnings("ignore")

  from trading_system.qlib_setup import init_qlib
  from model_trainer import train_and_select_best, mse_eval

  STOCK_CODE = "600519"  # 贵州茅台
  QLIB_CODE = "SH600519"
  ```

  **4.2 Download & Convert to Qlib**:
  - Use `trading_system.data_fetcher.download_all()` or `ak.stock_zh_a_hist()` for single stock
  - Convert to Qlib CSV format (already in `trading_system/data_fetcher.py`)
  - Dump to Qlib binary
  - Re-init Qlib to pick up new data

  **4.3 Create Single-Stock Dataset**:
  ```python
  from qlib.data.dataset import DatasetH
  from qlib.contrib.data.handler import Alpha158

  dataset = DatasetH(
      handler={
          "class": "Alpha158",
          "module_path": "qlib.contrib.data.handler",
          "kwargs": {
              "start_time": "2018-01-01",
              "end_time": "2024-12-31",
              "fit_start_time": "2018-01-01",
              "fit_end_time": "2022-12-31",
              "instruments": [QLIB_CODE],  # Single stock as list
              "label": ["Ref($close, -1)/$close - 1"],  # Next-day return
          },
      },
      segments={
          "train": ("2018-01-01", "2022-12-31"),
          "valid": ("2023-01-01", "2023-12-31"),
          "test": ("2024-01-01", "2024-12-31"),
      },
  )
  ```

  **4.4 AutoML Training**:
  - Call `train_and_select_best(dataset, mse_eval, "Neg MSE")`
  - Get best_model, best_name

  **4.5 Prediction**:
  ```python
  predictions = best_model.predict(dataset, segment="test")
  # predictions is pd.Series with MultiIndex [datetime, instrument]
  ```

  **4.6 Backtrader Integration**:
  ```python
  import backtrader as bt

  class AutoMLTimingStrategy(bt.Strategy):
      """Score > 0 buy, Score < 0 sell"""

      def __init__(self):
          self.signal = self.datas[0].signal  # Custom signal line
          self.order = None

      def next(self):
          if self.order:
              return  # Pending order

          score = self.signal[0]
          if not self.position:
              if score > 0:
                  self.order = self.buy()
          else:
              if score < 0:
                  self.order = self.close()

      def notify_order(self, order):
          if order.status in [order.Completed, order.Canceled, order.Margin]:
              self.order = None
  ```

  **4.7 Backtrader Execution**:
  - Load price data as `bt.feeds.PandasData`
  - Add signal as a custom line indicator or merge into DataFrame
  - Run cerebro, print results
  - Output latest prediction score and recommendation (BUY/HOLD/SELL)

  **Must NOT do**:
  - Add visualization charts — print only
  - Modify existing trading_system files
  - Add CLI argument parsing

  **Recommended Agent Profile**:
  - **Category**: `deep`
    - Reason: Complex integration of Qlib dataset → AutoML → Backtrader requiring understanding of multiple frameworks
  - **Skills**: []
  - **Skills Evaluated but Omitted**: None needed

  **Parallelization**:
  - **Can Run In Parallel**: NO
  - **Parallel Group**: Sequential (Task 4)
  - **Blocks**: Task 5
  - **Blocked By**: Task 3

  **References**:
  **Pattern References**:
  - `trading_system/data_fetcher.py:150-200` — download_all() and transform_to_qlib_csv() for single stock download pattern
  - `trading_system/data_fetcher.py:300-350` — dump_to_binary() for Qlib binary conversion
  - `trading_system/model.py:50-80` — StockPredictor.predict() returning pd.Series, get_top_predictions() filtering
  - `trading_system/backtest.py:20-100` — run_backtest() position tracking pattern (reference only, not reuse)
  - `model_trainer.py` — train_and_select_best() function interface

  **API/Type References**:
  - `trading_system/config.py:DataConfig.RAW_DIR` — raw_stock_data/ path
  - `trading_system/config.py:DataConfig.QLIB_CSV_DIR` — qlib_csv_data/ path
  - `trading_system/utils.py:code_to_qlib()` — Convert "600519" to "SH600519"

  **External References**:
  - Backtrader docs: `https://www.backtrader.com/docu/quickstart/quickstart/` — Basic strategy and cerebro setup
  - Backtrader feeds: `bt.feeds.PandasData` — Load DataFrame as Backtrader data feed

  **WHY Each Reference Matters**:
  - `data_fetcher.py` — Reuse download pattern: ak.stock_zh_a_hist() for single stock, CSV conversion
  - `config.py` — Know where to save raw CSV and Qlib CSV
  - `model.py` — Understand prediction output format (pd.Series with MultiIndex)
  - `model_trainer.py` — Use train_and_select_best() with mse_eval
  - Backtrader docs — Understand bt.Strategy subclass, cerebro.add_data, cerebro.run pattern

  **Acceptance Criteria**:
  - [ ] Downloads SH600519 data via AkShare (6 years)
  - [ ] Converts to Qlib binary format
  - [ ] Creates single-stock Alpha158 dataset with custom label
  - [ ] AutoML selects best model, prints comparison table
  - [ ] Backtrader runs backtest on test period
  - [ ] Prints: total return, max drawdown, final portfolio value
  - [ ] Prints: latest prediction score + action (BUY/HOLD/SELL)

  **QA Scenarios**:

  ```
  Scenario: Single stock system end-to-end
    Tool: Bash
    Preconditions: Qlib data, dependencies, model_trainer.py working
    Steps:
      1. python single_stock_system.py 2>&1
    Expected Result: Completes without crash, prints model comparison, backtest results, latest signal
    Failure Indicators: Unhandled traceback, no backtest output
    Evidence: .sisyphus/evidence/task-4-single-stock.txt

  Scenario: Latest prediction output format
    Tool: Bash
    Preconditions: single_stock_system.py ran successfully
    Steps:
      1. python single_stock_system.py 2>&1 | grep -i "recommendation\|latest\|signal\|score"
    Expected Result: Output contains date, score value, and BUY/HOLD/SELL recommendation
    Failure Indicators: No recommendation line in output
    Evidence: .sisyphus/evidence/task-4-signal-output.txt
  ```

  **Commit**: YES
  - Message: `feat(automl): add single_stock_system.py with Backtrader timing backtest`
  - Files: `single_stock_system.py`

---

- [x] 5. Build weekly_ranking_system.py

  **What to do**:
  Create `weekly_ranking_system.py` in project root:

  **5.1 Data Download & Qlib Setup**:
  ```python
  from trading_system.qlib_setup import init_qlib
  from trading_system.data_fetcher import get_csi300_codes, download_all, transform_to_qlib_csv, dump_to_binary
  from model_trainer import train_and_select_best, rank_ic_eval
  import warnings
  warnings.filterwarnings("ignore")
  ```

  **5.2 Dataset with 5-Day Return Label**:
  ```python
  dataset = DatasetH(
      handler={
          "class": "Alpha158",
          "module_path": "qlib.contrib.data.handler",
          "kwargs": {
              "start_time": "2018-01-01",
              "end_time": "2024-12-31",
              "fit_start_time": "2018-01-01",
              "fit_end_time": "2022-12-31",
              "instruments": "csi300",
              "label": ["Ref($close, -5)/Ref($open, -1) - 1"],  # 5-day return
          },
      },
      segments={
          "train": ("2018-01-01", "2022-12-31"),
          "valid": ("2023-01-01", "2023-12-31"),
          "test": ("2024-01-01", "2024-12-31"),
      },
  )
  ```

  **5.3 AutoML with Rank IC**:
  - Call `train_and_select_best(dataset, rank_ic_eval, "Rank IC")`
  - Rank IC = Spearman correlation between predicted and actual ranks

  **5.4 Backtrader Weekly Strategy**:
  ```python
  import backtrader as bt
  from datetime import datetime

  class WeeklyRankStrategy(bt.Strategy):
      """Monday buy top 3, Friday sell all"""

      params = dict(predictions=None, top_n=3)

      def __init__(self):
          self.predictions = self.params.predictions  # dict of {date: {code: score}}
          self.pending_order = None

      def next(self):
          dt = self.datas[0].datetime.date(0)
          weekday = dt.weekday()

          # Friday (4): sell all
          if weekday == 4:
              for d in self.datas:
                  if self.getposition(d).size > 0:
                      self.sell(data=d)

          # Monday (0): buy top 3
          if weekday == 0:
              date_str = dt.strftime("%Y-%m-%d")
              if date_str in self.predictions:
                  scores = self.predictions[date_str]
                  # Filter: skip limit-up (open==high==low==close) and suspended (volume==0)
                  filtered = {}
                  for d in self.datas:
                      code = d._name
                      if code in scores:
                          if d.volume[0] > 0 and not (d.open[0] == d.high[0] == d.low[0] == d.close[0]):
                              filtered[code] = scores[code]
                  # Buy top N
                  top_codes = sorted(filtered, key=filtered.get, reverse=True)[:self.params.top_n]
                  for d in self.datas:
                      if d._name in top_codes and self.getposition(d).size == 0:
                          self.buy(data=d)
  ```

  **5.5 Output Next Week Top 3**:
  - Use best_model to predict on latest test date
  - Rank all stocks by score, filter suspended/limit-up
  - Print top 3 with stock codes and scores

  **Must NOT do**:
  - Add visualization — print only
  - Modify existing files
  - Add holiday-aware logic (accept as limitation)

  **Recommended Agent Profile**:
  - **Category**: `deep`
    - Reason: Complex multi-stock Backtrader integration with weekly rebalancing logic
  - **Skills**: []
  - **Skills Evaluated but Omitted**: None needed

  **Parallelization**:
  - **Can Run In Parallel**: NO
  - **Parallel Group**: Sequential (Task 5)
  - **Blocks**: Task 6
  - **Blocked By**: Task 4

  **References**:
  **Pattern References**:
  - `trading_system/data_fetcher.py:40-60` — get_csi300_codes() returns list of stock codes
  - `trading_system/data_fetcher.py:60-140` — parse_pool() and download_all() for batch download
  - `trading_system/data_fetcher.py:200-280` — transform_to_qlib_csv() and dump_to_binary() for batch conversion
  - `trading_system/model.py:90-120` — get_top_predictions() ranking pattern (nlargest/top_n)
  - `model_trainer.py` — train_and_select_best() with rank_ic_eval

  **API/Type References**:
  - `trading_system/signals.py:40-60` — Detect limit-up/down and suspended stocks pattern

  **WHY Each Reference Matters**:
  - `data_fetcher.py` — Reuse existing batch download pipeline for CSI300
  - `model.py` — Reference stock ranking pattern (sort by score descending)
  - `signals.py` — Reference pattern for filtering suspended/limit-up stocks
  - `model_trainer.py` — Use train_and_select_best() with rank_ic_eval

  **Acceptance Criteria**:
  - [ ] Downloads/uses CSI300 data
  - [ ] Creates dataset with 5-day return label
  - [ ] AutoML selects best model using Rank IC
  - [ ] Backtrader runs Monday-buy-Friday-sell strategy on test period
  - [ ] Prints: total return, max drawdown
  - [ ] Prints: next Monday's Top 3 stock recommendations with scores
  - [ ] Filters suspended/limit-up stocks from recommendations

  **QA Scenarios**:

  ```
  Scenario: Weekly ranking system end-to-end
    Tool: Bash
    Preconditions: CSI300 Qlib data available, model_trainer.py working
    Steps:
      1. python weekly_ranking_system.py 2>&1
    Expected Result: Completes, prints model comparison, backtest results, next week Top 3
    Failure Indicators: Unhandled traceback, no ranking output
    Evidence: .sisyphus/evidence/task-5-weekly-ranking.txt

  Scenario: Top 3 recommendations format
    Tool: Bash
    Preconditions: weekly_ranking_system.py ran successfully
    Steps:
      1. python weekly_ranking_system.py 2>&1 | grep -i "top\|recommend\|next week"
    Expected Result: Output lists 3 stock codes with scores
    Failure Indicators: No recommendation or fewer than 3 stocks
    Evidence: .sisyphus/evidence/task-5-top3.txt
  ```

  **Commit**: YES
  - Message: `feat(automl): add weekly_ranking_system.py with Backtrader Mon-Fri strategy`
  - Files: `weekly_ranking_system.py`

---

- [x] 6. End-to-end verification

  **What to do**:
  - Run all 3 scripts sequentially:
    1. `python model_trainer.py`
    2. `python single_stock_system.py`
    3. `python weekly_ranking_system.py`
  - Verify each produces expected output
  - Verify no existing files were modified: `git diff` should show only new files

  **Must NOT do**:
  - Modify any files

  **Recommended Agent Profile**:
  - **Category**: `quick`
    - Reason: Verification run

  **Parallelization**:
  - **Can Run In Parallel**: NO
  - **Parallel Group**: Sequential (Task 6, final)
  - **Blocks**: None
  - **Blocked By**: Task 5

  **References**:
  - All 3 scripts

  **Acceptance Criteria**:
  - [ ] All 3 scripts run without crash
  - [ ] Each script prints model comparison table
  - [ ] single_stock_system.py prints backtest + latest signal
  - [ ] weekly_ranking_system.py prints backtest + Top 3
  - [ ] `git diff` shows only new files (model_trainer.py, single_stock_system.py, weekly_ranking_system.py, requirements.txt)

  **QA Scenarios**:

  ```
  Scenario: Full pipeline verification
    Tool: Bash
    Preconditions: All tasks 1-5 complete
    Steps:
      1. python model_trainer.py 2>&1 | tail -5
      2. python single_stock_system.py 2>&1 | tail -10
      3. python weekly_ranking_system.py 2>&1 | tail -10
    Expected Result: Each script completes and shows expected output sections
    Failure Indicators: Any script crashes
    Evidence: .sisyphus/evidence/task-6-full-verify.txt
  ```

  **Commit**: NO (final verification only)

---

## Final Verification Wave

- [x] F1. **Plan Compliance Audit** — `oracle`
  Verify all 3 scripts exist, each has model pool with 3+ models, try-except per model, prints comparison table. Verify no existing files modified.

- [x] F2. **Code Quality Review** — `unspecified-high`
  Check: no `as any`, no empty catches, no unused imports, proper error messages when all models fail.

- [x] F3. **Real Manual QA** — `unspecified-high`
  Run each script end-to-end. Verify output format matches task.md requirements.

---

## Commit Strategy

- **1-3**: No commits (setup and testing)
- **4**: `feat(automl): add single_stock_system.py with Backtrader timing backtest`
- **5**: `feat(automl): add weekly_ranking_system.py with Backtrader Mon-Fri strategy`

---

## Success Criteria

### Verification Commands
```bash
# Dependencies
pip install -r requirements.txt

# Model trainer test
python model_trainer.py

# Single stock system
python single_stock_system.py

# Weekly ranking system
python weekly_ranking_system.py
```

### Final Checklist
- [ ] Model pool has 3+ candidates (LGBM, XGB, RF)
- [ ] Auto-selection picks best model based on validation metrics
- [ ] Error handling: try-except per model, skips failures
- [ ] Single stock: downloads data → trains → predicts → Backtrader backtest → latest signal
- [ ] Weekly ranking: CSI300 → trains (Rank IC) → predicts → Backtrader Mon-Fri → Top 3
- [ ] No existing files modified
- [ ] All scripts runnable independently
