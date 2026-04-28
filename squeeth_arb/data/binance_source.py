"""
Binance Data Source
===================

Provider for ETH spot and perpetual futures data from Binance.

Data Sources:
-------------
- Binance REST API: https://binance-docs.github.io/apidocs/
- Public klines endpoint (no API key needed)
- ETHUSDT spot and perpetual futures

Usage:
------
Fetch ETH hourly data:
    provider = BinanceSource()
    df = provider.fetch_ohlcv("ETHUSDT", "2024-01-01", "2024-01-31", "1h")
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Union

import numpy as np
import pandas as pd
import requests

from squeeth_arb.data.base import DataProvider


BINANCE_REST_URL = "https://api.binance.com"
BINANCE_FUTURES_URL = "https://fapi.binance.com"


class BinanceSource(DataProvider):
    """
    Provider for ETH/BTC spot and futures data from Binance.

    Features:
    - Spot OHLCV data
    - Perpetual futures funding rates
    - No API key required for public endpoints
    """

    def __init__(self, use_futures: bool = False):
        super().__init__("Binance")
        self.use_futures = use_futures
        self.base_url = BINANCE_FUTURES_URL if use_futures else BINANCE_REST_URL
        self.session = requests.Session()

    def is_available(self) -> bool:
        """Check if Binance API is accessible."""
        try:
            response = self.session.get(
                f"{self.base_url}/api/v3/ping",
                timeout=5
            )
            return response.status_code == 200
        except Exception:
            return False

    def fetch_ohlcv(
        self,
        symbol: str,
        start: Union[datetime, str],
        end: Union[datetime, str],
        interval: str = "1h",
        limit: int = 1000,
    ) -> pd.DataFrame:
        """
        Fetch OHLCV klines from Binance.

        Args:
            symbol: Trading pair (e.g., "ETHUSDT", "BTCUSDT")
            start: Start datetime
            end: End datetime
            interval: Binance interval ("1m", "5m", "15m", "1h", "4h", "1d")
            limit: Max records per request (default: 1000, max: 1000)

        Returns:
            DataFrame with columns: [open, high, low, close, volume]
            Index: datetime
        """
        if isinstance(start, str):
            start = pd.to_datetime(start)
        if isinstance(end, str):
            end = pd.to_datetime(end)

        symbol = symbol.upper().replace("/", "")

        # Convert to Binance interval format
        binance_interval = self._convert_interval(interval)

        # Calculate number of requests needed
        total_minutes = int((end - start).total_seconds() / 60)
        interval_minutes = self._interval_to_minutes(binance_interval)
        total_periods = total_minutes // interval_minutes

        all_data = []

        current_start = int(start.timestamp() * 1000)

        while current_start < int(end.timestamp() * 1000):
            try:
                params = {
                    "symbol": symbol,
                    "interval": binance_interval,
                    "startTime": current_start,
                    "limit": min(limit, 1000),
                }

                endpoint = "/fapi/v1/klines" if self.use_futures else "/api/v3/klines"
                response = self.session.get(
                    f"{self.base_url}{endpoint}",
                    params=params,
                    timeout=10,
                )
                response.raise_for_status()
                klines = response.json()

                if not klines:
                    break

                all_data.extend(klines)

                # Move to next batch
                current_start = klines[-1][0] + 1

                # Rate limit delay
                import time
                time.sleep(0.1)

            except Exception as e:
                raise DataFetchError(f"Failed to fetch Binance data: {e}")

        if not all_data:
            return pd.DataFrame()

        # Parse klines
        df = pd.DataFrame(
            all_data,
            columns=[
                "timestamp", "open", "high", "low", "close", "volume",
                "close_time", "quote_volume", "trades", "taker_buy_base",
                "taker_buy_quote", "ignore"
            ]
        )

        # Convert types
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
        for col in ["open", "high", "low", "close", "volume"]:
            df[col] = df[col].astype(float)

        df = df.set_index("timestamp")
        df = df[["open", "high", "low", "close", "volume"]]

        # Filter to requested range
        df = df.loc[start:end]

        return df

    def fetch_funding_rate(
        self,
        symbol: str,
        start: Union[datetime, str],
        end: Union[datetime, str],
    ) -> pd.DataFrame:
        """
        Fetch perpetual futures funding rate history.

        Args:
            symbol: Trading pair (e.g., "ETHUSDT")
            start: Start datetime
            end: End datetime

        Returns:
            DataFrame with columns:
                - timestamp: Datetime index
                - funding_rate: Applied funding rate
                - funding_time: Time of funding application
        """
        if isinstance(start, str):
            start = pd.to_datetime(start)
        if isinstance(end, str):
            end = pd.to_datetime(end)

        symbol = symbol.upper().replace("/", "")

        all_data = []

        try:
            # Binance provides last 1000 funding entries
            response = self.session.get(
                f"{BINANCE_FUTURES_URL}/fapi/v1/fundingRate",
                params={
                    "symbol": symbol,
                    "limit": 1000,
                },
                timeout=10,
            )
            response.raise_for_status()
            data = response.json()

            if not isinstance(data, list):
                return pd.DataFrame()

            df = pd.DataFrame(data)
            df["fundingTime"] = pd.to_datetime(df["fundingTime"], unit="ms")
            df = df.rename(columns={"fundingTime": "timestamp"})
            df["fundingRate"] = df["fundingRate"].astype(float)

            df = df.set_index("timestamp")
            df = df[["fundingRate"]].rename(columns={"fundingRate": "funding_rate"})

            # Filter to requested range
            df = df.loc[start:end]

            return df

        except Exception as e:
            raise DataFetchError(f"Failed to fetch funding rate: {e}")

    def get_current_price(self, symbol: str = "ETHUSDT") -> float:
        """Get current spot price."""
        try:
            response = self.session.get(
                f"{self.base_url}/api/v3/ticker/price",
                params={"symbol": symbol.upper()},
                timeout=5,
            )
            response.raise_for_status()
            return float(response.json()["price"])
        except Exception:
            return 0.0

    @staticmethod
    def _convert_interval(interval: str) -> str:
        """Convert common interval format to Binance format."""
        mapping = {
            "1m": "1m",
            "5m": "5m",
            "15m": "15m",
            "30m": "30m",
            "1h": "1h",
            "4h": "4h",
            "1d": "1d",
            "1w": "1w",
        }
        return mapping.get(interval, "1h")

    @staticmethod
    def _interval_to_minutes(interval: str) -> int:
        """Convert interval string to minutes."""
        mapping = {
            "1m": 1,
            "5m": 5,
            "15m": 15,
            "30m": 30,
            "1h": 60,
            "4h": 240,
            "1d": 1440,
            "1w": 10080,
        }
        return mapping.get(interval, 60)


# Re-export for compatibility
from squeeth_arb.data.base import DataFetchError
