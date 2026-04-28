"""
Risk Limits
===========

Implements exposure limits, daily loss tracking, and drawdown monitoring.
"""

from dataclasses import dataclass, field
from datetime import datetime, date, timedelta
from typing import List, Optional, Dict
import numpy as np


@dataclass
class ExposureLimits:
    """Position and exposure limits."""
    max_total_exposure: float = 50000.0     # $50K max
    max_per_side_exposure: float = 25000.0  # $25K per side
    max_concentration: float = 0.3          # 30% max in one position

    def check_exposure(
        self,
        current_long: float,
        current_short: float,
        proposed_long: float = 0.0,
        proposed_short: float = 0.0,
    ) -> tuple:
        """
        Check if exposure limits would be breached.

        Returns:
            (allowed, reason)
        """
        new_long = current_long + proposed_long
        new_short = current_short + proposed_short
        total = new_long + new_short

        if total > self.max_total_exposure:
            return False, f"Total exposure ${total:,.0f} exceeds ${self.max_total_exposure:,.0f}"

        if new_long > self.max_per_side_exposure:
            return False, f"Long exposure ${new_long:,.0f} exceeds ${self.max_per_side_exposure:,.0f}"

        if new_short > self.max_per_side_exposure:
            return False, f"Short exposure ${new_short:,.0f} exceeds ${self.max_per_side_exposure:,.0f}"

        if total > 0:
            long_pct = new_long / total
            if long_pct > self.max_concentration:
                return False, f"Long concentration {long_pct:.1%} exceeds {self.max_concentration:.1%}"

            short_pct = new_short / total
            if short_pct > self.max_concentration:
                return False, f"Short concentration {short_pct:.1%} exceeds {self.max_concentration:.1%}"

        return True, ""


@dataclass
class DailyPnLRecord:
    """Record of daily PnL."""
    date: date
    realized_pnl: float
    unrealized_pnl: float
    total_pnl: float
    trade_count: int
    max_drawdown: float


class DailyLossTracker:
    """
    Tracks daily PnL and enforces daily loss limits.

    Features:
    - Daily PnL tracking
    - Loss limit enforcement
    - Daily statistics
    - High water mark tracking
    """

    def __init__(
        self,
        initial_capital: float = 100000.0,
        daily_loss_limit_pct: float = 0.08,  # 8%
    ):
        """
        Initialize daily loss tracker.

        Args:
            initial_capital: Starting capital
            daily_loss_limit_pct: Daily loss limit as percentage
        """
        self.initial_capital = initial_capital
        self.daily_loss_limit = initial_capital * daily_loss_limit_pct

        self._current_date = date.today()
        self._daily_pnl = 0.0
        self._daily_trades = 0
        self._peak_equity = initial_capital
        self._high_water_mark = initial_capital

        self._history: List[DailyPnLRecord] = []

    def record_trade(
        self,
        pnl: float,
        timestamp: Optional[datetime] = None,
    ) -> tuple:
        """
        Record a trade's PnL.

        Args:
            pnl: Realized PnL from trade
            timestamp: Trade timestamp (defaults to now)

        Returns:
            (allowed, reason) - whether trade is allowed
        """
        ts = timestamp or datetime.now()
        trade_date = ts.date()

        # Check if new day
        if trade_date != self._current_date:
            self._roll_to_new_day(trade_date)

        # Check if would exceed daily loss limit
        potential_pnl = self._daily_pnl + pnl
        remaining_loss_limit = self.daily_loss_limit + self._daily_pnl

        if pnl < 0 and potential_pnl < -self.daily_loss_limit:
            return False, f"Would exceed daily loss limit: ${potential_pnl:,.2f}"

        # Record the trade
        self._daily_pnl = potential_pnl
        self._daily_trades += 1

        # Update high water mark
        current_equity = self.initial_capital + self._daily_pnl
        if current_equity > self._high_water_mark:
            self._high_water_mark = current_equity

        return True, ""

    def get_daily_status(self) -> dict:
        """Get current daily status."""
        current_equity = self.initial_capital + self._daily_pnl
        daily_return = self._daily_pnl / self.initial_capital

        return {
            "date": self._current_date.isoformat(),
            "daily_pnl": self._daily_pnl,
            "daily_return": daily_return,
            "daily_return_pct": daily_return * 100,
            "trade_count": self._daily_trades,
            "current_equity": current_equity,
            "daily_loss_limit": self.daily_loss_limit,
            "remaining_loss_limit": self.daily_loss_limit + self._daily_pnl,
            "high_water_mark": self._high_water_mark,
        }

    def _roll_to_new_day(self, new_date: date) -> None:
        """Roll over to new day."""
        # Record yesterday
        if self._daily_trades > 0 or self._daily_pnl != 0:
            record = DailyPnLRecord(
                date=self._current_date,
                realized_pnl=self._daily_pnl,
                unrealized_pnl=0.0,
                total_pnl=self._daily_pnl,
                trade_count=self._daily_trades,
                max_drawdown=0.0,  # Would need intraday tracking
            )
            self._history.append(record)

        # Reset for new day
        self._current_date = new_date
        self._daily_pnl = 0.0
        self._daily_trades = 0

    def get_daily_history(self, days: int = 30) -> List[DailyPnLRecord]:
        """Get recent daily history."""
        return self._history[-days:]

    def get_statistics(self, days: int = 30) -> dict:
        """Get statistics over recent period."""
        history = self.get_daily_history(days)

        if not history:
            return {
                "avg_daily_pnl": 0.0,
                "win_rate": 0.0,
                "best_day": 0.0,
                "worst_day": 0.0,
                "total_trades": 0,
            }

        daily_pnls = [r.total_pnl for r in history]
        winning_days = [r for r in history if r.total_pnl > 0]
        total_trades = sum(r.trade_count for r in history)

        return {
            "avg_daily_pnl": np.mean(daily_pnls),
            "std_daily_pnl": np.std(daily_pnls),
            "win_rate": len(winning_days) / len(history) if history else 0.0,
            "best_day": max(daily_pnls),
            "worst_day": min(daily_pnls),
            "total_trades": total_trades,
            "sharpe": np.mean(daily_pnls) / np.std(daily_pnls) if len(daily_pnls) > 1 else 0.0,
        }


