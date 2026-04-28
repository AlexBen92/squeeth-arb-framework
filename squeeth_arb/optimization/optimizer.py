"""
Grid Search Optimizer
======================

Implements grid search optimization for strategy parameters.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Any, Optional, Callable, Tuple
from enum import Enum
import numpy as np
import pandas as pd
from pathlib import Path

from ..backtest.engine import BacktestEngine, BacktestConfig
from ..config import StrategyConfig
from ..signals.arb_signal import ArbSignalGenerator


class ObjectiveFunction(Enum):
    """Optimization objective."""
    SHARPE_RATIO = "sharpe_ratio"
    SORTINO_RATIO = "sortino_ratio"
    NET_PROFIT = "net_profit"
    RETURN = "return"
    CALMAR_RATIO = "calmar_ratio"
    WIN_RATE = "win_rate"
    PROFIT_FACTOR = "profit_factor"


@dataclass
class ParameterGrid:
    """
    Grid of parameters to search.

    Example:
        grid = ParameterGrid()
        grid.add_param("entry_threshold", [0.01, 0.015, 0.02])
        grid.add_param("exit_threshold", [0.003, 0.005, 0.01])
    """
    params: Dict[str, List[Any]] = field(default_factory=dict)

    def add_param(self, name: str, values: List[Any]) -> None:
        """Add a parameter to the grid."""
        self.params[name] = values

    def remove_param(self, name: str) -> None:
        """Remove a parameter from the grid."""
        self.params.pop(name, None)

    def size(self) -> int:
        """Calculate total number of combinations."""
        if not self.params:
            return 0
        size = 1
        for values in self.params.values():
            size *= len(values)
        return size

    def generate_combinations(self) -> List[Dict[str, Any]]:
        """Generate all parameter combinations."""
        if not self.params:
            return [{}]

        names = list(self.params.keys())
        value_lists = list(self.params.values())

        def recursive_generate(current_idx, current_combination):
            """Recursively generate combinations."""
            if current_idx >= len(names):
                return [current_combination.copy()]

            results = []
            for value in value_lists[current_idx]:
                current_combination[names[current_idx]] = value
                results.extend(recursive_generate(current_idx + 1, current_combination))
            return results

        return recursive_generate(0, {})

    def create_default_grid(self) -> "ParameterGrid":
        """Create a default parameter grid."""
        grid = ParameterGrid()
        grid.add_param("entry_threshold", [0.01, 0.015, 0.02, 0.025])
        grid.add_param("exit_threshold", [0.003, 0.005, 0.01])
        return grid


@dataclass
class OptimizationConfig:
    """Configuration for optimization run."""
    param_grid: ParameterGrid
    objective: ObjectiveFunction = ObjectiveFunction.SHARPE_RATIO
    maximize: bool = True
    cv_folds: int = 1  # Cross-validation folds (1 = no CV)
    validation_split: float = 0.2
    parallel_jobs: int = 1
    random_seed: int = 42

    # Constraints
    min_trades: int = 10
    max_drawdown_limit: float = 0.5
    sharpe_min: float = -1.0


@dataclass
class OptimizationResult:
    """Result of a single optimization run."""
    params: Dict[str, Any]
    metrics: Dict[str, float]
    objective_value: float
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "params": self.params,
            "metrics": self.metrics,
            "objective_value": self.objective_value,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass
class OptimizationSummary:
    """Summary of optimization results."""
    best_result: OptimizationResult
    all_results: List[OptimizationResult]
    total_runs: int
    successful_runs: int
    failed_runs: int
    computation_time: float

    def to_dataframe(self) -> pd.DataFrame:
        """Convert results to DataFrame."""
        rows = []
        for result in self.all_results:
            row = {
                **result.params,
                **result.metrics,
                "objective_value": result.objective_value,
            }
            rows.append(row)

        return pd.DataFrame(rows)

    def get_top_n(self, n: int = 10) -> List[OptimizationResult]:
        """Get top N results by objective value."""
        sorted_results = sorted(
            self.all_results,
            key=lambda x: x.objective_value,
            reverse=True,
        )
        return sorted_results[:n]

    def rank_by_metric(self, metric: str, top_n: int = 10) -> pd.DataFrame:
        """Rank results by a specific metric."""
        df = self.to_dataframe()
        if metric in df.columns:
            return df.nlargest(top_n, metric)
        return df.head(top_n)


class GridSearchOptimizer:
    """
    Grid search optimizer for strategy parameters.

    Searches over a parameter grid and finds the optimal configuration.
    """

    def __init__(
        self,
        data: pd.DataFrame,
        base_config: StrategyConfig,
    ):
        """
        Initialize optimizer.

        Args:
            data: Historical data for backtesting
            base_config: Base strategy configuration
        """
        self.data = data
        self.base_config = base_config
        self.results: List[OptimizationResult] = []

    def optimize(
        self,
        config: OptimizationConfig,
        progress_callback: Optional[Callable] = None,
    ) -> OptimizationSummary:
        """
        Run grid search optimization.

        Args:
            config: Optimization configuration
            progress_callback: Optional progress callback

        Returns:
            Optimization summary
        """
        import time
        start_time = time.time()

        combinations = config.param_grid.generate_combinations()
        total_runs = len(combinations)

        successful = 0
        failed = 0

        for i, params in enumerate(combinations):
            try:
                result = self._evaluate_params(params, config)

                # Check constraints
                if self._check_constraints(result, config):
                    self.results.append(result)
                    successful += 1
                else:
                    failed += 1

                if progress_callback:
                    progress_callback(i + 1, total_runs)

            except Exception as e:
                failed += 1
                print(f"Error evaluating {params}: {e}")

        computation_time = time.time() - start_time

        # Find best result
        if self.results:
            best = max(
                self.results,
                key=lambda x: x.objective_value if config.maximize else -x.objective_value,
            )
        else:
            best = None

        return OptimizationSummary(
            best_result=best,
            all_results=self.results,
            total_runs=total_runs,
            successful_runs=successful,
            failed_runs=failed,
            computation_time=computation_time,
        )

    def _evaluate_params(
        self,
        params: Dict[str, Any],
        config: OptimizationConfig,
    ) -> OptimizationResult:
        """Evaluate a single parameter combination."""
        # Update config with params
        entry_threshold = params.get("entry_threshold", self.base_config.signal.entry_threshold)
        exit_threshold = params.get("exit_threshold", self.base_config.signal.exit_threshold)

        # Create backtest config
        bt_config = BacktestConfig(
            start_date=self.data.index.min(),
            end_date=self.data.index.max(),
            initial_capital=100000,
            entry_threshold=entry_threshold,
            exit_threshold=exit_threshold,
            fee_rate=self.base_config.costs.taker_fee,
            gas_cost_usd=self.base_config.costs.gas_cost_usd,
            slippage_bps=self.base_config.costs.slippage_bps,
            max_position=self.base_config.position.max_position_size,
            leverage_limit=self.base_config.position.max_leverage,
        )

        # Create signal generator
        signal_gen = ArbSignalGenerator(
            entry_threshold=entry_threshold,
            exit_threshold=exit_threshold,
        )

        # Run backtest
        engine = BacktestEngine(bt_config)
        results = engine.run(self.data, signal_gen)

        # Extract objective value
        objective_value = self._extract_objective(
            results["metrics"],
            config.objective,
        )

        return OptimizationResult(
            params=params,
            metrics=results["metrics"],
            objective_value=objective_value,
        )

    def _extract_objective(
        self,
        metrics: Dict[str, float],
        objective: ObjectiveFunction,
    ) -> float:
        """Extract objective value from metrics."""
        return metrics.get(objective.value, 0.0)

    def _check_constraints(
        self,
        result: OptimizationResult,
        config: OptimizationConfig,
    ) -> bool:
        """Check if result satisfies constraints."""
        metrics = result.metrics

        if metrics.get("total_trades", 0) < config.min_trades:
            return False

        if metrics.get("max_drawdown", 1.0) > config.max_drawdown_limit:
            return False

        if metrics.get("sharpe_ratio", -999) < config.sharpe_min:
            return False

        return True

    def save_results(
        self,
        output_path: Path,
        summary: OptimizationSummary,
    ) -> None:
        """Save optimization results to file."""
        output_path = Path(output_path)
        output_path.mkdir(parents=True, exist_ok=True)

        # Save DataFrame
        df = summary.to_dataframe()
        df.to_csv(output_path / "results.csv", index=False)

        # Save best params
        if summary.best_result:
            import json
            with open(output_path / "best_params.json", "w") as f:
                json.dump(summary.best_result.to_dict(), f, indent=2)

        # Save summary
        summary_dict = {
            "total_runs": summary.total_runs,
            "successful_runs": summary.successful_runs,
            "failed_runs": summary.failed_runs,
            "computation_time": summary.computation_time,
        }
        with open(output_path / "summary.json", "w") as f:
            json.dump(summary_dict, f, indent=2)


def run_optimization(
    data: pd.DataFrame,
    config: StrategyConfig,
    param_grid: Optional[ParameterGrid] = None,
    objective: ObjectiveFunction = ObjectiveFunction.SHARPE_RATIO,
    progress_callback: Optional[Callable] = None,
) -> OptimizationSummary:
    """
    Convenience function to run optimization.

    Args:
        data: Historical data
        config: Strategy configuration
        param_grid: Parameter grid (default if None)
        objective: Optimization objective
        progress_callback: Progress callback

    Returns:
        Optimization summary
    """
    if param_grid is None:
        param_grid = ParameterGrid().create_default_grid()

    opt_config = OptimizationConfig(
        param_grid=param_grid,
        objective=objective,
    )

    optimizer = GridSearchOptimizer(data, config)
    return optimizer.optimize(opt_config, progress_callback)
