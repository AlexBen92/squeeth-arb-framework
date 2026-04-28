"""
Arbitrage Signal Generator
===========================

Generates signals based on mispricing between theoretical and observed
power perpetual prices.

Signal Logic:
-------------
1. Compute theoretical price from variance forecast
2. Compare to observed price
3. Generate signal if difference exceeds threshold + costs

Entry Signals:
- Short Squeeth if: observed - theoretical > entry_threshold
- Long Squeeth if: theoretical - observed > entry_threshold

Exit Signals:
- Close position if: |observed - theoretical| < exit_threshold
- Or if stop loss / take profit is hit
"""

from typing import Dict, List, Optional, Union

import numpy as np
import pandas as pd

from squeeth_arb.signals.base import Signal, SignalGenerator, SignalType
from squeeth_arb.pricing.squeeth import SqueethPricer
from squeeth_arb.pricing.markup import MarkUpCalculator, MarkupAnalysis


class ArbSignalGenerator(SignalGenerator):
    """
    Signal generator for power perp arbitrage.

    Usage:
        generator = ArbSignalGenerator(
            entry_threshold=0.02,  # 2% deviation
            exit_threshold=0.005,   # 0.5% to exit
            costs=0.005,            # 0.5% total costs
        )

        signal = generator.generate(
            prices=squeeth_prices,
            forecasts=theoretical_prices,
            current_position=0,
        )
    """

    def __init__(
        self,
        entry_threshold: float = 0.02,
        exit_threshold: float = 0.005,
        costs: float = 0.005,
        min_confidence: float = 0.6,
        max_position: float = 10.0,
        use_vol_scaling: bool = True,
    ):
        """
        Initialize arbitrage signal generator.

        Args:
            entry_threshold: Min price deviation to enter (as %, e.g., 0.02 = 2%)
            exit_threshold: Price deviation to exit position
            costs: Total trading costs (fees + gas + slippage + hedge)
            min_confidence: Minimum confidence to emit signal
            max_position: Maximum position size
            use_vol_scaling: Scale threshold by volatility regime
        """
        super().__init__("ArbSignal")
        self.entry_threshold = entry_threshold
        self.exit_threshold = exit_threshold
        self.costs = costs
        self.min_confidence = min_confidence
        self.max_position = max_position
        self.use_vol_scaling = use_vol_scaling

        self.pricer = SqueethPricer()
        self.markup_calc = MarkUpCalculator(
            entry_threshold=entry_threshold,
            exit_threshold=exit_threshold,
        )

    def generate(
        self,
        prices: pd.Series,
        forecasts: pd.Series,
        current_position: float = 0.0,
        eth_price: float = 3000.0,
        variance: Optional[float] = None,
        **kwargs
    ) -> Optional[Signal]:
        """
        Generate a trading signal.

        Args:
            prices: Series of observed Squeeth prices (latest is last)
            forecasts: Series of theoretical price forecasts
            current_position: Current position (positive=long, negative=short)
            eth_price: Current ETH price
            variance: Current variance forecast (optional, derived from forecast)
            **kwargs: Additional parameters

        Returns:
            Signal or None
        """
        if len(prices) == 0 or len(forecasts) == 0:
            return None

        observed_price = prices.iloc[-1]
        theoretical_price = forecasts.iloc[-1]

        # Compute mark-up analysis
        markup = self.markup_calc.compute_markup(
            observed_price,
            theoretical_price,
            eth_price,
        )

        # Get effective threshold
        effective_threshold = self.entry_threshold
        if self.use_vol_scaling and variance is not None:
            vol = np.sqrt(variance)
            effective_threshold = self.markup_calc.get_entry_threshold_scaled(vol)

        # Check exit conditions first (if we have a position)
        if abs(current_position) > 0:
            if abs(markup.normalized_markup) < self.exit_threshold:
                return self._create_close_signal(
                    markup,
                    current_position,
                    prices.index[-1],
                )

        # Check entry conditions
        edge = abs(markup.normalized_markup) - self.costs
        if edge < 0 or abs(markup.normalized_markup) < effective_threshold:
            return None

        # Determine direction
        if markup.normalized_markup > effective_threshold:
            # Overpriced → Short
            signal_type = SignalType.SHORT
            expected_return = -edge * 100
            reason = f"Squeeth overpriced by {markup.markup_pct:.2f}% vs theoretical"

        elif markup.normalized_markup < -effective_threshold:
            # Underpriced → Long
            signal_type = SignalType.LONG
            expected_return = edge * 100
            reason = f"Squeeth underpriced by {abs(markup.markup_pct):.2f}% vs theoretical"

        else:
            return None

        # Calculate confidence based on signal strength
        confidence = min(abs(markup.normalized_markup) / effective_threshold * 0.8, 1.0)

        if confidence < self.min_confidence:
            return None

        # Risk estimate (worst case: mark-up doubles before reverting)
        risk_estimate = abs(markup.normalized_markup) * 2 * 100

        # Position sizing
        position_size = self._calculate_position_size(
            confidence,
            current_position,
            markup,
        )

        # Don't emit signal if no position change needed
        if position_size <= 0:
            return None

        return Signal(
            timestamp=prices.index[-1],
            signal_type=signal_type,
            asset="SQUEETH",
            confidence=confidence,
            expected_return=expected_return,
            risk_estimate=risk_estimate,
            position_size=position_size,
            reason=reason,
            metadata={
                "markup": markup.markup,
                "markup_pct": markup.markup_pct,
                "theoretical_price": theoretical_price,
                "observed_price": observed_price,
                "variance_diff": markup.variance_diff,
                "edge": edge,
            },
        )

    def _create_close_signal(
        self,
        markup: MarkupAnalysis,
        current_position: float,
        timestamp: pd.Timestamp,
    ) -> Signal:
        """Create a signal to close existing position."""
        if current_position > 0:
            signal_type = SignalType.CLOSE_LONG
            reason = f"Closing long: markup converged to {markup.markup_pct:.2f}%"
        else:
            signal_type = SignalType.CLOSE_SHORT
            reason = f"Closing short: markup converged to {markup.markup_pct:.2f}%"

        return Signal(
            timestamp=timestamp,
            signal_type=signal_type,
            asset="SQUEETH",
            confidence=1.0,
            expected_return=0.0,
            risk_estimate=0.0,
            position_size=abs(current_position),
            reason=reason,
            metadata={"markup": markup.markup, "markup_pct": markup.markup_pct},
        )

    def _calculate_position_size(
        self,
        confidence: float,
        current_position: float,
        markup: MarkupAnalysis,
    ) -> float:
        """
        Calculate optimal position size.

        Uses a simplified Kelly criterion approach.

        Args:
            confidence: Signal confidence
            current_position: Current position (positive=long, negative=short)
            markup: Mark-up analysis

        Returns:
            Position size (absolute value, sign handled by signal type)
        """
        # Kelly fraction: f = (mu - r) / sigma²
        # Simplified: f = confidence / risk
        risk = abs(markup.normalized_markup)
        kelly_fraction = confidence / (risk + 0.01)  # Avoid division by zero

        # Cap at max position
        target_position = min(kelly_fraction * self.max_position, self.max_position)

        # If already positioned in same direction, return only increment
        # to avoid exponential position growth
        if abs(current_position) > 0:
            # target_position is the desired absolute position
            # Return only the increment needed
            return max(0, target_position - abs(current_position))

        return target_position

    def generate_batch(
        self,
        data: pd.DataFrame,
        price_col: str = "price",
        theoretical_col: str = "theoretical",
        eth_col: str = "eth_price",
    ) -> List[Signal]:
        """
        Generate signals for historical data.

        Args:
            data: DataFrame with price columns
            price_col: Name of observed price column
            theoretical_col: Name of theoretical price column
            eth_col: Name of ETH price column

        Returns:
            List of signals
        """
        signals = []
        current_position = 0.0

        for i in range(len(data)):
            row = data.iloc[i]
            hist_data = data.iloc[:i+1]

            # Get current values
            prices = hist_data[price_col]
            theoretical = hist_data[theoretical_col]
            eth_price = row[eth_col]

            # Generate signal
            signal = self.generate(
                prices=prices,
                forecasts=theoretical,
                current_position=current_position,
                eth_price=eth_price,
            )

            if signal:
                signals.append(signal)

                # Update position
                if signal.signal_type == SignalType.LONG:
                    current_position += signal.position_size
                elif signal.signal_type == SignalType.SHORT:
                    current_position -= signal.position_size
                elif signal.signal_type == SignalType.CLOSE_LONG:
                    current_position = 0
                elif signal.signal_type == SignalType.CLOSE_SHORT:
                    current_position = 0

        return signals

    def compute_signals_series(
        self,
        observed_prices: pd.Series,
        theoretical_prices: pd.Series,
        eth_prices: pd.Series,
    ) -> pd.DataFrame:
        """
        Compute signal indicators for analysis.

        Returns a DataFrame with:
            - markup: Raw mark-up
            - markup_pct: Mark-up percentage
            - signal: 1 for long, -1 for short, 0 for neutral
            - confidence: Signal confidence
            - position: Position size

        Args:
            observed_prices: Series of observed prices
            theoretical_prices: Series of theoretical prices
            eth_prices: Series of ETH prices

        Returns:
            DataFrame with signal indicators
        """
        # Align series
        common_index = observed_prices.index.intersection(
            theoretical_prices.index
        ).intersection(eth_prices.index)

        result = pd.DataFrame(index=common_index)

        # Compute mark-ups
        markups = self.markup_calc.compute_historical_markups(
            observed_prices.loc[common_index],
            theoretical_prices.loc[common_index],
            eth_prices.loc[common_index],
        )

        result = pd.concat([result, markups], axis=1)

        # Compute signals
        result["signal"] = 0
        result.loc[
            result["normalized"] > self.entry_threshold,
            "signal"
        ] = -1  # Short when overpriced
        result.loc[
            result["normalized"] < -self.entry_threshold,
            "signal"
        ] = 1   # Long when underpriced

        # Confidence based on how far beyond threshold
        result["confidence"] = (
            abs(result["normalized"]) / self.entry_threshold * 0.8
        ).clip(upper=1.0)

        # Position (simplified)
        result["position"] = result["signal"].cumsum() * result["confidence"]

        return result


