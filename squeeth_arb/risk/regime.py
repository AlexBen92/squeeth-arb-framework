"""
Volatility Regime Classification
=================================

Classify and track volatility regimes for risk-adjusted trading.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import List, Tuple, Optional
from enum import Enum
import numpy as np
import pandas as pd


class VolatilityRegime(Enum):
    """Volatility regime classification."""
    LOW = 0           # < 30% vol, calm markets
    NORMAL = 1        # 30-60% vol, normal conditions
    ELEVATED = 2      # 60-100% vol, elevated risk
    EXTREME = 3       # > 100% vol, crisis conditions


@dataclass
class RegimeTransition:
    """Record of a regime transition."""
    from_regime: VolatilityRegime
    to_regime: VolatilityRegime
    timestamp: datetime
    trigger_volatility: float
    duration_periods: int = 0


@dataclass
class RegimeHistory:
    """Historical regime data."""
    transitions: List[RegimeTransition] = field(default_factory=list)
    regime_durations: dict = field(default_factory=dict)
    last_update: datetime = field(default_factory=datetime.now)

    def add_transition(self, transition: RegimeTransition) -> None:
        """Add a regime transition."""
        self.transitions.append(transition)
        self.last_update = datetime.now()

    def get_current_regime(self) -> VolatilityRegime:
        """Get current regime."""
        if not self.transitions:
            return VolatilityRegime.NORMAL
        return self.transitions[-1].to_regime

    def get_regime_duration(self, current_time: datetime) -> int:
        """Get duration in current regime in periods."""
        if not self.transitions:
            return 0

        last_transition = self.transitions[-1]
        delta = current_time - last_transition.timestamp
        return int(delta.total_seconds() / 3600)  # Hours


class VolatilityRegimeClassifier:
    """
    Classifies volatility into regimes for risk-adjusted trading.

    Uses multiple indicators:
    - Current volatility level
    - Volatility trend
    - Volatility of volatility
    - Historical percentiles
    """

    def __init__(
        self,
        lookback_periods: int = 168,  # 1 week in hours
        regime_thresholds: Optional[dict] = None,
    ):
        """
        Initialize regime classifier.

        Args:
            lookback_periods: Periods to look back for percentile calculation
            regime_thresholds: Custom regime thresholds
        """
        self.lookback_periods = lookback_periods
        self.history = RegimeHistory()

        # Default thresholds (annualized volatility)
        self.thresholds = regime_thresholds or {
            VolatilityRegime.LOW: 0.30,      # 30%
            VolatilityRegime.NORMAL: 0.60,   # 60%
            VolatilityRegime.ELEVATED: 1.0,  # 100%
        }

        # Historical volatility data
        self._vol_history: List[Tuple[datetime, float]] = []

    def classify(
        self,
        current_volatility: float,
        vol_trend: Optional[float] = None,
        vol_of_vol: Optional[float] = None,
    ) -> VolatilityRegime:
        """
        Classify current volatility regime.

        Args:
            current_volatility: Current volatility (annualized)
            vol_trend: Recent volatility trend (positive = rising)
            vol_of_vol: Volatility of volatility

        Returns:
            Current volatility regime
        """
        # Record history
        self._vol_history.append((datetime.now(), current_volatility))

        # Trim history
        if len(self._vol_history) > self.lookback_periods:
            self._vol_history = self._vol_history[-self.lookback_periods:]

        # Base classification from level
        regime = self._classify_by_level(current_volatility)

        # Adjust based on trend
        if vol_trend is not None:
            regime = self._adjust_for_trend(regime, vol_trend)

        # Adjust based on vol of vol
        if vol_of_vol is not None:
            regime = self._adjust_for_vvol(regime, vol_of_vol)

        # Check for regime change
        old_regime = self.history.get_current_regime()
        if old_regime != regime:
            transition = RegimeTransition(
                from_regime=old_regime,
                to_regime=regime,
                timestamp=datetime.now(),
                trigger_volatility=current_volatility,
            )
            self.history.add_transition(transition)

        return regime

    def _classify_by_level(self, volatility: float) -> VolatilityRegime:
        """Classify based on volatility level."""
        if volatility < self.thresholds[VolatilityRegime.LOW]:
            return VolatilityRegime.LOW
        elif volatility < self.thresholds[VolatilityRegime.NORMAL]:
            return VolatilityRegime.NORMAL
        elif volatility < self.thresholds[VolatilityRegime.ELEVATED]:
            return VolatilityRegime.ELEVATED
        else:
            return VolatilityRegime.EXTREME

    def _adjust_for_trend(
        self,
        regime: VolatilityRegime,
        trend: float,
    ) -> VolatilityRegime:
        """Adjust regime based on volatility trend."""
        # If volatility is rising rapidly, bump up regime
        if trend > 0.2:  # Rising by 20%+ per period
            if regime == VolatilityRegime.LOW:
                return VolatilityRegime.NORMAL
            elif regime == VolatilityRegime.NORMAL:
                return VolatilityRegime.ELEVATED

        # If volatility is falling rapidly, bump down regime
        elif trend < -0.2:  # Falling by 20%+ per period
            if regime == VolatilityRegime.ELEVATED:
                return VolatilityRegime.NORMAL
            elif regime == VolatilityRegime.EXTREME:
                return VolatilityRegime.ELEVATED

        return regime

    def _adjust_for_vvol(
        self,
        regime: VolatilityRegime,
        vvol: float,
    ) -> VolatilityRegime:
        """Adjust regime based on vol of vol."""
        # High vol of vol indicates instability
        if vvol > 0.5:  # Vol of vol > 50%
            if regime == VolatilityRegime.LOW:
                return VolatilityRegime.NORMAL
            elif regime == VolatilityRegime.NORMAL:
                return VolatilityRegime.ELEVATED

        return regime

    def get_position_multiplier(self, regime: Optional[VolatilityRegime] = None) -> float:
        """
        Get position size multiplier for a regime.

        Args:
            regime: Volatility regime (uses current if None)

        Returns:
            Position multiplier (1.0 = normal, <1 = reduce size)
        """
        if regime is None:
            regime = self.history.get_current_regime()

        multipliers = {
            VolatilityRegime.LOW: 1.2,      # Can increase size in calm
            VolatilityRegime.NORMAL: 1.0,   # Normal sizing
            VolatilityRegime.ELEVATED: 0.6, # Reduce by 40%
            VolatilityRegime.EXTREME: 0.2,  # Reduce by 80%
        }

        return multipliers.get(regime, 1.0)

    def get_threshold_multiplier(self, regime: Optional[VolatilityRegime] = None) -> float:
        """
        Get entry threshold multiplier for a regime.

        Higher multiplier = require more edge to trade.

        Args:
            regime: Volatility regime

        Returns:
            Threshold multiplier
        """
        if regime is None:
            regime = self.history.get_current_regime()

        multipliers = {
            VolatilityRegime.LOW: 0.8,      # Lower threshold in calm
            VolatilityRegime.NORMAL: 1.0,   # Normal threshold
            VolatilityRegime.ELEVATED: 1.5, # Require 50% more edge
            VolatilityRegime.EXTREME: 2.0,  # Require 2x edge
        }

        return multipliers.get(regime, 1.0)

    def get_volatility_percentile(self, volatility: float) -> float:
        """
        Get percentile of current volatility vs history.

        Args:
            volatility: Current volatility

        Returns:
            Percentile (0-1)
        """
        if len(self._vol_history) < 10:
            return 0.5

        historical_vols = [v for _, v in self._vol_history]
        count_below = sum(1 for v in historical_vols if v < volatility)

        return count_below / len(historical_vols)

    def is_regime_transition_recent(
        self,
        max_hours: int = 24,
    ) -> bool:
        """
        Check if there was a recent regime transition.

        Args:
            max_hours: Maximum hours to consider "recent"

        Returns:
            True if recent transition occurred
        """
        if not self.history.transitions:
            return False

        last_transition = self.history.transitions[-1]
        delta = datetime.now() - last_transition.timestamp

        return delta.total_seconds() / 3600 < max_hours

    def get_regime_statistics(self) -> dict:
        """
        Get statistics about regime history.

        Returns:
            Dictionary with regime stats
        """
        if not self.history.transitions:
            return {
                "current_regime": VolatilityRegime.NORMAL.value,
                "transition_count": 0,
                "avg_duration_hours": 0,
            }

        # Calculate durations
        durations = []
        for i in range(len(self.history.transitions) - 1):
            delta = (self.history.transitions[i + 1].timestamp -
                    self.history.transitions[i].timestamp)
            durations.append(delta.total_seconds() / 3600)

        return {
            "current_regime": self.history.get_current_regime().value,
            "transition_count": len(self.history.transitions),
            "avg_duration_hours": np.mean(durations) if durations else 0,
            "last_transition": self.history.transitions[-1].timestamp.isoformat(),
            "is_transition_recent": self.is_regime_transition_recent(),
        }

    def get_historical_volatility_series(self) -> pd.Series:
        """Get historical volatility as pandas Series."""
        if not self._vol_history:
            return pd.Series([], dtype=float)

        timestamps = [ts for ts, _ in self._vol_history]
        values = [v for _, v in self._vol_history]

        return pd.Series(values, index=timestamps)
