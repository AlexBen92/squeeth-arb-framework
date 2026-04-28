"""
Power Perpetual Pricing
=======================

Theoretical pricing for power perpetuals.

Power Perpetual Definition:
---------------------------
A power perpetual is a derivative that tracks (S_T / S_0)^p - 1,
where S is the underlying price and p is the power exponent.

For p = 2 (Squeeth), the payoff is (ETH_T / ETH_0)² - 1.

Theoretical Value:
------------------
Under Black-Scholes with risk-free rate r and volatility σ,
the value at time t with time to expiry T is:

V_t = E[(S_T / S_0)^p] - 1

For a perpetual with funding, we take the limit as T → 0 and
account for continuous funding.

For p = 2 (Squeeth):
--------------------
V_t ≈ 2 * σ² * τ

where τ is the funding period (typically 1 hour = 1/24 year).

This means Squeeth price is approximately:
2 × (annualized variance) × (funding period)

Model Assumptions:
-----------------
1. Geometric Brownian Motion for underlying
2. Constant volatility (for simple model)
3. Risk-neutral pricing
4. No jumps or regime changes

Limitations:
-----------
- Real crypto markets show fat tails
- Volatility is stochastic
- Leverage effect exists (vol ↑ after price ↓)
- Funding is not perfectly continuous

References:
----------
- https://www.paradigm.xyz/2021/05/power-perpetuals/
- https://www.opyn.co/blog/squeeth
"""

from dataclasses import dataclass
from typing import Dict, Optional, Union

import numpy as np
import pandas as pd


@dataclass
class PowerPerpParams:
    """Parameters for power perpetual pricing."""
    power: float = 2.0           # Exponent p (2 for Squeeth)
    base_price: float = 1.0      # Reference price S_0
    risk_free_rate: float = 0.0  # Risk-free rate (often negligible for crypto)
    funding_period: float = 1/24 # Funding period in years (1 hour)


