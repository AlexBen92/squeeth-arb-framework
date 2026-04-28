"""
Greeks Calculator
=================

Calculate and track option Greeks for power perpetuals.
"""

from dataclasses import dataclass
from typing import Optional, Tuple
import numpy as np


@dataclass
class GreeksExposure:
    """Current Greeks exposure."""
    delta: float = 0.0
    gamma: float = 0.0
    vega: float = 0.0
    theta: float = 0.0
    notional: float = 0.0

    def __add__(self, other: "GreeksExposure") -> "GreeksExposure":
        """Add two Greeks exposures."""
        return GreeksExposure(
            delta=self.delta + other.delta,
            gamma=self.gamma + other.gamma,
            vega=self.vega + other.vega,
            theta=self.theta + other.theta,
            notional=self.notional + other.notional,
        )

    def __sub__(self, other: "GreeksExposure") -> "GreeksExposure":
        """Subtract two Greeks exposures."""
        return GreeksExposure(
            delta=self.delta - other.delta,
            gamma=self.gamma - other.gamma,
            vega=self.vega - other.vega,
            theta=self.theta - other.theta,
            notional=self.notional - other.notional,
        )

    def magnitude(self) -> float:
        """Calculate overall magnitude of exposure."""
        return np.sqrt(
            self.delta ** 2 +
            self.gamma ** 2 +
            self.vega ** 2
        )


