"""
Squeeth (ETH²) Specific Pricing
================================

Specialized pricer for Squeeth power perpetuals.

Squeeth is a power perpetual with power = 2, tracking (ETH/ETH_0)² - 1.

Key Features:
-------------
- Long volatility: Gains from volatility increases
- No upside cap: Theoretical unlimited upside
- Downside limited: Losses bounded by initial collateral
- Funding: Based on variance difference (realized - implied)

Pricing Formula:
---------------
V = 2 * σ² * τ

where:
- σ²: Annualized variance
- τ: Funding period (typically 1 hour = 1/24 year)

Mark-up Analysis:
----------------
The observed Squeeth price typically includes:
1. Theoretical variance component: 2 * σ² * τ
2. Convenience yield: Premium for holding vol exposure
3. Liquidity premium: Compensation for illiquidity
4. Counterparty risk: Small but non-zero

Observed Price = Theoretical + Mark-up
"""

from typing import Dict, Optional, Union

import numpy as np
import pandas as pd

from squeeth_arb.pricing.power_perp import PowerPerpPricer, compute_realized_variance


class SqueethPricer(PowerPerpPricer):
    """
    Squeeth-specific pricer with ETH² conventions.

    Usage:
        pricer = SqueethPricer(base_eth_price=3000)
        theoretical = pricer.price_from_variance(variance=0.25, eth_price=3200)

        # Get full breakdown
        breakdown = pricer.price_breakdown(eth_price=3200, variance=0.25)
    """

    def __init__(
        self,
        base_eth_price: float = 3000.0,
        risk_free_rate: float = 0.0,
        funding_period_hours: float = 1.0,
    ):
        """
        Initialize Squeeth pricer.

        Args:
            base_eth_price: Reference ETH price for index calculation
            risk_free_rate: Annual risk-free rate (typically 0 for crypto)
            funding_period_hours: Funding period in hours (default: 1)
        """
        funding_period_years = funding_period_hours / 24 / 365

        super().__init__(
            power=2.0,
            base_price=base_eth_price,
            risk_free_rate=risk_free_rate,
            funding_period=funding_period_years,
        )

        self.base_eth_price = base_eth_price
        self.funding_period_hours = funding_period_hours

    def price_from_variance(
        self,
        variance: Union[float, np.ndarray, pd.Series],
        eth_price: float,
        drift: Optional[float] = None,
    ) -> Union[float, np.ndarray, pd.Series]:
        """
        Calculate Squeeth price from variance.

        Squeeth formula: V = 2 * σ² * τ

        where τ = 1 hour = 1/24 year for hourly funding

        Args:
            variance: Annualized variance (σ²)
            eth_price: Current ETH price
            drift: Price drift (usually ignored for perps)

        Returns:
            Theoretical Squeeth price
        """
        # Squeeth specific: 2 * variance * funding_period
        theoretical = 2 * variance * self.params.funding_period

        if isinstance(variance, pd.Series):
            return pd.Series(theoretical, index=variance.index)
        return theoretical

    def price_breakdown(
        self,
        eth_price: float,
        variance: float,
        observed_price: Optional[float] = None,
        cumulative_funding: float = 0.0,
    ) -> Dict[str, float]:
        """
        Get complete price breakdown.

        Args:
            eth_price: Current ETH price
            variance: Annualized variance
            observed_price: Observed market price (if available)
            cumulative_funding: Cumulative funding

        Returns:
            Dict with:
                - eth_price: Input ETH price
                - base_eth_price: Reference price
                - eth_ratio: ETH / base_ETH
                - index: Theoretical index (ETH/base_ETH)²
                - variance: Input variance
                - vol: Implied volatility (√variance)
                - theoretical_price: 2 * variance * tau
                - funding_adjusted: theoretical - cumulative_funding
                - observed_price: Input observed price (if provided)
                - markup: observed - theoretical (if observed provided)
                - markup_pct: markup / theoretical * 100
                - annualized_markup: markup annualized
        """
        eth_ratio = eth_price / self.base_eth_price
        index = eth_ratio ** 2
        vol = np.sqrt(variance)
        theoretical = self.price_from_variance(variance, eth_price)

        result = {
            "eth_price": eth_price,
            "base_eth_price": self.base_eth_price,
            "eth_ratio": eth_ratio,
            "index": index,
            "variance": variance,
            "vol": vol,
            "theoretical_price": float(theoretical),
            "funding_adjusted": float(theoretical - cumulative_funding),
        }

        if observed_price is not None:
            markup = observed_price - theoretical
            markup_pct = (markup / theoretical * 100) if theoretical != 0 else 0

            # Annualized markup (for comparison with variance)
            # Markup is in price units, variance is annualized
            # To annualize: markup / tau
            annualized_markup = markup / self.params.funding_period

            result.update({
                "observed_price": observed_price,
                "markup": markup,
                "markup_pct": markup_pct,
                "annualized_markup": annualized_markup,
                "implied_variance_from_observed": observed_price / (2 * self.params.funding_period),
            })

        return result

    def delta_hedge_ratio(
        self,
        eth_price: float,
    ) -> float:
        """
        Calculate delta hedge ratio for Squeeth.

        Delta = d(price)/d(ETH) = 2 * (ETH / ETH_0)

        This means for every 1 Squeeth contract, you need 2 * (ETH/ETH_0)
        ETH units to be delta-neutral.

        Args:
            eth_price: Current ETH price

        Returns:
            Delta (units of ETH per Squeeth contract)
        """
        return 2 * eth_price / self.base_eth_price

    def compute_funding_from_variance_diff(
        self,
        realized_var: float,
        implied_var: float,
    ) -> float:
        """
        Compute funding from variance difference.

        Funding ≈ 2 * (realized_var - implied_var) * tau

        Positive funding = longs pay shorts (realized > implied)
        Negative funding = shorts pay longs (implied > realized)

        Args:
            realized_var: Realized variance over period
            implied_var: Implied variance at start of period

        Returns:
            Funding rate (as decimal, not annualized)
        """
        return 2 * (realized_var - implied_var) * self.params.funding_period

    def compute_implied_variance(
        self,
        observed_price: float,
    ) -> float:
        """
        Back out implied variance from observed price.

        V = 2 * σ² * τ
        → σ² = V / (2 * τ)

        Args:
            observed_price: Observed Squeeth price

        Returns:
            Implied annualized variance
        """
        if self.params.funding_period <= 0:
            raise ValueError("funding_period must be positive")

        implied_var = observed_price / (2 * self.params.funding_period)
        return implied_var

    def compute_implied_volatility(
        self,
        observed_price: float,
    ) -> float:
        """
        Back out implied volatility from observed price.

        Args:
            observed_price: Observed Squeeth price

        Returns:
            Implied annualized volatility
        """
        implied_var = self.compute_implied_variance(observed_price)
        return np.sqrt(implied_var)

    def validate_price_series(
        self,
        prices: pd.Series,
        eth_prices: pd.Series,
    ) -> Dict[str, any]:
        """
        Validate price series for Squeeth.

        Checks:
        - Prices are positive
        - Index tracks ETH² reasonably
        - No obvious outliers

        Args:
            prices: Squeeth price series
            eth_prices: ETH price series

        Returns:
            Dict with validation results
        """
        result = {
            "valid": True,
            "issues": [],
        }

        # Check for negative prices
        if (prices <= 0).any():
            result["valid"] = False
            result["issues"].append("Negative or zero Squeeth prices found")

        # Check length match
        if len(prices) != len(eth_prices):
            result["issues"].append(
                f"Length mismatch: Squeeth={len(prices)}, ETH={len(eth_prices)}"
            )

        # Check for extreme values
        price_mean = prices.mean()
        price_std = prices.std()
        outliers = (np.abs(prices - price_mean) > 5 * price_std).sum()
        if outliers > 0:
            result["issues"].append(f"{outliers} extreme outliers detected")

        # Check index correlation
        theoretical_index = (eth_prices / self.base_eth_price) ** 2
        correlation = prices.corr(theoretical_index)

        result["correlation_with_index"] = correlation
        if correlation < 0.5:
            result["issues"].append(
                f"Low correlation with index ({correlation:.2f})"
            )

        result["n_obs"] = len(prices)
        result["price_mean"] = float(price_mean)
        result["price_std"] = float(price_std)
        result["index_mean"] = float(theoretical_index.mean())

        return result


def compute_squeeth_fair_value(
    eth_price: float,
    forecast_variance: float,
    base_eth_price: float = 3000.0,
    funding_period_hours: float = 1.0,
) -> Dict[str, float]:
    """
    Convenience function to compute Squeeth fair value.

    Args:
        eth_price: Current ETH price
        forecast_variance: Forecasted annualized variance
        base_eth_price: Reference ETH price
        funding_period_hours: Funding period in hours

    Returns:
        Dict with:
            - fair_value: Theoretical Squeeth price
            - index: (ETH/base_ETH)²
            - implied_vol: √forecast_variance
    """
    pricer = SqueethPricer(
        base_eth_price=base_eth_price,
        funding_period_hours=funding_period_hours,
    )

    fair_value = pricer.price_from_variance(forecast_variance, eth_price)
    index = pricer.compute_index(eth_price)

    return {
        "fair_value": float(fair_value),
        "index": index,
        "implied_vol": np.sqrt(forecast_variance),
        "variance": forecast_variance,
    }
