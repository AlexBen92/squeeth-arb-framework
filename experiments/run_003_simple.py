"""
Simple experiment with manually controlled mispricing.
"""

import sys
sys.path.insert(0, "/root/squeeth_arb_framework")

from datetime import datetime, timedelta
import pandas as pd
import numpy as np

from squeeth_arb.pricing import SqueethPricer
from squeeth_arb.signals import ArbSignalGenerator
from squeeth_arb.backtest import BacktestEngine, BacktestConfig
from squeeth_arb.backtest.costs import ZeroCostModel, StandardCostModel

def generate_simple_data():
    """Generate simple data with controlled mispricing."""
    np.random.seed(42)
    
    # Time range: 30 days hourly
    start = datetime(2024, 1, 1)
    n_points = 30 * 24
    timestamps = pd.date_range(start, periods=n_points, freq="1h")
    
    # ETH price: random walk around 3000
    eth_returns = np.random.randn(n_points) * 0.01  # 1% hourly vol
    eth_price = 3000 * np.cumprod(1 + eth_returns)
    
    # Calculate index
    index = (eth_price / 3000) ** 2
    
    # Squeeth theoretical price (variance component only)
    pricer = SqueethPricer(base_eth_price=3000)
    variance = 0.25  # 50% vol annualized
    variance_price = pricer.price_from_variance(variance, eth_price[0])
    # For simplicity, use constant variance price
    theoretical_price = index + variance_price
    
    # Add controlled mispricing that mean-reverts
    # Create oscillating mispricing: sine wave + noise
    t = np.arange(n_points)
    mispricing_pct = 0.02 * np.sin(2 * np.pi * t / (24 * 5))  # 5-day cycle
    mispricing_pct += np.random.randn(n_points) * 0.005  # Add noise
    
    # Clip mispricing to reasonable range
    mispricing_pct = np.clip(mispricing_pct, -0.05, 0.05)
    
    # Final squeeth price
    squeeth_price = theoretical_price * (1 + mispricing_pct)
    
    # Create DataFrame
    data = pd.DataFrame({
        "eth_price": eth_price,
        "squeeth_price": squeeth_price,
        "variance": np.full(n_points, variance),
        "theoretical_price": theoretical_price,
        "index": index,
    }, index=timestamps)
    data["premium"] = data["squeeth_price"] - data["theoretical_price"]
    data["premium_pct"] = data["premium"] / data["theoretical_price"]
    
    return data


def run_simple_experiment():
    """Run simple experiment comparing zero costs vs standard costs."""
    print("=" * 60)
    print("SQUEETH ARB - ZERO COSTS VS STANDARD COSTS")
    print("=" * 60)

    # Generate data
    print("\n1. Generating simple data...")
    data = generate_simple_data()

    print(f"   Generated {len(data)} data points")
    print(f"   Premium stats: mean={data['premium_pct'].mean()*100:.2f}%, std={data['premium_pct'].std()*100:.2f}%")
    print(f"   Max premium: {data['premium_pct'].max()*100:.2f}%")
    print(f"   Min premium: {data['premium_pct'].min()*100:.2f}%")

    # Signal generator (same for both)
    signal_gen = ArbSignalGenerator(
        entry_threshold=0.01,
        exit_threshold=0.005,
        costs=0.0,  # Zero costs for signal generation
    )

    # Run with ZERO COSTS
    print("\n2. Running backtest with ZERO COSTS...")
    bt_config_zero = BacktestConfig(
        start_date=data.index.min(),
        end_date=data.index.max(),
        initial_capital=100000,
        entry_threshold=0.01,
        exit_threshold=0.005,
        fee_rate=0.0,
        gas_cost_usd=0.0,
        slippage_bps=0.0,
        max_position=10.0,
    )

    engine_zero = BacktestEngine(bt_config_zero)
    engine_zero.cost_model = ZeroCostModel()
    results_zero = engine_zero.run(data, signal_gen)

    # Run with STANDARD COSTS
    print("\n3. Running backtest with STANDARD COSTS...")
    bt_config_std = BacktestConfig(
        start_date=data.index.min(),
        end_date=data.index.max(),
        initial_capital=100000,
        entry_threshold=0.01,
        exit_threshold=0.005,
        fee_rate=0.0005,
        gas_cost_usd=5.0,
        slippage_bps=5.0,
        max_position=10.0,
    )

    engine_std = BacktestEngine(bt_config_std)
    results_std = engine_std.run(data, signal_gen)

    # Print comparison
    print("\n" + "=" * 60)
    print("RESULTS COMPARISON")
    print("=" * 60)

    print(f"\n{'Metric':<25} {'Zero Costs':>15} {'Standard Costs':>15}")
    print("-" * 60)

    mz = results_zero["metrics"]
    ms = results_std["metrics"]

    print(f"{'Final Capital':<25} ${results_zero['final_capital']:>12,.2f} ${results_std['final_capital']:>12,.2f}")
    print(f"{'Total Return':<25} {results_zero['total_return']*100:>14.2f}% {results_std['total_return']*100:>14.2f}%")
    print(f"{'Sharpe Ratio':<25} {mz.get('sharpe_ratio', 0):>14.2f} {ms.get('sharpe_ratio', 0):>14.2f}")
    print(f"{'Sortino Ratio':<25} {mz.get('sortino_ratio', 0):>14.2f} {ms.get('sortino_ratio', 0):>14.2f}")
    print(f"{'Max Drawdown':<25} {mz.get('max_drawdown', 0)*100:>14.2f}% {ms.get('max_drawdown', 0)*100:>14.2f}%")
    print(f"{'Total Trades':<25} {mz.get('total_trades', 0):>14d} {ms.get('total_trades', 0):>14d}")
    print(f"{'Win Rate':<25} {mz.get('win_rate', 0)*100:>14.1f}% {ms.get('win_rate', 0)*100:>14.1f}%")
    print(f"{'Profit Factor':<25} {mz.get('profit_factor', 0):>14.2f} {ms.get('profit_factor', 0):>14.2f}")

    # Trade sample comparison
    if not results_zero["trades"].empty:
        print(f"\nZero Costs Trade Sample (first 10):")
        print(results_zero["trades"][["action", "quantity", "price", "pnl"]].head(10))

    if not results_std["trades"].empty:
        print(f"\nStandard Costs Trade Sample (first 10):")
        print(results_std["trades"][["action", "quantity", "price", "pnl"]].head(10))

    print("\n" + "=" * 60)

    return results_zero, results_std


if __name__ == "__main__":
    results_zero, results_std = run_simple_experiment()
