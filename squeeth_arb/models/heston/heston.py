"""
Heston Stochastic Volatility Model Implementation
=================================================

The Heston model assumes:
dS = μS dt + √v S dW₁
dv = κ(θ - v) dt + σ√v dW₂
dW₁dW₂ = ρ dt

For power perpetuals, we need the characteristic function approach
to compute expected values of S^p.
"""

from dataclasses import dataclass, field
from typing import Optional, Tuple, Callable
import numpy as np
from scipy.integrate import quad
from scipy.optimize import minimize


@dataclass
class HestonParams:
    """
    Heston model parameters.

    Attributes:
        kappa: Mean reversion speed of variance
        theta: Long-term variance
        sigma: Vol of vol
        rho: Correlation between price and variance shocks
        v0: Initial variance
    """
    kappa: float = 1.5      # Mean reversion speed
    theta: float = 0.25     # Long-term variance (50% vol annualized)
    sigma: float = 0.8      # Vol of vol
    rho: float = -0.6       # Negative correlation (leverage effect)
    v0: float = 0.25        # Initial variance

    def __post_init__(self):
        """Validate parameters."""
        if self.kappa <= 0:
            raise ValueError("kappa must be positive")
        if self.theta <= 0:
            raise ValueError("theta must be positive")
        if self.sigma <= 0:
            raise ValueError("sigma must be positive")
        if abs(self.rho) > 1:
            raise ValueError("rho must be in [-1, 1]")
        if self.v0 <= 0:
            raise ValueError("v0 must be positive")

        # Feller condition: 2*kappa*theta >= sigma^2
        # Ensures variance stays positive
        self.feller_condition = 2 * self.kappa * self.theta >= self.sigma ** 2


@dataclass
class HestonCalibrationResult:
    """Result of Heston model calibration."""
    params: HestonParams
    calibration_error: float
    iteration_count: int
    success: bool
    message: str = ""


