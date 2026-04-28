"""
IV Surface Interpolation Methods
=================================

Various interpolation methods for the volatility surface.
"""

from abc import ABC, abstractmethod
from typing import List, Tuple, Optional
import numpy as np
from scipy.interpolate import (
    CubicSpline,
    RectBivariateSpline,
    griddata,
)
from scipy.optimize import minimize

from .surface import IVPoint, VolSurface


class IVInterpolator(ABC):
    """Base class for IV surface interpolation."""

    @abstractmethod
    def interpolate(
        self,
        points: List[IVPoint],
        target_tte: float,
        target_moneyness: float,
    ) -> float:
        """
        Interpolate IV at target point.

        Args:
            points: List of IV points
            target_tte: Target time to expiry
            target_moneyness: Target log-moneyness

        Returns:
            Interpolated IV
        """
        pass


class CubicSplineInterpolator(IVInterpolator):
    """
    Cubic spline interpolation across strikes for each expiry.
    """

    def __init__(self, spot: float):
        """
        Initialize interpolator.

        Args:
            spot: Current spot price for moneyness calculation
        """
        self.spot = spot
        self._splines: dict = {}

    def interpolate(
        self,
        points: List[IVPoint],
        target_tte: float,
        target_moneyness: float,
    ) -> float:
        """
        Interpolate using cubic spline.

        Args:
            points: List of IV points
            target_tte: Target time to expiry
            target_moneyness: Target log-moneyness

        Returns:
            Interpolated IV
        """
        if not points:
            return 0.5  # Default IV

        # Group by expiry
        by_expiry = {}
        for pt in points:
            tte = pt.time_to_expiry
            if tte not in by_expiry:
                by_expiry[tte] = []
            by_expiry[tte].append(pt)

        # Find closest expiry
        closest_tte = min(by_expiry.keys(), key=lambda x: abs(x - target_tte))
        expiry_points = by_expiry[closest_tte]

        if len(expiry_points) < 2:
            return expiry_points[0].iv if expiry_points else 0.5

        # Create spline
        moneyness = [pt.moneyness(self.spot) for pt in expiry_points]
        ivs = [pt.iv for pt in expiry_points]

        # Sort by moneyness
        sorted_data = sorted(zip(moneyness, ivs))
        moneyness = [x[0] for x in sorted_data]
        ivs = [x[1] for x in sorted_data]

        # Create spline
        spline = CubicSpline(moneyness, ivs)

        # Interpolate/extrapolate
        result = float(spline(target_moneyness))

        return max(result, 0.1)  # Floor


