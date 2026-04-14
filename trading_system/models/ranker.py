"""
Ranking Model Wrapper for LGBM

Supports lambdarank and rank_xendcg objectives for cross-sectional ranking.

Usage:
    from trading_system.models.ranker import RankLGBModel
    
    model = RankLGBModel(
        objective="lambdarank",
        rank_bins=5,
    )
    model.fit(dataset)
"""

import numpy as np
import pandas as pd
from typing import Optional, Dict, Any

from qlib.model.base import Model
from qlib.data.dataset.handler import DataHandlerLP


class RankLGBModel(Model):
    """
    LGBM with ranking objective wrapper.
    
    Supports:
    - lambdarank: Pairwise ranking with LambdaRank
    - rank_xendcg: Listwise ranking with XeNDCG
    """
    
    def __init__(
        self,
        objective: str = "lambdarank",
        rank_bins: int = 5,
        learning_rate: float = 0.05,
        max_depth: int = 8,
        num_leaves: int = 210,
        num_threads: int = 4,
        device: str = "cpu",
        n_estimators: int = 200,
        early_stopping_rounds: int = 50,
        **kwargs,
    ):
        self.objective = objective
        self.rank_bins = rank_bins
        self.learning_rate = learning_rate
        self.max_depth = max_depth
        self.num_leaves = num_leaves
        self.num_threads = num_threads
        self.device = device
        self.n_estimators = n_estimators
        self.early_stopping_rounds = early_stopping_rounds
        self.extra_params = kwargs
        
        self.model = None
        self._fitted = False
        
    def _create_labels_for_ranking(self, label_series: pd.Series) -> np.ndarray:
        """
        Convert continuous labels to discrete ranking bins for each day.
        
        Uses cross-sectional quantile binning per trading day.
        """
        # Group by date
        binned_labels = []
        
        for dt, group in label_series.groupby(level="datetime"):
            valid = group.dropna()
            if len(valid) < 3:
                # Not enough samples, use original values
                binned_labels.extend(group.values)
                continue
            
            # Quantile binning
            try:
                bins = pd.qcut(valid, q=self.rank_bins, labels=False, duplicates="drop")
                # Map back to original index
                for idx in valid.index:
                    binned_labels.append(bins.loc[idx])
            except Exception:
                # Fallback: use rank
                ranks = valid.rank(pct=True)
                bins = (ranks * self.rank_bins).astype(int).clip(0, self.rank_bins - 1)
                for idx in valid.index:
                    binned_labels.append(bins.loc[idx])
        
        # Ensure same length as original
        result = np.array(binned_labels[:len(label_series)])
        return result
    
    def _build_groups(self, label_series: pd.Series) -> np.ndarray:
        """
        Build group array for ranking: one entry per sample indicating which group it belongs to.
        """
        # Each trading day is a group
        dates = label_series.index.get_level_values("datetime")
        unique_dates = dates.unique()
        
        group_sizes = []
        for dt in unique_dates:
            group_sizes.append((dates == dt).sum())
        
        return np.array(group_sizes)
    
    def fit(self, dataset, reweighter=None):
        """Train LGBM with ranking objective."""
        import lightgbm as lgb
        
        print(f"  [RankLGB] Training with objective={self.objective}, bins={self.rank_bins}")
        
        # Load data
        df_train = dataset.prepare("train", col_set=["feature", "label"], data_key=DataHandlerLP.DK_L)
        df_valid = dataset.prepare("valid", col_set=["feature", "label"], data_key=DataHandlerLP.DK_L)
        
        x_train = df_train["feature"]
        y_train = df_train["label"]
        x_valid = df_valid["feature"]
        y_valid = df_valid["label"]
        
        # Convert to 1D if needed
        if hasattr(y_train, "values"):
            if y_train.values.ndim == 2 and y_train.values.shape[1] == 1:
                y_train = y_train.values.squeeze()
            else:
                y_train = y_train.values
        if hasattr(y_valid, "values"):
            if y_valid.values.ndim == 2 and y_valid.values.shape[1] == 1:
                y_valid = y_valid.values.squeeze()
            else:
                y_valid = y_valid.values
        
        # For ranking, we need group information
        # Build group array for training data (by date)
        train_dates = x_train.index.get_level_values("datetime")
        unique_train_dates = train_dates.unique()
        train_groups = np.array([(train_dates == dt).sum() for dt in unique_train_dates])
        
        valid_dates = x_valid.index.get_level_values("datetime")
        unique_valid_dates = valid_dates.unique()
        valid_groups = np.array([(valid_dates == dt).sum() for dt in unique_valid_dates])
        
        # Create ranking labels
        y_train_rank = self._create_labels_for_ranking(pd.Series(y_train, index=x_train.index))
        y_valid_rank = self._create_labels_for_ranking(pd.Series(y_valid, index=x_valid.index))
        
        # Create LGB datasets with group info
        train_data = lgb.Dataset(
            x_train.values,
            label=y_train_rank,
            group=train_groups,
            feature_name=list(x_train.columns),
        )
        valid_data = lgb.Dataset(
            x_valid.values,
            label=y_valid_rank,
            group=valid_groups,
            feature_name=list(x_valid.columns),
            reference=train_data,
        )
        
        # LGBM parameters for ranking
        params = {
            "objective": self.objective,
            "learning_rate": self.learning_rate,
            "max_depth": self.max_depth,
            "num_leaves": self.num_leaves,
            "num_threads": self.num_threads,
            "device": self.device,
            "metric": "ndcg",
            "eval_at": [5, 10, 20],  # NDCG@k
            "verbosity": -1,
            "seed": 42,
        }
        params.update(self.extra_params)
        
        # Train with early stopping
        self.model = lgb.train(
            params,
            train_data,
            num_boost_round=self.n_estimators,
            valid_sets=[train_data, valid_data],
            valid_names=["train", "valid"],
            callbacks=[
                lgb.early_stopping(stopping_rounds=self.early_stopping_rounds, verbose=False),
                lgb.log_evaluation(period=20),
            ],
        )
        
        self._fitted = True
        print(f"  [RankLGB] Training complete: {self.model.best_iteration} iterations")
        
        return self
    
    def predict(self, dataset, segment="test"):
        """Generate predictions."""
        if self.model is None:
            raise ValueError("Model not fitted!")
        
        x_test = dataset.prepare(segment, col_set="feature", data_key=DataHandlerLP.DK_I)
        preds = self.model.predict(x_test.values)
        
        return pd.Series(preds, index=x_test.index)
    
    def get_feature_importance(self) -> pd.Series:
        """Get feature importance as a Series."""
        if self.model is None:
            raise ValueError("Model not fitted!")
        
        importance = self.model.feature_importance(importance_type="gain")
        return pd.Series(importance, index=self.model.feature_name())


def create_ranker(objective: str = "lambdarank", rank_bins: int = 5, **kwargs) -> RankLGBModel:
    """Factory function to create a ranking model."""
    return RankLGBModel(objective=objective, rank_bins=rank_bins, **kwargs)


__all__ = ["RankLGBModel", "create_ranker"]