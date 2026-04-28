"""
Example: Using default config for backtesting.
"""

import sys
sys.path.insert(0, "/root/squeeth_arb_framework")

from datetime import datetime
import pandas as pd
import numpy as np

from squeeth_arb.pricing import SqueethPricer
from squeeth_arb.signals import ArbSignalGenerator
from squeeth_arb.backtest import BacktestEngine, BacktestConfig
from squeeth_arb.config import (
    DEFAULT_BACKTEST,
    DEFAULT_SIGNAL,
    get_backtest_config,
    get_preset,
)


def generate_data(days=90):
    """Generate test data."""
    np.random.seed(42)
    start = datetime(2024, 1, 1)
    n_points = days * 24
    timestamps = pd.date_range(start, periods=n_points, freq="1h")
    
    eth_returns = np.random.randn(n_points) * 0.01
    eth_price = 3000 * np.cumprod(1 + eth_returns)
    index = (eth_price / 3000) ** 2
    
    pricer = SqueethPricer(base_eth_price=3000)
    variance_price = pricer.price_from_variance(0.25, eth_price[0])
    theoretical_price = index + variance_price
    
    # Mispricing
    t = np.arange(n_points)
    mispricing_pct = 0.025 * np.sin(2 * np.pi * t / (24 * 7)) + np.random.randn(n_points) * 0.005
    mispricing_pct = np.clip(mispricing_pct, -0.06, 0.06)
    squeeth_price = theoretical_price * (1 + mispricing_pct)
    
    return pd.DataFrame({
        "eth_price": eth_price,
        "squeeth_price": squeeth_price,
        "variance": np.full(n_points, 0.25),
        "theoretical_price": theoretical_price,
    }, index=timestamps)


def run_with_config(preset_name="aggressive"):
    """Run backtest using config preset."""
    print("=" * 60)
    print(f"SQUEETH ARB - Using preset: {preset_name.upper()}")
    print("=" * 60)
    
    # Get preset config
    preset = get_preset(preset_name)
    print(f"\nConfig: {preset}")
    
    # Generate data
    data = generate_data(days=90)
    print(f"\nData: {len(data)} points")
    
    # Create config from preset
    bt_config = BacktestConfig(
        start_date=data.index.min(),
        end_date=data.index.max(),
        initial_capital=DEFAULT_BACKTEST.initial_capital,
        entry_threshold=preset["entry_threshold"],
        exit_threshold=preset["exit_threshold"],
        fee_rate=DEFAULT_BACKTEST.fee_rate,
        gas_cost_usd=DEFAULT_BACKTEST.gas_cost_usd,
        slippage_bps=DEFAULT_BACKTEST.slippage_bps,
        max_position=preset["max_position"],
    )
    
    signal_gen = ArbSignalGenerator(
        entry_threshold=preset["entry_threshold"],
        exit_threshold=preset["exit_threshold"],
        costs=DEFAULT_SIGNAL.costs,
        max_position=preset["max_position"],
    )
    
    # Run backtest
    engine = BacktestEngine(bt_config)
    results = engine.run(data, signal_gen)
    
    # Print results
    metrics = results["metrics"]
    print(f"\nResults:")
    print(f"  Final Capital:  ${results['final_capital']:,.2f}")
    print(f"  Total Return:   {results['total_return']*100:.2f}%")
    print(f"  Sharpe Ratio:   {metrics.get('sharpe_ratio', 0):.2f}")
    print(f"  Max Drawdown:   {metrics.get('max_drawdown', 0)*100:.2f}%")
    print(f"  Total Trades:   {metrics.get('total_trades', 0)}")
    print(f"  Win Rate:       {metrics.get('win_rate', 0)*100:.1f}%")
    
    return results


def compare_presets():
    """Compare all presets."""
    print("\n" + "=" * 80)
    print("COMPARING ALL PRESETS")
    print("=" * 80)
    
    results = {}
    for preset_name in ["conservative", "balanced", "aggressive"]:
        results[preset_name] = run_with_config(preset_name)
    
    # Comparison table
    print("\n" + "=" * 80)
    print("PRESET COMPARISON")
    print("=" * 80)
    print(f"{'Preset':<15} {'Return':>10} {'Sharpe':>8} {'Max DD':>8} {'Trades':>8} {'Win%':>8}")
    print("-" * 80)
    
    for name, res in results.items():
        m = res["metrics"]
        print(f"{name:<15} {res['total_return']*100:>9.2f}% {m.get('sharpe_ratio', 0):>8.2f} "
              f"{m.get('max_drawdown', 0)*100:>7.2f}% {m.get('total_trades', 0):>8} "
              f"{m.get('win_rate', 0)*100:>7.1f}%")
    
    print("=" * 80)


if __name__ == "__main__":
    compare_presets()
