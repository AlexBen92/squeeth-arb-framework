#!/usr/bin/env python3
"""
ArbitrageX Research Runner
==========================

Complete research workflow for Squeeth arbitrage strategies.

Usage:
    python run_research.py --preset balanced --optimize
    python run_research.py --preset conservative --backtest-only
    python run_research.py --custom-entry 0.02 --custom-exit 0.01
"""

import argparse
import sys
from pathlib import Path
from datetime import datetime
import pandas as pd
import numpy as np

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from squeeth_arb.config import load_preset, get_config_loader
from squeeth_arb.data import MockPowerPerpProvider
from squeeth_arb.models.heston import HestonPricer
from squeeth_arb.models.egarch import EGARCHForecaster
from squeeth_arb.models.fusion import create_fusion_engine
from squeeth_arb.signals.arb_signal import ArbSignalGenerator
from squeeth_arb.backtest.engine import BacktestEngine, BacktestConfig
from squeeth_arb.optimization import run_optimization as run_grid_search, ParameterGrid, ObjectiveFunction
from squeeth_arb.research import BacktestReport, OptimizationReport, ResearchReport
from squeeth_arb.risk import RiskManager, RiskLimits


def generate_data(
    start_date: str = "2024-01-01",
    end_date: str = "2024-12-31",
    eth_start_price: float = 3000.0,
    seed: int = 42,
) -> pd.DataFrame:
    """Generate mock data for backtesting."""
    provider = MockPowerPerpProvider(
        eth_start_price=eth_start_price,
        seed=seed,
    )

    start = pd.to_datetime(start_date)
    end = pd.to_datetime(end_date)

    # Generate price data
    squeeth_data = provider.fetch_power_perp_price(start, end, interval="1h")
    eth_data = provider.fetch_ohlcv("ETHUSDT", start, end, interval="1h")

    # Merge data
    data = pd.DataFrame({
        "eth_price": eth_data["close"],
        "squeeth_price": squeeth_data["price"],
    })

    # Compute initial theoretical prices using simple model
    data["theoretical_price"] = data["eth_price"] ** 2 / eth_start_price ** 2 * 0.01

    # Add some noise/mispricing to create trading opportunities
    np.random.seed(seed)
    noise = np.random.normal(0, 0.005, len(data))
    data["squeeth_price"] *= (1 + noise)

    # Compute variance proxy
    returns = data["eth_price"].pct_change()
    data["variance"] = (returns.rolling(24).std() ** 2) * 8760  # Annualized
    data["volatility"] = np.sqrt(data["variance"])

    return data.dropna()


def run_single_backtest(
    data: pd.DataFrame,
    preset_name: str = "balanced",
    custom_params: dict = None,
) -> dict:
    """Run a single backtest with given parameters."""
    # Load config
    config = load_preset(preset_name)

    # Apply custom params if provided
    if custom_params:
        for key, value in custom_params.items():
            if hasattr(config.signal, key):
                setattr(config.signal, key, value)

    # Create signal generator
    signal_gen = ArbSignalGenerator(
        entry_threshold=config.signal.entry_threshold,
        exit_threshold=config.signal.exit_threshold,
    )

    # Create backtest config
    bt_config = BacktestConfig(
        start_date=data.index.min(),
        end_date=data.index.max(),
        initial_capital=config.position.max_position_size * 2000,  # Scale capital
        max_position=config.position.max_position_size,
        leverage_limit=config.position.max_leverage,
        fee_rate=config.costs.taker_fee,
        gas_cost_usd=config.costs.gas_cost_usd,
        slippage_bps=config.costs.slippage_bps,
        entry_threshold=config.signal.entry_threshold,
        exit_threshold=config.signal.exit_threshold,
    )

    # Run backtest
    engine = BacktestEngine(bt_config)
    results = engine.run(data, signal_gen)

    return {
        "config": config,
        "results": results,
        "preset_name": preset_name,
    }


