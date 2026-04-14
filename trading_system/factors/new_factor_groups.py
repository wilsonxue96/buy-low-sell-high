"""
Backward Compatibility Module

This module is deprecated. Use trading_system.factors.quant_edge instead.

Alias for backward compatibility:
- NewFactorGenerator -> QuantEdgeGenerator

Usage (deprecated):
    from trading_system.factors.new_factor_groups import NewFactorGenerator

Usage (recommended):
    from trading_system.factors.quant_edge import QuantEdgeGenerator
"""

# Re-export from new module for backward compatibility
from trading_system.factors.quant_edge import QuantEdgeGenerator as NewFactorGenerator

__all__ = ["NewFactorGenerator"]