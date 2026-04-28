"""
Baseline experiment for Squeeth arbitrage.

Run with: python -m experiments.run_001_baseline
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
from experiments.config_base import EXPERIMENTS


def run_baseline_experiment():
    """Run the baseline experiment."""

    print("=" * 60)
    print("SQUEETH ARB - BASELINE EXPERIMENT")
    print("=" * 60)

    # Load config
    config = EXPERIMENTS["baseline"]
    print(f"\nConfig: {config.name}")
    print(f"Description: {config.description}")

    # Generate data
    print("\n1. Generating mock data...")
    provider = MockPowerPerpProvider(
        eth_start_price=3000.0,
        base_vol=0.5,
        premium_pct=0.02,
        seed=42,
    )

    squeeth_data = provider.fetch_power_perp_price(
        config.start_date,
        config.end_date,
        interval=config.data_interval,
    )
    eth_data = provider.fetch_ohlcv(
        "ETHUSDT",
        config.start_date,
        config.end_date,
        interval=config.data_interval,
    )

    print(f"   Generated {len(squeeth_data)} data points")

    # Fit volatility model
    print("\n2. Fitting EGARCH model...")
    split_idx = int(len(eth_data) * 0.8)
    train_returns = eth_data["close"].iloc[:split_idx].pct_change().dropna()

    forecaster = EGARCHForecaster(
        p=config.model_params["p"],
        q=config.model_params["q"],
        o=config.model_params.get("o", 0),
    )
    forecaster.fit(train_returns)

    params = forecaster.get_model_params()
    print(f"   omega: {params.get('omega', 0):.4f}")
    print(f"   alpha: {params.get('alpha', 0):.4f}")
    print(f"   beta: {params.get('beta', 0):.4f}")
    if "gamma" in params:
        print(f"   gamma: {params['gamma']:.4f}")

    # Compute theoretical prices
    print("\n3. Computing theoretical prices...")
    pricer = SqueethPricer(base_eth_price=3000)

    from squeeth_arb.models.egarch import forecast_variance_rolling
    returns = eth_data["close"].pct_change()
    rolling_var = forecast_variance_rolling(
        returns,
        horizon=1,
        model="egarch",
        window=168,
    )

    data = pd.DataFrame({
        "eth_price": eth_data["close"],
        "squeeth_price": squeeth_data["price"],
        "variance": rolling_var,
    }).dropna()

    data["theoretical_price"] = data.apply(
        lambda row: pricer.price_from_variance(row["variance"], row["eth_price"]),
        axis=1,
    )

    print(f"   Prepared {len(data)} rows for backtest")

    # Run backtest
    print("\n4. Running backtest...")
    bt_config = BacktestConfig(
        start_date=data.index.min(),
        end_date=data.index.max(),
        initial_capital=config.initial_capital,
        entry_threshold=config.entry_threshold,
        exit_threshold=config.exit_threshold,
        fee_rate=config.fee_rate,
        gas_cost_usd=config.gas_cost_usd,
        slippage_bps=config.slippage_bps,
    )

    signal_gen = ArbSignalGenerator(
        entry_threshold=config.entry_threshold,
        exit_threshold=config.exit_threshold,
        costs=config.fee_rate + config.gas_cost_usd / 100000,  # Approx
    )

    engine = BacktestEngine(bt_config)
    results = engine.run(data, signal_gen)

    # Print results
    print("\n" + "=" * 60)
    print("RESULTS")
    print("=" * 60)

    metrics = results["metrics"]
    print(f"\nInitial Capital:  ${config.initial_capital:,.2f}")
    print(f"Final Capital:    ${results['final_capital']:,.2f}")
    print(f"Total Return:     {results['total_return']*100:.2f}%")
    print(f"Ann. Return:      {metrics.get('annualized_return', 0)*100:.2f}%")
    print(f"\nSharpe Ratio:     {metrics.get('sharpe_ratio', 0):.2f}")
    print(f"Sortino Ratio:    {metrics.get('sortino_ratio', 0):.2f}")
    print(f"Max Drawdown:     {metrics.get('max_drawdown', 0)*100:.2f}%")
    print(f"\nTotal Trades:     {metrics.get('total_trades', 0)}")
    print(f"Win Rate:         {metrics.get('win_rate', 0)*100:.1f}%")
    print(f"Profit Factor:    {metrics.get('profit_factor', 0):.2f}")

    print("\n" + "=" * 60)

    return results


if __name__ == "__main__":
    results = run_baseline_experiment()
