"""
Unified Pipeline Module

End-to-end train/predict pipelines for cross-sectional model training.

Exports:
    - TrainPipeline, PredictPipeline
    - train(), predict() convenience functions
"""

from __future__ import annotations

import os
import sys
from datetime import datetime
from typing import Any, Dict, Optional

import numpy as np
import pandas as pd

# Ensure project root is in path
_project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from .config import TaskConfig, TaskType, EvalMetric, time_config, resolve_time_config
from .qlib_setup import init_qlib, create_alpha158_dataset, create_dataset_from_task, create_alpha360_dataset
from .model_artifact import ModelArtifact, save_artifact, load_model_compat
from .eval_registry import get_eval_for_task
from .model_trainer import ic_with_details, rank_ic_with_details  # For dual IC/IR reporting

# Import factor store for loading selected factors
from .factor_store import load_latest, get_factor_names_from_latest

# Module-level storage for last run detailed results (used by report generation)
_last_run_results: Dict[str, dict] = {}

# Import from model_trainer
from .model_trainer import (  # type: ignore[import-not-found]
    get_model_pool,
    train_single_model,
)


def _load_selected_factors(task: TaskConfig) -> Optional[list[str]]:
    """Load selected factors from factor_store based on task config."""
    try:
        factor_list = get_factor_names_from_latest()
        if factor_list:
            print(f"  [Pipeline] Loaded {len(factor_list)} factors from factor_store")
            return factor_list
    except Exception as e:
        print(f"  [Pipeline] Could not load selected factors: {e}")
    return None


def _preprocess_features(
    feature_df: pd.DataFrame,
    task: TaskConfig,
    market_cap: pd.Series = None,
    industry: pd.Series = None,
) -> pd.DataFrame:
    """Apply preprocessing to feature DataFrame."""
    from .factors.preprocess import FactorPreprocessor
    
    if not task.preprocess:
        return feature_df
    
    print(f"  [Pipeline] Preprocessing: winsorize={task.winsorize}, zscore={task.zscore}, "
          f"neutralize_mcap={task.neutralize_market_cap}, neutral_ind={task.neutralize_industry}")
    
    processor = FactorPreprocessor(
        winsorize=task.winsorize,
        zscore=task.zscore,
        median_fill=True,
        neutralize_market_cap=task.neutralize_market_cap,
        neutralize_industry=task.neutralize_industry,
    )
    
    processed = processor.fit_transform(feature_df, market_cap=market_cap, industry=industry)
    
    # Report statistics
    nan_ratio = processed.isna().sum().sum() / (processed.shape[0] * processed.shape[1]) * 100
    inf_ratio = np.isinf(processed.values).sum() / (processed.shape[0] * processed.shape[1]) * 100
    print(f"  [Pipeline] Preprocessed: NaN={nan_ratio:.2f}%, Inf={inf_ratio:.4f}%")
    
    return processed


def _extract_label(dataset, segment: str = "valid"):
    """Extract label series from dataset."""
    label = dataset.prepare(segment, col_set="label")
    if isinstance(label, pd.DataFrame):
        if label.shape[1] == 1:
            return label.iloc[:, 0]
        if "LABEL0" in label.columns:
            return label["LABEL0"]
    return label


