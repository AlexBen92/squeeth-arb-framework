"""
GARCH Volatility Forecaster
============================

Standard GARCH(p,q) model for volatility forecasting.

Serves as a benchmark for EGARCH. GARCH assumes symmetric response
to shocks, while EGARCH captures asymmetry (leverage effect).

Model Specification (GARCH(1,1)):
----------------------------------
σ_t² = ω + α * ε_{t-1}² + β * σ_{t-1}²

where:
    - σ_t²: Conditional variance
    - ε_{t-1}: Previous shock
    - ω: Constant term
    - α: ARCH coefficient (shock impact)
    - β: GARCH coefficient (persistence)

Constraint: α + β < 1 for stationarity
"""

import warnings
from typing import Dict, Optional

import numpy as np
import pandas as pd

from squeeth_arb.models.base import ForecastModel, ForecastResult

# Try importing arch package
try:
    from arch.univariate import GARCH, arch_model
    ARCH_AVAILABLE = True
except ImportError:
    ARCH_AVAILABLE = False
    arch_model = None


class GARCHForecaster(ForecastModel):
    """
    GARCH(p,q) volatility forecaster.

    Usage:
        forecaster = GARCHForecaster(p=1, q=1)
        forecaster.fit(returns)
        result = forecaster.forecast(horizon=24)
    """

    def __init__(
        self,
        p: int = 1,
        q: int = 1,
        dist: str = "normal",
        power: float = 2.0,
    ):
        """
        Initialize GARCH forecaster.

        Args:
            p: GARCH lag order
            q: ARCH lag order
            dist: Error distribution ("normal" or "t")
            power: Power for GARCH (2 = standard variance, 1 = absolute value)
        """
        super().__init__("GARCH")
        self.p = p
        self.q = q
        self.dist = dist
        self.power = power

        self._model = None
        self._fitted_model = None
        self._last_date = None
        self._returns_scale = 1.0

    def fit(self, returns: pd.Series, **kwargs) -> "GARCHForecaster":
        """Fit GARCH model to returns."""
        self.validate_data(returns)

        if not ARCH_AVAILABLE:
            raise ValueError("Package 'arch' required for GARCH")

        self._last_date = returns.index[-1]

        # Rescale returns
        self._returns_scale = np.std(returns.values)
        scaled_returns = returns / self._returns_scale
        scaled_returns = scaled_returns * 100  # Percentage convention

        try:
            dist = "t" if self.dist == "t" else "normal"  # Use string, not object

            self._model = arch_model(
                scaled_returns,
                p=self.p,
                q=self.q,
                vol="GARCH",
                dist=dist,
                mean="Zero",
                power=self.power,
            )

            self._fitted_model = self._model.fit(
                update_freq=0,
                disp="off",
                **kwargs
            )

            self._extract_params()
            self.is_fitted = True

        except Exception as e:
            warnings.warn(f"GARCH fitting failed: {e}", UserWarning)
            raise

        return self

    def forecast(self, horizon: int = 1, **kwargs) -> ForecastResult:
        """Generate variance forecasts."""
        if not self.is_fitted:
            raise ValueError("Model must be fitted first")

        try:
            forecast = self._fitted_model.forecast(horizon=horizon)
            variance_forecast = forecast.variance.values[-horizon:]

            # Convert back from scaling
            variance_forecast = variance_forecast / 10000
            variance_forecast = variance_forecast * (self._returns_scale ** 2)

            start = self._last_date + pd.Timedelta(hours=1)
            forecast_dates = pd.date_range(start, periods=horizon, freq="1h")

            return ForecastResult(
                forecast=variance_forecast,
                forecast_dates=forecast_dates,
                model_name=self.name,
                horizon=horizon,
                metadata=self.get_model_params(),
            )

        except Exception as e:
            warnings.warn(f"GARCH forecast failed: {e}", UserWarning)
            raise

    def get_model_params(self) -> Dict:
        """Get fitted GARCH parameters."""
        if not self.is_fitted:
            return {}

        params = {}
        if self._fitted_model is not None:
            for name, value in self._fitted_model.params.items():
                params[name] = float(value)

            params["loglikelihood"] = float(self._fitted_model.loglikelihood)
            params["aic"] = float(self._fitted_model.aic)
            params["bic"] = float(self._fitted_model.bic)

            # Persistence
            alpha = params.get("alpha[1]", 0)
            beta = params.get("beta[1]", 0)
            params["persistence"] = alpha + beta

        return params

    def _extract_params(self) -> None:
        """Extract GARCH parameters."""
        if self._fitted_model is None:
            return

        self._fitted_params = {
            "omega": float(self._fitted_model.params.get("omega", 0)),
            "alpha": float(self._fitted_model.params.get("alpha[1]", 0)),
            "beta": float(self._fitted_model.params.get("beta[1]", 0)),
        }

        if "nu" in self._fitted_model.params:
            self._fitted_params["nu"] = float(self._fitted_model.params["nu"])

    def get_conditional_variance(self) -> pd.Series:
        """Get in-sample conditional variance."""
        if not self.is_fitted:
            raise ValueError("Model must be fitted first")

        cond_var = self._fitted_model.conditional_volatility ** 2
        cond_var = cond_var / 10000
        cond_var = cond_var * (self._returns_scale ** 2)

        return cond_var
