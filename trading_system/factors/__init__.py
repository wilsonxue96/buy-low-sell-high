"""Factor subpackage: evaluation, selection, preprocessing, and custom factors."""

from .evaluator import FactorEvaluator, generate_eval_report
from .selector import FactorSelector, SelectionResult, save_selection, print_selection_summary
from .flipper import FactorFlipper
from .dedup import FactorDedup
from .family import FactorFamily
from .preprocess import FactorPreprocessor

# AlphaPulse (formerly CustomFactors) - First wave of proprietary A-share factors
from .alpha_pulse import AlphaPulseGenerator
# QuantEdge (formerly NewFactorGroups) - Second wave of proprietary A-share factors
from .quant_edge import QuantEdgeGenerator

# Backward compatibility - re-export old names
from . import custom_factors
from . import new_factor_groups
from .custom_factors import CustomFactorGenerator
from .new_factor_groups import NewFactorGenerator

__all__ = [
    "FactorEvaluator", "generate_eval_report",
    "FactorSelector", "SelectionResult", "save_selection", "print_selection_summary",
    "FactorFlipper",
    "FactorDedup",
    "FactorFamily",
    "FactorPreprocessor",
    # New names
    "AlphaPulseGenerator",
    "QuantEdgeGenerator",
    # Backward compatibility
    "CustomFactorGenerator",
    "NewFactorGenerator",
]
