"""
Default Configuration for Squeeth Arbitrage Backtest
=====================================================

Optimal parameters based on grid search optimization.
"""

from dataclasses import dataclass
from typing import Optional


@dataclass
class BacktestDefaults:
    """Default parameters for backtesting."""
    
    # Position sizing
    max_position: float = 50.0  # Maximum position size (contracts)
    
    # Signal thresholds
    entry_threshold: float = 0.01  # 1% mispricing to enter
    exit_threshold: float = 0.005  # 0.5% mispricing to exit
    
    # Cost model (realistic DEX perp costs)
    fee_rate: float = 0.0005  # 0.05% exchange fee
    gas_cost_usd: float = 3.0  # $3 per transaction (L2)
    slippage_bps: float = 3.0  # 3 bps slippage
    
    # Capital
    initial_capital: float = 100000.0  # $100k starting capital
    leverage_limit: float = 3.0  # Max leverage


@dataclass
class SignalDefaults:
    """Default parameters for signal generation."""
    
    entry_threshold: float = 0.01  # 1% mispricing
    exit_threshold: float = 0.005  # 0.5% mispricing
    costs: float = 0.002  # Estimated total costs (~0.2%)
    max_position: float = 50.0  # Max position size
    min_confidence: float = 0.6  # Minimum signal confidence


@dataclass 
class DataDefaults:
    """Default parameters for data generation/fetching."""
    
    # Time
    lookback_days: int = 90  # Days of historical data
    
    # Variance
    variance_window: int = 24  # Hours for realized variance
    base_variance: float = 0.25  # 50% vol annualized
    
    # ETH reference
    base_eth_price: float = 3000.0
    
    # Funding
    funding_period_hours: float = 1.0


# Singleton instances
DEFAULT_BACKTEST = BacktestDefaults()
DEFAULT_SIGNAL = SignalDefaults()
DEFAULT_DATA = DataDefaults()


def get_backtest_config(
    max_position: Optional[float] = None,
    entry_threshold: Optional[float] = None,
    exit_threshold: Optional[float] = None,
    **kwargs
) -> BacktestDefaults:
    """
    Get backtest config with optional overrides.
    
    Usage:
        config = get_backtest_config(max_position=100)
    """
    config = BacktestDefaults()
    
    if max_position is not None:
        config.max_position = max_position
    if entry_threshold is not None:
        config.entry_threshold = entry_threshold
    if exit_threshold is not None:
        config.exit_threshold = exit_threshold
    
    for key, value in kwargs.items():
        if hasattr(config, key):
            setattr(config, key, value)
    
    return config


def get_signal_config(
    entry_threshold: Optional[float] = None,
    exit_threshold: Optional[float] = None,
    **kwargs
) -> SignalDefaults:
    """
    Get signal config with optional overrides.
    """
    config = SignalDefaults()
    
    if entry_threshold is not None:
        config.entry_threshold = entry_threshold
    if exit_threshold is not None:
        config.exit_threshold = exit_threshold
    
    for key, value in kwargs.items():
        if hasattr(config, key):
            setattr(config, key, value)
    
    return config


# Presets for different strategies
PRESETS = {
    "conservative": {
        "entry_threshold": 0.02,  # 2% entry
        "exit_threshold": 0.01,   # 1% exit
        "max_position": 25.0,
    },
    "balanced": {
        "entry_threshold": 0.015,  # 1.5% entry
        "exit_threshold": 0.005,   # 0.5% exit
        "max_position": 50.0,
    },
    "aggressive": {
        "entry_threshold": 0.01,   # 1% entry
        "exit_threshold": 0.005,   # 0.5% exit
        "max_position": 50.0,
    },
}


def get_preset(name: str) -> dict:
    """Get a preset configuration."""
    name = name.lower()
    if name not in PRESETS:
        raise ValueError(f"Unknown preset: {name}. Available: {list(PRESETS.keys())}")
    return PRESETS[name].copy()
