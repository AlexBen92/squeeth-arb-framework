"""
EGARCH Volatility Forecaster
=============================

Exponential GARCH (EGARCH) model for forecasting ETH variance.

Why EGARCH for ETH:
-------------------
1. **Leverage Effect**: Negative returns increase volatility more than positive returns
2. **Asymmetry**: Crypto markets show asymmetric volatility responses
3. **Spikes**: EGARCH handles volatility spikes better than standard GARCH
4. **Positivity**: Log-variance formulation ensures variance > 0

Model Specification (EGARCH(1,1,1)):
------------------------------------
log(σ_t²) = ω + β * log(σ_{t-1}²) + α * |z_{t-1}| + γ * z_{t-1}

where:
    - σ_t²: Conditional variance at time t
    - z_t: Standardized shock (ε_t / σ_t)
    - ω: Constant term
    - β: Persistence parameter (0 < β < 1)
    - α: Symmetric shock parameter
    - γ: Asymmetric/leverage parameter (γ < 0 for leverage effect)

Interpretation:
---------------
- β: Volatility persistence (closer to 1 = more persistent)
- α: Magnitude effect of shocks
- γ: Sign effect (negative = leverage effect)

Implementation:
---------------
Uses the `arch` package for EGARCH estimation.
Falls back to simple historical vol if fitting fails.
"""

import warnings
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, Union

import numpy as np
import pandas as pd

from squeeth_arb.models.base import ForecastModel, ForecastResult


# Try importing arch package
try:
    from arch.univariate import EGARCH, GARCH, Normal, StudentsT, ZeroMean, arch_model
    ARCH_AVAILABLE = True
except ImportError:
    ARCH_AVAILABLE = False
    warnings.warn(
        "Package 'arch' not found. EGARCHForecaster will use fallback methods. "
        "Install with: pip install arch>=8.0",
        ImportWarning,
    )


