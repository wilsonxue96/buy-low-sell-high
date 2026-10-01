"""
Factor Deduplication

Remove highly correlated factors to reduce redundancy.
For |corr| > threshold, keep the one with higher RankIC_IR.

Usage:
    from trading_system.factors.dedup import FactorDedup

    dedup = FactorDedup(feature_df, metrics_df)
    result = dedup.deduplicate(threshold=0.85)
"""

import pandas as pd
import numpy as np
from dataclasses import dataclass


@dataclass
class FactorDedup:
    """Remove highly cross-sectionally correlated factors."""

    feature_df: pd.DataFrame  # MultiIndex: (date, instrument) × factors
    metrics_df: pd.DataFrame  # output from FactorEvaluator, must have RankIC_IR

    def deduplicate(
        self,
        threshold: float = 0.85,
        *,
        short_window_preference: bool = True,
        whitelist: list[str] | None = None,
    ) -> dict:
        """
        Args:
            threshold: |correlation| above this triggers dedup.
            short_window_preference: When RankIC_IR is close, prefer shorter window (5, 10 over 60).
            whitelist: Factors to always keep regardless of correlation.
        Returns:
            dict with keys: kept_factors (list), dropped_info (DataFrame), correlation_clusters (DataFrame)
        """
        whitelist = whitelist or []
        factor_cols = [c for c in self.feature_df.columns if c in self.metrics_df["factor_name"].values]
        df = self.feature_df[factor_cols]

        # Correlation must be cross-sectional within each date. Aggregating
        # daily means can hide rank redundancy and is not a valid panel
        # deduplication statistic.
        daily_ranked = df.groupby(level=0, sort=False).rank(pct=True, method="average")
        corr_matrix = daily_ranked.corr().abs()

        records_to_drop: set[str] = set()
        cluster_records: list[dict] = []

        # Pairwise comparison — only upper triangle
        factor_list = list(corr_matrix.columns)
        for i in range(len(factor_list)):
            fi = factor_list[i]
            if fi in records_to_drop or fi in whitelist:
                continue
            for j in range(i + 1, len(factor_list)):
                fj = factor_list[j]
                if fj in records_to_drop or fj in whitelist:
                    continue
                corr_val = corr_matrix.loc[fi, fj]
                if corr_val < threshold:
                    continue

                # Both are highly correlated, decide which to drop
                ri = self._get_ric_ir(fi)
                rj = self._get_ric_ir(fj)

                if abs(ri - rj) < 0.01:
                    # Similar RankIC_IR, prefer shorter window
                    winner = self._pick_shorter(fi, fj) if short_window_preference else fi
                else:
                    winner = fi if ri > rj else fj

                loser = fj if winner == fi else fi
                records_to_drop.add(loser)
                cluster_records.append({
                    "survivor": winner,
                    "dropped": loser,
                    "correlation": round(corr_val, 4),
                    "survivor_ric_ir": round(ri, 4),
                    "dropped_ric_ir": round(rj, 4),
                })

        kept = [f for f in factor_list if f not in records_to_drop]
        cluster_df = pd.DataFrame(cluster_records)

        return {
            "kept_factors": kept,
            "dropped_factors": sorted(records_to_drop),
            "correlation_clusters": cluster_df,
        }

    def _get_ric_ir(self, factor: str) -> float:
        row = self.metrics_df[self.metrics_df["factor_name"] == factor]
        if len(row) == 0:
            return 0.0
        return float(row.iloc[0]["RankIC_IR"])

    @staticmethod
    def _pick_shorter(f1: str, f2: str) -> str:
        """Pick factor with shorter implied window (extract numbers from name)."""
        num1 = [int(x) for x in f1.split("_") if x.isdigit()]
        num2 = [int(x) for x in f2.split("_") if x.isdigit()]
        # Also try to extract trailing digits
        import re
        d1 = [int(m) for m in re.findall(r"(\d+)", f1)]
        d2 = [int(m) for m in re.findall(r"(\d+)", f2)]
        if not d1 and not d2:
            return f1
        n1 = min(d1) if d1 else 999
        n2 = min(d2) if d2 else 999
        return f1 if n1 <= n2 else f2


