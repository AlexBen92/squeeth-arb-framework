"""
Mock Data Provider
==================

Generates synthetic data for development and testing.
Produces realistic price paths with configurable volatility patterns.

IMPORTANT: This data is synthetic and should NEVER be used for
production trading decisions or real backtests.
"""

import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Union

from squeeth_arb.data.base import PowerPerpProvider, DataFetchError


class MockPowerPerpProvider(PowerPerpProvider):
    """
    Mock provider for Power Perpetual data.

    Generates synthetic ETH prices and Squeeth (ETH²) prices with
    realistic properties:
    - ETH follows geometric Brownian motion with stochastic volatility
    - Squeeth price tracks ETH² with time-varying premium
    - Premium varies with volatility regime
    - Funding rates follow realized variance

    Configuration:
    --------------
    - eth_start_price: Initial ETH price (default: 3000)
    - base_vol: Base volatility level (default: 0.5 for 50% annualized)
    - vol_of_vol: Volatility of volatility (default: 0.3)
    - premium_pct: Average premium as % of index (default: 0.02 = 2%)
    - premium_vol: Volatility of premium (default: 0.5)
    - mean_reversion_speed: Speed of vol mean reversion (default: 0.05)
    """

    def __init__(
        self,
        eth_start_price: float = 3000.0,
        base_vol: float = 0.5,
        vol_of_vol: float = 0.3,
        premium_pct: float = 0.02,
        premium_vol: float = 0.5,
        mean_reversion_speed: float = 0.05,
        seed: Optional[int] = None,
    ):
        super().__init__("MockPowerPerp")
        self.eth_start_price = eth_start_price
        self.base_vol = base_vol
        self.vol_of_vol = vol_of_vol
        self.premium_pct = premium_pct
        self.premium_vol = premium_vol
        self.mean_reversion_speed = mean_reversion_speed

        if seed is not None:
            np.random.seed(seed)

    def is_available(self) -> bool:
        return True

    def fetch_ohlcv(
        self,
        symbol: str,
        start: Union[datetime, str],
        end: Union[datetime, str],
        interval: str = "1h",
    ) -> pd.DataFrame:
        """
        Generate mock OHLCV data.

        Currently supports:
        - "ETHUSDT" or "ETH/USD": ETH price data
        - "SQEETH" or "SQUEETH": Squeeth price data

        For Squeeth, the close price is the perp price, and the
        "index" column is the theoretical ETH² value.
        """
        if isinstance(start, str):
            start = pd.to_datetime(start)
        if isinstance(end, str):
            end = pd.to_datetime(end)

        # Calculate number of periods
        interval_minutes = self._parse_interval(interval)
        total_minutes = int((end - start).total_seconds() / 60)
        n_periods = total_minutes // interval_minutes

        if n_periods <= 0:
            raise DataFetchError("Invalid date range")

        symbol_upper = symbol.upper().replace("/", "")

        if symbol_upper in ["ETHUSDT", "ETHUSD", "ETH"]:
            return self._generate_eth_ohlcv(n_periods, start, interval)
        elif symbol_upper in ["SQEETH", "SQUEETH", "ETH2"]:
            return self._generate_squeeth_ohlcv(n_periods, start, interval)
        else:
            raise DataFetchError(f"Unknown symbol: {symbol}")

    def fetch_power_perp_price(
        self,
        start: Union[datetime, str],
        end: Union[datetime, str],
        interval: str = "1h",
    ) -> pd.DataFrame:
        """
        Fetch Squeeth power perp price data.

        Columns:
            - timestamp: Datetime index
            - price: Observed Squeeth price (with premium)
            - index: Theoretical ETH² value
            - mark_price: Mark price (approx mid-price)
            - premium: price - index (premium over theoretical)
            - open_interest: Mock OI (in ETH)
            - volume: Mock volume (in ETH)
        """
        df = self.fetch_ohlcv("SQUEETH", start, end, interval)

        # Rename for consistency
        result = pd.DataFrame(index=df.index)
        result["price"] = df["close"]
        result["index"] = df["theoretical_index"]
        result["mark_price"] = df["close"] * 0.9995  # Slight mid-price adjustment
        result["premium"] = result["price"] - result["index"]
        result["premium_pct"] = result["premium"] / result["index"]

        # Mock OI and volume with some randomness
        np.random.seed(hash(str(start)) % 2**32)
        result["open_interest"] = 1000 + np.random.randn(len(result)) * 100
        result["open_interest"] = result["open_interest"].clip(lower=100)
        result["volume"] = np.random.exponential(50, len(result))

        return result

    def fetch_power_perp_funding(
        self,
        start: Union[datetime, str],
        end: Union[datetime, str],
    ) -> pd.DataFrame:
        """
        Fetch Squeeth funding history.

        For power perpetuals, funding is based on the difference
        between realized variance and implied variance.

        Columns:
            - timestamp: Datetime index
            - funding_rate: Hourly funding rate (can be positive or negative)
            - predicted_funding: Next period's predicted funding
            - funding_paid: Cumulative funding since start
        """
        price_df = self.fetch_power_perp_price(start, end, "1h")

        # Calculate returns for variance estimation
        eth_df = self.fetch_ohlcv("ETHUSDT", start, end, "1h")
        returns = eth_df["close"].pct_change()

        # Funding approximates (realized_var - implied_var) / 24
        # Use a rolling window for realized variance
        realized_var = returns.rolling(24).var() * 24  # Annualized
        implied_var = self.base_vol ** 2

        funding_rate = (realized_var - implied_var) / 24  # Hourly

        result = pd.DataFrame(index=price_df.index)
        result["funding_rate"] = funding_rate.fillna(0)
        result["predicted_funding"] = result["funding_rate"].shift(-1).fillna(0)
        result["funding_paid"] = result["funding_rate"].cumsum()

        return result

    def fetch_funding_rate(
        self,
        symbol: str,
        start: Union[datetime, str],
        end: Union[datetime, str],
    ) -> pd.DataFrame:
        """Alias for fetch_power_perp_funding."""
        return self.fetch_power_perp_funding(start, end)

    def get_power_perp_info(self) -> Dict:
        return {
            "contract_address": "0x0000000000000000000000000000000000000000",
            "underlying": "ETH",
            "power": 2,
            "min_tick_size": 0.0001,
            "contract_size": 1.0,
            "collateral_asset": "USDC",
            "exchange": "Mock Exchange",
            "is_mock": True,
        }

    def _generate_eth_ohlcv(
        self,
        n_periods: int,
        start: datetime,
        interval: str,
    ) -> pd.DataFrame:
        """Generate ETH price path with stochastic volatility."""

        dt = self._parse_interval(interval) / (365 * 24 * 60)  # Year fraction

        # Heston-like stochastic volatility process
        # dS = mu * S * dt + sqrt(v) * S * dW1
        # dv = kappa * (theta - v) * dt + sigma * sqrt(v) * dW2

        mu = 0.05  # Drift
        kappa = self.mean_reversion_speed  # Mean reversion speed
        theta = self.base_vol ** 2  # Long-run variance
        sigma = self.vol_of_vol  # Vol of vol

        # Initialize arrays
        S = np.zeros(n_periods + 1)
        v = np.zeros(n_periods + 1)

        S[0] = self.eth_start_price
        v[0] = theta

        # Generate correlated Brownian motions
        rho = -0.7  # Negative leverage effect
        cov = [[1, rho], [rho, 1]]
        L = np.linalg.cholesky(cov)

        dW = np.random.randn(2, n_periods) * np.sqrt(dt)
        dW_corr = L @ dW

        for t in range(n_periods):
            # Euler discretization
            sqrt_v = np.sqrt(max(v[t], 0))

            S[t + 1] = S[t] * (1 + mu * dt + sqrt_v * dW_corr[0, t])
            v[t + 1] = max(
                v[t] + kappa * (theta - v[t]) * dt + sigma * sqrt_v * dW_corr[1, t],
                0.01 ** 2,  # Floor variance
            )

        # Generate OHLC from close prices
        timestamps = pd.date_range(start, periods=n_periods, freq=interval)
        close = S[1:]

        # Generate realistic OHLC
        noise = np.random.randn(n_periods) * 0.001
        high = close * (1 + np.abs(noise) * 0.005)
        low = close * (1 - np.abs(noise) * 0.005)
        open_ = np.roll(close, 1)
        open_[0] = self.eth_start_price

        # Add some intraday variation
        high = np.maximum(high, open_)
        high = np.maximum(high, close)
        low = np.minimum(low, open_)
        low = np.minimum(low, close)

        volume = np.random.exponential(1000, n_periods)

        df = pd.DataFrame(
            {
                "timestamp": timestamps,
                "open": open_,
                "high": high,
                "low": low,
                "close": close,
                "volume": volume,
            }
        ).set_index("timestamp")

        return df

    def _generate_squeeth_ohlcv(
        self,
        n_periods: int,
        start: datetime,
        interval: str,
    ) -> pd.DataFrame:
        """Generate Squeeth price path with time-varying premium."""

        eth_df = self._generate_eth_ohlcv(n_periods, start, interval)

        # Theoretical index = (ETH / ETH_0)² - 1
        # But for power perp pricing, we use ETH² directly scaled
        eth_0 = self.eth_start_price
        theoretical_index = (eth_df["close"] / eth_0) ** 2

        # Generate time-varying premium
        # Premium follows Ornstein-Uhlenbeck process
        premium_mean = self.premium_pct
        premium_speed = 0.1
        premium_vol = self.premium_vol * self.premium_pct

        premium = np.zeros(n_periods)
        premium[0] = premium_mean

        for t in range(1, n_periods):
            # Premium correlates with volatility regime
            vol_regime = (eth_df["close"].iloc[t] / eth_df["close"].iloc[t-24:t].std() if t >= 24 else 1)
            adjusted_mean = premium_mean * (1 + 0.5 * (vol_regime - 1))

            premium[t] = (
                premium[t-1]
                + premium_speed * (adjusted_mean - premium[t-1]) * (1/24)
                + premium_vol * np.random.randn() * np.sqrt(1/24)
            )

        # Add premium to theoretical price
        squeeth_close = theoretical_index * (1 + premium)

        # Generate OHLC
        noise = np.random.randn(n_periods) * 0.0001
        high = squeeth_close * (1 + np.abs(noise) * 0.002)
        low = squeeth_close * (1 - np.abs(noise) * 0.002)
        open_ = np.roll(squeeth_close, 1)
        open_[0] = theoretical_index.iloc[0] * (1 + premium_mean)

        high = np.maximum(high, open_)
        high = np.maximum(high, squeeth_close)
        low = np.minimum(low, open_)
        low = np.minimum(low, squeeth_close)

        volume = np.random.exponential(100, n_periods)

        df = pd.DataFrame(
            {
                "timestamp": eth_df.index,
                "open": open_,
                "high": high,
                "low": low,
                "close": squeeth_close,
                "volume": volume,
                "theoretical_index": theoretical_index,
                "eth_price": eth_df["close"].values,
            }
        ).set_index("timestamp")

        return df

    @staticmethod
    def _parse_interval(interval: str) -> int:
        """Parse interval string to minutes."""
        mapping = {
            "1m": 1,
            "5m": 5,
            "15m": 15,
            "30m": 30,
            "1h": 60,
            "4h": 240,
            "1d": 1440,
        }
        if interval in mapping:
            return mapping[interval]
        raise ValueError(f"Unknown interval: {interval}")