class EGARCHForecaster(ForecastModel):
    """
    EGARCH(1,1,1) volatility forecaster.

    Usage:
        forecaster = EGARCHForecaster(p=1, q=1, o=1)
        forecaster.fit(returns)
        result = forecaster.forecast(horizon=24)
        forecast_var = result.forecast  # Variance forecasts
        forecast_vol = np.sqrt(forecast_var)  # Volatility forecasts
    """

    def __init__(
        self,
        p: int = 1,
        q: int = 1,
        o: int = 1,
        dist: str = "normal",
        mean_model: str = "zero",
        rescale: bool = True,
    ):
        """
        Initialize EGARCH forecaster.

        Args:
            p: GARCH lag order (default: 1)
            q: ARCH lag order (default: 1)
            o: Asymmetric order (default: 1)
            dist: Error distribution ("normal" or "t")
            mean_model: Mean model ("zero" or "AR")
            rescale: Whether to rescale returns for stability
        """
        super().__init__("EGARCH")
        self.p = p
        self.q = q
        self.o = o
        self.dist = dist
        self.mean_model = mean_model
        self.rescale = rescale

        self._model = None
        self._fitted_model = None
        self._last_date = None
        self._returns_scale = 1.0

    def fit(
        self,
        returns: pd.Series,
        **kwargs
    ) -> "EGARCHForecaster":
        """
        Fit EGARCH model to returns.

        Args:
            returns: Series of returns (not prices)
            **kwargs: Passed to arch.fit() (update_freq, disp, etc.)

        Returns:
            Self (fitted)

        Raises:
            ValueError: If data is invalid or arch not available
        """
        self.validate_data(returns)

        if not ARCH_AVAILABLE:
            raise ValueError(
                "Package 'arch' is required for EGARCH. "
                "Install with: pip install arch>=8.0"
            )

        # Store metadata
        self._last_date = returns.index[-1]

        # Rescale returns for numerical stability
        if self.rescale:
            self._returns_scale = np.std(returns.values)
            scaled_returns = returns / self._returns_scale
        else:
            scaled_returns = returns

        # Convert to percentage for arch package (standard convention)
        scaled_returns = scaled_returns * 100

        try:
            # Build EGARCH model
            vol = "EGARCH" if self.o > 0 else "GARCH"
            dist = "t" if self.dist == "t" else "normal"  # Use string, not object

            self._model = arch_model(
                scaled_returns,
                p=self.p,
                q=self.q,
                o=self.o,
                vol=vol,
                dist=dist,
                mean="Zero" if self.mean_model == "zero" else "AR",
            )

            # Fit model
            fit_options = {
                "update_freq": 0,
                "disp": "off",
            }
            fit_options.update(kwargs)

            self._fitted_model = self._model.fit(**fit_options)

            # Extract parameters
            self._extract_params()

            self.is_fitted = True

        except Exception as e:
            warnings.warn(
                f"EGARCH fitting failed: {e}. Falling back to simple vol model.",
                UserWarning,
            )
            self._fit_fallback(returns)

        return self

    def forecast(
        self,
        horizon: int = 1,
        reindex: bool = True,
        start: Optional[datetime] = None,
    ) -> ForecastResult:
        """
        Generate variance forecasts.

        Args:
            horizon: Number of steps to forecast
            reindex: Whether to reindex to actual dates
            start: Start date for forecast index

        Returns:
            ForecastResult with variance forecasts
        """
        if not self.is_fitted:
            raise ValueError("Model must be fitted before forecasting")

        if not ARCH_AVAILABLE or self._fitted_model is None:
            return self._forecast_fallback(horizon, start)

        try:
            # Generate forecast using arch package
            forecast = self._fitted_model.forecast(horizon=horizon, reindex=reindex)

            # Extract variance forecasts
            # arch returns variance in %², need to convert back
            variance_forecast = forecast.variance.values[-horizon:]

            # Convert back from percentage scaling
            variance_forecast = variance_forecast / 10000  # (%² to decimal)
            if self.rescale:
                variance_forecast = variance_forecast * (self._returns_scale ** 2)

            # Generate forecast dates
            if start is None:
                start = self._last_date + pd.Timedelta(hours=1)
            forecast_dates = pd.date_range(start, periods=horizon, freq="1h")

            # Confidence intervals (simplified, using normal approximation)
            std_error = np.sqrt(variance_forecast) / np.sqrt(10)  # Approx
            lower = np.maximum(variance_forecast - 2 * std_error, 1e-6)
            upper = variance_forecast + 2 * std_error

            return ForecastResult(
                forecast=variance_forecast,
                forecast_dates=forecast_dates,
                model_name=self.name,
                horizon=horizon,
                confidence_interval=(lower, upper),
                metadata=self.get_model_params(),
            )

        except Exception as e:
            warnings.warn(
                f"EGARCH forecast failed: {e}. Using fallback.",
                UserWarning,
            )
            return self._forecast_fallback(horizon, start)

    def get_model_params(self) -> Dict:
        """Get fitted model parameters."""
        if not self.is_fitted:
            return {}

        if not ARCH_AVAILABLE:
            return self._fitted_params.get("fallback", {})

        params = {}

        if self._fitted_model is not None:
            param_names = self._fitted_model.params.index.tolist()
            param_values = self._fitted_model.params.values.tolist()

            for name, value in zip(param_names, param_values):
                params[name] = float(value)

            # Add likelihood and AIC
            params["loglikelihood"] = float(self._fitted_model.loglikelihood)
            params["aic"] = float(self._fitted_model.aic)
            params["bic"] = float(self._fitted_model.bic)

            # Add persistence (sum of GARCH coefficients)
            if "beta[1]" in params:
                params["persistence"] = params.get("beta[1]", 0)

            # Add leverage effect
            if "gamma[1]" in params:
                params["leverage_effect"] = params["gamma[1]"]

        return params

    def _extract_params(self) -> None:
        """Extract parameters from fitted model."""
        if self._fitted_model is None:
            return

        self._fitted_params = {
            "omega": float(self._fitted_model.params.get("omega", 0)),
            "alpha": float(self._fitted_model.params.get("alpha[1]", 0)),
            "beta": float(self._fitted_model.params.get("beta[1]", 0)),
            "gamma": float(self._fitted_model.params.get("gamma[1]", 0)),
        }

        # Student-T degrees of freedom if applicable
        if "nu" in self._fitted_model.params:
            self._fitted_params["nu"] = float(self._fitted_model.params["nu"])

    def _fit_fallback(self, returns: pd.Series) -> None:
        """Fallback to EWMA volatility model."""
        # Use EWMA (exponentially weighted moving average)
        lambda_ = 0.94  # RiskMetrics standard

        ewm_var = returns.ewm(alpha=1 - lambda_).var()
        self._fallback_vol = ewm_var.iloc[-1]

        self._fitted_params = {
            "fallback": True,
            "method": "EWMA",
            "lambda": lambda_,
            "variance": float(self._fallback_vol),
        }
        self.is_fitted = True

    def _forecast_fallback(
        self,
        horizon: int,
        start: Optional[datetime] = None,
    ) -> ForecastResult:
        """Fallback forecast using EWMA."""
        # EWMA forecast is flat (variance converges to long-run average)
        long_run_var = self._fitted_params.get("variance", 0.01)

        variance_forecast = np.full(horizon, long_run_var)

        if start is None:
            start = self._last_date + pd.Timedelta(hours=1)
        forecast_dates = pd.date_range(start, periods=horizon, freq="1h")

        return ForecastResult(
            forecast=variance_forecast,
            forecast_dates=forecast_dates,
            model_name=f"{self.name}_fallback",
            horizon=horizon,
            metadata=self._fitted_params,
        )

    def get_conditional_variance(
        self,
        returns: pd.Series,
    ) -> pd.Series:
        """
        Get in-sample conditional variance estimates.

        Useful for model diagnostics and comparison with realized vol.
        """
        if not self.is_fitted:
            raise ValueError("Model must be fitted first")

        if not ARCH_AVAILABLE or self._fitted_model is None:
            # Fallback: EWMA variance
            lambda_ = 0.94
            cond_var = returns.ewm(alpha=1 - lambda_).var()
            return cond_var

        # Extract conditional variance from fitted model
        cond_var = self._fitted_model.conditional_volatility ** 2

        # Convert back from scaling
        cond_var = cond_var / 10000
        if self.rescale:
            cond_var = cond_var * (self._returns_scale ** 2)

        return cond_var

    def compute_long_run_variance(self) -> float:
        """
        Compute long-run variance from EGARCH parameters.

        For EGARCH, the unconditional variance is:
        σ² = exp(ω / (1 - β))

        Returns:
            Long-run variance (annualized)
        """
        params = self.get_model_params()

        if "fallback" in params:
            return params.get("variance", 0.01)

        omega = params.get("omega", 0)
        beta = params.get("beta", 0.9)

        if beta >= 1:
            warnings.warn("Beta >= 1: non-stationary model")
            return 0.01

        long_run_var = np.exp(omega / (1 - beta))

        # Convert back from scaling
        if self.rescale:
            long_run_var = long_run_var * (self._returns_scale ** 2)

        return float(long_run_var)


