"""
Unit tests for pricing modules.
"""

import pytest
import numpy as np
import pandas as pd
from datetime import datetime

from squeeth_arb.pricing import SqueethPricer, MarkUpCalculator, compute_realized_variance


class TestSqueethPricer:
    """Test Squeeth pricing functions."""

    @pytest.fixture
    def pricer(self):
        return SqueethPricer(base_eth_price=3000.0)

    def test_price_from_variance(self, pricer):
        """Test price calculation from variance."""
        variance = 0.25  # 50% vol
        eth_price = 3000.0

        price = pricer.price_from_variance(variance, eth_price)

        # V = 2 * variance * tau
        # tau = 1 hour = 1/24/365 year
        expected = 2 * 0.25 * (1 / 24 / 365)

        assert abs(price - expected) < 1e-6

    def test_index_calculation(self, pricer):
        """Test index calculation."""
        # ETH at same price as base
        assert pricer.compute_index(3000.0) == 1.0

        # ETH doubled
        assert abs(pricer.compute_index(6000.0) - 4.0) < 1e-6

        # ETH halved
        assert abs(pricer.compute_index(1500.0) - 0.25) < 1e-6

    def test_delta_calculation(self, pricer):
        """Test delta hedge ratio."""
        # At base price
        delta = pricer.delta_hedge_ratio(3000.0)
        assert abs(delta - 2.0) < 1e-6  # 2 * (3000/3000)

        # Double price
        delta = pricer.delta_hedge_ratio(6000.0)
        assert abs(delta - 4.0) < 1e-6  # 2 * (6000/3000)

    def test_compute_implied_variance(self, pricer):
        """Test backing out implied variance."""
        observed_price = 0.001  # Example price
        implied_var = pricer.compute_implied_variance(observed_price)

        # V = 2 * var * tau
        # var = V / (2 * tau)
        tau = pricer.params.funding_period
        expected_var = observed_price / (2 * tau)

        assert abs(implied_var - expected_var) < 1e-6

    def test_price_breakdown(self, pricer):
        """Test complete price breakdown."""
        result = pricer.price_breakdown(
            eth_price=3200.0,
            variance=0.25,
            observed_price=0.0015,
        )

        assert result["eth_price"] == 3200.0
        assert result["variance"] == 0.25
        assert result["vol"] == 0.5
        assert "markup" in result
        assert "implied_variance" in result


class TestMarkupCalculator:
    """Test mark-up analysis."""

    @pytest.fixture
    def calculator(self):
        return MarkUpCalculator(
            entry_threshold=0.02,
            exit_threshold=0.005,
        )

    def test_compute_markup_overpriced(self, calculator):
        """Test mark-up when overpriced."""
        analysis = calculator.compute_markup(
            observed_price=0.0015,
            theoretical_price=0.0010,
            eth_price=3000.0,
        )

        assert analysis.markup > 0
        assert analysis.is_overpriced == True
        assert analysis.markup_pct > 0

    def test_compute_markup_underpriced(self, calculator):
        """Test mark-up when underpriced."""
        analysis = calculator.compute_markup(
            observed_price=0.0005,
            theoretical_price=0.0010,
            eth_price=3000.0,
        )

        assert analysis.markup < 0
        assert analysis.is_overpriced == False

    def test_should_trade(self, calculator):
        """Test trade decision logic."""
        # At threshold exactly
        markup = 0.02  # Exactly at entry
        assert calculator.should_trade(markup, costs=0.005) == True

        # Below threshold
        markup = 0.01
        assert calculator.should_trade(markup, costs=0.005) == False

        # Below costs
        markup = 0.004
        assert calculator.should_trade(markup, costs=0.005) == False


class TestRealizedVariance:
    """Test realized variance calculation."""

    @pytest.fixture
    def sample_prices(self):
        # Create price series with known variance
        np.random.seed(42)
        returns = np.random.normal(0, 0.01, 100)
        prices = 100 * np.exp(returns.cumsum())
        return pd.Series(prices)

    def test_compute_realized_variance(self, sample_prices):
        """Test variance computation."""
        rv = compute_realized_variance(sample_prices, window=24)

        # Should have NaN for initial periods
        assert rv.isna().sum() > 0
        assert rv.isna().sum() < 24

        # Should be positive
        assert (rv.dropna() > 0).all()

    def test_compute_realized_volatility(self, sample_prices):
        """Test volatility computation."""
        from squeeth_arb.pricing.power_perp import compute_realized_volatility

        rv = compute_realized_volatility(sample_prices, window=24)

        # Vol should be sqrt of var
        var = compute_realized_variance(sample_prices, window=24)
        assert np.allclose(rv.dropna(), np.sqrt(var.dropna()), rtol=1e-5)
