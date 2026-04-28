"""
Backtest Engine
===============

Event-driven backtesting engine for power perp arbitrage.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Callable, Any

import numpy as np
import pandas as pd

from squeeth_arb.backtest.events import (
    Event, EventType, MarketEvent, OrderEvent, FillEvent,
    SettlementEvent, SignalEvent, Side, EventQueue,
)
from squeeth_arb.backtest.costs import CostModel, StandardCostModel, TradeCost
from squeeth_arb.signals.base import SignalGenerator, Signal
from squeeth_arb.pricing.squeeth import SqueethPricer


@dataclass
class BacktestConfig:
    """Configuration for backtest."""
    start_date: datetime
    end_date: datetime
    initial_capital: float = 100000.0
    max_position: float = 10.0
    leverage_limit: float = 3.0

    # Cost model
    fee_rate: float = 0.0005
    gas_cost_usd: float = 5.0
    slippage_bps: float = 5.0

    # Signal config
    entry_threshold: float = 0.02
    exit_threshold: float = 0.005

    # Other
    compute_metrics: bool = True
    log_trades: bool = True


@dataclass
class BacktestState:
    """Current state of the backtest."""
    capital: float
    position: float  # Current position (+long, -short)
    entry_price: float  # Average entry price
    unrealized_pnl: float
    realized_pnl: float
    total_funding: float

    # Trade tracking
    trade_count: int = 0
    winning_trades: int = 0
    losing_trades: int = 0

    # High water mark
    peak_capital: float = 0.0
    max_drawdown: float = 0.0

    def update_peak_and_dd(self) -> None:
        """Update peak capital and max drawdown."""
        total_capital = self.capital + self.unrealized_pnl
        if total_capital > self.peak_capital:
            self.peak_capital = total_capital

        if self.peak_capital > 0:
            dd = (self.peak_capital - total_capital) / self.peak_capital
            self.max_drawdown = max(self.max_drawdown, dd)


class BacktestEngine:
    """
    Event-driven backtest engine for power perp arbitrage.

    Usage:
        config = BacktestConfig(
            start_date=datetime(2024, 1, 1),
            end_date=datetime(2024, 12, 31),
            initial_capital=100000,
        )

        engine = BacktestEngine(config)
        results = engine.run(data, signal_generator)
    """

    def __init__(
        self,
        config: BacktestConfig,
        cost_model: Optional[CostModel] = None,
    ):
        """
        Initialize backtest engine.

        Args:
            config: Backtest configuration
            cost_model: Cost model (defaults to StandardCostModel)
        """
        self.config = config
        self.cost_model = cost_model or StandardCostModel(
            taker_fee=config.fee_rate,
            gas_cost_usd=config.gas_cost_usd,
            slippage_bps=config.slippage_bps,
        )

        # Initialize state
        self.state = BacktestState(
            capital=config.initial_capital,
            position=0.0,
            entry_price=0.0,
            unrealized_pnl=0.0,
            realized_pnl=0.0,
            total_funding=0.0,
            peak_capital=config.initial_capital,
        )

        # Event queue
        self.queue = EventQueue()

        # History
        self.trade_history: List[Dict] = []
        self.equity_curve: List[Dict] = []
        self.signal_history: List[Signal] = []

        # Pricer
        self.pricer = SqueethPricer()

    def run(
        self,
        data: pd.DataFrame,
        signal_generator: SignalGenerator,
        progress_callback: Optional[Callable] = None,
    ) -> Dict[str, Any]:
        """
        Run backtest on historical data.

        Args:
            data: DataFrame with columns:
                - eth_price: ETH spot price
                - squeeth_price: Observed Squeeth price
                - theoretical_price: Theoretical price forecast
                - variance: Variance forecast (optional)
            signal_generator: Signal generator instance
            progress_callback: Optional callback for progress updates

        Returns:
            Dict with backtest results:
                - equity_curve: Series of portfolio values
                - trades: List of trades
                - metrics: Performance metrics
                - final_capital: Ending capital
        """
        # Reset state
        self._reset_state()

        required_cols = ["eth_price", "squeeth_price", "theoretical_price"]
        missing = [c for c in required_cols if c not in data.columns]
        if missing:
            raise ValueError(f"Missing required columns: {missing}")

        # Process each bar
        for i, (timestamp, row) in enumerate(data.iterrows()):
            # Create market event
            market_event = MarketEvent(
                timestamp=timestamp,
                type=EventType.MARKET,
                eth_price=row["eth_price"],
                squeeth_price=row["squeeth_price"],
                theoretical_price=row["theoretical_price"],
                variance=row.get("variance", row.get("volatility", 0.5) ** 2),
                volatility=row.get("volatility", np.sqrt(row.get("variance", 0.25))),
            )

            # Prepare historical data for signal generator
            historical_prices = data["squeeth_price"].iloc[:i+1]
            historical_forecasts = data["theoretical_price"].iloc[:i+1]

            # Process market event
            self._on_market_event(
                market_event,
                row,
                signal_generator,
                historical_prices,
                historical_forecasts,
            )

            # Update equity curve
            self._update_equity_curve(timestamp, row)

            # Progress callback
            if progress_callback and i % 100 == 0:
                progress_callback(i, len(data))

        # Close any remaining position
        if abs(self.state.position) > 0:
            self._close_position(
                timestamp=data.index[-1],
                price=data["squeeth_price"].iloc[-1],
                reason="End of backtest",
            )

        # Compute final metrics
        results = self._generate_results()

        return results

    def _reset_state(self) -> None:
        """Reset backtest state."""
        self.state = BacktestState(
            capital=self.config.initial_capital,
            position=0.0,
            entry_price=0.0,
            unrealized_pnl=0.0,
            realized_pnl=0.0,
            total_funding=0.0,
            peak_capital=self.config.initial_capital,
        )
        self.trade_history = []
        self.equity_curve = []
        self.signal_history = []

    def _on_market_event(
        self,
        event: MarketEvent,
        row: pd.Series,
        signal_generator: SignalGenerator,
        historical_prices: pd.Series = None,
        historical_forecasts: pd.Series = None,
    ) -> None:
        """Handle market event."""

        # Update unrealized PnL
        self._update_unrealized_pnl(event.squeeth_price)

        # Generate signal with historical data
        if historical_prices is None:
            historical_prices = pd.Series([event.squeeth_price], index=[event.timestamp])
        if historical_forecasts is None:
            historical_forecasts = pd.Series([event.theoretical_price], index=[event.timestamp])

        signal = signal_generator.generate(
            prices=historical_prices,
            forecasts=historical_forecasts,
            current_position=self.state.position,
            eth_price=event.eth_price,
            variance=event.variance,
        )

        if signal:
            self.signal_history.append(signal)
            self._handle_signal(signal, event, row)

    def _handle_signal(
        self,
        signal: Signal,
        market_event: MarketEvent,
        row: pd.Series,
    ) -> None:
        """Handle trading signal."""

        if signal.signal_type.value == "LONG":
            if self.state.position < 0:
                # Close short first
                self._close_position(
                    timestamp=signal.timestamp,
                    price=market_event.squeeth_price,
                    reason="Signal: Close short before long",
                )
            self._open_position(
                timestamp=signal.timestamp,
                price=market_event.squeeth_price,
                quantity=signal.position_size,
                side=Side.BUY,
                reason=signal.reason,
            )

        elif signal.signal_type.value == "SHORT":
            if self.state.position > 0:
                # Close long first
                self._close_position(
                    timestamp=signal.timestamp,
                    price=market_event.squeeth_price,
                    reason="Signal: Close long before short",
                )
            self._open_position(
                timestamp=signal.timestamp,
                price=market_event.squeeth_price,
                quantity=signal.position_size,
                side=Side.SELL,
                reason=signal.reason,
            )

        elif signal.signal_type.value in ["CLOSE_LONG", "CLOSE_SHORT"]:
            self._close_position(
                timestamp=signal.timestamp,
                price=market_event.squeeth_price,
                reason=signal.reason,
            )

    def _open_position(
        self,
        timestamp: datetime,
        price: float,
        quantity: float,
        side: Side,
        reason: str = "",
    ) -> None:
        """Open or add to position."""

        # Check limits
        if abs(self.state.position + quantity) > self.config.max_position:
            return  # Would exceed max position

        # Calculate cost
        cost = self.cost_model.calculate_cost(
            quantity=quantity,
            price=price,
            is_taker=True,
        )

        total_cost = quantity * price + cost.total

        if side == Side.BUY:
            # Check we have enough capital
            if total_cost > self.state.capital:
                # Size down to available capital
                available = self.state.capital - cost.total
                quantity = max(0, available / price)
                total_cost = quantity * price + cost.total

            self.state.capital -= total_cost
            self.state.position += quantity

        else:  # SELL (short)
            # For short, we post margin
            margin_required = abs(quantity) * price * 0.5  # 50% margin
            if margin_required > self.state.capital:
                return

            self.state.position -= quantity
            self.state.capital -= cost.total  # Only pay costs on short open

        # Update entry price (average)
        if self.state.position != 0:
            total_size = abs(self.state.position)
            old_size = total_size - quantity
            self.state.entry_price = (
                (self.state.entry_price * old_size + price * quantity) / total_size
            )

        # Log trade
        self.trade_history.append({
            "timestamp": timestamp,
            "action": "BUY" if side == Side.BUY else "SELL",
            "quantity": quantity,
            "price": price,
            "cost": cost.total,
            "reason": reason,
            "position_after": self.state.position,
        })

        self.state.trade_count += 1

    def _close_position(
        self,
        timestamp: datetime,
        price: float,
        reason: str = "",
    ) -> None:
        """Close current position."""

        if abs(self.state.position) < 1e-6:
            return  # No position

        quantity = abs(self.state.position)
        side = Side.SELL if self.state.position > 0 else Side.BUY

        # Calculate cost
        cost = self.cost_model.calculate_cost(
            quantity=quantity,
            price=price,
            is_taker=True,
        )

        # Calculate PnL
        if self.state.position > 0:
            # Long PnL
            pnl = quantity * (price - self.state.entry_price) - cost.total
        else:
            # Short PnL
            pnl = quantity * (self.state.entry_price - price) - cost.total

        # Update state
        self.state.capital += quantity * price + pnl
        self.state.realized_pnl += pnl

        # Track wins/losses
        if pnl > 0:
            self.state.winning_trades += 1
        else:
            self.state.losing_trades += 1

        # Log trade
        self.trade_history.append({
            "timestamp": timestamp,
            "action": "CLOSE",
            "quantity": quantity,
            "entry_price": self.state.entry_price,
            "exit_price": price,
            "pnl": pnl,
            "cost": cost.total,
            "reason": reason,
        })

        # Reset position
        self.state.position = 0.0
        self.state.entry_price = 0.0
        self.state.unrealized_pnl = 0.0

        # Update peak and DD
        self.state.update_peak_and_dd()

    def _update_unrealized_pnl(self, current_price: float) -> None:
        """Update unrealized PnL based on current price."""

        if abs(self.state.position) < 1e-6:
            self.state.unrealized_pnl = 0.0
            return

        if self.state.position > 0:
            self.state.unrealized_pnl = (
                self.state.position * (current_price - self.state.entry_price)
            )
        else:
            self.state.unrealized_pnl = (
                abs(self.state.position) * (self.state.entry_price - current_price)
            )

    def _update_equity_curve(self, timestamp: datetime, row: pd.Series) -> None:
        """Update equity curve."""

        total_equity = self.state.capital + self.state.unrealized_pnl

        self.equity_curve.append({
            "timestamp": timestamp,
            "capital": self.state.capital,
            "unrealized_pnl": self.state.unrealized_pnl,
            "realized_pnl": self.state.realized_pnl,
            "total_equity": total_equity,
            "position": self.state.position,
            "eth_price": row["eth_price"],
            "squeeth_price": row["squeeth_price"],
        })

        # Update peak and DD
        self.state.update_peak_and_dd()

    def _generate_results(self) -> Dict[str, Any]:
        """Generate backtest results."""

        equity_df = pd.DataFrame(self.equity_curve)
        if not equity_df.empty:
            equity_df = equity_df.set_index("timestamp")

        trades_df = pd.DataFrame(self.trade_history)
        if not trades_df.empty:
            trades_df = trades_df.set_index("timestamp")

        # Calculate metrics
        metrics = self._calculate_metrics(equity_df, trades_df)

        return {
            "equity_curve": equity_df,
            "trades": trades_df,
            "metrics": metrics,
            "final_capital": self.state.capital + self.state.unrealized_pnl,
            "total_return": (
                (self.state.capital + self.state.unrealized_pnl) /
                self.config.initial_capital - 1
            ),
        }

    def _calculate_metrics(
        self,
        equity_df: pd.DataFrame,
        trades_df: pd.DataFrame,
    ) -> Dict[str, float]:
        """Calculate performance metrics."""

        if equity_df.empty:
            return {}

        equity = equity_df["total_equity"]
        returns = equity.pct_change().dropna()

        metrics = {}

        # Return metrics
        metrics["total_return"] = (
            equity.iloc[-1] / self.config.initial_capital - 1
        )
        metrics["annualized_return"] = (
            (equity.iloc[-1] / self.config.initial_capital) **
            (365 / len(equity)) - 1
        )

        # Risk metrics
        metrics["volatility"] = returns.std() * np.sqrt(24 * 365)
        metrics["max_drawdown"] = self.state.max_drawdown

        # Sharpe ratio (assuming 0% risk-free)
        if metrics["volatility"] > 0:
            metrics["sharpe_ratio"] = (
                metrics["annualized_return"] / metrics["volatility"]
            )
        else:
            metrics["sharpe_ratio"] = 0.0

        # Sortino
        downside_returns = returns[returns < 0]
        if len(downside_returns) > 0:
            downside_dev = downside_returns.std() * np.sqrt(24 * 365)
            metrics["sortino_ratio"] = (
                metrics["annualized_return"] / downside_dev
                if downside_dev > 0 else 0.0
            )
        else:
            metrics["sortino_ratio"] = float("inf")

        # Trade metrics
        metrics["total_trades"] = self.state.trade_count
        metrics["winning_trades"] = self.state.winning_trades
        metrics["losing_trades"] = self.state.losing_trades
        if self.state.trade_count > 0:
            metrics["win_rate"] = (
                self.state.winning_trades / self.state.trade_count
            )
        else:
            metrics["win_rate"] = 0.0

        # Average trade metrics
        if not trades_df.empty and "pnl" in trades_df.columns:
            pnls = trades_df["pnl"].dropna()
            if len(pnls) > 0:
                metrics["avg_trade_pnl"] = pnls.mean()
                metrics["median_trade_pnl"] = pnls.median()
                metrics["best_trade"] = pnls.max()
                metrics["worst_trade"] = pnls.min()

        # Calmar ratio
        if metrics["max_drawdown"] > 0:
            metrics["calmar_ratio"] = (
                metrics["annualized_return"] / metrics["max_drawdown"]
            )
        else:
            metrics["calmar_ratio"] = float("inf")

        return metrics


def run_simple_backtest(
    data: pd.DataFrame,
    entry_threshold: float = 0.02,
    exit_threshold: float = 0.005,
    initial_capital: float = 100000.0,
) -> Dict[str, Any]:
    """
    Convenience function for simple backtest.

    Args:
        data: DataFrame with eth_price, squeeth_price, theoretical_price
        entry_threshold: Entry threshold for signals
        exit_threshold: Exit threshold
        initial_capital: Starting capital

    Returns:
        Backtest results
    """
    from squeeth_arb.signals.arb_signal import ArbSignalGenerator

    config = BacktestConfig(
        start_date=data.index.min(),
        end_date=data.index.max(),
        initial_capital=initial_capital,
        entry_threshold=entry_threshold,
        exit_threshold=exit_threshold,
    )

    signal_gen = ArbSignalGenerator(
        entry_threshold=entry_threshold,
        exit_threshold=exit_threshold,
    )

    engine = BacktestEngine(config)
    return engine.run(data, signal_gen)
