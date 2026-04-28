"""
Volatility Fusion Implementation
=================================

Implements dynamic weight fusion of multiple volatility forecasts.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, Callable
from enum import Enum
import numpy as np
import pandas as pd

from ..heston import HestonModel, HestonParams
from ..egarch import EGARCHForecaster
from ..iv_surface import VolSurface, DeribitIVProvider


class ForecastSource(Enum):
    """Source of volatility forecast."""
    HESTON = "heston"
    EGARCH = "egarch"
    IV_SURFACE = "iv_surface"
    HISTORICAL = "historical"


class VolatilityRegime(Enum):
    """Volatility regime classification."""
    LOW = "low"           # < 30% vol
    NORMAL = "normal"     # 30-60% vol
    ELEVATED = "elevated" # 60-100% vol
    EXTREME = "extreme"   # > 100% vol


@dataclass
class FusionWeights:
    """
    Dynamic weights for each forecast source.

    Weights should sum to 1.0.
    """
    heston: float = 0.25
    egarch: float = 0.50
    iv_surface: float = 0.25

    def __post_init__(self):
        """Normalize weights."""
        total = self.heston + self.egarch + self.iv_surface
        if total > 0:
            self.heston /= total
            self.egarch /= total
            self.iv_surface /= total

    def as_array(self) -> np.ndarray:
        """Return as numpy array."""
        return np.array([self.heston, self.egarch, self.iv_surface])

    def to_dict(self) -> Dict[str, float]:
        """Convert to dictionary."""
        return {
            "heston": self.heston,
            "egarch": self.egarch,
            "iv_surface": self.iv_surface,
        }


@dataclass
class ForecastContribution:
    """Individual forecast contribution."""
    source: ForecastSource
    variance: float
    confidence: float = 1.0  # 0-1, lower for uncertain forecasts
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class FusionResult:
    """
    Result of volatility fusion.

    Attributes:
        fused_variance: Final consensus variance
        fused_volatility: Final consensus volatility (sqrt of variance)
        contributions: Individual forecast contributions
        weights: Weights used
        regime: Current volatility regime
        timestamp: When fusion was computed
    """
    fused_variance: float
    fused_volatility: float
    contributions: Dict[ForecastSource, ForecastContribution]
    weights: FusionWeights
    regime: VolatilityRegime
    timestamp: datetime = field(default_factory=datetime.now)

    @property
    def dispersion(self) -> float:
        """Measure of disagreement among forecasts (std dev)."""
        variances = [c.variance for c in self.contributions.values()]
        if len(variances) < 2:
            return 0.0
        return np.std(variances)


class VolatilityFusionEngine:
    """
    Combines multiple volatility forecasts using dynamic weights.

    The fusion approach:
    1. Collect forecasts from multiple sources
    2. Assess current volatility regime
    3. Adjust weights based on regime and recent accuracy
    4. Compute weighted average
    5. Apply regime-specific adjustments
    """

    def __init__(
        self,
        heston_model: Optional[HestonModel] = None,
        egarch_model: Optional[EGARCHForecaster] = None,
        iv_provider: Optional[DeribitIVProvider] = None,
        base_weights: Optional[FusionWeights] = None,
    ):
        """
        Initialize fusion engine.

        Args:
            heston_model: Heston stochastic vol model
            egarch_model: EGARCH forecaster
            iv_provider: IV surface provider
            base_weights: Base weights (will be adjusted dynamically)
        """
        self.heston = heston_model or HestonModel()
        self.egarch = egarch_model
        self.iv_provider = iv_provider
        self.base_weights = base_weights or FusionWeights()

        # Accuracy tracking for dynamic weighting
        self.accuracy_history: Dict[ForecastSource, List[float]] = {
            ForecastSource.HESTON: [],
            ForecastSource.EGARCH: [],
            ForecastSource.IV_SURFACE: [],
        }

        # Forecast history for regime detection
        self.variance_history: List[float] = []
        self.max_history = 100  # Keep last 100 forecasts

    def classify_regime(self, variance: float) -> VolatilityRegime:
        """
        Classify current volatility regime.

        Args:
            variance: Current variance estimate

        Returns:
            Volatility regime
        """
        vol = np.sqrt(variance)

        if vol < 0.30:
            return VolatilityRegime.LOW
        elif vol < 0.60:
            return VolatilityRegime.NORMAL
        elif vol < 1.0:
            return VolatilityRegime.ELEVATED
        else:
            return VolatilityRegime.EXTREME

    def compute_dynamic_weights(
        self,
        regime: VolatilityRegime,
        forecast_horizon: float = 1.0/24,  # 1 hour default
    ) -> FusionWeights:
        """
        Compute dynamic weights based on regime and conditions.

        Weight logic:
        - LOW vol: EGARCH dominates (captures clustering)
        - NORMAL vol: Balanced approach
        - ELEVATED vol: IV surface more reliable (market pricing)
        - EXTREME vol: Heston dominates (mean reversion expected)

        Args:
            regime: Current volatility regime
            forecast_horizon: Forecast horizon in years

        Returns:
            Dynamic weights
        """
        weights = FusionWeights()

        if regime == VolatilityRegime.LOW:
            # EGARCH best at capturing normal dynamics
            weights.egarch = 0.60
            weights.heston = 0.20
            weights.iv_surface = 0.20

        elif regime == VolatilityRegime.NORMAL:
            # Use base weights
            weights = FusionWeights(
                heston=self.base_weights.heston,
                egarch=self.base_weights.egarch,
                iv_surface=self.base_weights.iv_surface,
            )

        elif regime == VolatilityRegime.ELEVATED:
            # Trust market-implied vol more
            weights.iv_surface = 0.50
            weights.egarch = 0.30
            weights.heston = 0.20

        elif regime == VolatilityRegime.EXTREME:
            # Heston's mean reversion helps in extreme vol
            weights.heston = 0.50
            weights.iv_surface = 0.30
            weights.egarch = 0.20

        # Adjust based on forecast horizon
        # Short horizons: trust IV more
        # Long horizons: trust EGARCH/Heston more
        if forecast_horizon < 1/365:  # < 1 day
            weights.iv_surface *= 1.2
            weights.egarch *= 0.9
        elif forecast_horizon > 7/365:  # > 1 week
            weights.iv_surface *= 0.8
            weights.heston *= 1.1

        # Renormalize
        weights.__post_init__()

        return weights

    def adjust_for_accuracy(
        self,
        weights: FusionWeights,
    ) -> FusionWeights:
        """
        Adjust weights based on recent forecast accuracy.

        Sources with better recent accuracy get higher weights.

        Args:
            weights: Base weights

        Returns:
            Accuracy-adjusted weights
        """
        # Compute recent accuracy scores
        accuracy_scores = {}

        for source, history in self.accuracy_history.items():
            if len(history) >= 5:
                # Use inverse of recent RMSE
                recent_errors = history[-5:]
                score = 1.0 / (np.mean(recent_errors) + 1e-6)
                accuracy_scores[source] = score
            else:
                # Default score if insufficient history
                accuracy_scores[source] = 1.0

        # Normalize scores
        total_score = sum(accuracy_scores.values())
        if total_score > 0:
            accuracy_scores = {
                k: v / total_score
                for k, v in accuracy_scores.items()
            }

        # Blend with base weights (50/50)
        def blend(source: ForecastSource, base_weight: float) -> float:
            if source in accuracy_scores:
                acc_weight = accuracy_scores[source]
                return 0.5 * base_weight + 0.5 * acc_weight
            return base_weight

        adjusted = FusionWeights(
            heston=blend(ForecastSource.HESTON, weights.heston),
            egarch=blend(ForecastSource.EGARCH, weights.egarch),
            iv_surface=blend(ForecastSource.IV_SURFACE, weights.iv_surface),
        )

        return adjusted

    def forecast(
        self,
        current_var: float,
        current_price: float,
        horizon_hours: float = 1.0,
        iv_surface: Optional[VolSurface] = None,
        historical_returns: Optional[pd.Series] = None,
    ) -> FusionResult:
        """
        Generate fused volatility forecast.

        Args:
            current_var: Current variance level
            current_price: Current ETH price
            horizon_hours: Forecast horizon in hours
            iv_surface: Optional IV surface data
            historical_returns: Optional historical returns for EGARCH

        Returns:
            Fusion result with consensus forecast
        """
        horizon_years = horizon_hours / 24 / 365

        # Classify regime
        regime = self.classify_regime(current_var)

        # Get individual forecasts
        contributions: Dict[ForecastSource, ForecastContribution] = {}

        # 1. Heston forecast
        heston_var = self.heston.forecast_variance(
            current_var=current_var,
            horizon=horizon_years,
        )
        contributions[ForecastSource.HESTON] = ForecastContribution(
            source=ForecastSource.HESTON,
            variance=heston_var,
            confidence=0.8,  # Good for mean reversion
        )

        # 2. EGARCH forecast
        if self.egarch and historical_returns is not None and len(historical_returns) > 50:
            try:
                egarch_forecast = self.egarch.forecast(horizon=int(horizon_hours))
                egarch_var = egarch_forecast.forecast.iloc[-1] if hasattr(egarch_forecast, 'forecast') else current_var
                contributions[ForecastSource.EGARCH] = ForecastContribution(
                    source=ForecastSource.EGARCH,
                    variance=float(egarch_var),
                    confidence=0.9,  # High confidence in normal conditions
                )
            except Exception:
                # Fallback to current variance
                contributions[ForecastSource.EGARCH] = ForecastContribution(
                    source=ForecastSource.EGARCH,
                    variance=current_var,
                    confidence=0.5,
                )
        else:
            contributions[ForecastSource.EGARCH] = ForecastContribution(
                source=ForecastSource.EGARCH,
                variance=current_var,
                confidence=0.0,  # Low confidence if no model
            )

        # 3. IV surface forecast
        if iv_surface:
            # Get constant maturity variance (e.g., 7-day)
            iv_var = iv_surface.get_atm_iv(int(horizon_hours / 24)) or current_var
            iv_var = iv_var ** 2
            contributions[ForecastSource.IV_SURFACE] = ForecastContribution(
                source=ForecastSource.IV_SURFACE,
                variance=iv_var,
                confidence=0.7,  # Market-implied but includes risk premium
            )
        elif self.iv_provider:
            # Fetch IV surface
            surface = self.iv_provider.fetch_surface(
                timestamp=datetime.now(),
                max_expiry_days=90,
                spot=current_price,
            )
            if surface:
                iv_var = surface.get_atm_iv(int(horizon_hours / 24)) or current_var
                iv_var = iv_var ** 2
                contributions[ForecastSource.IV_SURFACE] = ForecastContribution(
                    source=ForecastSource.IV_SURFACE,
                    variance=iv_var,
                    confidence=0.7,
                )
            else:
                contributions[ForecastSource.IV_SURFACE] = ForecastContribution(
                    source=ForecastSource.IV_SURFACE,
                    variance=current_var,
                    confidence=0.0,
                )
        else:
            contributions[ForecastSource.IV_SURFACE] = ForecastContribution(
                source=ForecastSource.IV_SURFACE,
                variance=current_var,
                confidence=0.0,
            )

        # Compute dynamic weights
        weights = self.compute_dynamic_weights(regime, horizon_years)
        weights = self.adjust_for_accuracy(weights)

        # Compute weighted average
        fused_variance = 0.0
        total_confidence = 0.0

        weight_array = weights.as_array()
        sources = [ForecastSource.HESTON, ForecastSource.EGARCH, ForecastSource.IV_SURFACE]

        for i, source in enumerate(sources):
            if source in contributions:
                contrib = contributions[source]
                # Adjust weight by confidence
                adjusted_weight = weight_array[i] * contrib.confidence
                fused_variance += adjusted_weight * contrib.variance
                total_confidence += adjusted_weight

        # Normalize by total confidence
        if total_confidence > 0:
            fused_variance /= total_confidence
        else:
            # Fallback to simple average
            fused_variance = np.mean([c.variance for c in contributions.values()])

        # Apply regime adjustment
        if regime == VolatilityRegime.EXTREME:
            # In extreme vol, variance tends to mean revert down
            fused_variance = fused_variance * 0.9 + self.heston.params.theta * 0.1
        elif regime == VolatilityRegime.LOW:
            # In low vol, variance tends to mean revert up
            fused_variance = fused_variance * 0.9 + self.heston.params.theta * 0.1

        # Update history
        self.variance_history.append(fused_variance)
        if len(self.variance_history) > self.max_history:
            self.variance_history.pop(0)

        return FusionResult(
            fused_variance=fused_variance,
            fused_volatility=np.sqrt(fused_variance),
            contributions=contributions,
            weights=weights,
            regime=regime,
        )

    def update_accuracy(
        self,
        source: ForecastSource,
        forecasted_var: float,
        realized_var: float,
    ) -> None:
        """
        Update accuracy tracking for a forecast source.

        Args:
            source: Forecast source
            forecasted_var: Forecasted variance
            realized_var: Realized variance
        """
        # Squared error
        error = (forecasted_var - realized_var) ** 2

        if source not in self.accuracy_history:
            self.accuracy_history[source] = []

        self.accuracy_history[source].append(error)

        # Keep only recent history
        if len(self.accuracy_history[source]) > 20:
            self.accuracy_history[source].pop(0)

    def get_volatility_of_volatility(self) -> float:
        """
        Estimate current volatility of volatility.

        Based on recent variance history.

        Returns:
            Vol of vol estimate
        """
        if len(self.variance_history) < 10:
            return 0.3  # Default

        var_series = np.array(self.variance_history[-30:])
        vol_series = np.sqrt(var_series)

        return np.std(vol_series) * np.sqrt(365)  # Annualized


def create_fusion_engine(
    use_heston: bool = True,
    use_egarch: bool = True,
    use_iv: bool = True,
) -> VolatilityFusionEngine:
    """
    Factory function for creating a fusion engine.

    Args:
        use_heston: Include Heston model
        use_egarch: Include EGARCH model
        use_iv: Include IV surface

    Returns:
        Configured fusion engine
    """
    heston = HestonModel() if use_heston else None
    egarch = EGARCHForecaster() if use_egarch else None
    iv_provider = DeribitIVProvider() if use_iv else None

    return VolatilityFusionEngine(
        heston_model=heston,
        egarch_model=egarch,
        iv_provider=iv_provider,
    )
