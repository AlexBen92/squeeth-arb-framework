"""
Volatility Models
=================

Models for forecasting variance/volatility:
- EGARCH: Exponential GARCH (handles asymmetry, leverage effect)
- GARCH: Standard GARCH benchmark
- HAR-RV: Heterogeneous AutoRegressive model for Realized Volatility
"""

from squeeth_arb.models.base import ForecastModel, ForecastResult
from squeeth_arb.models.egarch import EGARCHForecaster
from squeeth_arb.models.garch import GARCHForecaster

__all__ = [
    "ForecastModel",
    "ForecastResult",
    "EGARCHForecaster",
    "GARCHForecaster",
]
