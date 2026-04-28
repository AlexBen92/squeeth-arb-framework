"""
Deribit Volatility Provider
============================

Provider for ETH options implied volatility data from Deribit exchange.

Data Sources:
-------------
- Deribit REST API: https://docs.deribit.com/
- Public endpoints (no API key for read-only)
- ETH options IV surface

Usage:
------
Get ATM IV for 7-day expiry:
    provider = DeribitVolProvider()
    iv = provider.get_atm_iv("ETH", datetime.now(), expiry_days=7)

Get full IV surface:
    surface = provider.fetch_vol_surface("ETH", datetime.now())
"""

import warnings
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Union

import numpy as np
import pandas as pd
import requests

from squeeth_arb.data.base import VolatilityProvider, DataFetchError


# Deribit API endpoints
DERIBIT_REST_URL = "https://www.deribit.com/api/v2"
DERIBIT_TESTNET_URL = "https://test.deribit.com/api/v2"


class DeribitVolProvider(VolatilityProvider):
    """
    Provider for ETH/BTC options implied volatility from Deribit.

    Current Status: PARTIALLY IMPLEMENTED
    --------------------------------------
    - Implements fetch_implied_volatility() for ATM options
    - Implements get_atm_iv() for quick ATM lookup
    - fetch_vol_surface() stubbed (needs more complex aggregation)

    Rate Limits:
    ------------
    Public endpoints: ~10 requests/second
    For backtesting, implement caching or use historical data API.
    """

    def __init__(
        self,
        use_testnet: bool = False,
        api_key: Optional[str] = None,
        api_secret: Optional[str] = None,
    ):
        super().__init__("DeribitVol")
        self.base_url = DERIBIT_TESTNET_URL if use_testnet else DERIBIT_REST_URL
        self.api_key = api_key
        self.api_secret = api_secret
        self.session = requests.Session()

    def is_available(self) -> bool:
        """Check if Deribit API is accessible."""
        try:
            response = self.session.get(
                f"{self.base_url}/public/test",
                timeout=5
            )
            return response.status_code == 200
        except Exception:
            return False

    def fetch_implied_volatility(
        self,
        underlying: str,
        start: Union[datetime, str],
        end: Union[datetime, str],
        strike: Optional[float] = None,
        expiry: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """
        Fetch historical implied volatility data.

        NOTE: Deribit's public API does NOT provide historical IV.
        This method returns current IV as a constant series (for testing)
        or raises NotImplementedError for historical requests.

        For historical IV, you need to:
        1. Use Deribit's historical data export (requires authentication)
        2. Store IV snapshots yourself
        3. Use third-party data providers (e.g., Deribit Index)

        Args:
            underlying: "ETH" or "BTC"
            start: Start datetime
            end: End datetime
            strike: Strike price (None for ATM)
            expiry: Expiration date (None for next weekly)

        Returns:
            DataFrame with IV data (constant series for testing)
        """
        if isinstance(start, str):
            start = pd.to_datetime(start)
        if isinstance(end, str):
            end = pd.to_datetime(end)

        # For now, return constant IV (placeholder)
        # In production, this would fetch historical data
        warnings.warn(
            "Deribit API does not provide historical IV via public endpoints. "
            "Returning constant IV as placeholder. "
            "For backtesting, use stored IV data.",
            UserWarning,
        )

        current_iv = self.get_atm_iv(underlying, datetime.now())

        timestamps = pd.date_range(start, end, freq="1h")
        df = pd.DataFrame({
            "timestamp": timestamps,
            "iv": current_iv,
            "delta": 0.5,  # ATM
            "gamma": 0.0,
            "vega": 0.0,
            "strike": strike or 0.0,
        }).set_index("timestamp")

        return df

    def fetch_vol_surface(
        self,
        underlying: str,
        timestamp: Union[datetime, str],
    ) -> pd.DataFrame:
        """
        Fetch full volatility surface at a point in time.

        Returns IV for multiple strikes and expiries.

        Raises:
            NotImplementedError: Historical surface data not available
        """
        raise NotImplementedError(
            "DeribitVolProvider.fetch_vol_surface() not implemented.\n"
            "Historical IV surface data requires:\n"
            "- Authentication with Deribit\n"
            "- Historical data export or local storage\n"
            "- Consider using a dedicated IV data provider"
        )

    def get_atm_iv(
        self,
        underlying: str,
        timestamp: Union[datetime, str],
        expiry_days: int = 7,
    ) -> float:
        """
        Get current at-the-money implied volatility.

        Uses Deribit's public API to get current option prices
        and backs out the IV.

        Args:
            underlying: "ETH" or "BTC"
            timestamp: Point in time (ignored, uses current)
            expiry_days: Days to expiration (default: 7)

        Returns:
            ATM IV as decimal (e.g., 0.5 for 50%)
        """
        try:
            # Get current index price
            ticker = self._get_instrument_summary(f"{underlying}-PERPETUAL")
            if not ticker:
                return 0.5  # Fallback

            spot_price = float(ticker.get("index_price", 3000))

            # Find nearest expiry option
            expiry_timestamp = int((datetime.now() + timedelta(days=expiry_days)).timestamp())

            # Get ATM strike (round to nearest 100)
            atm_strike = round(spot_price / 100) * 100

            # Fetch option price
            option_summary = self._get_instrument_summary(
                f"{underlying}-{expiry_timestamp}-{atm_strike}-C"
            )

            if option_summary and "mark_iv" in option_summary:
                return float(option_summary["mark_iv"]) / 100  # Convert to decimal

            # Fallback: estimate from option price using Black-Scholes
            # This is a rough approximation
            option_price = float(option_summary.get("mark_price", 0)) if option_summary else 0
            if option_price > 0:
                return self._back_out_iv(
                    option_price,
                    spot_price,
                    atm_strike,
                    expiry_days / 365,
                )

            return 0.5  # Default fallback

        except Exception as e:
            warnings.warn(f"Failed to get ATM IV from Deribit: {e}", UserWarning)
            return 0.5

    def _get_instrument_summary(self, instrument_name: str) -> Optional[Dict]:
        """Get instrument summary from Deribit."""
        try:
            params = {"instrument_name": instrument_name}
            response = self.session.get(
                f"{self.base_url}/public/get_book_summary_by_instrument_name",
                params=params,
                timeout=10,
            )
            response.raise_for_status()
            data = response.json()

            if data.get("result"):
                return data["result"]

            return None

        except Exception as e:
            return None

    @staticmethod
    def _back_out_iv(
        option_price: float,
        spot: float,
        strike: float,
        time_to_expiry: float,
        risk_free_rate: float = 0.0,
    ) -> float:
        """
        Back out IV from option price using simple approximation.

        This is a simplified calculation. For accurate IV, use
        a proper root-finding algorithm with Black-Scholes.

        Approximation for ATM calls:
        IV ≈ option_price / (spot * sqrt(T) * 0.4)
        """
        if time_to_expiry <= 0 or spot <= 0:
            return 0.5

        # Very rough approximation (works reasonably well for ATM)
        iv_approx = option_price / (spot * np.sqrt(time_to_expiry) * 0.4)
        return np.clip(iv_approx, 0.1, 2.0)  # Reasonable bounds

    def fetch_ohlcv(
        self,
        symbol: str,
        start: Union[datetime, str],
        end: Union[datetime, str],
        interval: str = "1h",
    ) -> pd.DataFrame:
        """Not applicable for volatility provider."""
        raise NotImplementedError("Use fetch_implied_volatility() instead")

    def fetch_funding_rate(
        self,
        symbol: str,
        start: Union[datetime, str],
        end: Union[datetime, str],
    ) -> pd.DataFrame:
        """Not applicable for volatility provider."""
        raise NotImplementedError("Use fetch_implied_volatility() instead")


class DeribitHistoricalVol:
    """
    Interface for historical Deribit volatility data.

    This class provides methods to access stored historical IV data.
    You would need to:
    1. Export historical data from Deribit (requires authentication)
    2. Store it locally (Parquet, CSV, database)
    3. Load it using this class

    Example storage format:
    data/external/deribit_iv/
        ├── eth_iv_1h.parquet
        ├── eth_iv_surface.parquet
        └── metadata.json
    """

    def __init__(self, data_path: str = "data/external/deribit_iv"):
        self.data_path = data_path

    def load_historical_iv(
        self,
        underlying: str,
        start: datetime,
        end: datetime,
    ) -> pd.DataFrame:
        """
        Load historical IV from stored data.

        Expected file format:
            - timestamp: Datetime index
            - iv_7d: 7-day ATM IV
            - iv_30d: 30-day ATM IV
            - iv_90d: 90-day ATM IV
            - skew_25d: 25-delta risk reversal (proxy for skew)
        """
        import os

        filename = f"{underlying.lower()}_iv_1h.parquet"
        filepath = os.path.join(self.data_path, filename)

        if not os.path.exists(filepath):
            raise FileNotFoundError(
                f"Historical IV data not found at {filepath}\n"
                f"To use historical IV:\n"
                f"1. Export from Deribit (requires authentication)\n"
                f"2. Store to {filepath}\n"
                f"3. Use MockVolProvider for development"
            )

        df = pd.read_parquet(filepath)
        return df.loc[start:end]
