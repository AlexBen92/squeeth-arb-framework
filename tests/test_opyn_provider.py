"""
Tests for Opyn Squeeth Real Data Provider
==========================================

Validates that the real provider:
- Connects to Uniswap V3 pool correctly
- Fetches current prices accurately
- Computes funding rates correctly
- Handles errors gracefully
"""

import pytest
from datetime import datetime, timedelta
import pandas as pd
import numpy as np

from squeeth_arb.data.opyn_real_source import (
    OpynSqueethRealProvider,
    OpynConfig,
    create_opyn_provider,
    DataFetchError
)


class TestOpynConfig:
    """Test OpynConfig initialization and defaults."""

    def test_default_config(self):
        """Test default configuration values."""
        config = OpynConfig()

        assert config.osqth_pool_address == "0xFb32771C23F3d3E816f35CfbEb88bC63e8EAD4Bc"
        assert config.pool_fee == 3000
        assert config.opyn_subgraph is not None
        assert config.uniswap_subgraph is not None
        assert config.rpc_url is not None

    def test_custom_config(self):
        """Test custom configuration."""
        config = OpynConfig(
            osqth_pool_address="0x1234567890123456789012345678901234567890",
            rpc_url="https://custom.rpc.url"
        )

        assert config.osqth_pool_address == "0x1234567890123456789012345678901234567890"
        assert config.rpc_url == "https://custom.rpc.url"

    def test_pool_abi_generated(self):
        """Test that pool ABI is generated in post_init."""
        config = OpynConfig()
        assert config.pool_abi is not None
        assert isinstance(config.pool_abi, list)
        assert len(config.pool_abi) > 0


@pytest.mark.integration
class TestOpynSqueethRealProvider:
    """Integration tests for real Opyn provider."""

    @pytest.fixture
    def provider(self):
        """Create provider instance."""
        config = OpynConfig(rpc_url="https://eth.llamarpc.com")
        return OpynSqueethRealProvider(config)

    def test_provider_initialization(self, provider):
        """Test provider initializes correctly."""
        assert provider.config is not None
        assert provider.w3 is not None
        assert provider.w3.is_connected()

    def test_pool_connection(self, provider):
        """Test connection to Uniswap V3 pool."""
        assert provider.pool is not None

        # Test we can call pool functions
        slot0 = provider.pool.functions.slot0().call()
        assert slot0 is not None
        assert len(slot0) == 7  # slot0 returns 7 values

    def test_get_current_price(self, provider):
        """Test fetching current price."""
        price = provider.get_current_price()

        assert isinstance(price, float)
        assert price > 0
        assert price < 1  # OSQTH is quoted in ETH, should be < 1

    def test_get_power_perp_info(self, provider):
        """Test fetching market info."""
        info = provider.get_power_perp_info()

        assert "symbol" in info
        assert info["symbol"] == "OSQTH"
        assert "current_price_eth" in info
        assert info["current_price_eth"] > 0
        assert "power" in info
        assert info["power"] == 2

    def test_fetch_price_data_structure(self, provider):
        """Test that price data has correct structure."""
        end = datetime.now()
        start = end - timedelta(days=1)

        df = provider.fetch_power_perp_price(start, end, interval="1h")

        assert isinstance(df, pd.DataFrame)
        assert "price" in df.columns
        assert len(df) > 0
        assert (df["price"] > 0).all()

    def test_fetch_funding_data_structure(self, provider):
        """Test that funding data has correct structure."""
        end = datetime.now()
        start = end - timedelta(days=1)

        df = provider.fetch_power_perp_funding(start, end, interval="1h")

        assert isinstance(df, pd.DataFrame)
        assert "funding_rate" in df.columns
        assert "index_price" in df.columns
        assert "mark_price" in df.columns
        assert len(df) > 0

    def test_fetch_ohlcv_structure(self, provider):
        """Test OHLCV data structure."""
        end = datetime.now()
        start = end - timedelta(days=1)

        df = provider.fetch_ohlcv("OSQTHWETH", start, end, interval="1h")

        assert isinstance(df, pd.DataFrame)
        assert "open" in df.columns
        assert "high" in df.columns
        assert "low" in df.columns
        assert "close" in df.columns
        assert "volume" in df.columns
        assert len(df) > 0

    def test_compute_funding_from_variance(self, provider):
        """Test funding rate calculation from variance."""
        variance = 0.25  # 25% annualized variance
        eth_price = 3000

        funding = provider.compute_funding_from_variance(variance, eth_price, hours=1)

        assert isinstance(funding, float)
        assert funding > 0
        # Funding should be approximately: 2 * 0.25 * (1/8760) ≈ 0.000057
        assert 0.00004 < funding < 0.0001

    def test_funding_scales_with_variance(self, provider):
        """Test that funding scales with variance."""
        eth_price = 3000

        funding_low = provider.compute_funding_from_variance(0.1, eth_price)
        funding_high = provider.compute_funding_from_variance(0.5, eth_price)

        assert funding_high > funding_low
        assert funding_high / funding_low ≈ 5  # 0.5 / 0.1

    def test_funding_scales_with_time(self, provider):
        """Test that funding scales with time period."""
        variance = 0.25
        eth_price = 3000

        funding_1h = provider.compute_funding_from_variance(variance, eth_price, hours=1)
        funding_24h = provider.compute_funding_from_variance(variance, eth_price, hours=24)

        assert funding_24h > funding_1h
        assert abs(funding_24h / funding_1h - 24) < 0.1  # Should be ~24x