class HestonModel:
    """
    Heston stochastic volatility model.

    Uses the characteristic function approach for pricing.
    For power perpetuals, we compute E[(S_T/S_0)^p].
    """

    def __init__(
        self,
        params: Optional[HestonParams] = None,
        risk_free_rate: float = 0.0,
    ):
        """
        Initialize Heston model.

        Args:
            params: Heston parameters (defaults to typical crypto values)
            risk_free_rate: Risk-free rate (typically 0 for crypto)
        """
        self.params = params or HestonParams()
        self.r = risk_free_rate
        self._calibration_result: Optional[HestonCalibrationResult] = None

    def characteristic_function(
        self,
        u: complex,
        t: float,
        s0: float = 1.0,
    ) -> complex:
        """
        Compute the Heston characteristic function.

        The characteristic function is:
        φ(u) = exp(i*u*(log(S0) + (r-q)*t) + C(t,u) + D(t,u)*v0)

        Args:
            u: Complex argument
            t: Time to maturity (years)
            s0: Initial spot price (normalized, default 1.0)

        Returns:
            Characteristic function value
        """
        p = self.params
        r = self.r

        # Auxiliary parameters
        d = np.sqrt((p.rho * p.sigma * 1j - u) ** 2 + (1j * u + u ** 2) * p.sigma ** 2)

        g = (p.rho * p.sigma * 1j - u - d) / (p.rho * p.sigma * 1j - u + d)

        # C(t, u) - time-dependent term
        if abs(g) < 1e-10:
            C = r * 1j * u * t
        else:
            C = (r * 1j * u * t +
                 p.kappa * p.theta / (p.sigma ** 2) *
                 ((p.rho * p.sigma * 1j - u - d) * t -
                  2 * np.log((1 - g * np.exp(-d * t)) / (1 - g))))

        # D(t, u) - variance coefficient
        if abs(g) < 1e-10:
            D = 0
        else:
            D = ((p.rho * p.sigma * 1j - u - d) / (p.sigma ** 2) *
                 (1 - np.exp(-d * t)) / (1 - g * np.exp(-d * t)))

        # Characteristic function
        phi = np.exp(1j * u * np.log(s0) + C + D * p.v0)
        return phi

    def moment_power_p(
        self,
        p_power: float,
        t: float,
        s0: float = 1.0,
    ) -> float:
        """
        Compute E[(S_t/S_0)^p] using the characteristic function.

        For power perpetuals, we need moments of the price ratio.

        Uses the relationship:
        E[S^p] = (i)^(-p) * ∂^p φ(u)/∂u^p | u=0

        For p=2 (Squeeth), we can compute directly:
        E[(S_t/S_0)^2] = exp(2rt) * M(t)

        where M(t) depends on the variance process.

        Args:
            p_power: Power exponent (2 for Squeeth)
            t: Time to maturity (years)
            s0: Initial spot price

        Returns:
            Expected value of (S_t/S_0)^p_power
        """
        params = self.params

        # For power perpetuals with short time horizon, we can use
        # an approximation based on the variance expectation

        # Expected variance at time t
        # E[v_t] = theta + (v0 - theta) * exp(-kappa * t)
        expected_var = (params.theta +
                       (params.v0 - params.theta) *
                       np.exp(-params.kappa * t))

        # For the Heston model, the log-price is conditionally normal
        # We need E[S^p] which involves the moment generating function

        # Using approximation for small t (funding period):
        # E[(S_t/S_0)^p] ≈ exp(p * r * t + p*(p-1)/2 * E[∫v ds] + ...)

        # The integrated variance expectation:
        # E[∫_0^t v_s ds] = theta * t + (v0 - theta)/kappa * (1 - exp(-kappa*t))

        integrated_var = (
            params.theta * t +
            (params.v0 - params.theta) / params.kappa *
            (1 - np.exp(-params.kappa * t))
        )

        # For power p, the expected value involves cumulants
        # E[(S_t/S_0)^p] = exp(p * μ * t + p^2/2 * integrated_var + higher order)

        # For power perpetuals, the funding period is short (~1 hour),
        # so we can use the second-order approximation

        drift = self.r * t  # Risk-neutral drift
        variance_term = 0.5 * p_power * (p_power - 1) * integrated_var

        # Convexity adjustment for stochastic volatility
        # The vol of vol adds additional convexity
        convexity_adj = 0.25 * p_power * (p_power - 1) * params.sigma ** 2 * t ** 2 / 2

        expected_value = np.exp(p_power * drift + variance_term + convexity_adj)

        return expected_value

    def squeeth_fair_value(
        self,
        t: float,
        s0: float = 1.0,
    ) -> float:
        """
        Compute the fair value of a Squeeth (ETH^2) power perpetual.

        For a power perpetual with payoff (S_T/S_0)^2 - 1:
        V_t = E[(S_T/S_0)^2] - 1

        Note: This is the theoretical value without mark-up.
        The actual market price includes a variance premium.

        Args:
            t: Time period (funding period, in years)
            s0: Current ETH price

        Returns:
            Fair value of Squeeth
        """
        expected_power = self.moment_power_p(p_power=2, t=t, s0=s0)
        return expected_power - 1

    def implied_variance(
        self,
        market_price: float,
        t: float,
        s0: float = 1.0,
    ) -> float:
        """
        Back out the implied variance from a market price.

        For Squeeth: market_price ≈ 2 * σ_implied^2 * t

        Args:
            market_price: Observed market price
            t: Time period
            s0: Current ETH price

        Returns:
            Implied variance
        """
        # Simple approximation: price ≈ 2 * variance * t
        # variance ≈ price / (2 * t)

        if t <= 0:
            return 0.0

        implied_var = market_price / (2 * t)
        return max(implied_var, 0.01)  # Floor at reasonable minimum

    def forecast_variance(
        self,
        current_var: float,
        horizon: float,
    ) -> float:
        """
        Forecast variance at a future horizon.

        Uses the mean-reverting property of the Heston variance process.

        Args:
            current_var: Current variance level
            horizon: Forecast horizon (years)

        Returns:
            Forecasted variance
        """
        params = self.params

        # Expected variance: E[v_t] = theta + (v0 - theta) * exp(-kappa * t)
        forecast_var = (
            params.theta +
            (current_var - params.theta) *
            np.exp(-params.kappa * horizon)
        )

        return max(forecast_var, 0.01)

    def calibrate(
        self,
        historical_prices: np.ndarray,
        initial_params: Optional[HestonParams] = None,
        method: str = "method_of_moments",
    ) -> HestonCalibrationResult:
        """
        Calibrate Heston parameters to historical data.

        Args:
            historical_prices: Array of historical prices
            initial_params: Initial parameter guesses
            method: Calibration method ("method_of_moments" or "likelihood")

        Returns:
            Calibration result
        """
        if len(historical_prices) < 100:
            return HestonCalibrationResult(
                params=self.params,
                calibration_error=float('inf'),
                iteration_count=0,
                success=False,
                message="Insufficient data for calibration",
            )

        returns = np.diff(np.log(historical_prices))
        realized_var = np.var(returns) * 365  # Annualized

        if method == "method_of_moments":
            # Simple method of moments calibration
            params = HestonParams()

            # theta is set to long-term variance
            params.theta = max(realized_var, 0.1)

            # v0 is current variance
            params.v0 = max(realized_var, 0.1)

            # kappa: mean reversion speed (calibrated from variance autocorrelation)
            squared_returns = returns ** 2
            if len(squared_returns) > 10:
                autocorr = np.corrcoef(squared_returns[:-1], squared_returns[1:])[0, 1]
                params.kappa = max(0.1, -np.log(abs(autocorr)) if autocorr > 0 else 0.5)
            else:
                params.kappa = 0.5

            # sigma: vol of vol (from residuals variance)
            params.sigma = 0.8  # Default value

            # rho: correlation (leverage effect)
            if len(returns) > 10:
                # Negative correlation between returns and volatility
                params.rho = np.corrcoef(returns[:-1], squared_returns[1:])[0, 1]
                params.rho = max(-0.9, min(0.9, params.rho))
            else:
                params.rho = -0.6

            self.params = params

            self._calibration_result = HestonCalibrationResult(
                params=params,
                calibration_error=0.0,  # Not computed for method of moments
                iteration_count=1,
                success=True,
                message="Calibrated using method of moments",
            )

        return self._calibration_result


