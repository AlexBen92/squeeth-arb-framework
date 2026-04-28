"""
Research Outputs
================

Generates reports, diagnostics, and analysis outputs.
"""

from .reports import (
    ResearchReport,
    BacktestReport,
    OptimizationReport,
    ComparisonTable,
)
from .diagnostics import (
    DiagnosticsGenerator,
    EquityCurveAnalysis,
    SignalDiagnostics,
    ParameterSensitivity,
)

__all__ = [
    "ResearchReport",
    "BacktestReport",
    "OptimizationReport",
    "ComparisonTable",
    "DiagnosticsGenerator",
    "EquityCurveAnalysis",
    "SignalDiagnostics",
    "ParameterSensitivity",
]
