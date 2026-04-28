"""
Signal Filters
==============

Filters and conditions for trading signals.
"""

from abc import ABC, abstractmethod
from typing import List, Optional

import pandas as pd

from squeeth_arb.signals.base import Signal


class SignalFilter(ABC):
    """Abstract base class for signal filters."""

    def __init__(self, name: str):
        self.name = name

    @abstractmethod
    def filter(self, signal: Signal) -> bool:
        """
        Determine if signal should pass filter.

        Returns:
            True if signal passes, False otherwise
        """
        pass

    def filter_batch(self, signals: List[Signal]) -> List[Signal]:
        """Filter a batch of signals."""
        return [s for s in signals if self.filter(s)]


class ThresholdFilter(SignalFilter):
    """
    Filter signals based on confidence and expected return thresholds.

    Only passes signals with:
        - confidence >= min_confidence
        - expected_return >= min_expected_return
        - risk_reward_ratio >= min_risk_reward
    """

    def __init__(
        self,
        min_confidence: float = 0.6,
        min_expected_return: float = 0.5,
        min_risk_reward: float = 1.0,
    ):
        super().__init__("ThresholdFilter")
        self.min_confidence = min_confidence
        self.min_expected_return = min_expected_return
        self.min_risk_reward = min_risk_reward

    def filter(self, signal: Signal) -> bool:
        """Check if signal meets all thresholds."""
        if signal.confidence < self.min_confidence:
            return False

        if abs(signal.expected_return) < self.min_expected_return:
            return False

        if signal.risk_reward_ratio < self.min_risk_reward and signal.risk_reward_ratio > 0:
            return False

        return True


class VolatilityRegimeFilter(SignalFilter):
    """
    Filter signals based on volatility regime.

    Avoids trading in extreme volatility conditions
    or only trades in specific vol regimes.
    """

    def __init__(
        self,
        min_vol: float = 0.2,
        max_vol: float = 1.5,
        vol_col: str = "volatility",
    ):
        """
        Initialize vol regime filter.

        Args:
            min_vol: Minimum vol to trade (below = too quiet)
            max_vol: Maximum vol to trade (above = too chaotic)
            vol_col: Column name for volatility in signal metadata
        """
        super().__init__("VolatilityRegimeFilter")
        self.min_vol = min_vol
        self.max_vol = max_vol
        self.vol_col = vol_col

    def filter(self, signal: Signal) -> bool:
        """Check if vol is in acceptable range."""
        if signal.metadata is None:
            return True  # Pass if no vol data

        vol = signal.metadata.get(self.vol_col)
        if vol is None:
            return True

        return self.min_vol <= vol <= self.max_vol


class DrawdownFilter(SignalFilter):
    """
    Filter signals based on recent drawdown.

    Pauses trading if recent drawdown exceeds threshold.
    """

    def __init__(
        self,
        max_drawdown_pct: float = 10.0,
        lookback_signals: int = 10,
    ):
        """
        Initialize drawdown filter.

        Args:
            max_drawdown_pct: Max DD before pausing (%)
            lookback_signals: How many recent signals to check
        """
        super().__init__("DrawdownFilter")
        self.max_drawdown_pct = max_drawdown_pct
        self.lookback_signals = lookback_signals
        self._recent_pnls: List[float] = []

    def filter(self, signal: Signal) -> bool:
        """Check if recent drawdown is acceptable."""
        # For now, pass if we don't have PnL history
        if not self._recent_pnls:
            return True

        # Calculate drawdown from recent trades
        cumulative = pd.Series(self._recent_pnls).cumsum()
        peak = cumulative.expanding().max()
        drawdown = (peak - cumulative) / peak * 100

        if drawdown.iloc[-1] > self.max_drawdown_pct:
            return False  # Drawdown too high, skip signal

        return True

    def update_pnl(self, pnl: float) -> None:
        """Update with latest PnL."""
        self._recent_pnls.append(pnl)
        if len(self._recent_pnls) > self.lookback_signals:
            self._recent_pnls.pop(0)


class CooldownFilter(SignalFilter):
    """
    Prevents rapid-fire signals in same direction.

    Enforces minimum time between signals of same type.
    """

    def __init__(
        self,
        cooldown_minutes: int = 60,
    ):
        """
        Initialize cooldown filter.

        Args:
            cooldown_minutes: Minimum minutes between signals
        """
        super().__init__("CooldownFilter")
        self.cooldown_minutes = cooldown_minutes
        self._last_signal_time: Optional[pd.Timestamp] = None
        self._last_signal_type: Optional[str] = None

    def filter(self, signal: Signal) -> bool:
        """Check if enough time has passed since last signal."""
        if self._last_signal_time is None:
            return True

        time_diff = (signal.timestamp - self._last_signal_time).total_seconds() / 60

        # Only enforce cooldown for same signal type
        if (signal.signal_type.value == self._last_signal_type and
            time_diff < self.cooldown_minutes):
            return False

        return True

    def update(self, signal: Signal) -> None:
        """Update last signal info."""
        self._last_signal_time = signal.timestamp
        self._last_signal_type = signal.signal_type.value


class PositionSizeFilter(SignalFilter):
    """
    Filter signals based on current exposure.

    Rejects new signals if position size would exceed limits.
    """

    def __init__(
        self,
        max_position: float = 10.0,
        max_gross_exposure: float = 20.0,
    ):
        """
        Initialize position size filter.

        Args:
            max_position: Max single position size
            max_gross_exposure: Max total gross exposure
        """
        super().__init__("PositionSizeFilter")
        self.max_position = max_position
        self.max_gross_exposure = max_gross_exposure
        self._current_position: float = 0.0

    def filter(self, signal: Signal) -> bool:
        """Check if new position would exceed limits."""
        new_position = self._current_position

        if signal.signal_type.value in ["long", "short"]:
            if signal.signal_type.value == "long":
                new_position += signal.position_size
            else:
                new_position -= signal.position_size

        # Check absolute position size
        if abs(new_position) > self.max_position:
            return False

        # Check gross exposure
        if abs(new_position) > self.max_gross_exposure:
            return False

        return True

    def update_position(self, new_position: float) -> None:
        """Update current position."""
        self._current_position = new_position