class GreeksCalculator:
    """
    Calculate Greeks for power perpetuals.

    For Squeeth (ETH^2 power perpetual):
    - Delta = 2 * (S / S_0)
    - Gamma = 2 / S_0
    - Vega ≈ position * time_to_expiry
    - Theta ≈ -vega * variance / time_to_expiry
    """

    def __init__(self, base_price: float = 3000.0):
        """
        Initialize Greeks calculator.

        Args:
            base_price: Base ETH price for normalization
        """
        self.base_price = base_price

    def calculate_squeeth_greeks(
        self,
        quantity: float,
        eth_price: float,
        variance: float,
        time_to_expiry: float = 1.0 / 24 / 365,  # 1 hour
    ) -> GreeksExposure:
        """
        Calculate Greeks for a Squeeth position.

        Args:
            quantity: Number of contracts (positive = long, negative = short)
            eth_price: Current ETH price
            variance: Current variance
            time_to_expiry: Time to funding (years)

        Returns:
            Greeks exposure
        """
        # Delta: dP/dS = 2 * quantity * (S / S_0)
        delta = 2 * quantity * (eth_price / self.base_price)

        # Gamma: d^2P/dS^2 = 2 * quantity / S_0
        gamma = 2 * quantity / self.base_price

        # Vega: dP/dσ ≈ quantity * 2 * S * sqrt(t)
        # For power perpetuals, vega is approximately linear in time
        vega = quantity * 2 * eth_price * np.sqrt(time_to_expiry)

        # Theta: dP/dt (time decay)
        # For power perpetuals, theta is approximately -vega * variance / 2
        theta = -vega * variance / 2

        # Notional value
        notional = abs(quantity) * eth_price

        return GreeksExposure(
            delta=delta,
            gamma=gamma,
            vega=vega,
            theta=theta,
            notional=notional,
        )

    def calculate_portfolio_greeks(
        self,
        positions: list,
        eth_price: float,
        variance: float,
    ) -> GreeksExposure:
        """
        Calculate portfolio Greeks from multiple positions.

        Args:
            positions: List of (quantity, time_to_expiry) tuples
            eth_price: Current ETH price
            variance: Current variance

        Returns:
            Total Greeks exposure
        """
        total_greeks = GreeksExposure()

        for quantity, tte in positions:
            greeks = self.calculate_squeeth_greeks(
                quantity=quantity,
                eth_price=eth_price,
                variance=variance,
                time_to_expiry=tte,
            )
            total_greeks = total_greeks + greeks

        return total_greeks

    def calculate_delta_neutral_hedge(
        self,
        squeeth_quantity: float,
        eth_price: float,
    ) -> float:
        """
        Calculate ETH quantity needed for delta-neutral hedge.

        Args:
            squeeth_quantity: Squeeth position
            eth_price: Current ETH price

        Returns:
            ETH quantity to hedge (positive = long ETH for hedge)
        """
        squeeth_delta = 2 * squeeth_quantity * (eth_price / self.base_price)
        return -squeeth_delta  # Opposite sign to hedge

    def calculate_gamma_pnl(
        self,
        gamma: float,
        price_change: float,
    ) -> float:
        """
        Calculate PnL from gamma exposure.

        Gamma PnL ≈ 0.5 * gamma * (dS)^2

        Args:
            gamma: Gamma exposure
            price_change: Price change (dS)

        Returns:
            Gamma PnL
        """
        return 0.5 * gamma * price_change ** 2

    def calculate_vega_pnl(
        self,
        vega: float,
        vol_change: float,
    ) -> float:
        """
        Calculate PnL from vega exposure.

        Vega PnL = vega * dσ

        Args:
            vega: Vega exposure
            vol_change: Volatility change (dσ)

        Returns:
            Vega PnL
        """
        return vega * vol_change

    def estimate_delta_decay(
        self,
        current_delta: float,
        time_elapsed: float,
        funding_period: float = 1.0 / 24 / 365,  # 1 hour
    ) -> float:
        """
        Estimate delta decay over time.

        Delta decays as funding approaches.

        Args:
            current_delta: Current delta
            time_elapsed: Time elapsed (years)
            funding_period: Time to next funding (years)

        Returns:
            Estimated delta after time elapsed
        """
        # Linear approximation
        decay_factor = 1 - (time_elapsed / funding_period)
        return max(0, current_delta * decay_factor)

    def calculate_basis_risk(
        self,
        squeeth_delta: float,
        hedge_delta: float,
        correlation: float = 0.95,
    ) -> float:
        """
        Calculate basis risk from imperfect hedge.

        Args:
            squeeth_delta: Delta of Squeeth position
            hedge_delta: Delta of hedge position
            correlation: Correlation between Squeeth and hedge (0-1)

        Returns:
            Basis risk (residual delta)
        """
        residual_delta = squeeth_delta + hedge_delta

        # Adjust for correlation
        if correlation < 1.0:
            # Imperfect hedge increases risk
            residual_delta *= (1 + (1 - correlation))

        return residual_delta

    def get_greeks_report(
        self,
        greeks: GreeksExposure,
        eth_price: float,
    ) -> dict:
        """
        Generate a comprehensive Greeks report.

        Args:
            greeks: Current Greeks exposure
            eth_price: Current ETH price

        Returns:
            Dictionary with Greeks analysis
        """
        # Calculate dollar values
        delta_dollar = greeks.delta * eth_price
        gamma_dollar = greeks.gamma * eth_price ** 2 / 2  # Approx

        # Risk metrics
        price_move_risk = abs(greeks.delta) * eth_price * 0.01  # 1% move
        vol_move_risk = abs(greeks.vega) * 0.01  # 1% vol change

        return {
            "greeks": {
                "delta": greeks.delta,
                "gamma": greeks.gamma,
                "vega": greeks.vega,
                "theta": greeks.theta,
            },
            "dollar_values": {
                "delta": delta_dollar,
                "gamma_approx": gamma_dollar,
                "notional": greeks.notional,
            },
            "risk_estimates": {
                "price_move_1pct": price_move_risk,
                "vol_move_1pct": vol_move_risk,
            },
            "hedge_ratio": {
                "eth_needed": -greeks.delta,
                "eth_value_usd": -greeks.delta * eth_price,
            },
        }

    def validate_greeks_limits(
        self,
        greeks: GreeksExposure,
        max_delta: float,
        max_gamma: float,
        max_vega: float,
    ) -> Tuple[bool, list]:
        """
        Validate Greeks against limits.

        Args:
            greeks: Current Greeks
            max_delta: Maximum allowed delta
            max_gamma: Maximum allowed gamma
            max_vega: Maximum allowed vega

        Returns:
            (is_valid, list_of_breaches)
        """
        breaches = []

        if abs(greeks.delta) > max_delta:
            breaches.append(f"Delta {greeks.delta:.2f} exceeds limit {max_delta:.2f}")

        if abs(greeks.gamma) > max_gamma:
            breaches.append(f"Gamma {greeks.gamma:.2f} exceeds limit {max_gamma:.2f}")

        if abs(greeks.vega) > max_vega:
            breaches.append(f"Vega {greeks.vega:.2f} exceeds limit {max_vega:.2f}")

        return len(breaches) == 0, breaches
