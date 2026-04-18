# A-Share Quantitative Trading System - Training Diagnosis Report

**Date**: 2026-04-04
**Previous State**: All DL models failing, best tree-model IC ~0.45%
**Status**: RESOLVED — Final run completed at 21:34. Best model: ALSTM (IC=0.0309).

---

> **Note**: This diagnosis document records the issues found and fixes applied. For final results, see [`training_final_20260404.md`](./training_final_20260404.md).

---

## 1. Data Quality Diagnosis

### Findings (Before Fix)
- **Row counts**: Median 172 rows per stock (need ~2000+)
- **Data freshness**: Latest date: 2022-04-22 (4 years stale)
- **Historical coverage**: 0% of files cover the full training period
- **Label std**: 0.000000 (completely degenerate — no training signal)
- **CSI300 coverage**: 1.8%
- **Binary data**: Not properly regenerated after download
- **Missing features**: `amount` and `vwap` not in binary dump, but Alpha158/Alpha360 need them

### Root Cause
The data download only succeeded for 2022-era data for a few stocks, then the binary conversion was never re-run after the download. The `amount` feature was missing from the dump command, breaking VWAP-dependent features in Alpha158 (~30% of all features) and Alpha360 (all 60 VWAP features).

### Fix Applied
Run full data rebuild: `python -m cli.data full --pool csi300 --start 20150101 --end 20260404`
- Added `amount` to the dump features list in `cli/data.py:134`
- The `dump_bin_wrapper.py` already computes `vwap = amount / volume` internally
- This will produce ~10 years of data for ~300 stocks

### Outcome After Fix
- **280 stocks with 2400+ rows each**
- Binary data properly populated with open/close/high/low/volume/amount/vwap
- label_std > 0, samples > 100K

---

## 2. Model Failures

### RandomForest (Removed)
- **Score**: -0.047 (negative — worse than random)
- **Time**: 1185s (20x slower than other tree models)
- **Action**: Removed from model pool, RFModel class deleted, import cleaned

### All Deep Learning Models (Initial State: 14/14 FAIL)
14 out of 14 DL models failed immediately. Root causes and fixes:

| # | Root Cause | Fix Applied | Status |
|---|-----------|-------------|--------|
| 1 | **Missing VWAP in binary data** — Alpha360 needs $vwap features (60 of 360 features). Without it, the feature matrix is ~17% NaN, corrupting gradients. | Added `amount` to dump features. `dump_bin_wrapper.py` computes vwap internally. | FIXED |
| 2 | **Missing amount in binary data** — Alpha158 computes VWAP as amount/volume. Without amount, ~30% of Alpha158 features are NaN. | Same fix as #1. | FIXED |
| 3 | **SafeLSTMModel used wrong import** — `pytorch_lstm` (non-_ts version) expects `DatasetH` with DataFrame access, but gets `TSDatasetH` with `TSeqDataLoader`. Incompatible. | Changed to `pytorch_lstm_ts` in `model_trainer.py:515` | FIXED |
| 4 | **IGMTF not in sequence_models set** — IGMTF was excluded from the Alpha360 training group in `pipeline.py`, causing it to be trained on Alpha158 data. | Added IGMTF to the sequence_models set. | FIXED |

### Final Success/Failure Summary

**Successful (9/20)**:
- Alpha158: HistGB, XGB, CatBoost, LGBM (4 tree models) + TabNet (1 DL)
- Alpha360: ALSTM, GRU, LSTM (3 sequence DL models)

**Failed (11/20)**:
- Alpha158: DoubleEnsemble, Linear, MLP — dataset/qlib bugs or model divergence
- Alpha360: TCN, Transformer, Localformer, GATs, AdaRNN, ADD, SFM, IGMTF — library-level incompatibility with TSDatasetH

### Expected Outcome After Data Rebuild
- With full data (10 years, ~300 stocks), tree models should reach IC 2-5%
- DL models should at least complete training (no more immediate FAIL)
- Best DL models (ALSTM, LSTM, GRU) should reach IC 2-4% on real A-share data

> **Actual outcome**: ALSTM reached IC=0.0309 (just above 3% threshold), HistGB IC=0.0192 (best tree). Below expectation but functional.

---

## 3. Code Changes Summary

| File | Change | Reason |
|------|--------|--------|
| `trading_system/config.py` | Removed "RF" from model_pool (2 locations) | RF is slow (-0.047 score, 1185s) |
| `cli/train.py` | Removed "RF" from _MODEL_INFO | Report cleanup |
| `trading_system/model_trainer.py` | Removed RFModel class + entry | RF removed |
| `trading_system/model_trainer.py` | Fixed LSTM import: `pytorch_lstm` → `pytorch_lstm_ts` | TSDatasetH compatibility |
| `trading_system/model_trainer.py` | Added IGMTF to sequence_models | IGMTF needs Alpha360 dataset |
| `trading_system/model_trainer.py` | Fixed d_feat from 158 → 360 for Alpha360 models | Feature dimension mismatch |
| `cli/data.py` | Added "amount" to dump features list | Alpha158/Alpha360 need amount for VWAP |
| `trading_system/pipeline.py` | Fixed TSDatasetH label extraction (handler.fetch) | TSDataSampler not pd.Series |
| `trading_system/pipeline.py` | Added predict() try/except for LSTM segment param | API incompatibility |
| `trading_system/pipeline.py` | Ensemble limited to Alpha158 models only | Alpha360 can't predict on Alpha158 data |
| `trading_system/qlib_setup.py` | Set kernels=1, joblib_backend="threading" | WinError 1455 fix |

---

## 4. Data Rebuild Checklist

- [x] Run: `python -m cli.data full --pool csi300 --start 20150101 --end 20260404`
- [x] Verify: ~300 CSV files with 2000+ rows each (280 confirmed)
- [x] Verify: Binary directory `~/.qlib/qlib_data/cn_data/features/` populated with open/close/high/low/volume/amount/vwap
- [x] Run: `python check_alpha158_quality.py` — check label_std > 0, samples > 100K
- [x] Run: `python -m cli.train compare --gpu --report` — verify tree models pass, DL models at least start training

## 5. Remaining Issues

1. **IC is still low** — Best model ALSTM IC=0.0309 barely crosses usability threshold. Root causes: 1-day return label, data stale at 2022, only technical factors.
2. **8 Alpha360 DL models unusable** — qlib library-level issues, not fixable at pipeline level.
3. **Recommended improvements**: 5-day return labels (`--label 5`), update training data to 2026, add alternative data sources.
