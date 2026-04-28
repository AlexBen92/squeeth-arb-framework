"""
Base configuration for Squeeth arb experiments.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, Any


@dataclass
class ExperimentConfig:
    """Configuration for a single experiment."""

    # Experiment identification
    name: str = "baseline"
    description: str = ""
    created_at: datetime = field(default_factory=datetime.now)

    # Data parameters
    start_date: datetime = datetime(2024, 1, 1)
    end_date: datetime = datetime(2024, 12, 31)
    data_interval: str = "1h"

    # Model parameters
    model_type: str = "egarch"  # egarch, garch, simple
    model_params: Dict[str, Any] = field(default_factory=lambda: {
        "p": 1,
        "q": 1,
        "o": 1,
        "dist": "normal",
    })

    # Signal parameters
    entry_threshold: float = 0.02
    exit_threshold: float = 0.005
    use_vol_scaling: bool = True

    # Backtest parameters
    initial_capital: float = 100000.0
    max_position: float = 10.0
    leverage_limit: float = 3.0

    # Cost model
    fee_rate: float = 0.0005
    gas_cost_usd: float = 5.0
    slippage_bps: float = 5.0

    # Position sizing
    position_sizer: str = "kelly"  # fixed, percent, kelly, vol_parity
    kelly_fraction: float = 0.25

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        from dataclasses import asdict
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "ExperimentConfig":
        """Create from dictionary."""
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


# Predefined experiment configurations
EXPERIMENTS = {
    "baseline": ExperimentConfig(
        name="baseline",
        description="Baseline EGARCH strategy with 2% entry threshold",
    ),
    "aggressive": ExperimentConfig(
        name="aggressive",
        description="Lower thresholds for more frequent trading",
        entry_threshold=0.015,
        exit_threshold=0.003,
    ),
    "conservative": ExperimentConfig(
        name="conservative",
        description="Higher thresholds, fewer trades",
        entry_threshold=0.03,
        exit_threshold=0.01,
    ),
    "garch_benchmark": ExperimentConfig(
        name="garch_benchmark",
        description="GARCH instead of EGARCH for comparison",
        model_type="garch",
        model_params={"p": 1, "q": 1},
    ),
}
