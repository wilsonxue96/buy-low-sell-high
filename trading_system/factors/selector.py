"""
Factor Selector

Screen factors by IC/RankIC thresholds and output three lists:
- selected_factors.csv  (passed screening)
- dropped_factors.csv   (failed screening)
- factor_metrics.csv    (full metrics for all factors)

Rules (configurable):
  Direct drop:  RankIC_IR < 0  OR  RankIC_mean < 0
  Weak drop:    RankIC_IR < 0.03  AND  |RankIC_mean| < 0.005
  Keep candidate: RankIC_IR >= 0.05  OR  RankIC_mean >= 0.01
  Borderline:   everything else (kept as selected)

Usage:
    from trading_system.factors.selector import FactorSelector

    selector = FactorSelector(metrics_df)
    result = selector.select()  # returns SelectionResult
"""

import os
import pandas as pd
from dataclasses import dataclass


@dataclass
class SelectionResult:
    selected: pd.DataFrame
    dropped: pd.DataFrame
    all_metrics: pd.DataFrame
    summary: dict


class FactorSelector:
    """Rule-based factor screening."""

    def __init__(
        self,
        metrics_df: pd.DataFrame,
        *,
        direct_drop_ric_ir: float = 0.0,
        direct_drop_ric_mean: float = 0.0,
        weak_drop_ric_ir: float = 0.03,
        weak_drop_ric_mean: float = 0.005,
        keep_ric_ir: float = 0.05,
        keep_ric_mean: float = 0.01,
    ):
        self.metrics_df = metrics_df
        self.direct_drop_ric_ir = direct_drop_ric_ir
        self.direct_drop_ric_mean = direct_drop_ric_mean
        self.weak_drop_ric_ir = weak_drop_ric_ir
        self.weak_drop_ric_mean = weak_drop_ric_mean
        self.keep_ric_ir = keep_ric_ir
        self.keep_ric_mean = keep_ric_mean

    def select(self) -> SelectionResult:
        """Apply screening rules, return SelectionResult."""
        df = self.metrics_df.copy()
        df["selection_reason"] = ""

        selected_mask = pd.Series(False, index=df.index)

        for idx, row in df.iterrows():
            ric_ir = row["RankIC_IR"]
            ric_mean = row["RankIC_mean"]

            if ric_ir >= self.keep_ric_ir or ric_mean >= self.keep_ric_mean:
                selected_mask[idx] = True
                df.loc[idx, "selection_reason"] = "keep_candidate"
            elif ric_mean < 0 and row["IC_mean"] < 0:
                # Double negative: drop
                df.loc[idx, "selection_reason"] = "double_negative"
            elif ric_ir < self.direct_drop_ric_ir or ric_mean < self.direct_drop_ric_mean:
                df.loc[idx, "selection_reason"] = "direct_drop"
            elif ric_ir < self.weak_drop_ric_ir and abs(ric_mean) < self.weak_drop_ric_mean:
                df.loc[idx, "selection_reason"] = "weak_drop"
            else:
                # Borderline: keep
                selected_mask[idx] = True
                df.loc[idx, "selection_reason"] = "borderline"

        selected_df = df[selected_mask].copy()
        dropped_df = df[~selected_mask].copy()

        summary = {
            "total": len(df),
            "selected": int(selected_mask.sum()),
            "dropped": int((~selected_mask).sum()),
            "kept_by_candidate": int((df["selection_reason"] == "keep_candidate").sum()),
            "kept_by_borderline": int((df["selection_reason"] == "borderline").sum()),
            "dropped_direct": int((df["selection_reason"] == "direct_drop").sum()),
            "dropped_weak": int((df["selection_reason"] == "weak_drop").sum()),
            "dropped_double_neg": int((df["selection_reason"] == "double_negative").sum()),
        }
        summary["selected_pct"] = summary["selected"] / max(summary["total"], 1)

        # Summary: remove selection_reason from output files
        selected_df = selected_df.drop(columns=["selection_reason"]).reset_index(drop=True)
        dropped_df = dropped_df.drop(columns=["selection_reason"]).reset_index(drop=True)

        return SelectionResult(
            selected=selected_df,
            dropped=dropped_df,
            all_metrics=self.metrics_df,
            summary=summary,
        )


def save_selection(result: SelectionResult, save_dir: str = "./reports") -> list[str]:
    """Write selected/dropped/metrics CSVs. Return list of file paths."""
    os.makedirs(save_dir, exist_ok=True)
    paths = []
    for fname, frame in [
        ("selected_factors.csv", result.selected),
        ("dropped_factors.csv", result.dropped),
        ("factor_metrics.csv", result.all_metrics),
    ]:
        p = os.path.join(save_dir, fname)
        frame.to_csv(p, index=False, float_format="%.6f")
        paths.append(p)
    return paths


def print_selection_summary(result: SelectionResult):
    """Print human-readable selection summary."""
    s = result.summary
    print(f"\n{'='*50}")
    print(f"Factor Selection Summary")
    print(f"{'='*50}")
    print(f"  Total factors:      {s['total']}")
    print(f"  Selected:           {s['selected']} ({s['selected_pct']:.1%})")
    print(f"    - By candidate:   {s['kept_by_candidate']}")
    print(f"    - By borderline:  {s['kept_by_borderline']}")
    print(f"  Dropped:            {s['dropped']} ({1 - s['selected_pct']:.1%})")
    print(f"    - Direct drop:    {s['dropped_direct']}")
    print(f"    - Weak drop:      {s['dropped_weak']}")
    print(f"    - Double negative:{s['dropped_double_neg']}")
    print(f"{'='*50}")