class MockVolProvider:
    """
    Mock volatility provider for testing.

    Generates synthetic IV surface data.
    """

    def __init__(self, base_iv: float = 0.5, seed: Optional[int] = None):
        self.base_iv = base_iv
        if seed is not None:
            np.random.seed(seed)

    def fetch_implied_volatility(
        self,
        underlying: str,
        start: Union[datetime, str],
        end: Union[datetime, str],
        strike: Optional[float] = None,
        expiry: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """Generate mock IV time series."""

        if isinstance(start, str):
            start = pd.to_datetime(start)
        if isinstance(end, str):
            end = pd.to_datetime(end)

        n_periods = int((end - start).total_seconds() / 3600)  # Hourly

        # IV follows Ornstein-Uhlenbeck
        iv = np.zeros(n_periods)
        iv[0] = self.base_iv

        speed = 0.05
        vol = 0.1 * self.base_iv

        for t in range(1, n_periods):
            iv[t] = (
                iv[t-1]
                + speed * (self.base_iv - iv[t-1]) / 24
                + vol * np.random.randn() / np.sqrt(24)
            )
            iv[t] = max(iv[t], 0.1)  # Floor

        timestamps = pd.date_range(start, periods=n_periods, freq="1h")

        df = pd.DataFrame({
            "timestamp": timestamps,
            "iv": iv,
            "delta": 0.5,  # ATM
            "gamma": 0.0,
            "vega": 0.0,
        }).set_index("timestamp")

        return df