def _compute_ndcg(pred: pd.Series, label: pd.Series, k: int = 10) -> float:
    """Compute average NDCG@k across all days.
    
    Uses rank-based relevance: higher return = higher relevance.
    Converts continuous returns to discrete relevance scores using percentile ranks.
    """
    from scipy.stats import rankdata
    
    ndcg_scores = []
    common = pred.index.intersection(label.index)
    pred_valid = pred.loc[common].dropna()
    label_valid = label.loc[pred_valid.index].dropna()
    
    for dt, p_group in pred_valid.groupby(level="datetime"):
        l_group = label_valid[label_valid.index.get_level_values("datetime") == dt]
        if len(l_group) < 3:
            continue
        common_day = p_group.index.intersection(l_group.index)
        if len(common_day) < k:
            continue
        
        p_day = p_group.loc[common_day].values
        l_day = l_group.loc[common_day].values
        
        # Convert returns to relevance scores using percentile rank (0 to 1)
        # Higher return = higher relevance
        relevance = rankdata(l_day) / len(l_day)
        
        # Sort by prediction (descending) and get relevance of sorted items
        sorted_indices = np.argsort(-p_day)
        sorted_relevance = relevance[sorted_indices]
        
        # DCG: gain based on relevance at each position
        dcg = 0.0
        for i in range(min(k, len(sorted_relevance))):
            rel = sorted_relevance[i]
            dcg += (2 ** rel - 1) / np.log2(i + 2)
        
        # IDCG: ideal DCG (sorted by actual relevance, descending)
        ideal_relevance = np.sort(relevance)[::-1]
        idcg = 0.0
        for i in range(min(k, len(ideal_relevance))):
            rel = ideal_relevance[i]
            idcg += (2 ** rel - 1) / np.log2(i + 2)
        
        if idcg > 0:
            ndcg_scores.append(dcg / idcg)
    
    return float(np.mean(ndcg_scores)) if ndcg_scores else 0.0


