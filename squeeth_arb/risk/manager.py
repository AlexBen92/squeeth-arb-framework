"""
Risk Manager
============

Central risk management for all trading activity.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from enum import Enum
import numpy as np
import pandas as pd


class RiskCheckResult(Enum):
    """Result of a risk check."""
    APPROVED = "approved"
    POSITION_LIMIT = "position_limit"
    EXPOSURE_LIMIT = "exposure_limit"
    LEVERAGE_LIMIT = "leverage_limit"
    DRAWDOWN_LIMIT = "drawdown_limit"
    DAILY_LOSS_LIMIT = "daily_loss_limit"
    GREEKS_LIMIT = "greeks_limit"
    VOLATILITY_REGIME = "volatility_regime"
    INSUFFICIENT_LIQUIDITY = "insufficient_liquidity"
    ORACLE_STALE = "oracle_stale"
    PAUSED = "paused"


@dataclass
class RiskLimits:
    """Risk limit parameters."""
    # Position limits
    max_position_size: float = 50.0
    max_open_exposure: float = 0.5       # 50% of capital
    max_leverage: float = 3.0

    # Drawdown limits
    max_drawdown: float = 0.20           # 20%
    daily_loss_limit: float = 0.08       # 8%

    # Greeks limits
    max_gamma: float = 200.0
    max_vega: float = 100.0
    max_delta: float = 100.0

    # Volatility limits
    max_volatility: float = 2.0          # 200% vol
    stress_volatility: float = 1.5       # 150% vol

    # Liquidity
    min_liquidity: float = 250000        # $250K
    max_liquidity_ratio: float = 0.03    # Max 3% of liquidity


@dataclass
class PositionRisk:
    """Risk metrics for a position."""
    notional: float
    delta: float
    gamma: float
    vega: float
    theta: float = 0.0
    leverage: float = 1.0


@dataclass
class RiskState:
    """Current risk state."""
    current_exposure: float
    current_delta: float
    current_gamma: float
    current_vega: float
    daily_pnl: float
    peak_equity: float
    current_drawdown: float
    is_paused: bool
    in_circuit_breaker: bool
    volatility_regime: int = 1  # 0=low, 1=normal, 2=elevated, 3=extreme


@dataclass
class TradeRiskCheck:
    """Result of trading risk check."""
    approved: bool
    result: RiskCheckResult
    reason: str = ""
    adjusted_size: float = 0.0


class RiskManager:
    """
    Comprehensive risk management system.

    Features:
    - Position and exposure limits
    - Greeks-based risk controls
    - Drawdown monitoring
    - Daily loss limits
    - Volatility regime filtering
    - Circuit breaker functionality
    """

    def __init__(
        self,
        initial_capital: float = 100000.0,
        limits: Optional[RiskLimits] = None,
    ):
        """
        Initialize risk manager.

        Args:
            initial_capital: Starting capital
            limits: Risk limit parameters
        """
        self.initial_capital = initial_capital
        self.limits = limits or RiskLimits()

        # Current state
        self.state = RiskState(
            current_exposure=0.0,
            current_delta=0.0,
            current_gamma=0.0,
            current_vega=0.0,
            daily_pnl=0.0,
            peak_equity=initial_capital,
            current_drawdown=0.0,
            is_paused=False,
            in_circuit_breaker=False,
        )

        # Daily tracking
        self._day_start = datetime.now().date()
        self._daily_trades: List[Dict] = []

        # Circuit breaker
        self._circuit_breaker_until: Optional[datetime] = None
        self._circuit_breaker_count = 0

        # History
        self._exposure_history: List[Tuple[datetime, float]] = []
        self._regime_history: List[Tuple[datetime, int]] = []

    def check_trade(
        self,
        position_risk: PositionRisk,
        current_price: float,
        volatility: float,
        liquidity: float,
        force_regime: Optional[int] = None,
    ) -> TradeRiskCheck:
        """
        Check if a trade is allowed under risk limits.

        Args:
            position_risk: Risk metrics of proposed trade
            current_price: Current ETH price
            volatility: Current volatility
            liquidity: Available liquidity
            force_regime: Override volatility regime

        Returns:
            Trade risk check result
        """
        # Check if paused
        if self.state.is_paused:
            return TradeRiskCheck(
                approved=False,
                result=RiskCheckResult.PAUSED,
                reason="System is paused",
            )

        # Check circuit breaker
        if self.state.in_circuit_breaker:
            if self._circuit_breaker_until and datetime.now() < self._circuit_breaker_until:
                return TradeRiskCheck(
                    approved=False,
                    result=RiskCheckResult.VOLATILITY_REGIME,
                    reason="Circuit breaker is active",
                )
            else:
                # Reset circuit breaker
                self.state.in_circuit_breaker = False

        # Classify volatility regime
        regime = force_regime or self._classify_regime(volatility)

        # Check volatility limits
        if volatility > self.limits.stress_volatility:
            # In stress conditions, reduce limits
            position_limit = self.limits.max_position_size * 0.5
        elif regime >= 2:  # Elevated or extreme
            position_limit = self.limits.max_position_size * 0.75
        else:
            position_limit = self.limits.max_position_size

        # Check position size
        if position_risk.notional > position_limit:
            return TradeRiskCheck(
                approved=False,
                result=RiskCheckResult.POSITION_LIMIT,
                reason=f"Position size {position_risk.notional} exceeds limit {position_limit}",
                adjusted_size=position_limit,
            )

        # Check exposure
        new_exposure = self.state.current_exposure + position_risk.notional
        max_exposure = self.initial_capital * self.limits.max_open_exposure

        if new_exposure > max_exposure:
            # Try to adjust size
            available = max_exposure - self.state.current_exposure
            if available > 0:
                return TradeRiskCheck(
                    approved=False,
                    result=RiskCheckResult.EXPOSURE_LIMIT,
                    reason=f"Would exceed max exposure",
                    adjusted_size=available,
                )
            return TradeRiskCheck(
                approved=False,
                result=RiskCheckResult.EXPOSURE_LIMIT,
                reason="At maximum exposure",
            )

        # Check leverage
        if position_risk.leverage > self.limits.max_leverage:
            return TradeRiskCheck(
                approved=False,
                result=RiskCheckResult.LEVERAGE_LIMIT,
                reason=f"Leverage {position_risk.leverage} exceeds limit {self.limits.max_leverage}",
            )

        # Check Greeks
        new_gamma = self.state.current_gamma + position_risk.gamma
        new_vega = self.state.current_vega + position_risk.vega
        new_delta = self.state.current_delta + position_risk.delta

        if abs(new_gamma) > self.limits.max_gamma:
            return TradeRiskCheck(
                approved=False,
                result=RiskCheckResult.GREEKS_LIMIT,
                reason=f"Gamma {new_gamma} would exceed limit {self.limits.max_gamma}",
            )

        if abs(new_vega) > self.limits.max_vega:
            return TradeRiskCheck(
                approved=False,
                result=RiskCheckResult.GREEKS_LIMIT,
                reason=f"Vega {new_vega} would exceed limit {self.limits.max_vega}",
            )

        if abs(new_delta) > self.limits.max_delta:
            return TradeRiskCheck(
                approved=False,
                result=RiskCheckResult.GREEKS_LIMIT,
                reason=f"Delta {new_delta} would exceed limit {self.limits.max_delta}",
            )

        # Check liquidity
        if liquidity < self.limits.min_liquidity:
            return TradeRiskCheck(
                approved=False,
                result=RiskCheckResult.INSUFFICIENT_LIQUIDITY,
                reason=f"Insufficient liquidity: ${liquidity:,.0f}",
            )

        max_liquidity_use = liquidity * self.limits.max_liquidity_ratio
        if position_risk.notional > max_liquidity_use:
            return TradeRiskCheck(
                approved=False,
                result=RiskCheckResult.INSUFFICIENT_LIQUIDITY,
                reason=f"Position too large for liquidity",
            )

        # Check drawdown
        if self.state.current_drawdown > self.limits.max_drawdown:
            return TradeRiskCheck(
                approved=False,
                result=RiskCheckResult.DRAWDOWN_LIMIT,
                reason=f"Current drawdown {self.state.current_drawdown:.1%} exceeds limit",
            )

        # Check daily loss
        if self.state.daily_pnl < -self.limits.daily_loss_limit * self.initial_capital:
            return TradeRiskCheck(
                approved=False,
                result=RiskCheckResult.DAILY_LOSS_LIMIT,
                reason=f"Daily loss limit reached",
            )

        # All checks passed
        return TradeRiskCheck(
            approved=True,
            result=RiskCheckResult.APPROVED,
        )

    def update_position(
        self,
        old_risk: Optional[PositionRisk],
        new_risk: Optional[PositionRisk],
        realized_pnl: float = 0.0,
    ) -> None:
        """
        Update risk state after position change.

        Args:
            old_risk: Previous position risk (None for new position)
            new_risk: New position risk (None for closed position)
            realized_pnl: Realized PnL from trade
        """
        # Update Greeks
        if old_risk:
            self.state.current_delta -= old_risk.delta
            self.state.current_gamma -= old_risk.gamma
            self.state.current_vega -= old_risk.vega
            self.state.current_exposure -= old_risk.notional

        if new_risk:
            self.state.current_delta += new_risk.delta
            self.state.current_gamma += new_risk.gamma
            self.state.current_vega += new_risk.vega
            self.state.current_exposure += new_risk.notional

        # Update PnL
        self._update_pnl(realized_pnl)

        # Record exposure
        self._exposure_history.append((datetime.now(), self.state.current_exposure))

    def trigger_circuit_breaker(
        self,
        duration_minutes: int = 30,
        reason: str = "",
    ) -> None:
        """
        Trigger circuit breaker.

        Args:
            duration_minutes: Duration of circuit breaker
            reason: Reason for triggering
        """
        self.state.in_circuit_breaker = True
        self._circuit_breaker_until = datetime.now() + timedelta(minutes=duration_minutes)
        self._circuit_breaker_count += 1

        # Close positions (in real implementation, would do this)
        self.state.current_exposure = 0.0
        self.state.current_delta = 0.0
        self.state.current_gamma = 0.0
        self.state.current_vega = 0.0

    def reset_circuit_breaker(self) -> None:
        """Reset circuit breaker."""
        self.state.in_circuit_breaker = False
        self._circuit_breaker_until = None

    def pause(self, reason: str = "") -> None:
        """Pause trading."""
        self.state.is_paused = True

    def resume(self) -> None:
        """Resume trading."""
        self.state.is_paused = False

    def get_risk_report(self) -> Dict:
        """Get comprehensive risk report."""
        return {
            "state": {
                "current_exposure": self.state.current_exposure,
                "exposure_pct": self.state.current_exposure / self.initial_capital,
                "current_delta": self.state.current_delta,
                "current_gamma": self.state.current_gamma,
                "current_vega": self.state.current_vega,
                "daily_pnl": self.state.daily_pnl,
                "daily_pnl_pct": self.state.daily_pnl / self.initial_capital,
                "peak_equity": self.state.peak_equity,
                "current_drawdown": self.state.current_drawdown,
                "is_paused": self.state.is_paused,
                "in_circuit_breaker": self.state.in_circuit_breaker,
                "volatility_regime": self.state.volatility_regime,
            },
            "limits": {
                "max_position_size": self.limits.max_position_size,
                "max_exposure": self.initial_capital * self.limits.max_open_exposure,
                "max_leverage": self.limits.max_leverage,
                "max_drawdown": self.limits.max_drawdown,
                "daily_loss_limit": self.limits.daily_loss_limit * self.initial_capital,
                "max_gamma": self.limits.max_gamma,
                "max_vega": self.limits.max_vega,
                "max_delta": self.limits.max_delta,
            },
            "utilization": {
                "exposure_utilization": self.state.current_exposure / (self.initial_capital * self.limits.max_open_exposure),
                "gamma_utilization": abs(self.state.current_gamma) / self.limits.max_gamma,
                "vega_utilization": abs(self.state.current_vega) / self.limits.max_vega,
            },
            "stats": {
                "circuit_breaker_count": self._circuit_breaker_count,
                "daily_trade_count": len(self._daily_trades),
            },
        }

    def _classify_regime(self, volatility: float) -> int:
        """Classify volatility regime."""
        if volatility < 0.3:
            return 0  # LOW
        elif volatility < 0.6:
            return 1  # NORMAL
        elif volatility < 1.0:
            return 2  # ELEVATED
        else:
            return 3  # EXTREME

    def _update_pnl(self, realized_pnl: float) -> None:
        """Update daily PnL and related metrics."""
        # Check if new day
        current_date = datetime.now().date()
        if current_date != self._day_start:
            self._day_start = current_date
            self.state.daily_pnl = 0.0
            self._daily_trades = []

        # Update daily PnL
        self.state.daily_pnl += realized_pnl
        self._daily_trades.append({
            "timestamp": datetime.now(),
            "pnl": realized_pnl,
        })

        # Update peak equity and drawdown
        current_equity = self.initial_capital + self.state.daily_pnl
        if current_equity > self.state.peak_equity:
            self.state.peak_equity = current_equity

        self.state.current_drawdown = (self.state.peak_equity - current_equity) / self.state.peak_equity

        # Trigger circuit breaker on large loss
        if self.state.current_drawdown > self.limits.max_drawdown:
            self.trigger_circuit_breaker(
                duration_minutes=60,
                reason=f"Drawdown limit exceeded: {self.state.current_drawdown:.1%}",
            )

        if self.state.daily_pnl < -self.limits.daily_loss_limit * self.initial_capital:
            self.trigger_circuit_breaker(
                duration_minutes=120,
                reason=f"Daily loss limit exceeded",
            )