class IncrementalDedup:
    """
    Two-stage dedup: correlation + incremental contribution.
    
    Stage 1: Remove highly correlated factors (same as FactorDedup)
    Stage 2: Sort remaining by RankIC_IR and greedily add, 
             keeping only if they provide incremental contribution
    """
    
    def __init__(self, feature_df: pd.DataFrame, metrics_df: pd.DataFrame):
        self.feature_df = feature_df
        self.metrics_df = metrics_df
        self.base_dedup = FactorDedup(feature_df, metrics_df)
    
    def deduplicate(
        self,
        corr_threshold: float = 0.85,
        incremental_threshold: float = 0.01,  # Minimum ΔRankIC_IR to keep
        max_factors: int = 100,
        score_fn=None,
    ) -> dict:
        """
        Two-stage deduplication.
        
        Args:
            corr_threshold: Correlation threshold for stage 1
            incremental_threshold: Minimum ΔRankIC_IR to consider factor useful
            max_factors: Maximum number of factors to keep
            
        Returns:
            dict with kept_factors, dropped_factors, stage1_kept, stage2_added
        """
        # Stage 1: Correlation-based dedup
        print("  [Dedup] Stage 1: Correlation-based dedup...")
        stage1_result = self.base_dedup.deduplicate(
            threshold=corr_threshold,
            short_window_preference=True,
        )
        
        stage1_kept = stage1_result["kept_factors"]
        print(f"  [Dedup]   Stage 1 kept: {len(stage1_kept)} factors")
        
        # Stage 2: Incremental contribution
        print("  [Dedup] Stage 2: Incremental contribution...")
        stage2_kept, method = self._incremental_selection(
            stage1_kept, incremental_threshold, max_factors, score_fn=score_fn
        )
        
        # Compute final dropped
        all_factors = set(self.metrics_df["factor_name"].values)
        dropped = sorted(all_factors - set(stage2_kept))
        
        return {
            "kept_factors": stage2_kept,
            "dropped_factors": dropped,
            "stage1_kept": stage1_kept,
            "stage2_added": stage2_kept,
            "stage2_method": method,
            "correlation_clusters": stage1_result.get("correlation_clusters", pd.DataFrame()),
        }
    
    def _incremental_selection(
        self,
        candidate_factors: list[str],
        threshold: float = 0.01,
        max_factors: int = 100,
        score_fn=None,
    ) -> tuple[list[str], str]:
        """
        Greedy incremental selection based on RankIC_IR contribution.
        
        Start with top factor, then greedily add factors that improve overall RankIC_IR.
        """
        if not candidate_factors:
            return [], "oof_model_incremental" if score_fn else "not_evaluated"
        
        # Sort candidates by RankIC_IR descending
        sorted_candidates = sorted(
            candidate_factors,
            key=lambda f: self._get_ric_ir(f),
            reverse=True
        )
        
        kept: list[str] = []
        best_score = 0.0

        if score_fn is not None:
            best_score = float(score_fn(kept))
            for factor in sorted_candidates:
                if len(kept) >= max_factors:
                    break
                candidate_score = float(score_fn(kept + [factor]))
                if candidate_score - best_score >= threshold:
                    kept.append(factor)
                    best_score = candidate_score
            return kept, "oof_model_incremental"
        
        for factor in sorted_candidates:
            if len(kept) >= max_factors:
                break
            
            # Check incremental contribution
            candidate_score = self._get_ric_ir(factor)
            
            # Simple heuristic: add if better than current average
            if not kept:
                kept.append(factor)
                best_score = candidate_score
            else:
                # Keep if significantly better than threshold
                if candidate_score > threshold:
                    kept.append(factor)
                    best_score = (best_score * len(kept) + candidate_score) / (len(kept) + 1)
        
        print(f"  [Dedup]   Stage 2 kept: {len(kept)} factors (incremental)")
        
        return kept, "rank_ic_heuristic_not_model_incremental"
    
    def _get_ric_ir(self, factor: str) -> float:
        row = self.metrics_df[self.metrics_df["factor_name"] == factor]
        if len(row) == 0:
            return 0.0
        return float(row.iloc[0]["RankIC_IR"])
