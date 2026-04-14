"""
State-dependent Factor Flipper

Allows factor flipping based on market states:
- Trend: up / down / sideways
- Volatility: high_vol / low_vol
- Turnover: high_turnover / low_turnover

Usage:
    from trading_system.factors.state import MarketStateClassifier, StateFlipper
    
    classifier = MarketStateClassifier()
    flipper = StateFlipper(metrics_df, classifier)
    
    # Get state-dependent flipped factors
    state_factors = flipper.create_state_flip_factors(
        factors=["MOM5", "MADIST10", "RS5"],
        state_conditions=[("high_vol", True), ("down_market", True)]
    )
"""

import numpy as np
import pandas as pd
from dataclasses import dataclass
from typing import Optional


@dataclass
class MarketStateClassifier:
    """
    Classify market states based on historical data.
    
    States:
    - trend: up / down / sideways (based on past N-day return)
    - volatility: high_vol / low_vol (based on market return std)
    - turnover: high_turnover / low_turnover (based on average turnover)
    """
    
    trend_window: int = 20
    vol_window: int = 20
    vol_percentile: float = 0.6  # Above 60th percentile = high_vol
    turnover_percentile: float = 0.6
    
    def classify_trend(self, prices: pd.Series) -> str:
        """Classify market trend based on price series."""
        if len(prices) < self.trend_window:
            return "sideways"
        
        recent = prices.iloc[-self.trend_window:]
        ret = (recent.iloc[-1] / recent.iloc[0]) - 1
        
        if ret > 0.05:
            return "up"
        elif ret < -0.05:
            return "down"
        else:
            return "sideways"
    
    def classify_volatility(self, returns: pd.Series) -> str:
        """Classify volatility state."""
        if len(returns) < self.vol_window:
            return "low_vol"
        
        recent = returns.iloc[-self.vol_window:]
        vol = recent.std()
        
        # Compare to rolling percentile
        rolling_vol = returns.rolling(self.vol_window).std()
        threshold = rolling_vol.quantile(self.vol_percentile)
        
        return "high_vol" if vol > threshold else "low_vol"
    
    def classify_turnover(self, turnover: pd.Series) -> str:
        """Classify turnover state."""
        if len(turnover) < 20:
            return "low_turnover"
        
        recent = turnover.iloc[-20:]
        threshold = recent.quantile(self.turnover_percentile)
        
        return "high_turnover" if recent.iloc[-1] > threshold else "low_turnover"
    
    def classify_all(self, market_returns: pd.Series, 
                     prices: Optional[pd.Series] = None,
                     turnover: Optional[pd.Series] = None) -> dict:
        """
        Classify all states.
        
        Args:
            market_returns: Daily market returns (for volatility)
            prices: Daily prices (for trend)
            turnover: Daily turnover (for turnover state)
            
        Returns:
            dict with trend, volatility, turnover states
        """
        trend = self.classify_trend(prices) if prices is not None else "unknown"
        vol = self.classify_volatility(market_returns)
        turn = self.classify_turnover(turnover) if turnover is not None else "unknown"
        
        return {
            "trend": trend,
            "volatility": vol,
            "turnover": turn,
        }


