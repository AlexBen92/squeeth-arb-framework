"""
Optimization experiment - test different parameter combinations.
"""

import sys
sys.path.insert(0, "/root/squeeth_arb_framework")

from datetime import datetime
import pandas as pd
import numpy as np

from squeeth_arb.pricing import SqueethPricer
from squeeth_arb.signals import ArbSignalGenerator
from squeeth_arb.backtest import BacktestEngine, BacktestConfig
from squeeth_arb.backtest.costs import StandardCostModel


def generate_simple_data():
    """Generate simple data with controlled mispricing."""
    np.random.seed(42)
    
    start = datetime(2024, 1, 1)
    n_points = 90 * 24  # 90 days
    timestamps = pd.date_range(start, periods=n_points, freq="1h")
    
    # ETH price: random walk around 3000
    eth_returns = np.random.randn(n_points) * 0.01
    eth_price = 3000 * np.cumprod(1 + eth_returns)
    
    # Calculate index
    index = (eth_price / 3000) ** 2
    
    pricer = SqueethPricer(base_eth_price=3000)
    variance = 0.25
    variance_price = pricer.price_from_variance(variance, eth_price[0])
    theoretical_price = index + variance_price
    
    # Oscillating mispricing with different frequencies
    t = np.arange(n_points)
    mispricing_pct = (
        0.025 * np.sin(2 * np.pi * t / (24 * 7)) +  # Weekly cycle
        0.015 * np.sin(2 * np.pi * t / (24 * 3)) +  # 3-day cycle
        np.random.randn(n_points) * 0.005
    )
    mispricing_pct = np.clip(mispricing_pct, -0.06, 0.06)
    
    squeeth_price = theoretical_price * (1 + mispricing_pct)
    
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


def run_config(data, entry_th, exit_th, max_pos, label):
    """Run a single configuration."""
    signal_gen = ArbSignalGenerator(
        entry_threshold=entry_th,
        exit_threshold=exit_th,
        costs=0.002,
        max_position=max_pos,
    )
    
    bt_config = BacktestConfig(
        start_date=data.index.min(),
        end_date=data.index.max(),
        initial_capital=100000,
        entry_threshold=entry_th,
        exit_threshold=exit_th,
        fee_rate=0.0005,
        gas_cost_usd=3.0,  # Reduced gas cost
        slippage_bps=3.0,  # Reduced slippage
        max_position=max_pos,
    )
    
    engine = BacktestEngine(bt_config)
    results = engine.run(data, signal_gen)
    
    metrics = results["metrics"]
    return {
        "label": label,
        "entry_th": entry_th,
        "exit_th": exit_th,
        "max_pos": max_pos,
        "final_capital": results["final_capital"],
        "total_return": results["total_return"],
        "sharpe": metrics.get("sharpe_ratio", 0),
        "max_dd": metrics.get("max_drawdown", 0),
        "trades": metrics.get("total_trades", 0),
        "win_rate": metrics.get("win_rate", 0),
    }


def main():
    print("=" * 70)
    print("SQUEETH ARB - PARAMETER OPTIMIZATION")
    print("=" * 70)
    
    data = generate_simple_data()
    print(f"\nData: {len(data)} points")
    print(f"Premium: mean={data['premium_pct'].mean()*100:.2f}%, std={data['premium_pct'].std()*100:.2f}%")
    print(f"Range: [{data['premium_pct'].min()*100:.2f}%, {data['premium_pct'].max()*100:.2f}%]")
    
    # Test configurations
    configs = [
        # Baseline
        (0.01, 0.005, 10, "Baseline (1% entry, 10 pos)"),
        
        # Higher position size
        (0.01, 0.005, 25, "High Pos (1% entry, 25 pos)"),
        (0.01, 0.005, 50, "Max Pos (1% entry, 50 pos)"),
        
        # Higher thresholds
        (0.02, 0.01, 10, "High Th (2% entry, 10 pos)"),
        (0.02, 0.01, 25, "High Th+Pos (2% entry, 25 pos)"),
        (0.03, 0.015, 25, "Very High Th (3% entry, 25 pos)"),
        
        # Lower costs threshold
        (0.015, 0.005, 25, "Mid Th (1.5% entry, 25 pos)"),
    ]
    
    results = []
    for entry_th, exit_th, max_pos, label in configs:
        print(f"\nTesting: {label}...")
        r = run_config(data, entry_th, exit_th, max_pos, label)
        results.append(r)
    
    # Print comparison table
    print("\n" + "=" * 100)
    print("RESULTS COMPARISON")
    print("=" * 100)
    
    header = f"{'Config':<25} {'Entry':>7} {'Exit':>7} {'Pos':>5} {'Return':>10} {'Sharpe':>8} {'DD':>8} {'Trades':>7} {'Win%':>7}"
    print(header)
    print("-" * 100)
    
    for r in results:
        print(f"{r['label']:<25} {r['entry_th']*100:>6.1f}% {r['exit_th']*100:>6.1f}% "
              f"{r['max_pos']:>5} {r['total_return']*100:>9.2f}% {r['sharpe']:>8.2f} "
              f"{r['max_dd']*100:>7.2f}% {r['trades']:>7} {r['win_rate']*100:>6.1f}%")
    
    # Find best Sharpe
    best = max(results, key=lambda x: x["sharpe"])
    print("\n" + "=" * 100)
    print(f"BEST CONFIG (Sharpe): {best['label']}")
    print(f"  Return: {best['total_return']*100:.2f}%, Sharpe: {best['sharpe']:.2f}, Trades: {best['trades']}")
    print("=" * 100)


if __name__ == "__main__":
    main()
