"""
Abstract Data Provider Interface
=================================

Base classes for all data providers. Ensures consistent API
across different backends (mock, real-time, historical).
"""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Dict, List, Optional, Union

import pandas as pd
import numpy as np


class DataFetchError(Exception):
    """Raised when data fetch fails."""
    pass


class DataProvider(ABC):
    """
    Abstract base class for all data providers.

    All providers must implement these methods to ensure
    compatibility with the rest of the framework.
    """

    def __init__(self, name: str):
        self.name = name
        self._cache: Dict[str, pd.DataFrame] = {}

    @abstractmethod
    def fetch_ohlcv(
        self,
        symbol: str,
        start: Union[datetime, str],
        end: Union[datetime, str],
        interval: str = "1h",
    ) -> pd.DataFrame:
        """
        Fetch OHLCV data for a symbol.

        Args:
            symbol: Trading symbol (e.g., "ETHUSDT", "ETH-USD")
            start: Start datetime
            end: End datetime
            interval: Time interval ("1m", "5m", "1h", "1d", etc.)

        Returns:
            DataFrame with columns: [timestamp, open, high, low, close, volume]
            Index: datetime

        Raises:
            DataFetchError: If fetch fails
        """
        pass

    @abstractmethod
    def fetch_funding_rate(
        self,
        symbol: str,
        start: Union[datetime, str],
        end: Union[datetime, str],
    ) -> pd.DataFrame:
        """
        Fetch funding rate history.

        Returns:
            DataFrame with columns: [timestamp, funding_rate, predicted_rate]
        """
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Check if provider is available."""
        pass


class PowerPerpProvider(DataProvider):
    """
    Abstract provider for Power Perpetual data.

    Specific implementations: MockPowerPerpProvider, OpynSqueethProvider
    """

    @abstractmethod
    def fetch_power_perp_price(
        self,
        start: Union[datetime, str],
        end: Union[datetime, str],
        interval: str = "1h",
    ) -> pd.DataFrame:
        """
        Fetch power perpetual price data.

        Expected columns:
            - timestamp: Datetime index
            - price: Observed power perp price (mid-price or last traded)
            - index: Underlying index price (e.g., ETH price squared)
            - mark_price: Mark price used by exchange
            - premium: Premium over index (price - index)
            - open_interest: Open interest in contracts
            - volume: Trading volume

        Returns:
            DataFrame with power perp data
        """
        pass

    @abstractmethod
    def fetch_power_perp_funding(
        self,
        start: Union[datetime, str],
        end: Union[datetime, str],
    ) -> pd.DataFrame:
        """
        Fetch power perpetual funding history.

        Expected columns:
            - timestamp: Datetime index
            - funding_rate: Actual funding rate applied
            - predicted_funding: Predicted next funding
            - funding_paid: Total funding paid/received

        Returns:
            DataFrame with funding data
        """
        pass

    def get_power_perp_info(self) -> Dict:
        """
        Get static information about the power perpetual.

        Returns:
            Dict with keys:
                - contract_address: On-chain address
                - underlying: Underlying asset (e.g., "ETH")
                - power: Power exponent (e.g., 2 for ETH²)
                - min_tick_size: Minimum price increment
                - contract_size: Size of one contract
                - collateral_asset: Asset used for collateral
        """
        raise NotImplementedError(f"{self.name}: get_power_perp_info not implemented")


class VolatilityProvider(DataProvider):
    """
    Abstract provider for volatility data.

    Specific implementations: MockVolProvider, DeribitVolProvider
    """

    @abstractmethod
    def fetch_implied_volatility(
        self,
        underlying: str,
        start: Union[datetime, str],
        end: Union[datetime, str],
        strike: Optional[float] = None,
        expiry: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """
        Fetch implied volatility data.

        Expected columns:
            - timestamp: Datetime index
            - iv: Implied volatility (decimal, e.g., 0.5 for 50%)
            - delta: Option delta (if applicable)
            - gamma: Option gamma (if applicable)
            - vega: Option vega (if applicable)
            - strike: Strike price
            - expiry: Expiration date

        Args:
            underlying: Underlying asset (e.g., "ETH")
            strike: Strike price (None for ATM)
            expiry: Option expiration (None for next expiry)
            start: Start datetime
            end: End datetime

        Returns:
            DataFrame with IV data
        """
        pass

    @abstractmethod
    def fetch_vol_surface(
        self,
        underlying: str,
        timestamp: Union[datetime, str],
    ) -> pd.DataFrame:
        """
        Fetch full volatility surface at a point in time.

        Returns:
            DataFrame with columns: [strike, expiry, iv, delta, call_put]
        """
        pass

    def get_atm_iv(
        self,
        underlying: str,
        timestamp: Union[datetime, str],
        expiry_days: int = 7,
    ) -> float:
        """
        Get at-the-money implied volatility for a given expiry.

        Args:
            underlying: Underlying asset
            timestamp: Point in time
            expiry_days: Days to expiration (default: 7)

        Returns:
            ATM IV as decimal (e.g., 0.5 for 50%)
        """
        raise NotImplementedError(f"{self.name}: get_atm_iv not implemented")


class IndexProvider(DataProvider):
    """
    Abstract provider for index data.

    Used for ETH spot prices for variance calculation.
    """

    @abstractmethod
    def fetch_index(
        self,
        index_name: str,
        start: Union[datetime, str],
        end: Union[datetime, str],
        interval: str = "1h",
    ) -> pd.DataFrame:
        """
        Fetch index data.

        Expected columns:
            - timestamp: Datetime index
            - value: Index value
            - return_1h: 1-hour return
            - return_24h: 24-hour return
        """
        pass
