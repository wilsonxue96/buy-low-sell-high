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
        market_index: Optional[pd.DataFrame] = None,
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
        return df
    
    # ========================================================================
    # Part A: Residual Factors
    # ========================================================================
    
    def _get_market_return(self) -> Optional[pd.Series]:
        """Get market return for residual calculation."""
        if self.market_index is not None:
            mkt = self.market_index["close"].pct_change() if "close" in self.market_index.columns else None
            return mkt
        return None
    
    def _residual_reversal_factors(self) -> dict:
        """
        A1: Residual Reversal factors.
        Compute rolling residual returns after removing market exposure.
        """
        factors = {}
        daily_ret = self.close.pct_change()
        mkt_ret = self._get_market_return()
        
        for window in [3, 5, 10]:
            # Simple market residual: return - beta * market_return
            # Using rolling window to estimate beta
            if mkt_ret is not None:
                # Align market return with stock
                aligned_mkt = mkt_ret.reindex(daily_ret.index, level=0)
                # Rolling covariance and variance
                cov = daily_ret.rolling(window).cov(aligned_mkt)
                var = aligned_mkt.rolling(window).var()
                beta = cov / (var + 1e-10)
                residual = daily_ret - beta * aligned_mkt
                factors[f"RES_REV_{window}"] = residual.rolling(3).mean()
            else:
                # Simplified: deviation from rolling mean (reversal)
                factors[f"RES_REV_{window}"] = -daily_ret.rolling(window).mean()
        
        return factors
    
    def _residual_momentum_factors(self) -> dict:
        """
        A2: Residual Momentum factors.
        """
        factors = {}
        daily_ret = self.close.pct_change()
        mkt_ret = self._get_market_return()
        
        for window in [10, 20, 60]:
            if mkt_ret is not None:
                aligned_mkt = mkt_ret.reindex(daily_ret.index, level=0)
                cov = daily_ret.rolling(window).cov(aligned_mkt)
                var = aligned_mkt.rolling(window).var()
                beta = cov / (var + 1e-10)
                residual = daily_ret - beta * aligned_mkt
                factors[f"RES_MOM_{window}"] = residual.rolling(window).sum()
            else:
                factors[f"RES_MOM_{window}"] = daily_ret.rolling(window).sum()
        
        return factors
    
    def _skip_residual_momentum(self) -> dict:
        """
        A3: Skip recent period residual momentum.
        Skip 1-day or 5-days to avoid short-term reversal effects.
        """
        factors = {}
        daily_ret = self.close.pct_change()
        mkt_ret = self._get_market_return()
        
        # RES_MOM_SKIP1_20: skip 1 day, then 20-day momentum
        if mkt_ret is not None:
            aligned_mkt = mkt_ret.reindex(daily_ret.index, level=0)
            cov = daily_ret.rolling(20).cov(aligned_mkt)
            var = aligned_mkt.rolling(20).var()
            beta = cov / (var + 1e-10)
            residual = daily_ret - beta * aligned_mkt
            # Skip 1 day
            residual_skipped = residual.shift(1)
            factors["RES_MOM_SKIP1_20"] = residual_skipped.rolling(20).sum()
        else:
            factors["RES_MOM_SKIP1_20"] = daily_ret.shift(1).rolling(20).sum()
        
        # RES_MOM_SKIP5_60: skip 5 days, then 60-day momentum
        if mkt_ret is not None:
            aligned_mkt = mkt_ret.reindex(daily_ret.index, level=0)
            cov = daily_ret.rolling(60).cov(aligned_mkt)
            var = aligned_mkt.rolling(60).var()
            beta = cov / (var + 1e-10)
            residual = daily_ret - beta * aligned_mkt
            residual_skipped = residual.shift(5)
            factors["RES_MOM_SKIP5_60"] = residual_skipped.rolling(60).sum()
        else:
            factors["RES_MOM_SKIP5_60"] = daily_ret.shift(5).rolling(60).sum()
        
        return factors
    
    def _industry_neutral_reversal(self) -> dict:
        """
        A4: Industry neutral reversal.
        Note: Without industry classification, use cross-sectional median as proxy.
        """
        factors = {}
        daily_ret = self.close.pct_change()
        
        for window in [5, 10]:
            # Cross-sectional median neutralized return
            # For each date, subtract the cross-sectional median
            cs_median = daily_ret.groupby(level=0).transform('median')
            neutral_ret = daily_ret - cs_median
            factors[f"IND_NEUTRAL_REV_{window}"] = -neutral_ret.rolling(window).mean()
        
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
        daily_ret = self.close.pct_change()
        
        if self.amount is None:
            return factors
        
        # Avoid division by zero
        amount_safe = self.amount.replace(0, np.nan)
        
        for window in [5, 10, 20]:
            illiq = (np.abs(daily_ret) / amount_safe).rolling(window).mean()
            factors[f"AMIHUD_{window}"] = illiq
        
        return factors
    
    def _standardized_illiquidity(self) -> dict:
        """
        B2: Standardized illiquidity (z-score of Amihud).
        """
        factors = {}
        daily_ret = self.close.pct_change()
        
        if self.amount is None:
            return factors
        
        amount_safe = self.amount.replace(0, np.nan)
        illiq_raw = np.abs(daily_ret) / amount_safe
        
        for window in [20, 60]:
            illiq_mean = illiq_raw.rolling(window).mean()
            illiq_std = illiq_raw.rolling(window).std()
            factors[f"ILLIQ_Z_{window}"] = (illiq_raw - illiq_mean) / (illiq_std + 1e-10)
        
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
            factors[f"LOG_AMOUNT_{window}"] = np.log(self.amount.rolling(window).mean() + 1)
            
            # Dollar volume (amount = price * volume)
            if self.close is not None:
                dollar_vol = self.amount  # already in dollar terms
                factors[f"DOLLAR_VOL_{window}"] = dollar_vol.rolling(window).mean()
        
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
            turn_mean = self.turnover.rolling(window).mean()
            turn_std = self.turnover.rolling(window).std()
            factors[f"CV_TURN_{window}"] = turn_std / (turn_mean + 1e-10)
            
            # Turnover persistence: autocorrelation of turnover changes
            turn_change = self.turnover.pct_change()
            # Lag 1 autocorrelation
            turn_lag = turn_change.shift(1)
            valid = turn_change.notna() & turn_lag.notna()
            if valid.sum() > window:
                persistence = turn_change.rolling(window).corr(turn_lag)
                factors[f"TURN_PERSIST_{window}"] = persistence
        
        return factors
    
    def _price_impact_factors(self) -> dict:
        """
        B5: Price impact and divergence factors.
        """
        factors = {}
        daily_ret = self.close.pct_change()
        
        if self.turnover is None:
            return factors
        
        for window in [5, 20]:
            # Turnover divergence: return vs turnover change
            turn_change = self.turnover.pct_change(window)
            # Positive divergence: price up but turnover down (potential reversal)
            factors[f"TURN_DIVERGENCE_{window}"] = daily_ret.rolling(window).mean() - turn_change.rolling(window).mean()
            
            # Illiquidity x return interaction
            amount_safe = self.amount.replace(0, np.nan) if self.amount is not None else None
            if amount_safe is not None:
                illiq = (np.abs(daily_ret) / amount_safe).rolling(window).mean()
                factors[f"ILLIQ_X_RET_{window}"] = illiq * daily_ret.rolling(window).mean()
            
            # Turnover reversal pressure
            factors[f"TURN_REV_PRESSURE_{window}"] = -self.turnover.pct_change(window) * daily_ret.rolling(window).mean()
        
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
        daily_ret = self.close.pct_change()
        mkt_ret = self._get_market_return()
        
        for window in [20, 60]:
            if mkt_ret is not None:
                aligned_mkt = mkt_ret.reindex(daily_ret.index, level=0)
                cov = daily_ret.rolling(window).cov(aligned_mkt)
                var = aligned_mkt.rolling(window).var()
                beta = cov / (var + 1e-10)
                residual = daily_ret - beta * aligned_mkt
                factors[f"IVOL_{window}"] = residual.rolling(window).std()
            else:
                # Fallback: rolling std of return
                factors[f"IVOL_{window}"] = daily_ret.rolling(window).std()
        
        return factors
    
    def _residual_volatility(self) -> dict:
        """
        C2: Residual volatility (similar to IVOL but uses different window).
        """
        factors = {}
        daily_ret = self.close.pct_change()
        
        for window in [20, 60]:
            # Deviation from rolling mean
            rolling_mean = daily_ret.rolling(window).mean()
            residual = daily_ret - rolling_mean
            factors[f"RESID_VOL_{window}"] = residual.rolling(window).std()
        
        return factors
    
    def _beta_factors(self) -> dict:
        """
        C3: Beta factors.
        """
        factors = {}
        daily_ret = self.close.pct_change()
        mkt_ret = self._get_market_return()
        
        if mkt_ret is None:
            return factors
        
        aligned_mkt = mkt_ret.reindex(daily_ret.index, level=0)
        
        for window in [60, 120]:
            cov = daily_ret.rolling(window).cov(aligned_mkt)
            var = aligned_mkt.rolling(window).var()
            factors[f"BETA_{window}"] = cov / (var + 1e-10)
        
        return factors
    
    def _downside_risk_factors(self) -> dict:
        """
        C4: Downside risk factors.
        """
        factors = {}
        daily_ret = self.close.pct_change()
        mkt_ret = self._get_market_return()
        
        # Downside beta vs market
        if mkt_ret is not None:
            aligned_mkt = mkt_ret.reindex(daily_ret.index, level=0)
            down_mkt = aligned_mkt.copy()
            down_mkt[down_mkt > 0] = 0  # Only negative market returns
            
            down_stock = daily_ret.copy()
            down_stock[down_stock > 0] = 0  # Only negative stock returns
            
            for window in [60]:
                cov = down_stock.rolling(window).cov(down_mkt)
                var = down_mkt.rolling(window).var()
                factors[f"DOWNSIDE_BETA_{window}"] = cov / (var + 1e-10)
        
        # Semi-volatility (downside vs upside)
        for window in [20]:
            neg_ret = daily_ret.copy()
            neg_ret[neg_ret > 0] = 0
            pos_ret = daily_ret.copy()
            pos_ret[pos_ret < 0] = 0
            
            factors[f"SEMI_VOL_DOWN_{window}"] = neg_ret.rolling(window).std()
            factors[f"SEMI_VOL_UP_{window}"] = pos_ret.rolling(window).std()
        
        return factors
    
    def _volatility_skewness(self) -> dict:
        """
        C5: Volatility skewness / asymmetric risk.
        """
        factors = {}
        daily_ret = self.close.pct_change()
        
        for window in [20, 60]:
            # Return skewness
            factors[f"SKEW_RET_{window}"] = daily_ret.rolling(window).skew()
            
            # Coskew proxy: interaction of return with variance
            rolling_mean = daily_ret.rolling(window).mean()
            rolling_var = daily_ret.rolling(window).var()
            # Third moment normalized
            coskew = ((daily_ret - rolling_mean) ** 3).rolling(window).mean()
            factors[f"COSKEW_PROXY_{window}"] = coskew / (rolling_var ** 1.5 + 1e-10)
        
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
        daily_ret = self.close.pct_change()
        
        for window in [5, 20]:
            factors[f"MAXRET_{window}"] = daily_ret.rolling(window).max()
        
        return factors
    
    def _salient_return_factors(self) -> dict:
        """
        D2: Salient return factors.
        STR = sum of squared returns (tells us how "dramatic" price movements were)
        """
        factors = {}
        daily_ret = self.close.pct_change()
        
        for window in [20, 60]:
            # Sum of squared returns
            factors[f"STR_{window}"] = (daily_ret ** 2).rolling(window).sum()
        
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
            vol_mean = self.volume.rolling(window).mean()
            vol_std = self.volume.rolling(window).std()
            factors[f"STV_{window}"] = vol_std / (vol_mean + 1e-10)
        
        return factors
    
    def _lottery_score(self) -> dict:
        """
        D4: Lottery score factor.
        Combines max return, volatility, and skewness into a "lottery" proxy.
        """
        factors = {}
        daily_ret = self.close.pct_change()
        
        for window in [20]:
            # Expected maximum return proxy
            max_ret = daily_ret.rolling(window).max()
            vol = daily_ret.rolling(window).std()
            skew = daily_ret.rolling(window).skew()
            
            # Lottery score: high max, high vol, negative skew = lottery-like
            # Normalize components
            factors[f"LOTTERY_SCORE_{window}"] = max_ret * vol * (-skew.clip(upper=0))
        
        return factors
    
    def _return_skewness(self) -> dict:
        """
        D5: Return skewness factors.
        """
        factors = {}
        daily_ret = self.close.pct_change()
        
        for window in [20, 60]:
            factors[f"RET_SKEW_{window}"] = daily_ret.rolling(window).skew()
        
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
        daily_ret = self.close.pct_change()
        
        if self.market_index is None:
            # Use cross-sectional mean as market proxy
            market = daily_ret.groupby(level=0).transform('mean')
        else:
            market = self.market_index
        
        aligned_mkt = market.reindex(daily_ret.index, level=0)
        cov = daily_ret.rolling(window).cov(aligned_mkt)
        var = aligned_mkt.rolling(window).var()
        beta = cov / (var + 1e-10)
        return beta
    
    def residual_return(self, window: int = 20) -> pd.Series:
        """Compute residual returns after removing market exposure."""
        daily_ret = self.close.pct_change()
        beta = self.compute_beta(window)
        market = daily_ret.groupby(level=0).transform('mean') if self.market_index is None else self.market_index
        aligned_mkt = market.reindex(daily_ret.index, level=0)
        return daily_ret - beta * aligned_mkt
    
    def residual_momentum(self, window: int = 20) -> pd.Series:
        """Compute residual momentum."""
        residual = self.residual_return(window)
        return residual.rolling(window).sum()
    
    def industry_neutral_residual(self, industry分类: Optional[pd.Series] = None) -> pd.Series:
        """
        Compute industry-neutral residual.
        
        If industry classification is not provided, use cross-sectional median.
        """
        daily_ret = self.close.pct_change()
        
        if industry分类 is None:
            # Use cross-sectional median as industry proxy
            cs_median = daily_ret.groupby(level=0).transform('median')
            return daily_ret - cs_median
        else:
            # Subtract industry mean return
            industry_ret = daily_ret.groupby([daily_ret.index.get_level_values(0), industry分类]).transform('mean')
            return daily_ret - industry_ret
