"""
Volatility Fusion Engine
=========================

Combines multiple volatility forecasts (Heston, EGARCH, IV) into a single
consensus estimate using dynamic weighting based on regime and accuracy.
"""

from .fusion import (
    VolatilityFusionEngine,
    FusionWeights,
    ForecastSource,
    FusionResult,
    VolatilityRegime,
    create_fusion_engine,
)

__all__ = [
    "VolatilityFusionEngine",
    "FusionWeights",
    "ForecastSource",
    "FusionResult",
    "VolatilityRegime",
    "create_fusion_engine",
]