class PowerPerpPricer:
    """
    Theoretical pricer for power perpetuals.

    Usage:
        pricer = PowerPerpPricer(power=2)
        theoretical_price = pricer.price_from_variance(
            variance=0.25,  # 50% vol → 25% variance
            eth_price=3000,
        )
    """

    def __init__(
        self,
        power: float = 2.0,
        base_price: float = 1.0,
        risk_free_rate: float = 0.0,
        funding_period: float = 1/24,
    ):
        """
        Initialize power perp pricer.

        Args:
            power: Exponent p (default: 2 for Squeeth)
            base_price: Reference price for index calculation
            risk_free_rate: Annual risk-free rate
            funding_period: Funding period in years (1/24 for hourly)
        """
        self.params = PowerPerpParams(
            power=power,
            base_price=base_price,
            risk_free_rate=risk_free_rate,
            funding_period=funding_period,
        )

    def price_from_variance(
        self,
        variance: Union[float, np.ndarray, pd.Series],
        eth_price: float,
        drift: Optional[float] = None,
    ) -> Union[float, np.ndarray, pd.Series]:
        """
        Calculate theoretical price from forecasted variance.

        For power perpetual with exponent p, under Black-Scholes:
        V ≈ 0.5 * p * (p-1) * σ² * τ

        For p = 2 (Squeeth): V ≈ 2 * σ² * τ

        This is an approximation valid for small τ and σ².

        Args:
            variance: Annualized variance (σ²)
            eth_price: Current ETH price (for index calculation)
            drift: Price drift (default: risk_free_rate)

        Returns:
            Theoretical power perp price
        """
        if drift is None:
            drift = self.params.risk_free_rate

        p = self.params.power
        tau = self.params.funding_period

        # Base formula: 0.5 * p * (p-1) * variance * tau
        # For p=2: 2 * variance * tau
        base_price = 0.5 * p * (p - 1) * variance * tau

        # Add drift component: p * drift * tau
        drift_component = p * drift * tau

        theoretical = base_price + drift_component

        # Handle different input types
        if isinstance(variance, pd.Series):
            return pd.Series(theoretical, index=variance.index)
        return theoretical

    def price_from_volatility(
        self,
        volatility: Union[float, np.ndarray, pd.Series],
        eth_price: float,
        drift: Optional[float] = None,
    ) -> Union[float, np.ndarray, pd.Series]:
        """
        Calculate theoretical price from volatility (σ, not variance).

        Args:
            volatility: Annualized volatility (σ, e.g., 0.5 for 50%)
            eth_price: Current ETH price
            drift: Price drift

        Returns:
            Theoretical power perp price
        """
        variance = volatility ** 2
        return self.price_from_variance(variance, eth_price, drift)

    def compute_index(
        self,
        eth_price: float,
        base_price: Optional[float] = None,
    ) -> float:
        """
        Compute the theoretical index value.

        Index = (ETH / ETH_base) ^ p

        For Squeeth (p=2): Index = (ETH / ETH_0)²

        Args:
            eth_price: Current ETH price
            base_price: Base ETH price (default: params.base_price)

        Returns:
            Index value
        """
        if base_price is None:
            base_price = self.params.base_price

        if base_price <= 0:
            raise ValueError("base_price must be positive")

        return (eth_price / base_price) ** self.params.power

    def compute_delta(
        self,
        eth_price: float,
        variance: float,
    ) -> float:
        """
        Compute delta of the power perpetual.

        Delta = dV/dS = p * (S / S_0)^(p-1) * (some factor)

        For p=2: Delta ≈ 2 * (ETH / ETH_0)

        This is an approximation for hedging purposes.

        Args:
            eth_price: Current ETH price
            variance: Current variance

        Returns:
            Delta (change in perp price per $1 change in ETH)
        """
        p = self.params.power
        base_price = self.params.base_price

        # Simplified delta for power perp
        delta = p * (eth_price / base_price) ** (p - 1)

        return delta

    def compute_gamma(
        self,
        eth_price: float,
    ) -> float:
        """
        Compute gamma (second derivative).

        Gamma = d²V/dS² = p * (p-1) * (S / S_0)^(p-2) / S_0

        For p=2: Gamma = 2 / ETH_0 (constant!)

        Args:
            eth_price: Current ETH price

        Returns:
            Gamma
        """
        p = self.params.power
        base_price = self.params.base_price

        gamma = p * (p - 1) * (eth_price / base_price) ** (p - 2) / base_price

        return gamma

    def compute_vega(
        self,
        eth_price: float,
        volatility: float,
    ) -> float:
        """
        Compute vega (sensitivity to volatility).

        For power perp: Vega ≈ 2 * σ * τ * S (approximate)

        Args:
            eth_price: Current ETH price
            volatility: Current volatility

        Returns:
            Vega (change in price per 1.0 change in volatility)
        """
        p = self.params.power
        tau = self.params.funding_period

        # Approximate vega
        vega = p * (p - 1) * volatility * tau * eth_price / self.params.base_price

        return vega

    def price_with_funding(
        self,
        variance: float,
        eth_price: float,
        cumulative_funding: float = 0.0,
    ) -> Dict[str, float]:
        """
        Compute price components including funding.

        Args:
            variance: Forecasted variance
            eth_price: Current ETH price
            cumulative_funding: Cumulative funding paid/received

        Returns:
            Dict with:
                - index: Theoretical index value
                - theoretical: Theoretical price without funding
                - with_funding: Price adjusted for funding
                - funding_component: Funding contribution
        """
        index = self.compute_index(eth_price)
        theoretical = self.price_from_variance(variance, eth_price)

        # Funding affects the mark-to-market value
        with_funding = theoretical - cumulative_funding

        return {
            "index": index,
            "theoretical": theoretical,
            "with_funding": with_funding,
            "funding_component": -cumulative_funding,
        }

    def validate_variance_input(
        self,
        variance: Union[float, np.ndarray],
    ) -> bool:
        """
        Validate variance input.

        Variance must be positive and reasonable (< 4 for 200% vol).

        Args:
            variance: Variance to validate

        Returns:
            True if valid

        Raises:
            ValueError: If invalid
        """
        if isinstance(variance, (int, float)):
            if variance <= 0:
                raise ValueError("Variance must be positive")
            if variance > 4:
                warnings.warn(
                    f"Variance {variance} is very high (> 200% vol)",
                    UserWarning,
                )
            return True

        if isinstance(variance, np.ndarray):
            if np.any(variance <= 0):
                raise ValueError("All variance values must be positive")
            if np.any(variance > 4):
                warnings.warn(
                    f"Variance contains values > 4 (200% vol)",
                    UserWarning,
                )
            return True

        return False

    def compute_price_series(
        self,
        variance_series: pd.Series,
        eth_prices: pd.Series,
    ) -> pd.Series:
        """
        Compute theoretical price series from variance and ETH prices.

        Args:
            variance_series: Series of forecasted variance
            eth_prices: Series of ETH prices

        Returns:
            Series of theoretical prices indexed like inputs
        """
        # Align indices
        if not variance_series.index.equals(eth_prices.index):
            # Use common index
            common_index = variance_series.index.intersection(eth_prices.index)
            variance_series = variance_series.loc[common_index]
            eth_prices = eth_prices.loc[common_index]

        prices = []
        for i, (var, eth) in enumerate(zip(variance_series, eth_prices)):
            price = self.price_from_variance(var, eth)
            prices.append(price)

        return pd.Series(prices, index=variance_series.index)


def compute_realized_variance(
    prices: pd.Series,
    window: int = 24,
    annualize: bool = True,
) -> pd.Series:
    """
    Compute realized variance from price series.

    Uses the standard estimator: sum of squared returns.

    Args:
        prices: Price series
        window: Rolling window size
        annualize: Whether to annualize (× 24 × 365 for hourly)

    Returns:
        Series of realized variance
    """
    returns = prices.pct_change()
    realized_var = returns.rolling(window).var()

    if annualize:
        # Assume hourly data → multiply by 24*365
        realized_var = realized_var * 24 * 365

    return realized_var


def compute_realized_volatility(
    prices: pd.Series,
    window: int = 24,
    annualize: bool = True,
) -> pd.Series:
    """
    Compute realized volatility from price series.

    Args:
        prices: Price series
        window: Rolling window size
        annualize: Whether to annualize

    Returns:
        Series of realized volatility (σ, not variance)
    """
    realized_var = compute_realized_variance(prices, window, annualize)
    return np.sqrt(realized_var)
