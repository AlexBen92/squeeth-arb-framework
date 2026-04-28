"""
Position Sizing
===============

Methods for determining trade size based on edge, risk, and portfolio constraints.
"""

from abc import ABC, abstractmethod
from typing import Dict, Optional

import numpy as np

from squeeth_arb.signals.base import Signal


class PositionSizer(ABC):
    """Abstract base class for position sizers."""

    @abstractmethod
    def size(
        self,
        signal: Signal,
        account_value: float,
        current_position: float = 0.0,
    ) -> float:
        """
        Calculate position size for a signal.

        Args:
            signal: Trading signal
            account_value: Total account value
            current_position: Current position size

        Returns:
            Position size (positive for long, negative for short)
        """
        pass


class FixedSizeSizer(PositionSizer):
    """Fixed position size regardless of signal quality."""

    def __init__(self, size: float = 1.0):
        """
        Initialize fixed size sizer.

        Args:
            size: Fixed position size
        """
        self.size = size

    def size(
        self,
        signal: Signal,
        account_value: float,
        current_position: float = 0.0,
    ) -> float:
        """Return fixed size with direction from signal."""
        if signal.signal_type.value == "short":
            return -self.size
        return self.size


class PercentSizer(PositionSizer):
    """Position size as percentage of account value."""

    def __init__(self, percent: float = 10.0):
        """
        Initialize percent sizer.

        Args:
            percent: Percentage of account to risk (e.g., 10 for 10%)
        """
        self.percent = percent / 100

    def size(
        self,
        signal: Signal,
        account_value: float,
        current_position: float = 0.0,
    ) -> float:
        """Size based on percent of account."""
        notional = account_value * self.percent

        # Approximate contract value from signal metadata
        if signal.metadata and "observed_price" in signal.metadata:
            price = signal.metadata["observed_price"]
            size = notional / price
        else:
            size = notional / 3000  # Default ETH price assumption

        if signal.signal_type.value == "short":
            size = -size

        return size


class KellySizer(PositionSizer):
    """
    Kelly criterion position sizer.

    Kelly formula: f* = (mu - r) / sigma²

    Where:
        mu = expected return
        r = risk-free rate (assumed 0)
        sigma = risk/volatility estimate

    For safety, uses fractional Kelly (typically 1/4 or 1/2 Kelly).
    """

    def __init__(
        self,
        kelly_fraction: float = 0.25,
        max_position_pct: float = 0.20,
        min_edge_pct: float = 0.01,
    ):
        """
        Initialize Kelly sizer.

        Args:
            kelly_fraction: Fraction of full Kelly (0.25 = quarter Kelly)
            max_position_pct: Max position as % of account
            min_edge_pct: Minimum edge to size position
        """
        self.kelly_fraction = kelly_fraction
        self.max_position_pct = max_position_pct
        self.min_edge_pct = min_edge_pct

    def size(
        self,
        signal: Signal,
        account_value: float,
        current_position: float = 0.0,
    ) -> float:
        """Calculate Kelly-optimal position size."""
        # Extract edge and risk
        edge = abs(signal.expected_return) / 100  # Convert to decimal
        risk = signal.risk_estimate / 100 if signal.risk_estimate > 0 else 0.1

        if edge < self.min_edge_pct:
            return 0.0

        # Full Kelly
        full_kelly = (edge) / (risk ** 2)

        # Apply fractional Kelly
        kelly = full_kelly * self.kelly_fraction

        # Cap at max position
        kelly = min(kelly, self.max_position_pct)

        # Calculate notional position
        notional = account_value * kelly

        # Convert to contract size
        if signal.metadata and "observed_price" in signal.metadata:
            price = signal.metadata["observed_price"]
            size = notional / price
        else:
            size = notional / 3000

        # Apply direction
        if signal.signal_type.value == "short":
            size = -size

        return max(-self.max_position_pct * account_value / 3000,
                   min(size, self.max_position_pct * account_value / 3000))


class VolatilityParitySizer(PositionSizer):
    """
    Size positions based on volatility parity.

    Target equal volatility contribution from each position.
    Higher vol → smaller position.
    """

    def __init__(
        self,
        target_volatility: float = 0.15,
        lookback_vol: float = 0.5,
    ):
        """
        Initialize vol parity sizer.

        Args:
            target_volatility: Target annualized vol (15%)
            lookback_vol: Baseline vol for sizing
        """
        self.target_volatility = target_volatility
        self.lookback_vol = lookback_vol

    def size(
        self,
        signal: Signal,
        account_value: float,
        current_position: float = 0.0,
    ) -> float:
        """Size inversely proportional to volatility."""
        # Get vol from signal metadata if available
        if signal.metadata and "volatility" in signal.metadata:
            vol = signal.metadata["volatility"]
        else:
            vol = self.lookback_vol

        # Volatility scale factor
        vol_scale = self.target_volatility / vol

        # Base position: 10% of account at baseline vol
        base_position = account_value * 0.10 / 3000

        # Scale by vol
        size = base_position * vol_scale

        # Apply direction
        if signal.signal_type.value == "short":
            size = -size

        return size


class ConfidenceSizer(PositionSizer):
    """
    Size positions proportionally to signal confidence.

    Higher confidence → larger position.
    """

    def __init__(
        self,
        max_position_pct: float = 0.15,
        min_confidence: float = 0.5,
    ):
        """
        Initialize confidence sizer.

        Args:
            max_position_pct: Max position as % of account
            min_confidence: Min confidence to size position
        """
        self.max_position_pct = max_position_pct
        self.min_confidence = min_confidence

    def size(
        self,
        signal: Signal,
        account_value: float,
        current_position: float = 0.0,
    ) -> float:
        """Size based on confidence."""
        if signal.confidence < self.min_confidence:
            return 0.0

        # Scale confidence to position size
        confidence_scale = (signal.confidence - self.min_confidence) / (1 - self.min_confidence)

        # Calculate position
        notional = account_value * self.max_position_pct * confidence_scale

        if signal.metadata and "observed_price" in signal.metadata:
            price = signal.metadata["observed_price"]
            size = notional / price
        else:
            size = notional / 3000

        if signal.signal_type.value == "short":
            size = -size

        return size
