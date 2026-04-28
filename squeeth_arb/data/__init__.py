"""
Data Providers
==============

Abstract interfaces and implementations for:
- Power Perpetual price data (Squeeth/ETH²)
- ETH spot/funding data
- Implied volatility from Deribit
- Combined data registry
"""

from squeeth_arb.data.base import DataProvider, DataFetchError
from squeeth_arb.data.mock_source import MockPowerPerpProvider
from squeeth_arb.data.opyn_source import OpynSqueethProvider
from squeeth_arb.data.opyn_real_source import OpynSqueethRealProvider, OpynConfig, create_opyn_provider
from squeeth_arb.data.deribit_source import DeribitVolProvider
from squeeth_arb.data.binance_source import BinanceSource

__all__ = [
    "DataProvider",
    "DataFetchError",
    "MockPowerPerpProvider",
    "OpynSqueethProvider",
    "OpynSqueethRealProvider",
    "OpynConfig",
    "create_opyn_provider",
    "DeribitVolProvider",
    "BinanceSource",
]
