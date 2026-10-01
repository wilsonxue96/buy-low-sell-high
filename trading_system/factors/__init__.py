"""Factor subpackage: evaluation, selection, preprocessing, and custom factors."""

from .evaluator import FactorEvaluator, generate_eval_report
from .selector import FactorSelector, SelectionResult, save_selection, print_selection_summary
from .flipper import FactorFlipper
from .dedup import FactorDedup
from .family import FactorFamily
from .preprocess import FactorPreprocessor

# AlphaPulse (formerly CustomFactors) - First wave of proprietary A-share factors
from .alpha_pulse import AlphaPulseGenerator
from .challenger import (
    ChallengerConfig,
    ChallengerFactorGenerator,
    FAMILY_FEATURES,
    factor_definitions,
)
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
    "ChallengerConfig",
    "ChallengerFactorGenerator",
    "FAMILY_FEATURES",
    "factor_definitions",
    "QuantEdgeGenerator",
    # Backward compatibility
    "CustomFactorGenerator",
    "NewFactorGenerator",
]
from .library import (
    FactorLibraryArtifact,
    build_factor_library,
    build_library_from_frame,
    factor_library_from_manifest,
    load_factor_library,
    persist_factor_library,
)
from .provider import (
    FactorMatrixResult,
    FeatureProvider,
    FeatureProviderDataset,
    FeatureProviderError,
    FeatureMatrixCache,
    FeatureSelectionDataset,
)
from .registry import FactorRegistry, FactorRegistryError

__all__ = [
    "FactorLibraryArtifact",
    "FactorMatrixResult",
    "FactorRegistry",
    "FactorRegistryError",
    "FeatureProvider",
    "FeatureProviderDataset",
    "FeatureProviderError",
    "FeatureMatrixCache",
    "FeatureSelectionDataset",
    "build_factor_library",
    "build_library_from_frame",
    "factor_library_from_manifest",
    "load_factor_library",
    "persist_factor_library",
]