def compare_presets(data: pd.DataFrame) -> list:
    """Compare all three preset configurations."""
    presets = ["conservative", "balanced", "aggressive"]
    results = []

    for preset in presets:
        print(f"\n{'='*50}")
        print(f"Running {preset} preset...")
        print('='*50)

        result = run_single_backtest(data, preset)
        results.append(result)

        # Print summary
        metrics = result["results"]["metrics"]
        print(f"\n{preset.upper()} Results:")
        print(f"  Total Return: {metrics.get('total_return', 0):.2%}")
        print(f"  Sharpe Ratio: {metrics.get('sharpe_ratio', 0):.2f}")
        print(f"  Max Drawdown: {metrics.get('max_drawdown', 0):.2%}")
        print(f"  Win Rate: {metrics.get('win_rate', 0):.2%}")
        print(f"  Total Trades: {metrics.get('total_trades', 0)}")

    return results


def run_optimization(
    data: pd.DataFrame,
    preset_name: str = "balanced",
) -> dict:
    """Run parameter optimization."""
    config = load_preset(preset_name)

    # Create parameter grid
    param_grid = ParameterGrid()
    param_grid.add_param("entry_threshold", [0.01, 0.015, 0.02, 0.025])
    param_grid.add_param("exit_threshold", [0.003, 0.005, 0.01])

    print(f"\nOptimizing {preset_name} preset...")
    print(f"Grid size: {param_grid.size()} combinations")

    # Run optimization
    summary = run_grid_search(
        data=data,
        config=config,
        param_grid=param_grid,
        objective=ObjectiveFunction.SHARPE_RATIO,
    )

    return {
        "config": config,
        "summary": summary,
        "preset_name": preset_name,
    }


def generate_report(
    backtest_results: list,
    optimization_results: list = None,
    output_dir: str = "reports",
) -> None:
    """Generate comprehensive research report."""
    report = ResearchReport(
        title="ArbitrageX Research Report",
        description="Squeeth Power Perpetual Arbitrage Strategy Research",
    )

    # Add backtest reports
    for result in backtest_results:
        bt_result = result["results"]
        bt_config = result["config"]

        bt_report = BacktestReport(
            strategy_name=result["preset_name"],
            config=bt_config.to_dict(),
            total_return=bt_result.get("total_return", 0),
            annualized_return=bt_result["metrics"].get("annualized_return", 0),
            sharpe_ratio=bt_result["metrics"].get("sharpe_ratio", 0),
            sortino_ratio=bt_result["metrics"].get("sortino_ratio", 0),
            calmar_ratio=bt_result["metrics"].get("calmar_ratio", 0),
            max_drawdown=bt_result["metrics"].get("max_drawdown", 0),
            volatility=bt_result["metrics"].get("volatility", 0),
            total_trades=bt_result["metrics"].get("total_trades", 0),
            winning_trades=bt_result["metrics"].get("winning_trades", 0),
            losing_trades=bt_result["metrics"].get("losing_trades", 0),
            win_rate=bt_result["metrics"].get("win_rate", 0),
            avg_trade_pnl=bt_result["metrics"].get("avg_trade_pnl", 0),
            initial_capital=bt_config.position.max_position_size * 2000,
            final_capital=bt_result.get("final_capital", 0),
            equity_curve=bt_result.get("equity_curve"),
            trades_df=bt_result.get("trades"),
        )

        report.add_backtest(bt_report)

    # Add optimization reports
    if optimization_results:
        for result in optimization_results:
            summary = result["summary"]
            opt_report = OptimizationReport(
                strategy_name=result["preset_name"],
                best_params=summary.best_result.params if summary.best_result else {},
                best_score=summary.best_result.objective_value if summary.best_result else 0,
                all_results=[r.to_dict() for r in summary.all_results],
                total_runs=summary.total_runs,
                successful_runs=summary.successful_runs,
                computation_time=summary.computation_time,
            )
            report.add_optimization(opt_report)

    # Add comparison table
    comparison_text = "\n## Strategy Comparison\n\n"
    comparison_text += "| Strategy | Return | Sharpe | Max DD | Win Rate | Trades |\n"
    comparison_text += "|----------|--------|--------|--------|----------|--------|\n"

    for result in backtest_results:
        metrics = result["results"]["metrics"]
        comparison_text += (
            f"| {result['preset_name'].title()} | "
            f"{metrics.get('total_return', 0):.2%} | "
            f"{metrics.get('sharpe_ratio', 0):.2f} | "
            f"{metrics.get('max_drawdown', 0):.2%} | "
            f"{metrics.get('win_rate', 0):.2%} | "
            f"{metrics.get('total_trades', 0)} |\n"
        )

    report.add_section(comparison_text)

    # Save report
    output_path = Path(output_dir) / f"research_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
    report.save(output_path)

    print(f"\n{'='*50}")
    print(f"Report saved to: {output_path}")
    print('='*50)


