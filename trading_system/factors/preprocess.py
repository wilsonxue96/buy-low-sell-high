"""
Factor Preprocessing Pipeline

Standardizes factor values before model training:
1. Winsorize (MAD-based outlier clipping)
2. Missing value imputation (cross-sectional median fill)
3. Standardization (daily cross-sectional z-score)
4. Optional neutralization (market-cap / industry)

Usage:
    from trading_system.factors.preprocess import FactorPreprocessor

    processor = FactorPreprocessor(winsorize=True, zscore=True)
    processed = processor.fit_transform(feature_df)
"""

import numpy as np
import pandas as pd
from dataclasses import dataclass, field


@dataclass
class FactorPreprocessor:
    """Daily cross-sectional preprocessing pipeline for factor data."""

    winsorize: bool = True
    zscore: bool = True
    median_fill: bool = True
    mad_clip_threshold: float = 5.0  # Number of MADs to clip at
    neutralize_market_cap: bool = False
    neutralize_industry: bool = False

    def fit_transform(self, feature_df: pd.DataFrame,
                      market_cap: pd.Series = None,
                      industry: pd.Series = None) -> pd.DataFrame:
        """Apply full preprocessing chain. Returns processed DataFrame."""
        df = feature_df.copy()

        if self.median_fill:
            df = self._median_fill(df)

        if self.winsorize:
            df = self._winsorize(df)

        if self.zscore:
            df = self._zscore(df)

        if self.neutralize_market_cap and market_cap is not None:
            df = self._neutralize_market_cap(df, market_cap)

        if self.neutralize_industry and industry is not None:
            df = self._neutralize_industry(df, industry)

        return df

    def transform(self, feature_df: pd.DataFrame) -> pd.DataFrame:
        """Apply preprocessing without fit (same as fit_transform since stateless)."""
        return self.fit_transform(feature_df)

    @staticmethod
    def _median_fill(df: pd.DataFrame) -> pd.DataFrame:
        """Fill NaN values with daily cross-sectional median."""
        return df.groupby(level=0).transform(lambda x: x.fillna(x.median()))

    @staticmethod
    def _winsorize(df: pd.DataFrame, n_mads: float = 5.0) -> pd.DataFrame:
        """Clip outliers using Median Absolute Deviation (MAD)."""
        def _clip_col(x):
            valid = x.dropna()
            if len(valid) < 10:
                return x
            median = valid.median()
            mad = (valid - median).abs().median()
            if mad < 1e-15:
                return x
            lower = median - n_mads * mad
            upper = median + n_mads * mad
            return x.clip(lower, upper)

        return df.groupby(level=0).transform(_clip_col)

    @staticmethod
    def _zscore(df: pd.DataFrame) -> pd.DataFrame:
        """Daily cross-sectional z-score normalization."""
        def _zscore_col(x):
            valid = x.dropna()
            if len(valid) < 10:
                return x
            mean = valid.mean()
            std = valid.std()
            if std < 1e-15:
                return x - mean  # just center
            return (x - mean) / std

        return df.groupby(level=0).transform(_zscore_col)

    @staticmethod
    def _neutralize_market_cap(df: pd.DataFrame, market_cap: pd.Series) -> pd.DataFrame:
        """Cross-sectional market-cap neutralization via regression residual."""
        result = df.copy()
        for dt in df.index.get_level_values(0).unique():
            cap_dt = market_cap.loc[dt] if dt in market_cap.index.get_level_values(0) else None
            if cap_dt is None or len(cap_dt) < 30:
                continue
            try:
                log_cap = np.log(cap_dt + 1e-8)
                log_cap = log_cap.dropna()
                factors_dt = df.loc[dt].dropna(how="all")
                common_idx = factors_dt.index.intersection(log_cap.index)
                if len(common_idx) < 30:
                    continue
                X = log_cap.loc[common_idx].values.reshape(-1, 1)
                for col in factors_dt.columns:
                    y = factors_dt.loc[common_idx, col].values
                    mask = ~np.isnan(y)
                    if mask.sum() < 10:
                        continue
                    X_valid = X[mask]
                    y_valid = y[mask]
                    # Simple OLS residual
                    beta = np.linalg.lstsq(X_valid, y_valid, rcond=None)[0][0]
                    residual = y_valid - beta * X_valid.flatten()
                    result.loc[common_idx[mask], col] = residual
            except Exception:
                continue
        return result

    @staticmethod
    def _neutralize_industry(df: pd.DataFrame, industry: pd.Series) -> pd.DataFrame:
        """Cross-sectional industry neutralization (subtract industry mean)."""
        result = df.copy()
        for dt in df.index.get_level_values(0).unique():
            ind_dt = None
            if dt in industry.index.get_level_values(0):
                ind_dt = industry.loc[dt]
            if ind_dt is None or len(ind_dt) < 30:
                continue
            ind_dt_clean = ind_dt.dropna()
            factors_dt = df.loc[dt].dropna(how="all")
            common_idx = factors_dt.index.intersection(ind_dt_clean.index)
            if len(common_idx) < 30:
                continue
            ind_values = ind_dt_clean.loc[common_idx]
            for col in factors_dt.columns:
                fac_values = factors_dt.loc[common_idx, col].dropna()
                common2 = fac_values.index.intersection(ind_values.index)
                if len(common2) < 10:
                    continue
                industry_means = fac_values.loc[common2].groupby(ind_values.loc[common2]).transform("mean")
                result.loc[common2, col] = fac_values.loc[common2] - industry_means
        return result
