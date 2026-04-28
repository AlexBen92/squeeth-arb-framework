"""
Backtest Engine
===============

Event-driven backtesting for power perp arbitrage strategies.
"""

from squeeth_arb.backtest.engine import BacktestEngine, BacktestConfig
from squeeth_arb.backtest.events import Event, OrderEvent, FillEvent, SettlementEvent
from squeeth_arb.backtest.costs import CostModel, StandardCostModel
from squeeth_arb.backtest.metrics import BacktestMetrics, compute_metrics

__all__ = [
    "BacktestEngine",
    "BacktestConfig",
    "Event",
    "OrderEvent",
    "FillEvent",
    "SettlementEvent",
    "CostModel",
    "StandardCostModel",
    "BacktestMetrics",
    "compute_metrics",
]
