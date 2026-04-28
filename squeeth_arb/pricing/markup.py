"""
Mark-up Calculator
==================

Analyzes the spread between theoretical and observed power perp prices.

The mark-up represents:
1. Convenience yield: Premium for holding vol exposure
2. Liquidity premium
3. Counterparty risk
4. Market inefficiency (potential arb opportunity)

Key Concepts:
-------------
- Mark-up = Observed Price - Theoretical Price
- Normalized Mark-up = Mark-up / Theoretical Price
- Implied Variance from Mark-up = (Observed / (2*tau) - forecasted_var)

Usage:
------
    calculator = MarkUpCalculator()
    markup = calculator.compute(observed_price, theoretical_price)
    signal = calculator.generate_signal(markup, cost_estimate)
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Union

import numpy as np
import pandas as pd

from squeeth_arb.pricing.squeeth import SqueethPricer


@dataclass
class MarkupAnalysis:
    """Result of mark-up analysis."""
    observed_price: float
    theoretical_price: float
    markup: float
    markup_pct: float
    normalized_markup: float
    implied_variance: float
    implied_vol: float
    theoretical_variance: float
    variance_diff: float
    is_overpriced: bool
    signal_strength: float  # z-score like measure


@dataclass
class TradeSignal:
    """Trading signal based on mark-up analysis."""
    action: str  # "long", "short", "hold"
    confidence: float  # 0 to 1
    expected_edge: float  # Expected profit per unit
    risk_reward: float  # Risk/reward ratio
    entry_price: float
    target_price: float
    stop_loss: float
    rationale: str


class MarkUpCalculator:
    """
    Calculator for power perp mark-up analysis.

    Usage:
        calculator = MarkUpCalculator(
            entry_threshold=0.02,  # 2% deviation
            exit_threshold=0.005,   # 0.5% for exit
        )

        markup = calculator.compute_markup(observed, theoretical)

        if calculator.should_trade(markup):
            signal = calculator.generate_signal(observed, theoretical, costs)
    """

    def __init__(
        self,
        entry_threshold: float = 0.02,
        exit_threshold: float = 0.005,
        min_edge: float = 0.01,
        max_markup_pct: float = 0.50,
    ):
        """
        Initialize mark-up calculator.

        Args:
            entry_threshold: Min mark-up % to enter trade (default 2%)
            exit_threshold: Mark-up % to exit trade (default 0.5%)
            min_edge: Minimum expected edge after costs
            max_markup_pct: Maximum reasonable mark-up (filters errors)
        """
        self.entry_threshold = entry_threshold
        self.exit_threshold = exit_threshold
        self.min_edge = min_edge
        self.max_markup_pct = max_markup_pct

        self.pricer = SqueethPricer()

    def compute_markup(
        self,
        observed_price: float,
        theoretical_price: float,
        eth_price: float = 3000.0,
    ) -> MarkupAnalysis:
        """
        Compute mark-up analysis.

        Args:
            observed_price: Observed Squeeth price
            theoretical_price: Theoretical price from variance
            eth_price: Current ETH price

        Returns:
            MarkupAnalysis with full breakdown
        """
        markup = observed_price - theoretical_price
        markup_pct = (markup / theoretical_price * 100) if theoretical_price > 0 else 0
        normalized_markup = markup / theoretical_price if theoretical_price > 0 else 0

        # Back out implied variance from observed
        implied_var = self.pricer.compute_implied_variance(observed_price)
        theoretical_var = self.pricer.compute_implied_variance(theoretical_price)

        variance_diff = implied_var - theoretical_var
        is_overpriced = markup > 0

        # Signal strength: how many std devs from mean (simplified)
        # In production, use historical markup distribution
        signal_strength = abs(normalized_markup) / 0.02  # 2% baseline

        return MarkupAnalysis(
            observed_price=observed_price,
            theoretical_price=theoretical_price,
            markup=markup,
            markup_pct=markup_pct,
            normalized_markup=normalized_markup,
            implied_variance=implied_var,
            implied_vol=np.sqrt(implied_var),
            theoretical_variance=theoretical_var,
            variance_diff=variance_diff,
            is_overpriced=is_overpriced,
            signal_strength=signal_strength,
        )

    def should_trade(
        self,
        markup: Union[MarkupAnalysis, float],
        costs: float = 0.005,
    ) -> bool:
        """
        Determine if mark-up justifies a trade.

        Args:
            markup: MarkupAnalysis or mark-up value
            costs: Total costs (fees + gas + slippage + hedge)

        Returns:
            True if trade is justified
        """
        if isinstance(markup, MarkupAnalysis):
            normalized = markup.normalized_markup
        else:
            normalized = markup

        # Check if edge exceeds costs + threshold
        edge = abs(normalized) - costs

        return edge > self.min_edge and abs(normalized) > self.entry_threshold

    def generate_signal(
        self,
        observed_price: float,
        theoretical_price: float,
        eth_price: float = 3000.0,
        costs: float = 0.005,
        position_size: float = 1.0,
    ) -> Optional[TradeSignal]:
        """
        Generate trading signal based on mark-up.

        Args:
            observed_price: Observed Squeeth price
            theoretical_price: Theoretical price
            eth_price: Current ETH price
            costs: Total trading costs (as % of notional)
            position_size: Size of position

        Returns:
            TradeSignal or None if no trade
        """
        markup = self.compute_markup(observed_price, theoretical_price, eth_price)

        if not self.should_trade(markup, costs):
            return None

        edge = abs(markup.normalized_markup) - costs
        edge_pct = edge * 100

        # Determine direction
        if markup.normalized_markup > self.entry_threshold:
            # Overpriced → Short Squeeth
            action = "short"
            entry_price = observed_price
            target_price = theoretical_price * (1 + self.exit_threshold)
            stop_loss = observed_price * (1 + self.exit_threshold * 3)
            rationale = f"Squeeth overpriced by {markup.markup_pct:.2f}%"

        elif markup.normalized_markup < -self.entry_threshold:
            # Underpriced → Long Squeeth
            action = "long"
            entry_price = observed_price
            target_price = theoretical_price * (1 - self.exit_threshold)
            stop_loss = observed_price * (1 - self.exit_threshold * 3)
            rationale = f"Squeeth underpriced by {abs(markup.markup_pct):.2f}%"

        else:
            return None

        # Confidence based on signal strength
        confidence = min(markup.signal_strength / 2, 1.0)

        # Risk/reward
        risk = abs(entry_price - stop_loss)
        reward = abs(target_price - entry_price)
        risk_reward = reward / risk if risk > 0 else 0

        return TradeSignal(
            action=action,
            confidence=confidence,
            expected_edge=edge_pct,
            risk_reward=risk_reward,
            entry_price=entry_price,
            target_price=target_price,
            stop_loss=stop_loss,
            rationale=rationale,
        )

    def compute_historical_markups(
        self,
        observed_prices: pd.Series,
        theoretical_prices: pd.Series,
        eth_prices: pd.Series,
    ) -> pd.DataFrame:
        """
        Compute mark-up series for historical analysis.

        Args:
            observed_prices: Series of observed Squeeth prices
            theoretical_prices: Series of theoretical prices
            eth_prices: Series of ETH prices

        Returns:
            DataFrame with columns:
                - markup: Raw mark-up
                - markup_pct: Mark-up percentage
                - normalized: Normalized mark-up
                - implied_var: Implied variance from observed
                - variance_diff: Implied - theoretical variance
        """
        # Align series
        common_index = observed_prices.index.intersection(
            theoretical_prices.index
        ).intersection(eth_prices.index)

        observed = observed_prices.loc[common_index]
        theoretical = theoretical_prices.loc[common_index]
        eth = eth_prices.loc[common_index]

        markups = []
        for i in range(len(common_index)):
            markup = self.compute_markup(
                observed.iloc[i],
                theoretical.iloc[i],
                eth.iloc[i],
            )
            markups.append({
                "markup": markup.markup,
                "markup_pct": markup.markup_pct,
                "normalized": markup.normalized_markup,
                "implied_var": markup.implied_variance,
                "implied_vol": markup.implied_vol,
                "variance_diff": markup.variance_diff,
                "is_overpriced": markup.is_overpriced,
            })

        return pd.DataFrame(markups, index=common_index)

    def get_entry_threshold_scaled(
        self,
        volatility: float,
        baseline_vol: float = 0.5,
    ) -> float:
        """
        Scale entry threshold based on volatility regime.

        In high vol, wider thresholds may be appropriate.
        In low vol, tighter thresholds capture smaller opportunities.

        Args:
            volatility: Current volatility
            baseline_vol: Baseline volatility for scaling

        Returns:
            Scaled entry threshold
        """
        vol_ratio = volatility / baseline_vol
        return self.entry_threshold * np.sqrt(vol_ratio)

    def estimate_profit_potential(
        self,
        markup: MarkupAnalysis,
        holding_period_hours: float = 24,
        mean_reversion_speed: float = 0.1,
    ) -> Dict[str, float]:
        """
        Estimate potential profit from a mark-up trade.

        Assumes mean reversion: mark-up decays exponentially.

        Args:
            markup: Current mark-up analysis
            holding_period_hours: Expected holding period
            mean_reversion_speed: Speed of mean reversion (per hour)

        Returns:
            Dict with:
                - expected_markup_at_expiry: Expected mark-up after holding
                - expected_profit: Expected profit (notional-adjusted)
                - expected_return_pct: Expected return as %
                - probability_profitable: Rough prob of profit
        """
        # Mean reversion: markup_t = markup_0 * exp(-speed * t)
        decay = np.exp(-mean_reversion_speed * holding_period_hours)
        expected_markup_at_expiry = markup.markup * decay

        expected_profit = markup.markup - expected_markup_at_expiry
        expected_return_pct = (expected_profit / markup.theoretical_price * 100)

        # Rough probability: assume normal distribution
        # If markup is 2 std outs, prob of reversal is higher
        prob_profitable = min(0.5 + markup.signal_strength * 0.1, 0.9)

        return {
            "expected_markup_at_expiry": expected_markup_at_expiry,
            "expected_profit": expected_profit,
            "expected_return_pct": expected_return_pct,
            "probability_profitable": prob_profitable,
        }