def main():
    parser = argparse.ArgumentParser(description="ArbitrageX Research Runner")
    parser.add_argument("--preset", type=str, default="balanced",
                        choices=["conservative", "balanced", "aggressive"],
                        help="Strategy preset to use")
    parser.add_argument("--backtest-only", action="store_true",
                        help="Only run backtest, no optimization")
    parser.add_argument("--optimize", action="store_true",
                        help="Run parameter optimization")
    parser.add_argument("--compare-all", action="store_true",
                        help="Compare all three presets")
    parser.add_argument("--custom-entry", type=float,
                        help="Custom entry threshold")
    parser.add_argument("--custom-exit", type=float,
                        help="Custom exit threshold")
    parser.add_argument("--start-date", type=str, default="2024-01-01",
                        help="Backtest start date")
    parser.add_argument("--end-date", type=str, default="2024-12-31",
                        help="Backtest end date")
    parser.add_argument("--output-dir", type=str, default="reports",
                        help="Output directory for reports")

    args = parser.parse_args()

    print("="*60)
    print("ArbitrageX Research Runner")
    print("="*60)
    print(f"Start Date: {args.start_date}")
    print(f"End Date: {args.end_date}")
    print(f"Output: {args.output_dir}")
    print("="*60)

    # Generate data
    print("\nGenerating data...")
    data = generate_data(args.start_date, args.end_date)
    print(f"Generated {len(data)} data points")

    backtest_results = []
    optimization_results = []

    if args.compare_all:
        # Compare all presets
        backtest_results = compare_presets(data)

    else:
        # Single preset
        custom_params = {}
        if args.custom_entry:
            custom_params["entry_threshold"] = args.custom_entry
        if args.custom_exit:
            custom_params["exit_threshold"] = args.custom_exit

        result = run_single_backtest(data, args.preset, custom_params or None)
        backtest_results.append(result)

        # Print results
        metrics = result["results"]["metrics"]
        print(f"\n{'='*50}")
        print(f"BACKTEST RESULTS: {args.preset.upper()}")
        print('='*50)
        print(f"Total Return:     {metrics.get('total_return', 0):.2%}")
        print(f"Sharpe Ratio:     {metrics.get('sharpe_ratio', 0):.2f}")
        print(f"Sortino Ratio:    {metrics.get('sortino_ratio', 0):.2f}")
        print(f"Max Drawdown:     {metrics.get('max_drawdown', 0):.2%}")
        print(f"Win Rate:         {metrics.get('win_rate', 0):.2%}")
        print(f"Total Trades:     {metrics.get('total_trades', 0)}")
        print(f"Final Capital:    ${result['results'].get('final_capital', 0):,.2f}")
        print('='*50)

        # Run optimization if requested
        if args.optimize:
            opt_result = run_optimization(data, args.preset)
            optimization_results.append(opt_result)

            # Print optimization summary
            summary = opt_result["summary"]
            print(f"\n{'='*50}")
            print("OPTIMIZATION RESULTS")
            print('='*50)
            if summary.best_result:
                print(f"Best Sharpe: {summary.best_result.objective_value:.2f}")
                print(f"Best Params:")
                for key, value in summary.best_result.params.items():
                    print(f"  {key}: {value}")
            print(f"Total Runs: {summary.total_runs}")
            print(f"Successful: {summary.successful_runs}")
            print('='*50)

    # Generate report
    generate_report(backtest_results, optimization_results, args.output_dir)

    print("\nResearch complete!")


if __name__ == "__main__":
    main()