@pytest.mark.integration
class TestHistoricalSwaps:
    """Test fetching historical swap data from subgraph."""

    @pytest.fixture
    def provider(self):
        """Create provider instance."""
        return create_opyn_provider()

    def test_fetch_historical_swaps_structure(self, provider):
        """Test that swap data has correct structure."""
        end = datetime.now()
        start = end - timedelta(days=7)

        df = provider.get_historical_swaps(start, end, limit=100)

        assert isinstance(df, pd.DataFrame)

        if len(df) > 0:  # Only test if data exists
            assert "timestamp" in df.columns
            assert "transaction_id" in df.columns
            assert "sender" in df.columns
            assert "amountUSD" in df.columns
            assert df["timestamp"].dtype.kind == "M"  # datetime

    def test_historical_swaps_empty_date_range(self, provider):
        """Test handling of empty date range."""
        # Future dates should return empty DataFrame
        start = datetime.now() + timedelta(days=30)
        end = datetime.now() + timedelta(days=60)

        df = provider.get_historical_swaps(start, end, limit=100)

        assert isinstance(df, pd.DataFrame)
        assert len(df) == 0


class TestConvenienceFunctions:
    """Test convenience functions."""

    def test_create_opyn_provider_default(self):
        """Test creating provider with defaults."""
        provider = create_opyn_provider()

        assert isinstance(provider, OpynSqueethRealProvider)
        assert provider.config.rpc_url is not None

    def test_create_opyn_provider_custom(self):
        """Test creating provider with custom config."""
        provider = create_opyn_provider(
            rpc_url="https://custom.rpc.url",
            pool_address="0x1234567890123456789012345678901234567890"
        )

        assert provider.config.rpc_url == "https://custom.rpc.url"
        assert provider.config.osqth_pool_address == "0x1234567890123456789012345678901234567890"


class TestErrorHandling:
    """Test error handling."""

    def test_invalid_rpc_url(self):
        """Test handling of invalid RPC URL."""
        config = OpynConfig(rpc_url="https://invalid.rpc.url")

        with pytest.raises(DataFetchError):
            OpynSqueethRealProvider(config)

    def test_invalid_pool_address(self):
        """Test handling of invalid pool address."""
        config = OpynConfig(
            osqth_pool_address="0x0000000000000000000000000000000000000000",
            rpc_url="https://eth.llamarpc.com"
        )

        with pytest.raises(DataFetchError):
            OpynSqueethRealProvider(config)


@pytest.mark.unit
class TestDataConsistency:
    """Test data consistency and quality."""

    @pytest.fixture
    def provider(self):
        """Create provider instance."""
        return create_opyn_provider()

    def test_price_data_monotonic_timestamps(self, provider):
        """Test that price data has monotonic timestamps."""
        end = datetime.now()
        start = end - timedelta(days=1)

        df = provider.fetch_power_perp_price(start, end, interval="1h")

        # Check timestamps are monotonically increasing
        assert df.index.is_monotonic_increasing

    def test_no_negative_prices(self, provider):
        """Test that all prices are positive."""
        end = datetime.now()
        start = end - timedelta(days=1)

        df = provider.fetch_power_perp_price(start, end, interval="1h")

        assert (df["price"] > 0).all()

    def test_ohlcv_high_above_low(self, provider):
        """Test that OHLC high >= low."""
        end = datetime.now()
        start = end - timedelta(days=1)

        df = provider.fetch_ohlcv("OSQTHWETH", start, end, interval="1h")

        if len(df) > 0:
            assert (df["high"] >= df["low"]).all()

    def test_ohlcv_close_within_range(self, provider):
        """Test that close is between high and low."""
        end = datetime.now()
        start = end - timedelta(days=1)

        df = provider.fetch_ohlcv("OSQTHWETH", start, end, interval="1h")

        if len(df) > 0:
            assert (df["close"] <= df["high"]).all()
            assert (df["close"] >= df["low"]).all()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
