"""
Configuration Module
====================

Provides YAML-based configuration loading for strategy presets.
"""

from .loader import (
    ConfigLoader,
    StrategyConfig,
    SignalConfig,
    PositionConfig,
    CostConfig,
    VolatilityConfig,
    LiquidityConfig,
    ExecutionConfig,
    RiskConfig,
    HedgeConfig,
    StopLossConfig,
    ResearchConfig,
    MEVConfig,
    get_config_loader,
    load_preset,
    conservative_config,
    balanced_config,
    aggressive_config,
)

# Backward compatibility with old config.py
import squeeth_arb.config as _old_config_module
try:
    from squeeth_arb.config import BacktestDefaults, SignalDefaults, DataDefaults
    from squeeth_arb.config import get_backtest_config, get_signal_config, get_preset as old_get_preset
    DEFAULT_BACKTEST = BacktestDefaults()
    DEFAULT_SIGNAL = SignalDefaults()
    DEFAULT_DATA = DataDefaults()
except ImportError:
    # Create placeholder classes if old config doesn't have them
    from dataclasses import dataclass
    @dataclass
    class BacktestDefaults:
        max_position: float = 50.0
        entry_threshold: float = 0.01
        exit_threshold: float = 0.005
        fee_rate: float = 0.0005
        gas_cost_usd: float = 3.0
        slippage_bps: float = 3.0
        initial_capital: float = 100000.0
        leverage_limit: float = 3.0

    @dataclass
    class SignalDefaults:
        entry_threshold: float = 0.01
        exit_threshold: float = 0.005
        costs: float = 0.002
        max_position: float = 50.0
        min_confidence: float = 0.6

    @dataclass
    class DataDefaults:
        lookback_days: int = 90
        variance_window: int = 24
        base_variance: float = 0.25
        base_eth_price: float = 3000.0
        funding_period_hours: float = 1.0

    DEFAULT_BACKTEST = BacktestDefaults()
    DEFAULT_SIGNAL = SignalDefaults()
    DEFAULT_DATA = DataDefaults()

    def get_backtest_config(**kwargs):
        config = BacktestDefaults()
        for k, v in kwargs.items():
            if hasattr(config, k):
                setattr(config, k, v)
        return config

    def get_signal_config(**kwargs):
        config = SignalDefaults()
        for k, v in kwargs.items():
            if hasattr(config, k):
                setattr(config, k, v)
        return config

__all__ = [
    "ConfigLoader",
    "StrategyConfig",
    "SignalConfig",
    "PositionConfig",
    "CostConfig",
    "VolatilityConfig",
    "LiquidityConfig",
    "ExecutionConfig",
    "RiskConfig",
    "HedgeConfig",
    "StopLossConfig",
    "ResearchConfig",
    "MEVConfig",
    "get_config_loader",
    "load_preset",
    "conservative_config",
    "balanced_config",
    "aggressive_config",
    # Backward compatibility
    "DEFAULT_BACKTEST",
    "DEFAULT_SIGNAL",
    "DEFAULT_DATA",
    "get_backtest_config",
    "get_signal_config",
]
