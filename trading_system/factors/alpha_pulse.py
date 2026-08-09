"""
AlphaPulse Factor Definitions

First wave of proprietary A-share factors:
1. Short/Medium-term Momentum
2. Volatility & Downside Risk
3. Volume-Price Cooperation (including True Turnover)
4. Relative Strength
5. Moving Average Deviation
6. A-Share Specific: Overnight & Intraday Factors (T+1 adapted)
7. Turnover & Liquidity Factors (A-share specific)

These factors operate on a MultiIndex (date, instrument) DataFrame
with columns: open, close, high, low, volume, amount, turnover, outstanding_share.

Usage:
    from trading_system.factors.alpha_pulse import AlphaPulseGenerator

    generator = AlphaPulseGenerator(price_df)  # MultiIndex with OHLCVA + turnover
    alpha_pulse_factors = generator.compute_all()
"""

import numpy as np
import pandas as pd

from .ops import group_pct_change, group_rolling, group_rolling_pair, group_shift


class AlphaPulseGenerator:
    """Compute AlphaPulse factors from raw price/volume data."""

    def __init__(self, price_df: pd.DataFrame, use_turnover: bool = True):
        """
        Args:
            price_df: MultiIndex DataFrame (date, instrument) with columns
                      open, close, high, low, volume, amount, turnover, outstanding_share.
            use_turnover: If True, compute turnover-based factors (requires turnover column).
        """
        self.price_df = price_df
        self.close = price_df["close"]
        self.open = price_df["open"]
        self.high = price_df["high"]
        self.low = price_df["low"]
        self.volume = price_df["volume"]
        self.amount = price_df["amount"]
        
        # Turnover/liquidity data (optional - will be None if not available)
        self.use_turnover = use_turnover
        self.turnover = price_df.get("turnover") if use_turnover else None
        self.outstanding_share = price_df.get("outstanding_share") if use_turnover else None

    def compute_all(
        self,
        flip_negative: bool = False,
        include_rsrs: bool = False,
        include_experimental: bool = True,
    ) -> pd.DataFrame:
        """Compute ALL custom factors, return joined DataFrame.

        Args:
            flip_negative: If True, flip factors that are consistently negative
                          (MOM, MADIST, RS, VOLAT) to make them positive alpha.
            include_rsrs: If True, include RSRS factor family.
            include_experimental: If False, omit legacy factors whose formula
                                  depends on unsupported intraday assumptions.
        """
        results = {}
        results.update(self._momentum_factors())
        results.update(self._volatility_factors())
        results.update(self._volume_price_factors())
        results.update(self._relative_strength_factors())
        results.update(self._ma_deviation_factors())
        results.update(self._overnight_intraday_factors())  # A-share specific
        results.update(self._high_low_factors())  # A-share high-low factors

        # Turnover factors (if data available)
        if self.use_turnover and self.turnover is not None:
            results.update(self._turnover_factors())

        df = pd.DataFrame(results, index=self.close.index)

        # GOLDEN_REV uses an unsupported fixed 0.618 split despite daily OHLC
        # data containing no 10:00 observation.  Keep it available for legacy
        # callers, but exclude it from audited research libraries explicitly.
        if not include_experimental:
            df = df.drop(columns=["GOLDEN_REV"], errors="ignore")

        # RSRS factor family (optional, computed on the full dataset)
        if include_rsrs:
            try:
                from .rsrs import RSRSFactorGenerator
                rsrs_gen = RSRSFactorGenerator(self.price_df)
                rsrs_df = rsrs_gen.compute_all()
                # Interaction factors with existing custom factors
                rsrs_interactions = rsrs_gen.compute_interactions(df)
                rsrs_df = pd.concat([rsrs_df, rsrs_interactions], axis=1)
                df = pd.concat([df, rsrs_df], axis=1)
            except ImportError:
                print("  [Warning] RSRS module not available, skipping RSRS factors")

        # Flip consistently negative factors (A-share: short-term reversal dominates)
        if flip_negative:
            df = self._flip_negative_factors(df)

        return df.replace([np.inf, -np.inf], np.nan)

    # ========================================================================
    # 1. Momentum Factors
    # ========================================================================

    def _momentum_factors(self) -> dict:
        factors = {}
        for window in [3, 5, 10, 20]:
            factors[f"MOM{window}"] = group_pct_change(self.close, window)

        # Acceleration: short momentum - long momentum
        factors["MOM_ACC_5_20"] = group_pct_change(self.close, 5) - group_pct_change(self.close, 20)
        factors["MOM_ACC_3_10"] = group_pct_change(self.close, 3) - group_pct_change(self.close, 10)

        return factors

    # ========================================================================
    # 2. Volatility & Downside Risk Factors
    # ========================================================================

    def _volatility_factors(self) -> dict:
        factors = {}
        daily_ret = group_pct_change(self.close)

        for window in [5, 10, 20]:
            # Realized volatility
            factors[f"VOLAT{window}"] = group_rolling(daily_ret, window, "std")

            # Downside volatility (only negative returns)
            neg_ret = daily_ret.copy()
            neg_ret[neg_ret > 0] = 0
            factors[f"DOWNVOL{window}"] = group_rolling(neg_ret, window, "std")

            # Amplitude (high-low range) mean
            amplitude = (self.high - self.low) / group_shift(self.close).replace(0, np.nan)
            factors[f"AMPRANGE{window}"] = group_rolling(amplitude, window, "mean")

            # Downside/total vol ratio
            total_vol = group_rolling(daily_ret, window, "std")
            downside_vol = group_rolling(neg_ret, window, "std")
            factors[f"DOWNRATIO{window}"] = downside_vol / total_vol.replace(0, np.nan)

        return factors

    # ========================================================================
    # 3. Volume-Price Cooperation Factors
    # ========================================================================

    def _volume_price_factors(self) -> dict:
        factors = {}
        daily_ret = group_pct_change(self.close)

        # Price change * volume change (signed)
        vol_change = group_pct_change(self.volume)
        factors["PV_COOP"] = group_rolling(daily_ret, 5, "mean") * group_rolling(vol_change, 5, "mean")

        for window in [5, 10, 20]:
            # Volume-price correlation
            factors[f"VPCORR{window}"] = group_rolling_pair(
                daily_ret,
                vol_change.replace(0, np.nan),
                window,
                "corr",
            )

            # Volume Z-score
            vol_mean = group_rolling(self.volume, window, "mean")
            vol_std = group_rolling(self.volume, window, "std")
            factors[f"VOLZ{window}"] = (self.volume - vol_mean) / vol_std.replace(0, np.nan)

            # Turnover rate approximation (volume proxy)
            factors[f"VOLMA{window}"] = group_rolling(vol_change, window, "mean")

        # 放量上涨 / 缩量上涨: rising price with increasing/decreasing volume
        price_up = group_rolling(daily_ret, 5, "mean") > 0
        vol_up = group_rolling(vol_change, 5, "mean") > 0
        factors["VOL_UP_PRICE_UP"] = (price_up & vol_up).astype(float)
        factors["VOL_DOWN_PRICE_UP"] = (price_up & ~vol_up).astype(float)

        return factors

    # ========================================================================
    # 4. Relative Strength Factors
    # ========================================================================

    def _relative_strength_factors(self) -> dict:
        factors = {}
        daily_ret = group_pct_change(self.close)

        for window in [5, 10, 20]:
            # Individual return - cross-sectional median return (approx: 0 for z-score)
            factors[f"RS{window}"] = group_rolling(daily_ret, window, "sum")

            # Cross-sectional rank of return (computed per-date below)
            pass

        # Note: cross-sectional relative strength requires date-wise computation.
        # We'll add it as a post-processing method.
        return factors

    def compute_cross_sectional_rs(self, custom_df: pd.DataFrame, label_prefix: str = "RS",
                                    windows: tuple = (5, 10, 20)) -> pd.DataFrame:
        """Add cross-sectional rank and relative-to-median factors."""
        for window in windows:
            col = f"{label_prefix}{window}"
            if col not in custom_df.columns:
                continue

            # Cross-sectional rank: rank of stock's return within the date universe
            custom_df[f"RSRANK{window}"] = custom_df.groupby(level=0)[col].transform(
                lambda x: x.rank(pct=True)
            )

            # Deviation from cross-sectional median
            custom_df[f"RSMEDDEV{window}"] = custom_df.groupby(level=0)[col].transform(
                lambda x: x - x.median()
            )

        return custom_df

    # ========================================================================
    # 5. Moving Average Deviation Factors
    # ========================================================================

    def _ma_deviation_factors(self) -> dict:
        factors = {}

        for window in [5, 10, 20, 60]:
            ma = group_rolling(self.close, window, "mean")
            factors[f"MADIST{window}"] = self.close / ma.replace(0, np.nan) - 1  # deviation from MA

        # MA ratio: MA5 / MA20 - 1 (golden cross / death cross signal)
        ma5 = group_rolling(self.close, 5, "mean")
        ma20 = group_rolling(self.close, 20, "mean")
        factors["MA5_MA20"] = ma5 / ma20.replace(0, np.nan) - 1

        # MA10 / MA60
        ma10 = group_rolling(self.close, 10, "mean")
        ma60 = group_rolling(self.close, 60, "mean")
        factors["MA10_MA60"] = ma10 / ma60.replace(0, np.nan) - 1

        # Price position relative to MA bands
        factors["CLOSE_ABOVE_MA5"] = (self.close > ma5).astype(float)
        factors["CLOSE_ABOVE_MA20"] = (self.close > ma20).astype(float)

        return factors

    # ========================================================================
    # 6. A-Share Specific: Overnight & Intraday Factors (T+1 Adapted)
    # ========================================================================

    def _overnight_intraday_factors(self) -> dict:
        """
        A-share specific factors based on overnight vs intraday return decomposition.
        
        Due to T+1 trading制度, overnight returns (close->open) contain unique 
        information that is not present in US markets.
        
        Reference:
        - 华安证券: 昼夜分离，隔夜跳空与日内反转选股因子
        - 中信建投: 逐鹿Alpha专题报告——隔夜-日内异象因子及领先滞后分析
        - 广发证券: 基于隔夜相关性的因子研究
        """
        factors = {}
        
        # Overnight return: close(t-1) -> open(t)
        # Note: For first day of a stock, use previous close for calculation
        on_ret = self.open / group_shift(self.close).replace(0, np.nan) - 1
        factors["ON_RET"] = on_ret
        
        # Intraday return: open(t) -> close(t)
        id_ret = self.close / self.open.replace(0, np.nan) - 1
        factors["ID_RET"] = id_ret
        
        # Full day return (for reference)
        full_ret = self.close / group_shift(self.close).replace(0, np.nan) - 1
        
        # Gold split reversal factor (昼夜分离反转因子)
        # Core logic: Intraday reversal is stronger in the afternoon (10:00-end)
        # The "golden split" point is around 10:00
        # ON_RET has negative alpha (overnight drops predict positive returns)
        # ID_RET has positive alpha (intraday reversal)
        GOLDEN_RATIO = 0.618
        factors["GOLDEN_REV"] = -on_ret + GOLDEN_RATIO * (-id_ret)
        
        # Overnight gap absolute value factor
        # Both high open and low open have negative alpha next month
        factors["ON_GAP_ABS"] = np.abs(on_ret)
        
        # Overnight directional factor (sign)
        factors["ON_SIGN"] = np.sign(on_ret)
        
        # Intraday reversal strength
        factors["ID_REV"] = -id_ret
        
        # Ratio of overnight vs intraday return
        # Positive = more overnight movement
        factors["ON_ID_RATIO"] = on_ret / np.abs(id_ret).replace(0, np.nan)
        
        # Combined overnight + intraday factor (neutralized)
        factors["DAY_SPLIT"] = (1 + on_ret) * (1 + id_ret) - 1
        
        # Rolling statistics of overnight returns
        for window in [5, 10, 20]:
            # Mean overnight return (momentum of overnight)
            factors[f"ON_MEAN{window}"] = group_rolling(on_ret, window, "mean")
            
            # Std of overnight return (overnight volatility)
            factors[f"ON_STD{window}"] = group_rolling(on_ret, window, "std")
            
            # Sum of overnight returns (cumulative overnight)
            factors[f"ON_SUM{window}"] = group_rolling(on_ret, window, "sum")
            
            # Mean absolute overnight return (overnight activity)
            factors[f"ON_ABS_MEAN{window}"] = group_rolling(np.abs(on_ret), window, "mean")
        
        # Interaction: overnight return * intraday return
        # Negative interaction suggests mean reversion
        factors["ON_ID_INTERACT"] = on_ret * id_ret
        
        # Gap up/down detection (significant overnight moves)
        on_ret_zscore = (on_ret - group_rolling(on_ret, 20, "mean")) / group_rolling(
            on_ret, 20, "std"
        ).replace(0, np.nan)
        factors["ON_GAP_ZSCORE"] = on_ret_zscore
        
        return factors

    # ========================================================================
    # 7. Turnover & Liquidity Factors (A-share Specific)
    # ========================================================================

    def _turnover_factors(self) -> dict:
        """
        A-share specific turnover and liquidity factors.
        
        Turnover (换手率) is one of the most important factors in A-share markets:
        - High turnover often indicates retail crowding -> reversal signal
        - Turnover change captures sentiment shifts
        
        Reference:
        - 东吴证券: 换手率分布均匀度UTD选股因子
        - 东方证券: 换手率类因子的应用与实践
        
        Note: turnover is in decimal form (e.g., 0.05 = 5% daily turnover)
        """
        factors = {}
        
        if self.turnover is None:
            return factors
        
        # Raw turnover (daily)
        factors["TURN"] = self.turnover
        
        # Turnover in percentage for easier interpretation
        factors["TURN_PCT"] = self.turnover * 100
        
        # Rolling mean turnover (liquidity level)
        for window in [5, 10, 20, 60]:
            factors[f"TURN_MA{window}"] = group_rolling(self.turnover, window, "mean")
        
        # Rolling std of turnover (speculative intensity)
        for window in [5, 10, 20]:
            factors[f"TURN_STD{window}"] = group_rolling(self.turnover, window, "std")
        
        # Turnover z-score (deviation from recent average)
        for window in [10, 20]:
            turn_ma = group_rolling(self.turnover, window, "mean")
            turn_std = group_rolling(self.turnover, window, "std")
            factors[f"TURN_Z{window}"] = (self.turnover - turn_ma) / turn_std.replace(0, np.nan)
        
        # Turnover change rate (momentum of trading activity)
        for window in [5, 10, 20]:
            factors[f"TURN_CHG{window}"] = self.turnover / group_shift(
                self.turnover, window
            ).replace(0, np.nan) - 1
        
        # Turnover rank within day (cross-sectional)
        # This is computed in post-processing, not here
        
        # Amount per share (trading activity normalized by shares)
        if self.amount is not None and self.outstanding_share is not None:
            amount_per_share = self.amount / self.outstanding_share.replace(0, np.nan)
            factors["AMT_PER_SHARE"] = amount_per_share
            
            # Amount per share z-score
            for window in [10, 20]:
                amt_ma = group_rolling(amount_per_share, window, "mean")
                amt_std = group_rolling(amount_per_share, window, "std")
                factors[f"AMT_PS_Z{window}"] = (amount_per_share - amt_ma) / amt_std.replace(0, np.nan)
        
        # Volume normalized by outstanding shares
        if self.volume is not None and self.outstanding_share is not None:
            vol_per_share = self.volume / self.outstanding_share.replace(0, np.nan)
            factors["VOL_PER_SHARE"] = vol_per_share
            
            for window in [10, 20]:
                vol_ma = group_rolling(vol_per_share, window, "mean")
                vol_std = group_rolling(vol_per_share, window, "std")
                factors[f"VOL_PS_Z{window}"] = (vol_per_share - vol_ma) / vol_std.replace(0, np.nan)
        
        # Turnover relative to market (requires cross-sectional calculation, skip here)
        # This would be: TURN / cross-sectional mean of TURN
        
        # High turnover signal (binary)
        for threshold in [0.10, 0.20, 0.30]:  # 10%, 20%, 30% daily turnover
            factors[f"TURN_ABV_{int(threshold*100)}"] = (self.turnover > threshold).astype(float)
        
        # A rolling qcut of the whole window is both computationally expensive
        # and not a well-defined cross-sectional turnover rank.  It is omitted
        # from the corrected research library; use a date-wise rank when a
        # turnover percentile is needed.
        
        return factors

    # ========================================================================
    # 8. A-Share Specific: High-Low Price Factors
    # ========================================================================

    def _high_low_factors(self) -> dict:
        """
        A-share specific high-low price factors.
        
        These factors capture price position and range information that is
        particularly effective in A-share markets due to:
        - Price limits (涨跌停) create extreme high/low values
        - Retail investors focus on "bargain" stocks near lows
        - Institutional investors avoid stocks near highs
        
        Reference:
        - 中金公司: 高低价因子在A股的应用
        - 招商证券: 基于价格位置的选股因子
        """
        factors = {}
        
        for window in [10, 20, 60]:
            # Price position within N-day range (0 = at low, 1 = at high)
            high_max = group_rolling(self.high, window, "max")
            low_min = group_rolling(self.low, window, "min")
            price_range = high_max - low_min
            factors[f"PRICE_POS_{window}"] = (self.close - low_min) / price_range.replace(0, np.nan)
            
            # Distance from N-day high (negative = below high)
            factors[f"DIST_HIGH_{window}"] = self.close / high_max.replace(0, np.nan) - 1
            
            # Distance from N-day low (positive = above low)
            factors[f"DIST_LOW_{window}"] = self.close / low_min.replace(0, np.nan) - 1
            
            # High-low ratio (volatility proxy)
            factors[f"HL_RATIO_{window}"] = group_rolling(
                self.high - self.low, window, "mean"
            ) / group_rolling(self.close, window, "mean").replace(0, np.nan)
        
        # Intraday range (high-low)/close
        factors["INTRADAY_RANGE"] = (self.high - self.low) / self.close.replace(0, np.nan)
        
        # Price efficiency: how much of the range is utilized
        # High efficiency = price moved to extremes, low = stayed in middle
        for window in [10, 20]:
            rolling_low = group_rolling(self.low, window, "min")
            rolling_high = group_rolling(self.high, window, "max")
            range_util = (self.close - rolling_low) / (rolling_high - rolling_low).replace(0, np.nan)
            factors[f"PRICE_EFF_{window}"] = group_rolling(range_util, window, "std")
        
        return factors

    # ========================================================================
    # Factor Flipping (A-share: short-term reversal dominates)
    # ========================================================================

    def _flip_negative_factors(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Flip factors that are consistently negative in A-share markets.
        
        A-share markets exhibit strong short-term reversal effects:
        - Past winners tend to underperform (momentum is negative)
        - High volatility stocks underperform
        - Stocks far from moving averages tend to revert
        
        Flipping these factors converts negative alpha to positive.
        """
        # Factors to flip (based on empirical A-share evidence)
        flip_patterns = [
            "MOM",      # Momentum: negative in A-share (reversal effect)
            "MADIST",   # MA deviation: negative (mean reversion)
            "RS",       # Relative strength: negative (reversal)
            "VOLAT",    # Volatility: negative (low vol anomaly)
            "DOWNVOL",  # Downside vol: negative
            "AMPRANGE", # Amplitude range: negative
        ]
        
        flipped = df.copy()
        for col in df.columns:
            for pattern in flip_patterns:
                if col.startswith(pattern):
                    flipped[col] = -df[col]
                    break
        
        return flipped
