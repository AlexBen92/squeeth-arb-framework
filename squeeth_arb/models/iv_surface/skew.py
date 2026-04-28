"""
Volatility Skew Modeling
=========================

Tools for modeling and utilizing the volatility skew surface.
"""

from dataclasses import dataclass
from typing import List, Optional, Tuple
import numpy as np
from enum import Enum


class SkewType(Enum):
    """Type of skew pattern."""
    NORMAL = "normal"          # Negative skew (typical for equities/crypto)
    REVERSE = "reverse"        # Positive skew (commodities)
    SMILE = "smile"            # Volatility smile
    FLAT = "flat"              # No skew


@dataclass
class SkewModel:
    """
    Volatility skew model.

    Captures the relationship between implied volatility and moneyness.
    """

    slope: float = -0.15           # dIV/d(log-moneyness)
    curvature: float = 0.05        # Second derivative
    atm_iv: float = 0.6            # ATM volatility
    skew_type: SkewType = SkewType.NORMAL

    def iv_at_moneyness(self, log_moneyness: float) -> float:
        """
        Get IV at a given moneyness.

        Args:
            log_moneyness: log(strike/spot)

        Returns:
            Implied volatility
        """
        if self.skew_type == SkewType.FLAT:
            return self.atm_iv

        # Quadratic skew model
        # IV = ATM + slope * m + curvature * m^2
        iv = self.atm_iv + self.slope * log_moneyness + self.curvature * log_moneyness ** 2

        return max(iv, 0.1)  # Floor at 10%

    def risk_reversal(self, delta: float = 0.25) -> float:
        """
        Compute risk reversal at a given delta.

        Args:
            delta: Delta level (e.g., 0.25 for 25-delta RR)

        Returns:
            Risk reversal value
        """
        # Approximate log-moneyness for delta
        # For normal returns: m ≈ -σ * sqrt(t) * N^(-1)(delta)
        # Using approximation for ATM
        m = -1.0  # Approximate for 25-delta

        iv_call = self.iv_at_moneyness(-m)
        iv_put = self.iv_at_moneyness(m)

        return iv_put - iv_call


def compute_skew_slope(
    ivs: np.ndarray,
    strikes: np.ndarray,
    spot: float,
    method: str = "linear",
) -> float:
    """
    Compute skew slope from IV data.

    Args:
        ivs: Array of implied volatilities
        strikes: Array of strike prices
        spot: Current spot price
        method: Method ("linear", "quadratic")

    Returns:
        Skew slope (dIV/d(log-moneyness))
    """
    log_moneyness = np.log(strikes / spot)

    if method == "linear":
        # Linear regression
        if len(ivs) < 2:
            return 0.0

        coeffs = np.polyfit(log_moneyness, ivs, 1)
        return coeffs[0]

    elif method == "quadratic":
        # Quadratic fit
        if len(ivs) < 3:
            return 0.0

        coeffs = np.polyfit(log_moneyness, ivs, 2)
        return coeffs[1]  # Linear term

    return 0.0


def compute_risk_reversal(
    surface_data: dict,
    delta: float = 0.25,
) -> float:
    """
    Compute risk reversal from surface data.

    Args:
        surface_data: Dict with 'calls' and 'puts' IV data
        delta: Delta level

    Returns:
        Risk reversal value
    """
    # This would require delta calculation from option prices
    # For now, return placeholder
    return surface_data.get("rr_25", 0.0)


def estimate_skew_from_returns(
    returns: np.ndarray,
    window: int = 30,
) -> SkewModel:
    """
    Estimate skew model from historical returns.

    Uses the skewness and kurtosis of returns to estimate
    the volatility skew.

    Args:
        returns: Array of returns
        window: Lookback window

    Returns:
        Estimated SkewModel
    """
    if len(returns) < window:
        return SkewModel()

    recent_returns = returns[-window:]

    # Compute statistics
    std = np.std(recent_returns)
    skewness = np.mean((recent_returns - np.mean(recent_returns)) ** 3) / (std ** 3)
    kurtosis = np.mean((recent_returns - np.mean(recent_returns)) ** 4) / (std ** 4)

    # Map to skew parameters
    # Negative return skew -> negative IV skew
    slope = -skewness * 0.3

    # High kurtosis -> more curvature (smile)
    curvature = max(0, (kurtosis - 3) * 0.05)

    # ATM vol from historical
    atm_iv = std * np.sqrt(365)

    skew_type = SkewType.NORMAL if slope < 0 else SkewType.REVERSE
    if abs(slope) < 0.02:
        skew_type = SkewType.FLAT

    return SkewModel(
        slope=slope,
        curvature=curvature,
        atm_iv=atm_iv,
        skew_type=skew_type,
    )


def interpolate_skew(
    skew_models: List[SkewModel],
    ttes: List[float],
    target_tte: float,
) -> SkewModel:
    """
    Interpolate skew models across expiries.

    Args:
        skew_models: List of skew models for different expiries
        ttes: Corresponding times to expiry
        target_tte: Target time to expiry

    Returns:
        Interpolated SkewModel
    """
    if len(skew_models) == 0:
        return SkewModel()

    if len(skew_models) == 1:
        return skew_models[0]

    # Find bracketing models
    sorted_pairs = sorted(zip(ttes, skew_models), key=lambda x: x[0])

    before = [(t, m) for t, m in sorted_pairs if t <= target_tte]
    after = [(t, m) for t, m in sorted_pairs if t > target_tte]

    if before and after:
        # Interpolate
        t1, m1 = before[-1]
        t2, m2 = after[0]

        weight = (target_tte - t1) / (t2 - t1)

        return SkewModel(
            slope=m1.slope + weight * (m2.slope - m1.slope),
            curvature=m1.curvature + weight * (m2.curvature - m1.curvature),
            atm_iv=m1.atm_iv + weight * (m2.atm_iv - m1.atm_iv),
            skew_type=m1.skew_type,
        )
    elif before:
        return before[-1][1]
    else:
        return after[0][1]


def compute_skew_adjusted_power_variance(
    base_variance: float,
    skew: SkewModel,
    power: int = 2,
) -> float:
    """
    Compute variance adjusted for skew in power perpetuals.

    For power perpetuals, the skew affects the fair value
    because of the convex payoff.

    Args:
        base_variance: Base ATM variance
        skew: Skew model
        power: Power exponent (2 for Squeeth)

    Returns:
        Adjusted variance
    """
    # The adjustment depends on:
    # 1. The slope of the skew
    # 2. The power (convexity)
    # 3. The curvature

    # For power 2 (Squeeth), negative skew increases the fair value
    # because downside moves are magnified by the square

    # Approximation based on moment calculations
    skew_adjustment = abs(skew.slope) * (power - 1) * 0.3
    curvature_adjustment = skew.curvature * (power - 1) * 0.1

    adjusted_variance = base_variance * (1 + skew_adjustment + curvature_adjustment)

    return adjusted_variance
