"""
QuantEdge Factor Definitions

Second wave of proprietary A-share factors:
1. Residual Factors - Market/industry neutralized returns
2. Liquidity/Illiquidity Factors - Amihud, turnover stability
3. Idiosyncratic Risk Factors - IVOL, BETA, downside risk
4. Behavioral Salience Factors - MAXRET, LOTTERY_SCORE, return skewness
5. Fundamental Factors - EP, BP, ROA (data-dependent)

Usage:
    from trading_system.factors.quant_edge import QuantEdgeGenerator
    
    generator = QuantEdgeGenerator(price_df, market_index=mkt_ret)
    quant_edge_factors = generator.compute_all()
"""

import numpy as np
import pandas as pd
from typing import Optional, Dict

from .ops import align_date_series, group_pct_change, group_rolling, group_rolling_pair, group_shift


class QuantEdgeGenerator:
    """
    Compute QuantEdge factor families from raw price/volume data.
    
    Args:
        price_df: MultiIndex DataFrame (date, instrument) with columns
                 open, close, high, low, volume, amount, turnover, outstanding_share
        market_index: Optional market return series for residual calculation
                      MultiIndex (date, instrument) with close column
    """
    
    def __init__(
        self,
        price_df: pd.DataFrame, 
        market_index: Optional[pd.Series | pd.DataFrame] = None,
        industry: Optional[pd.Series] = None,
        use_turnover: bool = True
    ):
        self.price_df = price_df
        self.close = price_df["close"]
        self.open = price_df["open"]
        self.high = price_df["high"]
        self.low = price_df["low"]
        self.volume = price_df["volume"]
        self.amount = price_df.get("amount")
        self.turnover = price_df.get("turnover")
        self.outstanding_share = price_df.get("outstanding_share")
        self.market_index = market_index
        self.industry = industry
        self.use_turnover = use_turnover and self.turnover is not None
    
    def compute_all(self) -> pd.DataFrame:
        """Compute ALL new factor families."""
        results = {}
        
        # A1-A4: Residual factors
        results.update(self._residual_reversal_factors())
        results.update(self._residual_momentum_factors())
        results.update(self._skip_residual_momentum())
        results.update(self._industry_neutral_reversal())
        
        # B1-B5: Liquidity factors
        results.update(self._amihud_illiquidity())
        results.update(self._standardized_illiquidity())
        results.update(self._trading_amount_factors())
        results.update(self._turnover_stability())
        results.update(self._price_impact_factors())
        
        # C1-C5: Idiosyncratic risk factors
        results.update(self._idiosyncratic_volatility())
        results.update(self._residual_volatility())
        results.update(self._beta_factors())
        results.update(self._downside_risk_factors())
        results.update(self._volatility_skewness())
        
        # D1-D5: Behavioral salience factors
        results.update(self._max_return_factors())
        results.update(self._salient_return_factors())
        results.update(self._salient_volume_factors())
        results.update(self._lottery_score())
        results.update(self._return_skewness())
        
        # E1-E3: Fundamental factors (may be empty if data unavailable)
        results.update(self._value_factors())
        results.update(self._profitability_factors())
        results.update(self._investment_factors())
        
        df = pd.DataFrame(results, index=self.close.index)
        return df.replace([np.inf, -np.inf], np.nan)
    
    # ========================================================================
    # Part A: Residual Factors
    # ========================================================================
    
    def _get_market_return(self) -> Optional[pd.Series]:
        """Get market return for residual calculation."""
        if self.market_index is not None:
            if isinstance(self.market_index, pd.Series):
                close = self.market_index
            elif "close" in self.market_index.columns:
                close = self.market_index["close"]
            else:
                return None
            if isinstance(close.index, pd.MultiIndex):
                date = close.index.names.index("date") if "date" in close.index.names else (
                    close.index.names.index("datetime") if "datetime" in close.index.names else 0
                )
                close = close.groupby(level=date).mean()
            return close.sort_index().pct_change(fill_method=None)
        return None

    def _daily_return(self) -> pd.Series:
        """Daily close-to-close return computed independently per instrument."""
        return group_pct_change(self.close)

    def _market_on_panel(self, daily_ret: pd.Series) -> Optional[pd.Series]:
        market = self._get_market_return()
        if market is None:
            return None
        return align_date_series(market, daily_ret.index)
    
    def _residual_reversal_factors(self) -> dict:
        """
        A1: Residual Reversal factors.
        Compute rolling residual returns after removing market exposure.
        """
        factors = {}
        daily_ret = self._daily_return()
        aligned_mkt = self._market_on_panel(daily_ret)
        if aligned_mkt is None:
            return factors

        for window in [3, 5, 10]:
            cov = group_rolling_pair(daily_ret, aligned_mkt, window, "cov")
            var = group_rolling(aligned_mkt, window, "var")
            beta = cov / var.replace(0, np.nan)
            residual = daily_ret - beta * aligned_mkt
            factors[f"RES_REV_{window}"] = -group_rolling(residual, window, "mean")
        
        return factors
    
    def _residual_momentum_factors(self) -> dict:
        """
        A2: Residual Momentum factors.
        """
        factors = {}
        daily_ret = self._daily_return()
        aligned_mkt = self._market_on_panel(daily_ret)
        if aligned_mkt is None:
            return factors

        for window in [10, 20, 60]:
            cov = group_rolling_pair(daily_ret, aligned_mkt, window, "cov")
            var = group_rolling(aligned_mkt, window, "var")
            beta = cov / var.replace(0, np.nan)
            residual = daily_ret - beta * aligned_mkt
            factors[f"RES_MOM_{window}"] = group_rolling(residual, window, "sum")
        
        return factors
    
    def _skip_residual_momentum(self) -> dict:
        """
        A3: Skip recent period residual momentum.
        Skip 1-day or 5-days to avoid short-term reversal effects.
        """
        factors = {}
        daily_ret = self._daily_return()
        aligned_mkt = self._market_on_panel(daily_ret)
        if aligned_mkt is None:
            return factors
        
        # RES_MOM_SKIP1_20: skip 1 day, then 20-day momentum
        cov = group_rolling_pair(daily_ret, aligned_mkt, 20, "cov")
        var = group_rolling(aligned_mkt, 20, "var")
        beta = cov / var.replace(0, np.nan)
        residual = daily_ret - beta * aligned_mkt
        residual_skipped = group_shift(residual, 1)
        factors["RES_MOM_SKIP1_20"] = group_rolling(residual_skipped, 20, "sum")
        
        # RES_MOM_SKIP5_60: skip 5 days, then 60-day momentum
        cov = group_rolling_pair(daily_ret, aligned_mkt, 60, "cov")
        var = group_rolling(aligned_mkt, 60, "var")
        beta = cov / var.replace(0, np.nan)
        residual = daily_ret - beta * aligned_mkt
        residual_skipped = group_shift(residual, 5)
        factors["RES_MOM_SKIP5_60"] = group_rolling(residual_skipped, 60, "sum")
        
        return factors
    
    def _industry_neutral_reversal(self) -> dict:
        """
        A4: Industry neutral reversal.
        The factor is omitted unless point-in-time industry classification is supplied.
        """
        factors = {}
        # A market median is not an industry classification.  Do not emit a
        # misleadingly named factor unless point-in-time industry data is supplied.
        if self.industry is None:
            return factors

        daily_ret = self._daily_return()
        industry = self.industry.reindex(daily_ret.index)
        for window in [5, 10]:
            neutral_ret = daily_ret - daily_ret.groupby(
                [daily_ret.index.get_level_values(0), industry.to_numpy()]
            ).transform("mean")
            factors[f"IND_NEUTRAL_REV_{window}"] = -group_rolling(neutral_ret, window, "mean")
        
        return factors
    
    # ========================================================================
    # Part B: Liquidity / Illiquidity Factors
    # ========================================================================
    
    def _amihud_illiquidity(self) -> dict:
        """
        B1: Amihud non-liquidity factor.
        AMIHUD = mean(abs(ret) / amount, N)
        """
        factors = {}
        daily_ret = self._daily_return()
        
        if self.amount is None:
            return factors
        
        # Avoid division by zero
        amount_safe = self.amount.replace(0, np.nan)
        
        for window in [5, 10, 20]:
            illiq = group_rolling(np.abs(daily_ret) / amount_safe, window, "mean")
            factors[f"AMIHUD_{window}"] = illiq
        
        return factors
    
    def _standardized_illiquidity(self) -> dict:
        """
        B2: Standardized illiquidity (z-score of Amihud).
        """
        factors = {}
        daily_ret = self._daily_return()
        
        if self.amount is None:
            return factors
        
        amount_safe = self.amount.replace(0, np.nan)
        illiq_raw = np.abs(daily_ret) / amount_safe
        
        for window in [20, 60]:
            illiq_mean = group_rolling(illiq_raw, window, "mean")
            illiq_std = group_rolling(illiq_raw, window, "std")
            factors[f"ILLIQ_Z_{window}"] = (illiq_raw - illiq_mean) / illiq_std.replace(0, np.nan)
        
        return factors
    
    def _trading_amount_factors(self) -> dict:
        """
        B3: Trading amount factors.
        """
        factors = {}
        
        if self.amount is None:
            return factors
        
        for window in [20]:
            # Log of rolling mean amount
            factors[f"LOG_AMOUNT_{window}"] = np.log(group_rolling(self.amount, window, "mean") + 1)
            
            # Dollar volume (amount = price * volume)
            if self.close is not None:
                dollar_vol = self.amount  # already in dollar terms
                factors[f"DOLLAR_VOL_{window}"] = group_rolling(dollar_vol, window, "mean")
        
        return factors
    
    def _turnover_stability(self) -> dict:
        """
        B4: Turnover stability and persistence.
        """
        factors = {}
        
        if not self.use_turnover or self.turnover is None:
            return factors
        
        for window in [20]:
            # Coefficient of variation (CV) of turnover
            turn_mean = group_rolling(self.turnover, window, "mean")
            turn_std = group_rolling(self.turnover, window, "std")
            factors[f"CV_TURN_{window}"] = turn_std / turn_mean.replace(0, np.nan)
            
            # Turnover persistence: autocorrelation of turnover changes
            turn_change = group_pct_change(self.turnover)
            turn_lag = group_shift(turn_change, 1)
            factors[f"TURN_PERSIST_{window}"] = group_rolling_pair(
                turn_change,
                turn_lag,
                window,
                "corr",
            )
        
        return factors
    
    def _price_impact_factors(self) -> dict:
        """
        B5: Price impact and divergence factors.
        """
        factors = {}
        daily_ret = self._daily_return()
        
        if self.turnover is None:
            return factors
        
        for window in [5, 20]:
            # Turnover divergence: return vs turnover change
            turn_change = group_pct_change(self.turnover, window)
            # Positive divergence: price up but turnover down (potential reversal)
            factors[f"TURN_DIVERGENCE_{window}"] = (
                group_rolling(daily_ret, window, "mean")
                - group_rolling(turn_change, window, "mean")
            )
            
            # Illiquidity x return interaction
            amount_safe = self.amount.replace(0, np.nan) if self.amount is not None else None
            if amount_safe is not None:
                illiq = group_rolling(np.abs(daily_ret) / amount_safe, window, "mean")
                factors[f"ILLIQ_X_RET_{window}"] = illiq * group_rolling(daily_ret, window, "mean")
            
            # Turnover reversal pressure
            factors[f"TURN_REV_PRESSURE_{window}"] = (
                -group_pct_change(self.turnover, window) * group_rolling(daily_ret, window, "mean")
            )
        
        return factors
    
    # ========================================================================
    # Part C: Idiosyncratic Risk / Low Risk Factors
    # ========================================================================
    
    def _idiosyncratic_volatility(self) -> dict:
        """
        C1: Idiosyncratic volatility.
        IVOL = std(residual returns after removing market component)
        """
        factors = {}
        daily_ret = self._daily_return()
        aligned_mkt = self._market_on_panel(daily_ret)

        for window in [20, 60]:
            if aligned_mkt is None:
                continue
            cov = group_rolling_pair(daily_ret, aligned_mkt, window, "cov")
            var = group_rolling(aligned_mkt, window, "var")
            beta = cov / var.replace(0, np.nan)
            residual = daily_ret - beta * aligned_mkt
            factors[f"IVOL_{window}"] = group_rolling(residual, window, "std")

        return factors
    
    def _residual_volatility(self) -> dict:
        """
        C2: Residual volatility (similar to IVOL but uses different window).
        """
        factors = {}
        daily_ret = self._daily_return()
        aligned_mkt = self._market_on_panel(daily_ret)
        if aligned_mkt is None:
            return factors
        
        for window in [20, 60]:
            cov = group_rolling_pair(daily_ret, aligned_mkt, window, "cov")
            var = group_rolling(aligned_mkt, window, "var")
            beta = cov / var.replace(0, np.nan)
            residual = daily_ret - beta * aligned_mkt
            factors[f"RESID_VOL_{window}"] = group_rolling(residual, window, "std")
        
        return factors
    
    def _beta_factors(self) -> dict:
        """
        C3: Beta factors.
        """
        factors = {}
        daily_ret = self._daily_return()
        aligned_mkt = self._market_on_panel(daily_ret)
        
        if aligned_mkt is None:
            return factors
        
        for window in [60, 120]:
            cov = group_rolling_pair(daily_ret, aligned_mkt, window, "cov")
            var = group_rolling(aligned_mkt, window, "var")
            factors[f"BETA_{window}"] = cov / var.replace(0, np.nan)
        
        return factors
    
    def _downside_risk_factors(self) -> dict:
        """
        C4: Downside risk factors.
        """
        factors = {}
        daily_ret = self._daily_return()
        aligned_mkt = self._market_on_panel(daily_ret)
        
        # Downside beta vs market
        if aligned_mkt is not None:
            down_mkt = aligned_mkt.copy()
            down_mkt[down_mkt > 0] = 0  # Only negative market returns
            
            down_stock = daily_ret.copy()
            down_stock[down_stock > 0] = 0  # Only negative stock returns
            
            for window in [60]:
                cov = group_rolling_pair(down_stock, down_mkt, window, "cov")
                var = group_rolling(down_mkt, window, "var")
                factors[f"DOWNSIDE_BETA_{window}"] = cov / var.replace(0, np.nan)
        
        # Semi-volatility (downside vs upside)
        for window in [20]:
            neg_ret = daily_ret.copy()
            neg_ret[neg_ret > 0] = 0
            pos_ret = daily_ret.copy()
            pos_ret[pos_ret < 0] = 0
            
            factors[f"SEMI_VOL_DOWN_{window}"] = group_rolling(neg_ret, window, "std")
            factors[f"SEMI_VOL_UP_{window}"] = group_rolling(pos_ret, window, "std")
        
        return factors
    
    def _volatility_skewness(self) -> dict:
        """
        C5: Volatility skewness / asymmetric risk.
        """
        factors = {}
        daily_ret = self._daily_return()
        
        for window in [20, 60]:
            # Return skewness
            factors[f"SKEW_RET_{window}"] = group_rolling(daily_ret, window, "skew")
            
            # Coskew proxy: interaction of return with variance
            rolling_mean = group_rolling(daily_ret, window, "mean")
            rolling_var = group_rolling(daily_ret, window, "var")
            # Third moment normalized
            coskew = group_rolling((daily_ret - rolling_mean) ** 3, window, "mean")
            factors[f"COSKEW_PROXY_{window}"] = coskew / (rolling_var ** 1.5).replace(0, np.nan)
        
        return factors
    
    # ========================================================================
    # Part D: Behavioral Salience / Lottery Factors
    # ========================================================================
    
    def _max_return_factors(self) -> dict:
        """
        D1: Maximum return factors.
        MAXRET = max daily return in window (proxy for lottery-like behavior)
        """
        factors = {}
        daily_ret = self._daily_return()
        
        for window in [5, 20]:
            factors[f"MAXRET_{window}"] = group_rolling(daily_ret, window, "max")
        
        return factors
    
    def _salient_return_factors(self) -> dict:
        """
        D2: Salient return factors.
        STR = sum of squared returns (tells us how "dramatic" price movements were)
        """
        factors = {}
        daily_ret = self._daily_return()
        
        for window in [20, 60]:
            # Sum of squared returns
            factors[f"STR_{window}"] = group_rolling(daily_ret ** 2, window, "sum")
        
        return factors
    
    def _salient_volume_factors(self) -> dict:
        """
        D3: Salient volume factors.
        STV = coefficient of variation of volume (high = retail crowding)
        """
        factors = {}
        
        if self.volume is None:
            return factors
        
        for window in [20, 60]:
            vol_mean = group_rolling(self.volume, window, "mean")
            vol_std = group_rolling(self.volume, window, "std")
            factors[f"STV_{window}"] = vol_std / vol_mean.replace(0, np.nan)
        
        return factors
    
    def _lottery_score(self) -> dict:
        """
        D4: Lottery score factor.
        Combines max return, volatility, and skewness into a "lottery" proxy.
        """
        factors = {}
        daily_ret = self._daily_return()
        
        for window in [20]:
            # Expected maximum return proxy
            max_ret = group_rolling(daily_ret, window, "max")
            vol = group_rolling(daily_ret, window, "std")
            skew = group_rolling(daily_ret, window, "skew")
            
            # Lottery score: high max, high vol, negative skew = lottery-like
            # Normalize components
            factors[f"LOTTERY_SCORE_{window}"] = max_ret * vol * (-skew.clip(upper=0))
        
        return factors
    
    def _return_skewness(self) -> dict:
        """
        D5: Return skewness factors.
        """
        factors = {}
        daily_ret = self._daily_return()
        
        for window in [20, 60]:
            factors[f"RET_SKEW_{window}"] = group_rolling(daily_ret, window, "skew")
        
        return factors
    
    # ========================================================================
    # Part E: Fundamental Factors
    # ========================================================================
    
    def _value_factors(self) -> dict:
        """
        E1: Value factors.
        
        Note: These require financial data (PE, PB, etc.) which may not be
        available in the standard price/volume DataFrame. If data is missing,
        these factors will return empty dict.
        """
        factors = {}
        
        # Without financial data, we cannot compute value factors
        # Return empty dict - fundamental factors need separate data source
        return factors
    
    def _profitability_factors(self) -> dict:
        """
        E2: Profitability factors.
        
        Note: Requires ROA, ROE, gross profit data from financial statements.
        """
        factors = {}
        return factors
    
    def _investment_factors(self) -> dict:
        """
        E3: Investment factors.
        
        Note: Requires asset growth, investment ratio from financial statements.
        """
        factors = {}
        return factors


