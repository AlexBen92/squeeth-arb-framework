"""
Implied Volatility Surface
===========================

Defines the IV surface structure and providers for market-implied volatility data.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple
import numpy as np
import pandas as pd
from enum import Enum


class OptionType(Enum):
    """Option type."""
    CALL = "call"
    PUT = "put"


@dataclass
class IVPoint:
    """
    A single point on the IV surface.

    Attributes:
        expiry: Option expiration date
        strike: Strike price
        iv: Implied volatility (annualized)
        option_type: Call or Put
        timestamp: When this data was observed
    """
    expiry: datetime
    strike: float
    iv: float
    option_type: OptionType = OptionType.CALL
    timestamp: datetime = field(default_factory=datetime.now)

    @property
    def time_to_expiry(self) -> float:
        """Time to expiry in years."""
        delta = self.expiry - self.timestamp
        return max(delta.total_seconds() / 31536000, 1/365)  # Min 1 day

    @property
    def moneyness(self, spot: float) -> float:
        """Log moneyness: log(strike/spot)."""
        return np.log(self.strike / spot)


@dataclass
class ATMVol:
    """
    At-the-money volatility for a given expiry.

    Attributes:
        expiry: Expiration date
        iv: ATM implied volatility
        timestamp: Observation timestamp
    """
    expiry: datetime
    iv: float
    timestamp: datetime = field(default_factory=datetime.now)

    @property
    def time_to_expiry(self) -> float:
        """Time to expiry in years."""
        delta = self.expiry - self.timestamp
        return max(delta.total_seconds() / 31536000, 1/365)


@dataclass
class SkewPoint:
    """
    Skew information at a given expiry.

    Attributes:
        expiry: Expiration date
        slope: Risk reversal slope (change in IV per log-moneyness)
       二十五_delta_risk_reversal: 25-delta risk reversal
        timestamp: Observation timestamp
    """
    expiry: datetime
    slope: float
    twenty_five_delta_rr: float = 0.0
    timestamp: datetime = field(default_factory=datetime.now)


class VolSurface:
    """
    Implied volatility surface.

    Stores IV data and provides interpolation/extrapolation.
    """

    def __init__(self, spot: float):
        """
        Initialize IV surface.

        Args:
            spot: Current spot price
        """
        self.spot = spot
        self._points: List[IVPoint] = []
        self._atm_vols: List[ATMVol] = []
        self._skew_points: List[SkewPoint] = []

    def add_point(self, point: IVPoint) -> None:
        """Add a point to the surface."""
        self._points.append(point)

    def add_atm_vol(self, atm: ATMVol) -> None:
        """Add ATM volatility."""
        self._atm_vols.append(atm)

    def add_skew(self, skew: SkewPoint) -> None:
        """Add skew point."""
        self._skew_points.append(skew)

    def get_atm_iv(self, expiry_days: int) -> Optional[float]:
        """
        Get ATM IV for a given expiry.

        Args:
            expiry_days: Days to expiry

        Returns:
            ATM IV or None if not available
        """
        target_tte = expiry_days / 365

        # Find closest ATM vol
        if not self._atm_vols:
            return None

        sorted_atm = sorted(self._atm_vols, key=lambda x: x.time_to_expiry)

        # Find bracketing values
        before = [x for x in sorted_atm if x.time_to_expiry <= target_tte]
        after = [x for x in sorted_atm if x.time_to_expiry > target_tte]

        if before and after:
            # Interpolate
            t1 = before[-1].time_to_expiry
            t2 = after[0].time_to_expiry
            v1 = before[-1].iv
            v2 = after[0].iv

            if t2 - t1 > 0:
                weight = (target_tte - t1) / (t2 - t1)
                return v1 + weight * (v2 - v1)

        elif before:
            return before[-1].iv
        elif after:
            return after[0].iv

        return None

    def get_term_structure(self) -> pd.DataFrame:
        """
        Get the term structure as a DataFrame.

        Returns:
            DataFrame with columns: tte, iv
        """
        if not self._atm_vols:
            return pd.DataFrame(columns=['tte', 'iv'])

        data = [{
            'tte': atm.time_to_expiry,
            'iv': atm.iv,
            'expiry': atm.expiry,
        } for atm in self._atm_vols]

        return pd.DataFrame(data).sort_values('tte')

    def get_variance_curve(self) -> np.ndarray:
        """
        Get the variance term structure.

        Returns:
            Array of variance values (iv^2)
        """
        ts = self.get_term_structure()
        if ts.empty:
            return np.array([])

        return ts['iv'].values ** 2

    def get_skew_slope(self, expiry_days: int) -> float:
        """
        Get skew slope for a given expiry.

        Args:
            expiry_days: Days to expiry

        Returns:
            Skew slope (IV change per log-moneyness)
        """
        target_tte = expiry_days / 365

        if not self._skew_points:
            return 0.0

        # Find closest skew point
        sorted_skew = sorted(self._skew_points, key=lambda x: x.time_to_expiry)

        closest = min(
            sorted_skew,
            key=lambda x: abs(x.time_to_expiry - target_tte),
            default=None
        )

        return closest.slope if closest else 0.0


class IVSurfaceProvider:
    """
    Base class for IV data providers.
    """

    def fetch_surface(
        self,
        timestamp: datetime,
        max_expiry_days: int = 90,
    ) -> Optional[VolSurface]:
        """
        Fetch the complete IV surface.

        Args:
            timestamp: Timestamp for the data
            max_expiry_days: Maximum expiry to fetch

        Returns:
            VolSurface or None
        """
        raise NotImplementedError

    def fetch_atm(
        self,
        timestamp: datetime,
        expiries: List[int],
    ) -> List[ATMVol]:
        """
        Fetch ATM volatilities for specific expiries.

        Args:
            timestamp: Timestamp for the data
            expiries: List of days to expiry

        Returns:
            List of ATMVol
        """
        raise NotImplementedError


class DeribitIVProvider(IVSurfaceProvider):
    """
    Deribit IV data provider.

    In production, this would connect to Deribit's REST API.
    For now, provides a scaffold and mock data generation.
    """

    def __init__(
        self,
        base_iv: float = 0.6,  # 60% vol for ETH
        term_slope: float = -0.1,  # Term structure slope
        skew_value: float = -0.15,  # Negative skew
        use_mock: bool = True,
    ):
        """
        Initialize Deribit provider.

        Args:
            base_iv: Base ATM IV
            term_slope: Term structure slope (IV change per year)
            skew_value: Skew parameter
            use_mock: If True, use mock data instead of API
        """
        self.base_iv = base_iv
        self.term_slope = term_slope
        self.skew_value = skew_value
        self.use_mock = use_mock

    def fetch_surface(
        self,
        timestamp: datetime,
        max_expiry_days: int = 90,
        spot: Optional[float] = None,
    ) -> Optional[VolSurface]:
        """
        Fetch IV surface from Deribit.

        Args:
            timestamp: Data timestamp
            max_expiry_days: Maximum expiry
            spot: Current spot price

        Returns:
            VolSurface
        """
        if self.use_mock:
            return self._generate_mock_surface(timestamp, max_expiry_days, spot)
        else:
            return self._fetch_from_api(timestamp, max_expiry_days)

    def _generate_mock_surface(
        self,
        timestamp: datetime,
        max_expiry_days: int,
        spot: Optional[float] = None,
    ) -> VolSurface:
        """Generate mock IV surface for testing."""
        spot = spot or 3000.0
        surface = VolSurface(spot=spot)

        # Generate ATM vols for various expiries
        expiry_days = [1, 7, 14, 30, 60, 90]

        for days in expiry_days:
            if days > max_expiry_days:
                continue

            tte = days / 365
            # Term structure effect
            iv = self.base_iv * (1 + self.term_slope * tte)
            iv = max(iv, 0.2)  # Floor

            expiry = timestamp + timedelta(days=days)
            surface.add_atm_vol(ATMVol(expiry=expiry, iv=iv, timestamp=timestamp))

            # Add skew
            slope = self.skew_value * (1 + 0.5 * tte)
            surface.add_skew(SkewPoint(
                expiry=expiry,
                slope=slope,
                timestamp=timestamp
            ))

        return surface

    def _fetch_from_api(
        self,
        timestamp: datetime,
        max_expiry_days: int,
    ) -> Optional[VolSurface]:
        """
        Fetch from Deribit API (to be implemented).

        This would involve:
        1. GET /api/v2/public/get_instruments?currency=ETH&kind=option
        2. For each expiry, get strike chain
        3. Compute IV from option prices using Black-Scholes
        """
        # TODO: Implement API integration
        return None

    def get_constant_maturity_variance(
        self,
        surface: VolSurface,
        target_days: int = 7,
    ) -> float:
        """
        Get constant-maturity variance.

        Useful for comparing variance at a fixed horizon.

        Args:
            surface: IV surface
            target_days: Target days to expiry

        Returns:
            Variance at target maturity
        """
        iv = surface.get_atm_iv(target_days)
        if iv is None:
            # Fallback to base IV
            iv = self.base_iv

        return iv ** 2


def compute_term_structure_variance(
    atm_vols: List[ATMVol],
    weights: Optional[np.ndarray] = None,
) -> float:
    """
    Compute a weighted average variance from term structure.

    Args:
        atm_vols: List of ATM vols
        weights: Optional weights (defaults to exponential decay)

    Returns:
        Weighted variance
    """
    if not atm_vols:
        return 0.25  # Default 50% vol

    variances = np.array([v.iv ** 2 for v in atm_vols])

    if weights is None:
        # Exponential decay weights (more weight on near term)
        ttes = np.array([v.time_to_expiry for v in atm_vols])
        weights = np.exp(-2 * ttes)
        weights = weights / weights.sum()

    weighted_var = np.sum(variances * weights)
    return weighted_var


def compute_skew_adjusted_variance(
    base_variance: float,
    skew_slope: float,
    power: int = 2,
) -> float:
    """
    Adjust variance based on skew for power perpetuals.

    Power perpetuals have higher sensitivity to vol skew than linear options.

    Args:
        base_variance: Base ATM variance
        skew_slope: Skew slope
        power: Power exponent (2 for Squeeth)

    Returns:
        Skew-adjusted variance
    """
    # For power perpetuals, negative skew increases the fair value
    # because the payoff is convex

    # Adjustment factor based on power
    adjustment = 1 + abs(skew_slope) * (power - 1) * 0.5

    return base_variance * adjustment