class HestonPricer:
    """
    Pricer for power perpetuals using the Heston model.

    Combines the Heston model with power perpetual pricing formulas.
    """

    def __init__(
        self,
        params: Optional[HestonParams] = None,
        base_price: float = 3000.0,
    ):
        """
        Initialize Heston pricer.

        Args:
            params: Heston parameters
            base_price: Base ETH price for normalization
        """
        self.model = HestonModel(params=params)
        self.base_price = base_price

    def price(
        self,
        eth_price: float,
        variance: float,
        funding_period_hours: float = 1.0,
    ) -> float:
        """
        Price a Squeeth power perpetual.

        Args:
            eth_price: Current ETH price
            variance: Current variance estimate
            funding_period_hours: Funding period in hours

        Returns:
            Theoretical fair value
        """
        # Update model variance
        self.model.params.v0 = variance

        # Convert funding period to years
        t = funding_period_hours / 24 / 365

        # Compute fair value
        fair_value = self.model.squeeth_fair_value(t=t, s0=1.0)

        # Scale by current ETH price squared
        # The payoff is (ETH_T / ETH_0)^2 - 1
        # So we need to multiply by ETH_0^2 to get the contract value

        return fair_value

    def compute_mark_up(
        self,
        observed_price: float,
        eth_price: float,
        variance: float,
        funding_period_hours: float = 1.0,
    ) -> float:
        """
        Compute the mark-up (premium) over theoretical value.

        Args:
            observed_price: Market observed price
            eth_price: Current ETH price
            variance: Current variance
            funding_period_hours: Funding period

        Returns:
            Mark-up (positive = overpriced, negative = underpriced)
        """
        fair_value = self.price(
            eth_price=eth_price,
            variance=variance,
            funding_period_hours=funding_period_hours,
        )

        return observed_price - fair_value

    def delta(self, eth_price: float, variance: float) -> float:
        """
        Compute delta of Squeeth position.

        For Squeeth: Δ = dP/dS = 2 * (S / S_0)

        Args:
            eth_price: Current ETH price
            variance: Current variance (not used for delta)

        Returns:
            Delta hedge ratio
        """
        return 2 * (eth_price / self.base_price)
