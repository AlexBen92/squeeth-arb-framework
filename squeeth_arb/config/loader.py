"""
Configuration Loader
====================

Loads and manages YAML configuration files for strategy presets.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Any, Optional
import yaml


@dataclass
class SignalConfig:
    """Signal generation configuration."""
    entry_threshold: float = 0.015
    exit_threshold: float = 0.005
    min_confidence: float = 0.65
    zscore_window: int = 24


@dataclass
class PositionConfig:
    """Position sizing configuration."""
    max_position_size: float = 50.0
    base_size: float = 10.0
    max_leverage: float = 2.5
    kelly_fraction: float = 0.5


@dataclass
class CostConfig:
    """Transaction cost configuration."""
    taker_fee: float = 0.0005
    gas_cost_usd: float = 3.0
    slippage_bps: float = 3.0
    hedge_cost_bps: float = 2.0
    total_cost_threshold: float = 0.002


@dataclass
class VolatilityConfig:
    """Volatility filter configuration."""
    min_volatility: float = 0.25
    max_volatility: float = 2.0
    regime_filter: bool = True
    stress_threshold: float = 1.5


@dataclass
class LiquidityConfig:
    """Liquidity requirements configuration."""
    min_liquidity_usd: float = 500000
    max_position_ratio: float = 0.02
    depth_check: bool = True


@dataclass
class ExecutionConfig:
    """Execution parameters configuration."""
    rebalance_frequency: int = 3600
    cooldown_blocks: int = 20
    execution_delay: int = 1
    slippage_tolerance: float = 0.005


@dataclass
class RiskConfig:
    """Risk control configuration."""
    max_drawdown: float = 0.20
    daily_loss_limit: float = 0.08
    max_open_exposure: float = 0.5
    position_limit_per_side: float = 0.25
    gamma_limit: float = 150.0
    vega_limit: float = 75.0


@dataclass
class HedgeConfig:
    """Hedge parameters configuration."""
    hedge_ratio: float = 0.95
    delta_tolerance: float = 0.10
    rebalance_threshold: float = 0.03


@dataclass
class StopLossConfig:
    """Stop loss configuration."""
    enabled: bool = True
    trailing_stop: bool = True
    drawdown_stop: float = 0.15
    timeout_stop: int = 120


@dataclass
class ResearchConfig:
    """Research settings configuration."""
    backtest_start: str = "2024-01-01"
    backtest_end: str = "2024-12-31"
    min_trades: int = 30
    validation_split: float = 0.2


@dataclass
class MEVConfig:
    """MEV protection configuration."""
    use_private_tx: bool = True
    commit_reveal: bool = True
    max_slippage: float = 0.005
    deadline_blocks: int = 3


@dataclass
class StrategyConfig:
    """Complete strategy configuration."""
    name: str = "balanced"
    description: str = ""
    signal: SignalConfig = field(default_factory=SignalConfig)
    position: PositionConfig = field(default_factory=PositionConfig)
    costs: CostConfig = field(default_factory=CostConfig)
    volatility: VolatilityConfig = field(default_factory=VolatilityConfig)
    liquidity: LiquidityConfig = field(default_factory=LiquidityConfig)
    execution: ExecutionConfig = field(default_factory=ExecutionConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    hedge: HedgeConfig = field(default_factory=HedgeConfig)
    stop_loss: StopLossConfig = field(default_factory=StopLossConfig)
    research: ResearchConfig = field(default_factory=ResearchConfig)
    mev: MEVConfig = field(default_factory=MEVConfig)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "name": self.name,
            "description": self.description,
            "signal": self.signal.__dict__,
            "position": self.position.__dict__,
            "costs": self.costs.__dict__,
            "volatility": self.volatility.__dict__,
            "liquidity": self.liquidity.__dict__,
            "execution": self.execution.__dict__,
            "risk": self.risk.__dict__,
            "hedge": self.hedge.__dict__,
            "stop_loss": self.stop_loss.__dict__,
            "research": self.research.__dict__,
            "mev": self.mev.__dict__,
        }


class ConfigLoader:
    """
    Loads strategy configurations from YAML files.
    """

    def __init__(self, config_dir: Optional[Path] = None):
        """
        Initialize config loader.

        Args:
            config_dir: Directory containing config files
        """
        if config_dir is None:
            # Default to configs/presets
            project_root = Path(__file__).parent.parent.parent
            config_dir = project_root / "configs" / "presets"

        self.config_dir = Path(config_dir)
        self._cache: Dict[str, StrategyConfig] = {}

    def load(
        self,
        preset_name: str,
        use_cache: bool = True,
    ) -> StrategyConfig:
        """
        Load a strategy preset configuration.

        Args:
            preset_name: Name of the preset (conservative, balanced, aggressive)
            use_cache: Use cached configuration if available

        Returns:
            StrategyConfig instance
        """
        if use_cache and preset_name in self._cache:
            return self._cache[preset_name]

        config_file = self.config_dir / f"{preset_name}.yaml"

        if not config_file.exists():
            raise FileNotFoundError(
                f"Config file not found: {config_file}\n"
                f"Available presets: {self.list_presets()}"
            )

        with open(config_file, 'r') as f:
            data = yaml.safe_load(f)

        config = self._parse_config(data)

        if use_cache:
            self._cache[preset_name] = config

        return config

    def _parse_config(self, data: Dict[str, Any]) -> StrategyConfig:
        """Parse YAML data into StrategyConfig."""
        config = StrategyConfig()

        # Strategy metadata
        if "strategy" in data:
            config.name = data["strategy"].get("name", config.name)
            config.description = data["strategy"].get("description", "")

        # Parse each section
        if "signal" in data:
            config.signal = SignalConfig(**data["signal"])

        if "position" in data:
            config.position = PositionConfig(**data["position"])

        if "costs" in data:
            config.costs = CostConfig(**data["costs"])

        if "volatility" in data:
            config.volatility = VolatilityConfig(**data["volatility"])

        if "liquidity" in data:
            config.liquidity = LiquidityConfig(**data["liquidity"])

        if "execution" in data:
            config.execution = ExecutionConfig(**data["execution"])

        if "risk" in data:
            config.risk = RiskConfig(**data["risk"])

        if "hedge" in data:
            config.hedge = HedgeConfig(**data["hedge"])

        if "stop_loss" in data:
            config.stop_loss = StopLossConfig(**data["stop_loss"])

        if "research" in data:
            config.research = ResearchConfig(**data["research"])

        if "mev" in data:
            config.mev = MEVConfig(**data["mev"])

        return config

    def list_presets(self) -> list:
        """List available preset names."""
        if not self.config_dir.exists():
            return []

        presets = []
        for file in self.config_dir.glob("*.yaml"):
            presets.append(file.stem)

        return sorted(presets)

    def save(
        self,
        config: StrategyConfig,
        filename: Optional[str] = None,
    ) -> Path:
        """
        Save configuration to YAML file.

        Args:
            config: Configuration to save
            filename: Output filename (defaults to preset name)

        Returns:
            Path to saved file
        """
        if filename is None:
            filename = f"{config.name}.yaml"

        output_file = self.config_dir / filename

        # Ensure directory exists
        output_file.parent.mkdir(parents=True, exist_ok=True)

        with open(output_file, 'w') as f:
            yaml.dump(config.to_dict(), f, default_flow_style=False)

        return output_file

    def create_custom_config(
        self,
        base_preset: str = "balanced",
        **overrides,
    ) -> StrategyConfig:
        """
        Create a custom configuration by overriding a base preset.

        Args:
            base_preset: Base preset to start from
            **overrides: Key-value pairs to override

        Returns:
            New StrategyConfig with overrides applied
        """
        base = self.load(base_preset)

        for key, value in overrides.items():
            if hasattr(base, key):
                section = getattr(base, key)
                if isinstance(value, dict):
                    for sub_key, sub_value in value.items():
                        if hasattr(section, sub_key):
                            setattr(section, sub_key, sub_value)
                else:
                    setattr(base, key, value)

        return base


# Singleton instance
_default_loader: Optional[ConfigLoader] = None


def get_config_loader() -> ConfigLoader:
    """Get the default config loader instance."""
    global _default_loader
    if _default_loader is None:
        _default_loader = ConfigLoader()
    return _default_loader


def load_preset(name: str) -> StrategyConfig:
    """
    Convenience function to load a preset.

    Args:
        name: Preset name (conservative, balanced, aggressive)

    Returns:
        StrategyConfig instance
    """
    return get_config_loader().load(name)


# Quick access functions
def conservative_config() -> StrategyConfig:
    """Get conservative preset configuration."""
    return load_preset("conservative")


def balanced_config() -> StrategyConfig:
    """Get balanced preset configuration."""
    return load_preset("balanced")


def aggressive_config() -> StrategyConfig:
    """Get aggressive preset configuration."""
    return load_preset("aggressive")