class SimpleVolForecaster(ForecastModel):
    """
    Simple volatility forecaster using historical volatility.

    Fallback when EGARCH is not available or fails.
    """

    def __init__(self, method: str = "ewma", window: int = 24):
        """
        Initialize simple vol forecaster.

        Args:
            method: "ewma", "rolling", or "gk" (Garman-Klass)
            window: Window size for rolling methods
        """
        super().__init__("SimpleVol")
        self.method = method
        self.window = window
        self._lambda = 0.94  # EWMA decay

    def fit(self, returns: pd.Series, **kwargs) -> "SimpleVolForecaster":
        """Fit (compute historical volatility)."""
        self.validate_data(returns)
        self._last_date = returns.index[-1]
        self._returns = returns

        if self.method == "ewma":
            self._vol = returns.ewm(alpha=1 - self._lambda).std().iloc[-1]
        elif self.method == "rolling":
            self._vol = returns.rolling(self.window).std().iloc[-1]
        else:
            self._vol = returns.std()

        self.is_fitted = True
        return self

    def forecast(self, horizon: int = 1, **kwargs) -> ForecastResult:
        """Flat forecast (volatility doesn't change)."""
        forecast_var = np.full(horizon, self._vol ** 2)

        start = self._last_date + pd.Timedelta(hours=1)
        forecast_dates = pd.date_range(start, periods=horizon, freq="1h")

        return ForecastResult(
            forecast=forecast_var,
            forecast_dates=forecast_dates,
            model_name=self.name,
            horizon=horizon,
            metadata={"method": self.method, "window": self.window},
        )

    def get_model_params(self) -> Dict:
        return {
            "method": self.method,
            "window": self.window,
            "volatility": float(self._vol),
        }


def forecast_variance_rolling(
    returns: pd.Series,
    horizon: int,
    model: str = "egarch",
    window: int = 168,
) -> pd.Series:
    """
    Rolling variance forecast (expanding window).

    Useful for backtesting where you need causal forecasts at each point.

    Args:
        returns: Series of returns
        horizon: Forecast horizon
        model: "egarch", "garch", or "simple"
        window: Minimum window size for fitting

    Returns:
        Series of variance forecasts indexed like returns
    """
    forecasts = np.full(len(returns), np.nan)

    for i in range(window, len(returns)):
        train_returns = returns.iloc[:i]

        try:
            if model == "egarch":
                forecaster = EGARCHForecaster()
            else:
                forecaster = SimpleVolForecaster()

            forecaster.fit(train_returns)
            result = forecaster.forecast(horizon=horizon)
            forecasts[i] = result.forecast[0]  # First step forecast

        except Exception:
            # Fallback to EWMA
            vol = train_returns.ewm(alpha=0.06).std().iloc[-1]
            forecasts[i] = vol ** 2

    return pd.Series(forecasts, index=returns.index)