class SVIInterpolator(IVInterpolator):
    """
    Stochastic Volatility Inspired (SVI) interpolation.

    SVI parameterization:
    IV^2 * T = a + b * (rho * (m - m0) + sqrt((m - m0)^2 + sigma^2))

    where m is log-moneyness.
    """

    def __init__(
        self,
        spot: float,
        a: float = 0.1,
        b: float = 0.3,
        rho: float = -0.4,
        m0: float = 0.0,
        sigma: float = 0.2,
    ):
        """
        Initialize SVI interpolator.

        Args:
            spot: Current spot price
            a, b, rho, m0, sigma: SVI parameters
        """
        self.spot = spot
        self.params = {
            'a': a,
            'b': b,
            'rho': rho,
            'm0': m0,
            'sigma': sigma,
        }

    def _svi_variance(
        self,
        m: float,
        t: float,
        params: dict,
    ) -> float:
        """
        Compute SVI variance.

        Args:
            m: Log-moneyness
            t: Time to expiry
            params: SVI parameters

        Returns:
            Total variance (iv^2 * t)
        """
        a = params['a']
        b = params['b']
        rho = params['rho']
        m0 = params['m0']
        sigma = params['sigma']

        total_var = a + b * (
            rho * (m - m0) +
            np.sqrt((m - m0) ** 2 + sigma ** 2)
        )

        return total_var

    def interpolate(
        self,
        points: List[IVPoint],
        target_tte: float,
        target_moneyness: float,
    ) -> float:
        """
        Interpolate using SVI.

        Args:
            points: List of IV points
            target_tte: Target time to expiry
            target_moneyness: Target log-moneyness

        Returns:
            Interpolated IV
        """
        if not points:
            return 0.5

        # Fit SVI to data if possible
        if len(points) >= 5:
            params = self._fit_svi(points)
        else:
            params = self.params

        # Compute variance at target
        total_var = self._svi_variance(target_moneyness, target_tte, params)

        # Convert to IV
        iv = np.sqrt(total_var / max(target_tte, 1/365))

        return max(iv, 0.1)

    def _fit_svi(
        self,
        points: List[IVPoint],
    ) -> dict:
        """
        Fit SVI parameters to data.

        Args:
            points: IV points to fit

        Returns:
            Fitted parameters
        """
        def objective(params):
            test_params = {
                'a': params[0],
                'b': params[1],
                'rho': params[2],
                'm0': params[3],
                'sigma': params[4],
            }

            error = 0.0
            for pt in points:
                m = pt.moneyness(self.spot)
                t = pt.time_to_expiry

                # Ensure t is positive
                if t <= 0:
                    continue

                pred_var = self._svi_variance(m, t, test_params)
                target_var = (pt.iv ** 2) * t

                error += (pred_var - target_var) ** 2

            return error

        # Initial guess
        x0 = [
            self.params['a'],
            self.params['b'],
            self.params['rho'],
            self.params['m0'],
            self.params['sigma'],
        ]

        # Bounds (ensure no arbitrage)
        bounds = [
            (0.001, 1.0),   # a > 0
            (0.0, 2.0),     # b > 0
            (-1.0, 1.0),    # -1 <= rho <= 1
            (-1.0, 1.0),    # m0
            (0.001, 1.0),   # sigma > 0
        ]

        result = minimize(
            objective,
            x0,
            bounds=bounds,
            method='L-BFGS-B',
        )

        if result.success:
            return {
                'a': result.x[0],
                'b': result.x[1],
                'rho': result.x[2],
                'm0': result.x[3],
                'sigma': result.x[4],
            }

        return self.params


class BilinearInterpolator(IVInterpolator):
    """
    Simple bilinear interpolation on a regular grid.
    """

    def __init__(self, spot: float):
        """Initialize interpolator."""
        self.spot = spot

    def interpolate(
        self,
        points: List[IVPoint],
        target_tte: float,
        target_moneyness: float,
    ) -> float:
        """
        Interpolate using bilinear interpolation.

        Args:
            points: List of IV points
            target_tte: Target time to expiry
            target_moneyness: Target log-moneyness

        Returns:
            Interpolated IV
        """
        if not points:
            return 0.5

        # Convert to arrays
        ttes = np.array([pt.time_to_expiry for pt in points])
        moneyness = np.array([pt.moneyness(self.spot) for pt in points])
        ivs = np.array([pt.iv for pt in points])

        # Griddata interpolation
        try:
            result = griddata(
                points=np.column_stack([ttes, moneyness]),
                values=ivs,
                xi=[[target_tte, target_moneyness]],
                method='linear',
            )
            return float(result[0])
        except Exception:
            # Fallback to nearest neighbor
            distances = np.sqrt(
                (ttes - target_tte) ** 2 +
                (moneyness - target_moneyness) ** 2
            )
            return float(ivs[np.argmin(distances)])


def create_interpolator(
    method: str = "cubic_spline",
    spot: float = 3000.0,
    **kwargs,
) -> IVInterpolator:
    """
    Factory function for creating interpolators.

    Args:
        method: Interpolation method
        spot: Current spot price
        **kwargs: Additional parameters

    Returns:
        IVInterpolator instance
    """
    if method == "cubic_spline":
        return CubicSplineInterpolator(spot=spot)
    elif method == "svi":
        return SVIInterpolator(spot=spot, **kwargs)
    elif method == "bilinear":
        return BilinearInterpolator(spot=spot)
    else:
        raise ValueError(f"Unknown interpolation method: {method}")