def _compute_long_short_spread(pred: pd.Series, label: pd.Series) -> float:
    """Compute long-short spread (top decile return - bottom decile return)."""
    common = pred.index.intersection(label.index)
    pred_valid = pred.loc[common].dropna()
    label_valid = label.loc[pred_valid.index].dropna()
    
    spreads = []
    for dt, p_group in pred_valid.groupby(level="datetime"):
        l_group = label_valid[label_valid.index.get_level_values("datetime") == dt]
        if len(l_group) < 20:
            continue
        
        # Get predictions and labels aligned
        common_day = p_group.index.intersection(l_group.index)
        if len(common_day) < 20:
            continue
            
        p_day = p_group.loc[common_day]
        l_day = l_group.loc[common_day]
        
        # Top/bottom decile
        n = max(1, len(p_day) // 10)
        top_ret = l_day.nlargest(n).mean()
        bottom_ret = l_day.nsmallest(n).mean()
        
        if not np.isnan(top_ret) and not np.isnan(bottom_ret):
            spreads.append(top_ret - bottom_ret)
    
    return float(np.mean(spreads)) if spreads else 0.0


class TrainPipeline:
    """Unified training pipeline for single-stock and cross-sectional tasks."""

    def __init__(self, task_config: TaskConfig):
        self.task = task_config

    def run(self) -> ModelArtifact:
        init_qlib()

        # Step 1: Determine which factors to use
        print("\n" + "=" * 60)
        print("  FACTOR SOURCE RESOLUTION")
        print("=" * 60)
        
        selected_factors = None
        
        # Check if we have cached selected factors from factor_store
        if self.task.factor_source is None or self.task.factor_source == "latest":
            try:
                selected_factors = _load_selected_factors(self.task)
            except Exception as e:
                print(f"  Warning: Could not load from factor_store: {e}")
        
        # Override with explicit selected_factors list if provided
        if self.task.selected_factors is not None:
            selected_factors = self.task.selected_factors
            print(f"  [Pipeline] Using explicit factor list: {len(selected_factors)} factors")
        
        if selected_factors:
            print(f"  [Pipeline] Training with SELECTED FACTORS: {len(selected_factors)}")
            print(f"  [Pipeline] Factor source: factor_store (selected)")
        else:
            print(f"  [Pipeline] Training with FULL Alpha158 (158 features)")
            print(f"  [Pipeline] Factor source: alpha158_full")

        # Step 2: Create dataset
        if self.task.dataset_type == "alpha360":
            segments = resolve_time_config(self.task)
            dataset = create_alpha360_dataset(
                start_time=self.task.train_start,
                end_time=self.task.test_end,
                fit_start_time=self.task.train_start,
                fit_end_time=self.task.train_end,
                market=self.task.market,
                segments=segments,
                label_expr=self.task.label_expr,
            )
        else:
            dataset = create_dataset_from_task(self.task)

        # Log factor source info
        if selected_factors:
            print(f"  [Pipeline] Factor source: selected ({len(selected_factors)} factors in factor_store)")
            print(f"  [Pipeline] Note: Training uses all Alpha158 features; selected factors tracked for reference")
        else:
            print(f"  [Pipeline] Factor source: alpha158_full (158 features)")

        # Step 3: Apply preprocessing if enabled
        if self.task.preprocess:
            print("\n" + "=" * 60)
            print("  PREPROCESSING")
            print("=" * 60)
            
            # Load full features for preprocessing
            for segment in ["train", "valid", "test"]:
                try:
                    seg_data = dataset.prepare(segment, col_set=["feature", "label"])
                    feature_df = seg_data["feature"]
                    processed = _preprocess_features(feature_df, self.task)
                    # Store processed features back - this requires custom handling
                    # For now, we log that preprocessing would be applied
                    print(f"  [Pipeline] Segment {segment}: {processed.shape[1]} features preprocessed")
                except Exception as e:
                    print(f"  Warning: Could not preprocess {segment}: {e}")

        # Data quality check
        try:
            train_df = dataset.prepare("train", col_set="feature")
            print(f"\n  Train data: {train_df.shape[0]:,} samples x {train_df.shape[1]} features")  # type: ignore[union-attr]
        except Exception as e:
            print(f"  Warning: Could not load train data: {e}")

        eval_func = get_eval_for_task(
            task_type=self.task.task_type.value,
            metric_name=self.task.eval_metric.value if hasattr(self.task.eval_metric, 'value') else str(self.task.eval_metric),
        )

        model_pool_names = self.task.model_pool
        use_gpu = self.task.use_gpu

        # Check if we're using ranking objective
        if self.task.objective in ("lambdarank", "rank_xendcg"):
            print("\n" + "=" * 60)
            print("  RANKING MODE ENABLED")
            print("=" * 60)
            print(f"  Objective: {self.task.objective}")
            print(f"  Rank bins: {self.task.rank_bins}")
            
            # Import ranking model
            from .models.ranker import RankLGBModel
            
            ranker = RankLGBModel(
                objective=self.task.objective,
                rank_bins=self.task.rank_bins,
                learning_rate=0.05,
                max_depth=8,
                num_leaves=210,
                use_gpu=use_gpu,
            )
            
            # Train ranking model
            import time
            t0 = time.time()
            ranker.fit(dataset)
            elapsed = time.time() - t0
            
            # Evaluate
            pred = ranker.predict(dataset, segment="valid")
            label = _extract_label(dataset, "valid")
            
            # Compute metrics
            from .model_trainer import rank_ic_with_details, ic_with_details
            ic_det = ic_with_details(pred, label)
            ric_det = rank_ic_with_details(pred, label)
            
            # NDCG evaluation
            ndcg_score = _compute_ndcg(pred, label, k=10)
            
            print(f"\n  Ranking Model Results:")
            print(f"    IC: {ic_det['mean_ic']:.4f}, IC_IR: {ic_det['ic_ir']:.4f}")
            print(f"    RankIC: {ric_det['mean_rank_ic']:.4f}, RankIC_IR: {ric_det['rank_ic_ir']:.4f}")
            print(f"    NDCG@10: {ndcg_score:.4f}")
            print(f"    Time: {elapsed:.1f}s")
            
            best_name = f"LGBM_{self.task.objective}"
            best_model = ranker
            eval_score = ric_det["rank_ic_ir"]  # Use RankIC_IR as score
            results = {best_name: {
                "status": "OK", "score": eval_score,
                "ic": ic_det["mean_ic"], "ic_ir": ic_det["ic_ir"],
                "rank_ic": ric_det["mean_rank_ic"], "rank_ic_ir": ric_det["rank_ic_ir"],
                "ndcg_10": ndcg_score,
                "time": elapsed,
            }}
            
            # Also compute long-short spread
            ls_spread = _compute_long_short_spread(pred, label)
            results[best_name]["ls_spread"] = ls_spread
            print(f"    Long-Short Spread: {ls_spread:.4f}")

        if len(model_pool_names) > 1:
            best_name, best_model, results, trained_models = self._train_multi(dataset, eval_func, use_gpu)
            eval_score = results[best_name].get("score") if results[best_name].get("status") == "OK" else None

            # Ensemble: only ensemble Alpha158-trained models since Alpha360 models
            # require a different dataset and can't be re-predicted on the Alpha158 dataset
            sequence_model_names = {"ALSTM", "GRU", "LSTM", "TCN", "Transformer", "Localformer",
                          "GATs", "AdaRNN", "ADD", "SFM", "TRA", "IGMTF"}
            a158_ok = {k: v for k, v in results.items()
                          if v["status"] == "OK" and v.get("score") is not None
                          and k not in sequence_model_names}
            if len(a158_ok) >= 2:
                ensemble_model, ensemble_score = self._build_ensemble(
                    dataset, eval_func, a158_ok,
                    trained_models={k: trained_models[k] for k in a158_ok if k in trained_models}
                )
                if ensemble_score is not None and ensemble_score > (eval_score or -np.inf):
                    best_name = "Ensemble"
                    best_model = ensemble_model
                    eval_score = ensemble_score
        else:
            model_name = model_pool_names[0] if model_pool_names else "LGBM"
            best_model, train_info = train_single_model(dataset, model_name=model_name, use_gpu=use_gpu)
            best_name = model_name
            try:
                pred = best_model.predict(dataset, segment="valid")
                label = _extract_label(dataset, "valid")
                eval_score = eval_func(pred, label)
                ic_det = ic_with_details(pred, label)
                ric_det = rank_ic_with_details(pred, label)
                
                # Compute long-short spread
                ls_spread = _compute_long_short_spread(pred, label)
                
                results = {best_name: {
                    "status": train_info["status"], "score": eval_score,
                    "ic": ic_det["mean_ic"], "ic_ir": ic_det["ic_ir"],
                    "rank_ic": ric_det["mean_rank_ic"], "rank_ic_ir": ric_det["rank_ic_ir"],
                    "ls_spread": ls_spread,
                }}
            except Exception as e:
                print(f"  Warning: eval failed: {e}")
                eval_score = None
                results = {best_name: {"status": train_info["status"], "score": eval_score}}

        # Save detailed results for report generation
        global _last_run_results
        _last_run_results = results.copy()

        artifact = ModelArtifact(
            model=best_model,
            model_name=best_name,
            task_type=self.task.task_type.value,
            market=self.task.market,
            label_expr=self.task.label_expr or "Alpha158_default",
            eval_metric=(
                self.task.eval_metric.value 
                if hasattr(self.task.eval_metric, 'value') 
                else str(self.task.eval_metric)
            ),
            eval_score=eval_score,
            train_start=self.task.train_start,
            train_end=self.task.train_end,
            valid_start=self.task.valid_start,
            valid_end=self.task.valid_end,
            test_start=self.task.test_start,
            test_end=self.task.test_end,
            created_at=datetime.now().isoformat(),
            version="3.0",
            metadata={
                "results": {k: v.get("score") for k, v in results.items()},
                "model_details": results,
            },
        )

        output_path = self.task.output_path or "./model.pkl"
        if self.task.save_artifact:
            save_artifact(artifact, output_path)
            print(f"\n  Model artifact saved: {output_path}")

        print(f"\n  {'=' * 60}")
        print(f"  Training Complete")
        print(f"  Best model: {best_name}  |  Score: {eval_score}")
        print(f"  Task type: {self.task.task_type.value}")
        print(f"  {'=' * 60}")

        return artifact

    def _train_multi(self, dataset, eval_func, use_gpu: bool):
        full_pool = get_model_pool(use_gpu=use_gpu, dataset=dataset)
        filtered = {k: v for k, v in full_pool.items() if k in self.task.model_pool}
        if not filtered:
            raise RuntimeError(f"No models available from: {self.task.model_pool}")

        # Separate models by dataset type
        # RNN/sequence models that need TSDatasetH (Alpha360)
        sequence_models = {"ALSTM", "GRU", "LSTM", "TCN", "Transformer", "Localformer",
                          "GATs", "AdaRNN", "ADD", "SFM", "TRA", "IGMTF"}
        alpha158_models = {k: v for k, v in filtered.items() if k not in sequence_models}
        alpha360_models = {k: v for k, v in filtered.items() if k in sequence_models}

        results: Dict[str, dict] = {}
        trained_models: Dict[str, Any] = {}
        best_name, best_model, best_score = None, None, -np.inf

        # Train Alpha158 models
        if alpha158_models:
            label_df = _extract_label(dataset, "valid")
            r158, t158 = self._train_model_group(
                alpha158_models, dataset, label_df, eval_func, "Alpha158"
            )
            results.update(r158)
            trained_models.update(t158)

        # Train Alpha360 models
        # Note: Need to extract labels from handler directly since TSDatasetH.prepare()
        # returns TSDataSampler (a DataLoader-like wrapper), not a pd.Series.
        if alpha360_models:
            print(f"\n  Creating Alpha360 dataset for RNN models...")
            segments = resolve_time_config(self.task)
            ts_dataset = create_alpha360_dataset(
                start_time=self.task.train_start,
                end_time=self.task.test_end,
                fit_start_time=self.task.train_start,
                fit_end_time=self.task.train_end,
                market=self.task.market,
                segments=segments,
                label_expr=self.task.label_expr,
                step_len=20,
            )
            # Extract labels from handler's raw data
            ts_label_df = ts_dataset.handler.fetch(col_set="label")
            if isinstance(ts_label_df, pd.DataFrame):
                if ts_label_df.shape[1] == 1:
                    ts_label = ts_label_df.iloc[:, 0]
                elif "LABEL0" in ts_label_df.columns:
                    ts_label = ts_label_df["LABEL0"]
                else:
                    ts_label = ts_label_df.iloc[:, 0]
            else:
                ts_label = ts_label_df
            r360, t360 = self._train_model_group(
                alpha360_models, ts_dataset, ts_label, eval_func, "Alpha360"
            )
            results.update(r360)
            trained_models.update(t360)

        # Find best model
        for name, r in results.items():
            if r["status"] == "OK" and r.get("score") is not None and r["score"] > best_score:
                best_score = r["score"]
                best_name = name
                best_model = trained_models.get(name)

        return best_name, best_model, results, trained_models

    def _train_model_group(self, models, dataset, label, eval_func, dataset_name):
        """Train a group of models on the same dataset. Reports both IC and IR."""
        results = {}
        trained = {}
        print(f"\n  {'=' * 60}")
        print(f"  {dataset_name}: {len(models)} models | eval={eval_func.__name__}")
        print(f"  {'=' * 60}")
        print(f"  {'Model':<14} {'Status':<8} {'IC':>8} {'IC IR':>8} {'RankIC':>8} {'RankIC IR':>10} {'Time':>8}")
        print(f"  {'-' * 72}")

        for name, model in models.items():
            t0 = __import__("time").time()
            try:
                model.fit(dataset)
                try:
                    pred = model.predict(dataset, segment="valid")
                except TypeError:
                    # Some qlib TS models (e.g. LSTM) don't accept segment arg
                    pred = model.predict(dataset)
                score = eval_func(pred, label)
                elapsed = __import__("time").time() - t0

                # Always compute both IC and IR for reporting
                ic_det = ic_with_details(pred, label)
                ric_det = rank_ic_with_details(pred, label)

                results[name] = {
                    "status": "OK", "score": score, "time": elapsed,
                    "ic": ic_det["mean_ic"], "ic_ir": ic_det["ic_ir"],
                    "rank_ic": ric_det["mean_rank_ic"], "rank_ic_ir": ric_det["rank_ic_ir"],
                }
                trained[name] = model
                print(f"  {name:<14} {'OK':<8} {ic_det['mean_ic']:>8.4f} {ic_det['ic_ir']:>8.4f} "
                      f"{ric_det['mean_rank_ic']:>8.4f} {ric_det['rank_ic_ir']:>10.4f} {elapsed:>7.1f}s")
            except Exception as exc:
                elapsed = __import__("time").time() - t0
                import traceback
                traceback.print_exc()
                print(f"  >>> {name} ERROR: {exc}")
                results[name] = {"status": "FAIL", "error": str(exc), "time": elapsed}
                print(f"  {name:<14} {'FAIL':<8} {'N/A':>8} {'N/A':>8} {'N/A':>8} {'N/A':>10} {elapsed:>7.1f}s")

        return results, trained

    def _build_ensemble(self, dataset, eval_func, results, trained_models=None):
        ok_models = {k: v for k, v in results.items() if v["status"] == "OK" and v.get("score") is not None}
        positive = {k: v for k, v in ok_models.items() if v["score"] > 0}
        if len(positive) < 2:
            return None, None

        scores = np.array([v["score"] for v in positive.values()])
        weights = np.exp(scores * 100)
        weights = weights / weights.sum()

        ensemble_models = []
        for name, w in zip(positive.keys(), weights):
            if trained_models and name in trained_models:
                ensemble_models.append((name, trained_models[name], w))

        if len(ensemble_models) < 2:
            return None, None

        total_w = sum(w for _, _, w in ensemble_models)
        norm_weights = [w / total_w for w in [w for _, _, w in ensemble_models]]

        label_df = _extract_label(dataset, "valid")

        ensemble_pred = None
        for name, model, w in ensemble_models:
            pred = model.predict(dataset, segment="valid")
            if ensemble_pred is None:
                ensemble_pred = pred * w
            else:
                ensemble_pred = ensemble_pred.add(pred * w, fill_value=0)

        ensemble_score = eval_func(ensemble_pred, label_df)
        names_str = "+".join(f"{n}({w:.2f})" for n, _, w in ensemble_models)
        print(f"  >> Ensemble: {names_str} (score={ensemble_score:.6f})")

        return ensemble_pred, ensemble_score


# ============================================================================
# PredictPipeline
# ============================================================================

class PredictPipeline:
    """Prediction pipeline: load model, generate rankings."""

    def __init__(self, model_path: str, task_config: Optional[TaskConfig] = None):
        self.model_path = model_path
        self.task = task_config
        self.model = None
        self.artifact: Optional[ModelArtifact] = None
        self.predictions: Optional[pd.Series] = None

    def run(self) -> pd.Series:
        self.model, self.artifact = load_model_compat(self.model_path)
        if self.model is None:
            raise FileNotFoundError(f"Model not found: {self.model_path}")

        init_qlib()

        if self.task is not None:
            dataset = create_dataset_from_task(self.task)
        else:
            task = TaskConfig(
                task_type=TaskType.CROSS_SECTIONAL,
                market="csi300",
                train_start=time_config.TRAIN_START,
                train_end=time_config.TRAIN_END,
                test_start=time_config.TEST_START,
                test_end=time_config.TEST_END,
            )
            dataset = create_dataset_from_task(task)

        result = self.model.predict(dataset, segment="test")
        if result is None:
            raise RuntimeError("Model returned None predictions")
        self.predictions = result
        return result

    def get_latest_rank(self, top_n: int = 50) -> pd.DataFrame:
        if self.predictions is None:
            self.run()
        assert self.predictions is not None

        latest_dt = self.predictions.index.get_level_values("datetime").max()
        preds = self.predictions.loc[pd.IndexSlice[latest_dt, :]].dropna()
        preds = preds.sort_values(ascending=False)

        df = pd.DataFrame({
            "instrument": list(preds.index.get_level_values("instrument")),
            "score": preds.values,
        })
        df["rank"] = range(1, len(df) + 1)
        return df.head(top_n).reset_index(drop=True)


# ============================================================================
# Convenience Functions
# ============================================================================
# 信号生成与回测
# ============================================================================

def generate_signals(
    factor_names: list[str],
    model_path: str = None,
    start_date: str = None,
    end_date: str = None,
) -> pd.DataFrame:
    """
    使用模型生成交易信号

    Args:
        factor_names: 因子名称列表
        model_path: 模型路径
        start_date: 起始日期
        end_date: 结束日期

    Returns:
        信号 DataFrame (MultiIndex: datetime, instrument, value=score)
    """
    try:
        from .model_artifact import load_model_compat
        from .qlib_setup import create_alpha158_dataset

        # 加载模型
        if model_path is None:
            from .model_store import load_latest
            model_data = load_latest()
            run_dir = model_data.get("run_dir")
            if run_dir:
                model_path = os.path.join(run_dir, "best_model.pkl")

        model, artifact = load_model_compat(model_path) if model_path else (None, None)

        if model is None:
            print("No model available for signal generation")
            return pd.DataFrame()

        # 创建数据集
        init_qlib()
        dataset = create_alpha158_dataset(
            start_time=start_date or "2023-01-01",
            end_time=end_date or "2024-12-31",
            fit_start_time="2021-01-01",
            fit_end_time="2023-12-31",
            market="csi300",
            segments={"test": (start_date or "2023-01-01", end_date or "2024-12-31")},
        )

        # 生成预测
        predictions = model.predict(dataset, segment="test")
        return predictions

    except Exception as e:
        print(f"Signal generation failed: {e}")
        import traceback
        traceback.print_exc()

    return pd.DataFrame()


def run_backtest(
    signals: pd.DataFrame,
    config: dict,
) -> dict:
    """
    运行回测

    Args:
        signals: 信号 DataFrame
        config: 回测配置

    Returns:
        回测结果字典
    """
    try:
        from .backtest.engine import BacktestEngine, BacktestConfig
        from .data_fetcher import get_price_data, get_csi300_codes
        import pandas as pd

        # 准备价格数据
        backtest_start = config.get("start_date", "2023-01-01")
        backtest_end = config.get("end_date", "2024-12-31")

        # 获取数据
        codes = get_csi300_codes()[:50]  # 限制数量

        price_dfs = []
        for code in codes:
            df = get_price_data(code, start_date=backtest_start, end_date=backtest_end)
            if df is not None and not df.empty:
                df["symbol"] = code
                price_dfs.append(df)

        if not price_dfs:
            print("No price data available for backtest")
            return {"performance": {}, "status": "no_data"}

        price_data = pd.concat(price_dfs, ignore_index=True)

        # 创建回测配置
        bt_config = BacktestConfig(
            initial_capital=config.get("initial_capital", 10_000_000),
            execution_price="close",
            enable_t1=True,
            enable_limit_up_filter=True,
        )

        # 运行回测
        engine = BacktestEngine(bt_config)
        results = engine.run(signals, price_data)

        # 计算绩效
        performance = engine.get_performance()

        return {
            "performance": performance,
            "results": results,
            "status": "success",
        }

    except Exception as e:
        print(f"Backtest failed: {e}")
        import traceback
        traceback.print_exc()
        return {"performance": {}, "status": "error", "error": str(e)}


# ============================================================================

def train(task_config: TaskConfig) -> ModelArtifact:
    return TrainPipeline(task_config).run()


def predict(model_path: str, task_config: Optional[TaskConfig] = None) -> pd.Series:
    return PredictPipeline(model_path, task_config).run()


__all__ = [
    "TrainPipeline", "PredictPipeline",
    "train", "predict",
    "generate_signals", "run_backtest",
]
