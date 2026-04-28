"""
Aggressive experiment - Lower thresholds to generate trades.
"""

import sys
sys.path.insert(0, "/root/squeeth_arb_framework")

from datetime import datetime
import pandas as pd

from squeeth_arb.data import MockPowerPerpProvider
from squeeth_arb.models import EGARCHForecaster
from squeeth_arb.pricing import SqueethPricer
from squeeth_arb.signals import ArbSignalGenerator
from squeeth_arb.backtest import BacktestEngine, BacktestConfig
from squeeth_arb.models.egarch import forecast_variance_rolling


def run_aggressive_experiment():
    """Run experiment with lower thresholds to generate trades."""

    print("=" * 60)
    print("SQUEETH ARB - AGGRESSIVE EXPERIMENT")
    print("=" * 60)

    # Generate data with moderate premium variance (more realistic)
    print("\n1. Generating mock data with moderate premium volatility...")
    provider = MockPowerPerpProvider(
        eth_start_price=3000.0,
        base_vol=0.5,
        premium_pct=0.02,
        premium_vol=0.15,  # More realistic premium volatility
        seed=42,
    )

    start = datetime(2024, 1, 1)
    end = datetime(2024, 6, 30)

    squeeth_data = provider.fetch_power_perp_price(start, end, interval="1h")
    eth_data = provider.fetch_ohlcv("ETHUSDT", start, end, interval="1h")

    print(f"   Generated {len(squeeth_data)} data points")

    # Compute realized variance directly (no EGARCH fitting for now)
    print("\n2. Computing realized variance...")
    from squeeth_arb.pricing.power_perp import compute_realized_variance

    realized_var = compute_realized_variance(eth_data["close"], window=24, annualize=True)

    # Compute theoretical prices
    print("\n3. Computing theoretical prices...")
    pricer = SqueethPricer(base_eth_price=3000)

    data = pd.DataFrame({
        "eth_price": eth_data["close"],
        "squeeth_price": squeeth_data["price"],
        "variance": realized_var,
    }).dropna()

    # Recalculate index correctly based on current ETH price
    data["index"] = (data["eth_price"] / 3000) ** 2

    # Theoretical price = index + variance component
    data["variance_price"] = data.apply(
        lambda row: pricer.price_from_variance(row["variance"], row["eth_price"]),
        axis=1,
    )
    data["theoretical_price"] = data["index"] + data["variance_price"]

    # Add premium info
    data["premium"] = data["squeeth_price"] - data["theoretical_price"]
    data["premium_pct"] = data["premium"] / data["theoretical_price"]

    print(f"   Premium stats: mean={data['premium_pct'].mean()*100:.2f}%, std={data['premium_pct'].std()*100:.2f}%")
    print(f"   Max premium: {data['premium_pct'].max()*100:.2f}%")
    print(f"   Min premium: {data['premium_pct'].min()*100:.2f}%")

    # Run backtest with aggressive thresholds
    print("\n4. Running backtest with aggressive thresholds...")
    bt_config = BacktestConfig(
        start_date=data.index.min(),
        end_date=data.index.max(),
        initial_capital=100000,
        entry_threshold=0.005,  # 0.5% (much lower)
        exit_threshold=0.002,    # 0.2% exit (increased)
        fee_rate=0.0005,
        gas_cost_usd=5.0,
        slippage_bps=5.0,
    )

    signal_gen = ArbSignalGenerator(
        entry_threshold=0.005,
        exit_threshold=0.002,    # 0.2% exit (increased)
        costs=0.002,  # Approx 0.2% total costs
    )

    engine = BacktestEngine(bt_config)
    results = engine.run(data, signal_gen)

    # Print results
    print("\n" + "=" * 60)
    print("RESULTS")
    print("=" * 60)

    metrics = results["metrics"]
    print(f"\nInitial Capital:  $100,000.00")
    print(f"Final Capital:    ${results['final_capital']:,.2f}")
    print(f"Total Return:     {results['total_return']*100:.2f}%")
    print(f"Ann. Return:      {metrics.get('annualized_return', 0)*100:.2f}%")
    print(f"\nSharpe Ratio:     {metrics.get('sharpe_ratio', 0):.2f}")
    print(f"Sortino Ratio:    {metrics.get('sortino_ratio', 0):.2f}")
    print(f"Max Drawdown:     {metrics.get('max_drawdown', 0)*100:.2f}%")
    print(f"\nTotal Trades:     {metrics.get('total_trades', 0)}")
    print(f"Win Rate:         {metrics.get('win_rate', 0)*100:.1f}%")
    print(f"Profit Factor:    {metrics.get('profit_factor', 0):.2f}")

    # Show trades if any
    if not results["trades"].empty:
        print(f"\nTrade History ({len(results['trades'])} trades):")
        print(results["trades"][["action", "quantity", "price", "pnl"]].head(10))

    print("\n" + "=" * 60)

    return results


if __name__ == "__main__":
    results = run_aggressive_experiment()