@dataclass
class DrawdownEvent:
    """Record of a drawdown event."""
    start_time: datetime
    end_time: Optional[datetime]
    peak_equity: float
    trough_equity: float
    max_drawdown: float
    recovered: bool = False


class DrawdownMonitor:
    """
    Monitors and tracks drawdown events.

    Features:
    - Real-time drawdown calculation
    - Drawdown event tracking
    - Recovery detection
    - Maximum drawdown tracking
    """

    def __init__(
        self,
        initial_capital: float = 100000.0,
        max_drawdown_limit: float = 0.20,  # 20%
    ):
        """
        Initialize drawdown monitor.

        Args:
            initial_capital: Starting capital
            max_drawdown_limit: Maximum allowed drawdown (0-1)
        """
        self.initial_capital = initial_capital
        self.max_drawdown_limit = max_drawdown_limit

        self._peak_equity = initial_capital
        self._current_equity = initial_capital
        self._current_drawdown = 0.0
        self._max_drawdown = 0.0

        self._active_drawdown: Optional[DrawdownEvent] = None
        self._drawdown_history: List[DrawdownEvent] = []

    def update_equity(
        self,
        equity: float,
        timestamp: Optional[datetime] = None,
    ) -> tuple:
        """
        Update equity and check drawdown.

        Args:
            equity: Current equity value
            timestamp: Current timestamp

        Returns:
            (is_valid, reason, current_drawdown)
        """
        ts = timestamp or datetime.now()
        self._current_equity = equity

        # Update peak
        if equity > self._peak_equity:
            # Recovered from drawdown
            if self._active_drawdown:
                self._active_drawdown.end_time = ts
                self._active_drawdown.recovered = True
                self._drawdown_history.append(self._active_drawdown)
                self._active_drawdown = None

            self._peak_equity = equity
            self._current_drawdown = 0.0
        else:
            # Calculate drawdown
            self._current_drawdown = (self._peak_equity - equity) / self._peak_equity

            # Update max drawdown
            if self._current_drawdown > self._max_drawdown:
                self._max_drawdown = self._current_drawdown

            # Start or update drawdown event
            if self._current_drawdown > 0.01:  # 1% threshold
                if self._active_drawdown is None:
                    self._active_drawdown = DrawdownEvent(
                        start_time=ts,
                        end_time=None,
                        peak_equity=self._peak_equity,
                        trough_equity=equity,
                        max_drawdown=self._current_drawdown,
                    )
                else:
                    self._active_drawdown.trough_equity = equity
                    self._active_drawdown.max_drawdown = self._current_drawdown

        # Check limit
        if self._current_drawdown > self.max_drawdown_limit:
            return (
                False,
                f"Drawdown {self._current_drawdown:.1%} exceeds limit {self.max_drawdown_limit:.1%}",
                self._current_drawdown,
            )

        return True, "", self._current_drawdown

    def get_status(self) -> dict:
        """Get current drawdown status."""
        return {
            "current_equity": self._current_equity,
            "peak_equity": self._peak_equity,
            "current_drawdown": self._current_drawdown,
            "current_drawdown_pct": self._current_drawdown * 100,
            "max_drawdown": self._max_drawdown,
            "max_drawdown_pct": self._max_drawdown * 100,
            "in_drawdown": self._active_drawdown is not None,
            "drawdown_duration_hours": self._get_drawdown_duration(),
        }

    def _get_drawdown_duration(self) -> float:
        """Get duration of current drawdown in hours."""
        if self._active_drawdown is None:
            return 0.0

        end_time = self._active_drawdown.end_time or datetime.now()
        delta = end_time - self._active_drawdown.start_time
        return delta.total_seconds() / 3600

    def get_drawdown_history(self) -> List[DrawdownEvent]:
        """Get history of drawdown events."""
        return self._drawdown_history.copy()

    def reset_peak(self) -> None:
        """Reset peak to current equity (after withdrawal/deposit)."""
        self._peak_equity = self._current_equity
        self._current_drawdown = 0.0
