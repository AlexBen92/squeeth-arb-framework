"""
Base Forecast Model
===================

Abstract interface for all volatility/volume forecast models.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional, Union

import numpy as np
import pandas as pd


@dataclass
class ForecastResult:
    """
    Container for forecast results.

    Attributes:
        forecast: Array of forecasted values (variance or volatility)
        forecast_dates: Corresponding dates for forecasts
        model_name: Name of the model used
        horizon: Forecast horizon (steps ahead)
        confidence_interval: Optional (lower, upper) bounds
        metadata: Additional model-specific info
    """
    forecast: np.ndarray
    forecast_dates: pd.DatetimeIndex
    model_name: str
    horizon: int
    confidence_interval: Optional[tuple[np.ndarray, np.ndarray]] = None
    metadata: Optional[Dict] = None

    def to_dataframe(self) -> pd.DataFrame:
        """Convert result to DataFrame."""
        df = pd.DataFrame({
            "timestamp": self.forecast_dates,
            "forecast": self.forecast,
        })
        df = df.set_index("timestamp")

        if self.confidence_interval:
            df["lower"] = self.confidence_interval[0]
            df["upper"] = self.confidence_interval[1]

        return df

    def get_forecast_at_horizon(self, horizon: int) -> float:
        """Get forecast value at specific horizon step."""
        if horizon < 1 or horizon > self.horizon:
            raise ValueError(f"Horizon {horizon} out of range [1, {self.horizon}]")
        return self.forecast[horizon - 1]


class ForecastModel(ABC):
    """
    Abstract base class for forecast models.

    All models must implement:
    - fit(): Train the model on historical data
    - forecast(): Generate N-step ahead forecasts
    - get_model_params(): Return fitted parameters
    """

    def __init__(self, name: str):
        self.name = name
        self.is_fitted = False
        self._fitted_params: Dict = {}

    @abstractmethod
    def fit(
        self,
        returns: pd.Series,
        **kwargs
    ) -> "ForecastModel":
        """
        Fit the model to historical returns.

        Args:
            returns: Series of returns (not prices)
            **kwargs: Model-specific parameters

        Returns:
            Self (for method chaining)
        """
        pass

    @abstractmethod
    def forecast(
        self,
        horizon: int = 1,
        **kwargs
    ) -> ForecastResult:
        """
        Generate N-step ahead forecasts.

        Args:
            horizon: Number of steps to forecast
            **kwargs: Model-specific parameters

        Returns:
            ForecastResult with forecasts
        """
        pass

    @abstractmethod
    def get_model_params(self) -> Dict:
        """Return fitted model parameters."""
        pass

    def validate_data(self, returns: pd.Series) -> None:
        """
        Validate input data.

        Raises:
            ValueError: If data is invalid
        """
        if returns.isna().any():
            raise ValueError("Returns contain NaN values")
        if np.isinf(returns).any():
            raise ValueError("Returns contain infinite values")
        if len(returns) < 50:
            raise ValueError(f"Insufficient data: {len(returns)} < 50 minimum")

    def compute_residuals(
        self,
        returns: pd.Series,
        fitted_vol: pd.Series,
    ) -> pd.Series:
        """
        Compute standardized residuals.

        residuals = returns / fitted_vol
        """
        return returns / fitted_vol

    def check_model_fit(self, residuals: pd.Series) -> Dict:
        """
        Check model fit using residual diagnostics.

        Returns:
            Dict with test statistics:
                - ljung_box: Ljung-Box test for autocorrelation
                - jarque_bera: Test for normality
                - arch_lm: ARCH-LM test for heteroskedasticity
        """
        from scipy import stats

        result = {}

        # Ljung-Box test (autocorrelation)
        try:
            from statsmodels.stats.diagnostic import acorr_ljungbox
            lb_test = acorr_ljungbox(residuals ** 2, lags=[10], return_df=True)
            result["ljung_box_pvalue"] = lb_test["lb_pvalue"].iloc[0]
        except Exception:
            result["ljung_box_pvalue"] = None

        # Jarque-Bera test (normality)
        try:
            jb_stat, jb_pvalue = stats.jarque_bera(residuals)
            result["jarque_bera_stat"] = jb_stat
            result["jarque_bera_pvalue"] = jb_pvalue
        except Exception:
            result["jarque_bera_stat"] = None
            result["jarque_bera_pvalue"] = None

        # Summary statistics
        result["residual_mean"] = float(residuals.mean())
        result["residual_std"] = float(residuals.std())
        result["residual_skew"] = float(residuals.skew())
        result["residual_kurtosis"] = float(residuals.kurtosis())

        return result
