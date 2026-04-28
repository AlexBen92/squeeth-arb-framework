"""
Power Perpetual Pricing
=======================

Theoretical pricing models for power perpetuals:
- Squeeth (ETH²): Power perpetual with power = 2
- Generic power perpetuals: ETH^p for any p
- Variance swap pricing
- Mark-up calculations
"""

from squeeth_arb.pricing.power_perp import PowerPerpPricer
from squeeth_arb.pricing.squeeth import SqueethPricer
from squeeth_arb.pricing.markup import MarkUpCalculator

__all__ = [
    "PowerPerpPricer",
    "SqueethPricer",
    "MarkUpCalculator",
]