def compute_pnl_from_signals(
    signals: List[Signal],
    prices: pd.Series,
    theoretical_prices: pd.Series,
    costs_per_trade: float = 0.005,
) -> pd.Series:
    """
    Compute PnL from a list of signals.

    Args:
        signals: List of signals in chronological order
        prices: Price series for trade execution
        theoretical_prices: Theoretical prices (for convergence PnL)
        costs_per_trade: Cost per trade as %

    Returns:
        Series of cumulative PnL
    """
    pnl = []
    cumulative_pnl = 0.0
    position = 0.0
    entry_price = 0.0

    for signal in signals:
        if signal.timestamp not in prices.index:
            continue

        price = prices.loc[signal.timestamp]

        if signal.signal_type == SignalType.LONG:
            # Enter long
            position += signal.position_size
            entry_price = price
            trade_cost = price * signal.position_size * costs_per_trade
            cumulative_pnl -= trade_cost

        elif signal.signal_type == SignalType.SHORT:
            # Enter short
            position -= signal.position_size
            entry_price = price
            trade_cost = price * abs(signal.position_size) * costs_per_trade
            cumulative_pnl -= trade_cost

        elif signal.signal_type == SignalType.CLOSE_LONG:
            # Close long
            if position > 0:
                pnl_amount = (price - entry_price) * position
                trade_cost = price * position * costs_per_trade
                cumulative_pnl += pnl_amount - trade_cost
                position = 0

        elif signal.signal_type == SignalType.CLOSE_SHORT:
            # Close short
            if position < 0:
                pnl_amount = (entry_price - price) * abs(position)
                trade_cost = price * abs(position) * costs_per_trade
                cumulative_pnl += pnl_amount - trade_cost
                position = 0

        pnl.append({
            "timestamp": signal.timestamp,
            "cumulative_pnl": cumulative_pnl,
            "position": position,
        })

    if pnl:
        return pd.DataFrame(pnl).set_index("timestamp")["cumulative_pnl"]
    return pd.Series(dtype=float)