class ResidualFactorCalculator:
    """
    Helper class for computing residual factors with market/industry neutralization.
    
    Usage:
        calc = ResidualFactorCalculator(price_df)
        residual_mom = calc.residual_momentum(window=20)
    """
    
    def __init__(self, price_df: pd.DataFrame, market_index: Optional[pd.Series] = None):
        self.price_df = price_df
        self.close = price_df["close"]
        self.market_index = market_index
    
    def compute_beta(self, window: int = 20) -> pd.Series:
        """Compute rolling beta vs market."""
        daily_ret = group_pct_change(self.close)
        if self.market_index is None:
            raise ValueError("market_index is required for residual beta")
        aligned_mkt = align_date_series(self.market_index, daily_ret.index)
        cov = group_rolling_pair(daily_ret, aligned_mkt, window, "cov")
        var = group_rolling(aligned_mkt, window, "var")
        beta = cov / var.replace(0, np.nan)
        return beta
    
    def residual_return(self, window: int = 20) -> pd.Series:
        """Compute residual returns after removing market exposure."""
        daily_ret = group_pct_change(self.close)
        beta = self.compute_beta(window)
        aligned_mkt = align_date_series(self.market_index, daily_ret.index)  # type: ignore[arg-type]
        return daily_ret - beta * aligned_mkt
    
    def residual_momentum(self, window: int = 20) -> pd.Series:
        """Compute residual momentum."""
        residual = self.residual_return(window)
        return group_rolling(residual, window, "sum")
    
    def industry_neutral_residual(self, industry分类: Optional[pd.Series] = None) -> pd.Series:
        """
        Compute industry-neutral residual.
        
        Industry classification is required; a market median is not an industry proxy.
        """
        if industry分类 is None:
            raise ValueError("industry classification is required for industry neutralization")
        daily_ret = group_pct_change(self.close)
        industry = industry分类.reindex(daily_ret.index)
        industry_ret = daily_ret.groupby(
            [daily_ret.index.get_level_values(0), industry.to_numpy()]
        ).transform("mean")
        return daily_ret - industry_ret
