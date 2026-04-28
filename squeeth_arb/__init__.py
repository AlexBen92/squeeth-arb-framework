"""
Squeeth Arb Framework
====================

Power Perpetual Arbitrage Research Framework for ETH² / Squeeth trading.

Research Hypothesis:
-------------------
Power perpetuals trade at a persistent premium to their theoretical value due to
embedded optionality. The premium depends on expected/implicit variance.
Arbitrage opportunities exist when the gap between theoretical and observed prices
exceeds total costs (fees + gas + slippage + hedge cost + funding).
"""

__version__ = "0.1.0"

from squeeth_arb.data import (
    DataProvider,
    MockPowerPerpProvider,
    OpynSqueethProvider,
    DeribitVolProvider,
)
from squeeth_arb.config import (
    ConfigLoader,
    StrategyConfig,
    load_preset,
    get_config_loader,
)

__all__ = [
    "DataProvider",
    "MockPowerPerpProvider",
    "OpynSqueethProvider",
    "DeribitVolProvider",
    "ConfigLoader",
    "StrategyConfig",
    "load_preset",
    "get_config_loader",
]
