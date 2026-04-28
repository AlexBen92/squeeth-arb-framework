"""
Signal Generation
=================

Trading signals based on theoretical vs observed power perp prices.
"""

from squeeth_arb.signals.base import SignalGenerator, Signal
from squeeth_arb.signals.arb_signal import ArbSignalGenerator
from squeeth_arb.signals.filters import SignalFilter, ThresholdFilter
from squeeth_arb.signals.position_sizer import PositionSizer, KellySizer

__all__ = [
    "SignalGenerator",
    "Signal",
    "ArbSignalGenerator",
    "SignalFilter",
    "ThresholdFilter",
    "PositionSizer",
    "KellySizer",
]