class StateFlipper:
    """
    Create state-dependent flipped factors.
    
    Allows different flipping rules based on market state.
    """
    
    def __init__(self, metrics_df: pd.DataFrame, classifier: MarketStateClassifier = None):
        self.metrics_df = metrics_df
        self.classifier = classifier or MarketStateClassifier()
        
        # Default flip candidates (factors with negative RankIC)
        self.flip_candidates = self._get_default_flip_candidates()
    
    def _get_default_flip_candidates(self) -> list:
        """Get default flip candidates (stable negative factors)."""
        mask = (self.metrics_df["RankIC_IR"] <= -0.03) & (self.metrics_df["RankIC_mean"] < 0)
        return self.metrics_df.loc[mask, "factor_name"].tolist()
    
    def get_state_flip_rules(self) -> dict:
        """
        Define state-dependent flip rules.
        
        Returns dict of (factor_family, state_condition) -> flip_flag
        """
        return {
            # Momentum factors: flip in high volatility
            ("MOM", "high_vol"): True,
            ("MOM", "low_vol"): False,
            
            # MADIST: flip in down market
            ("MADIST", "down"): True,
            ("MADIST", "up"): False,
            
            # RS (Relative Strength): flip in low turnover
            ("RS", "low_turnover"): True,
            ("RS", "high_turnover"): False,
            
            # VOLAT: flip in high volatility
            ("VOLAT", "high_vol"): True,
            ("VOLAT", "low_vol"): False,
            
            # Default: no flip
            ("default", "default"): False,
        }
    
    def should_flip(self, factor_name: str, state: dict) -> bool:
        """
        Determine if factor should be flipped given current state.
        
        Args:
            factor_name: Factor name (e.g., "MOM5", "MADIST10")
            state: Dict with trend, volatility, turnover
            
        Returns:
            True if factor should be flipped in this state
        """
        rules = self.get_state_flip_rules()
        
        # Extract factor family (prefix before first underscore/number)
        import re
        match = re.match(r"^([A-Za-z]+)", factor_name)
        family = match.group(1) if match else "default"
        
        # Check specific rules
        if state["volatility"] == "high_vol" and (family, "high_vol") in rules:
            return rules[(family, "high_vol")]
        if state["volatility"] == "low_vol" and (family, "low_vol") in rules:
            return rules[(family, "low_vol")]
        if state["trend"] in ("up", "down", "sideways") and (family, state["trend"]) in rules:
            return rules[(family, state["trend"])]
        if state["turnover"] in ("high_turnover", "low_turnover") and (family, state["turnover"]) in rules:
            return rules[(family, state["turnover"])]
        
        # Default: flip if in default flip candidates
        return factor_name in self.flip_candidates
    
    def create_state_flip_metrics(self, 
                                   market_returns: pd.Series = None,
                                   prices: pd.Series = None,
                                   turnover: pd.Series = None,
                                   threshold: float = -0.05) -> pd.DataFrame:
        """
        Create metrics DataFrame with state-dependent flipped factors.
        
        Args:
            market_returns: Daily market returns
            prices: Daily prices
            turnover: Daily turnover
            threshold: RankIC_IR below which to consider flip
            
        Returns:
            DataFrame with original + state-flipped factor metrics
        """
        # Get current state if data provided
        if market_returns is not None:
            state = self.classifier.classify_all(market_returns, prices, turnover)
        else:
            state = {"trend": "unknown", "volatility": "unknown", "turnover": "unknown"}
        
        # Get base flipped candidates
        base_flipper = __import__("trading_system.factors.flipper", fromlist=["FactorFlipper"]).FactorFlipper
        flipper = base_flipper(self.metrics_df)
        flipped_df = flipper.create_flipped_metrics(threshold=threshold)
        
        # Add state-flipped versions
        rows = list(self.metrics_df.to_dict("records"))
        flip_candidates = flipper.get_flip_candidates(threshold=threshold)
        
        for _, row in self.metrics_df.iterrows():
            if row["factor_name"] not in flip_candidates:
                continue
            
            # Check if should flip in current state
            if self.should_flip(row["factor_name"], state):
                # Create state-flipped version
                state_flipped = dict(row)
                state_flipped["factor_name"] = f"{row['factor_name']}_stateflip"
                
                # Flip metrics
                state_flipped["IC_mean"] = -row["IC_mean"]
                state_flipped["RankIC_mean"] = -row["RankIC_mean"]
                state_flipped["RankIC_IR"] = -row["RankIC_IR"]
                state_flipped["IC_IR"] = -row["IC_IR"]
                
                # Add state info to metadata
                state_flipped["flip_state"] = f"{state['trend']}_{state['volatility']}"
                
                rows.append(state_flipped)
        
        result = pd.DataFrame(rows)
        return result.sort_values("RankIC_IR", ascending=False).reset_index(drop=True)


def create_state_flip_factors(factor_names: list, state: dict) -> list[str]:
    """
    Create state-dependent factor names (raw / flip / stateflip).
    
    Args:
        factor_names: List of factor names
        state: Dict with market state
        
    Returns:
        List of factor names including state-dependent versions
    """
    # This is a simpler interface for generating factor names
    result = []
    
    flip_candidates = {"MOM", "MADIST", "RS", "VOLAT", "DOWNVOL", "AMPRANGE"}
    
    for fn in factor_names:
        # Always include raw
        result.append(fn)
        
        # Include global flipped version
        result.append(f"{fn}_flipped")
        
        # Include state-flipped if applicable
        prefix = fn.split("_")[0]
        if prefix in flip_candidates:
            result.append(f"{fn}_stateflip")
    
    return result


__all__ = ["MarketStateClassifier", "StateFlipper", "create_state_flip_factors"]