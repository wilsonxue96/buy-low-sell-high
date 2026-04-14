"""
Backward Compatibility Module

This module is deprecated. Use trading_system.factors.alpha_pulse instead.

Alias for backward compatibility:
- CustomFactorGenerator -> AlphaPulseGenerator

Usage (deprecated):
    from trading_system.factors.custom_factors import CustomFactorGenerator

Usage (recommended):
    from trading_system.factors.alpha_pulse import AlphaPulseGenerator
"""

# Re-export from new module for backward compatibility
from trading_system.factors.alpha_pulse import AlphaPulseGenerator as CustomFactorGenerator

__all__ = ["CustomFactorGenerator"]