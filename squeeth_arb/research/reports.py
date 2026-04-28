"""
Research Reports
================

Generates formatted reports for research outputs.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Dict, Any, Optional
import pandas as pd
import numpy as np
from pathlib import Path


@dataclass
class BacktestReport:
    """Comprehensive backtest report."""

    # Metadata
    strategy_name: str
    run_timestamp: datetime = field(default_factory=datetime.now)
    config: Dict[str, Any] = field(default_factory=dict)

    # Performance metrics
    total_return: float = 0.0
    annualized_return: float = 0.0
    sharpe_ratio: float = 0.0
    sortino_ratio: float = 0.0
    calmar_ratio: float = 0.0
    max_drawdown: float = 0.0
    volatility: float = 0.0

    # Trade metrics
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    win_rate: float = 0.0
    avg_trade_pnl: float = 0.0
    median_trade_pnl: float = 0.0
    best_trade: float = 0.0
    worst_trade: float = 0.0
    profit_factor: float = 0.0

    # Capital metrics
    initial_capital: float = 100000.0
    final_capital: float = 100000.0
    peak_capital: float = 100000.0

    # Data
    equity_curve: Optional[pd.DataFrame] = None
    trades_df: Optional[pd.DataFrame] = None

    def to_dataframe(self) -> pd.DataFrame:
        """Convert key metrics to DataFrame."""
        data = {
            "Metric": [
                "Total Return",
                "Annualized Return",
                "Sharpe Ratio",
                "Sortino Ratio",
                "Calmar Ratio",
                "Max Drawdown",
                "Volatility",
                "Total Trades",
                "Win Rate",
                "Avg Trade PnL",
                "Profit Factor",
                "Initial Capital",
                "Final Capital",
            ],
            "Value": [
                f"{self.total_return:.2%}",
                f"{self.annualized_return:.2%}",
                f"{self.sharpe_ratio:.2f}",
                f"{self.sortino_ratio:.2f}",
                f"{self.calmar_ratio:.2f}",
                f"{self.max_drawdown:.2%}",
                f"{self.volatility:.2%}",
                self.total_trades,
                f"{self.win_rate:.2%}",
                f"${self.avg_trade_pnl:,.2f}",
                f"{self.profit_factor:.2f}",
                f"${self.initial_capital:,.0f}",
                f"${self.final_capital:,.0f}",
            ],
        }
        return pd.DataFrame(data)

    def to_markdown(self) -> str:
        """Generate markdown report."""
        md = f"""
# Backtest Report: {self.strategy_name}

**Run Date**: {self.run_timestamp.strftime("%Y-%m-%d %H:%M:%S")}

## Summary

| Metric | Value |
|--------|-------|
| Total Return | {self.total_return:.2%} |
| Annualized Return | {self.annualized_return:.2%} |
| Sharpe Ratio | {self.sharpe_ratio:.2f} |
| Sortino Ratio | {self.sortino_ratio:.2f} |
| Calmar Ratio | {self.calmar_ratio:.2f} |
| Max Drawdown | {self.max_drawdown:.2%} |
| Volatility | {self.volatility:.2%} |

## Trading Statistics

| Metric | Value |
|--------|-------|
| Total Trades | {self.total_trades} |
| Winning Trades | {self.winning_trades} |
| Losing Trades | {self.losing_trades} |
| Win Rate | {self.win_rate:.2%} |
| Avg Trade PnL | ${self.avg_trade_pnl:,.2f} |
| Median Trade PnL | ${self.median_trade_pnl:,.2f} |
| Best Trade | ${self.best_trade:,.2f} |
| Worst Trade | ${self.worst_trade:,.2f} |
| Profit Factor | {self.profit_factor:.2f} |

## Capital

| Stage | Value |
|-------|-------|
| Initial | ${self.initial_capital:,.0f} |
| Final | ${self.final_capital:,.0f} |
| Peak | ${self.peak_capital:,.0f} |

## Configuration

```yaml
{self._format_config()}
```
"""
        return md

    def _format_config(self) -> str:
        """Format config as YAML string."""
        lines = []
        for key, value in self.config.items():
            if isinstance(value, dict):
                lines.append(f"{key}:")
                for k, v in value.items():
                    lines.append(f"  {k}: {v}")
            else:
                lines.append(f"{key}: {value}")
        return "\n".join(lines)

    def save(self, output_dir: Path) -> None:
        """Save report to directory."""
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        # Save markdown
        with open(output_dir / "report.md", "w") as f:
            f.write(self.to_markdown())

        # Save metrics
        self.to_dataframe().to_csv(output_dir / "metrics.csv", index=False)

        # Save equity curve
        if self.equity_curve is not None:
            self.equity_curve.to_csv(output_dir / "equity_curve.csv")

        # Save trades
        if self.trades_df is not None:
            self.trades_df.to_csv(output_dir / "trades.csv")


@dataclass
class OptimizationReport:
    """Report from parameter optimization."""

    strategy_name: str
    optimization_method: str = "grid_search"
    run_timestamp: datetime = field(default_factory=datetime.now)

    # Results
    best_params: Dict[str, Any] = field(default_factory=dict)
    best_score: float = 0.0
    all_results: List[Dict] = field(default_factory=list)

    # Statistics
    total_runs: int = 0
    successful_runs: int = 0
    computation_time: float = 0.0

    def to_dataframe(self) -> pd.DataFrame:
        """Convert results to DataFrame."""
        if not self.all_results:
            return pd.DataFrame()

        rows = []
        for result in self.all_results:
            row = {
                **result.get("params", {}),
                **result.get("metrics", {}),
                "objective_value": result.get("objective_value", 0.0),
            }
            rows.append(row)

        return pd.DataFrame(rows)

    def get_top_n(self, n: int = 10) -> pd.DataFrame:
        """Get top N results."""
        df = self.to_dataframe()
        if df.empty:
            return df

        return df.nlargest(n, "objective_value")

    def to_markdown(self) -> str:
        """Generate markdown report."""
        top_5 = self.get_top_n(5)

        md = f"""
# Optimization Report: {self.strategy_name}

**Method**: {self.optimization_method}
**Run Date**: {self.run_timestamp.strftime("%Y-%m-%d %H:%M:%S")}

## Best Parameters

```json
{self._format_params(self.best_params)}
```

**Best Score**: {self.best_score:.4f}

## Statistics

| Metric | Value |
|--------|-------|
| Total Runs | {self.total_runs} |
| Successful | {self.successful_runs} |
| Success Rate | {self.successful_runs/max(self.total_runs,1):.1%} |
| Computation Time | {self.computation_time:.1f}s |

## Top 5 Configurations

{top_5.to_markdown(index=False)}
"""
        return md

    def _format_params(self, params: Dict) -> str:
        """Format params as JSON string."""
        import json
        return json.dumps(params, indent=2)

    def save(self, output_dir: Path) -> None:
        """Save report to directory."""
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        # Save markdown
        with open(output_dir / "optimization_report.md", "w") as f:
            f.write(self.to_markdown())

        # Save all results
        self.to_dataframe().to_csv(output_dir / "all_results.csv", index=False)


@dataclass
class ComparisonTable:
    """Compare multiple strategies or configurations."""

    name: str = "Strategy Comparison"
    results: List[Dict[str, Any]] = field(default_factory=list)
    primary_metric: str = "sharpe_ratio"

    def to_dataframe(self) -> pd.DataFrame:
        """Generate comparison DataFrame."""
        if not self.results:
            return pd.DataFrame()

        rows = []
        for i, result in enumerate(self.results):
            row = {
                "Rank": i + 1,
                "Strategy": result.get("name", f"Strategy_{i}"),
                **result.get("metrics", {}),
            }
            rows.append(row)

        df = pd.DataFrame(rows)

        # Sort by primary metric
        if self.primary_metric in df.columns:
            df = df.sort_values(self.primary_metric, ascending=False)
            df["Rank"] = range(1, len(df) + 1)

        return df

    def to_markdown(self) -> str:
        """Generate markdown table."""
        df = self.to_dataframe()

        if df.empty:
            return "# No results to compare\n"

        # Select key columns
        key_cols = ["Rank", "Strategy", "total_return", "sharpe_ratio",
                    "max_drawdown", "win_rate", "total_trades"]

        available_cols = [c for c in key_cols if c in df.columns]

        # Format for display
        display_df = df[available_cols].copy()

        # Format percentages and decimals
        if "total_return" in display_df.columns:
            display_df["total_return"] = display_df["total_return"].apply(lambda x: f"{x:.2%}")
        if "max_drawdown" in display_df.columns:
            display_df["max_drawdown"] = display_df["max_drawdown"].apply(lambda x: f"{x:.2%}")
        if "win_rate" in display_df.columns:
            display_df["win_rate"] = display_df["win_rate"].apply(lambda x: f"{x:.2%}")
        if "sharpe_ratio" in display_df.columns:
            display_df["sharpe_ratio"] = display_df["sharpe_ratio"].apply(lambda x: f"{x:.2f}")

        # Rename columns
        display_df.columns = [c.replace("_", " ").title() for c in display_df.columns]

        return f"# {self.name}\n\n{display_df.to_markdown(index=False)}"

    def rank_by_metric(self, metric: str) -> pd.DataFrame:
        """Rank strategies by specific metric."""
        df = self.to_dataframe()

        if metric in df.columns:
            return df.sort_values(metric, ascending=False)

        return df


class ResearchReport:
    """Complete research report combining all outputs."""

    def __init__(
        self,
        title: str,
        author: str = "",
        description: str = "",
    ):
        self.title = title
        self.author = author
        self.description = description
        self.sections: List[str] = []
        self.backtest_reports: List[BacktestReport] = []
        self.optimization_reports: List[OptimizationReport] = []

    def add_backtest(self, report: BacktestReport) -> None:
        """Add backtest report."""
        self.backtest_reports.append(report)

    def add_optimization(self, report: OptimizationReport) -> None:
        """Add optimization report."""
        self.optimization_reports.append(report)

    def add_section(self, content: str) -> None:
        """Add custom section."""
        self.sections.append(content)

    def generate(self) -> str:
        """Generate complete markdown report."""
        md = f"""# {self.title}

{"**Author**: " + self.author if self.author else ""}
{"**Description**: " + self.description if self.description else ""}
**Generated**: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

---

"""

        # Add custom sections
        for section in self.sections:
            md += section + "\n\n"

        # Add backtest reports
        if self.backtest_reports:
            md += "## Backtest Results\n\n"
            for report in self.backtest_reports:
                md += report.to_markdown() + "\n\n---\n\n"

        # Add optimization reports
        if self.optimization_reports:
            md += "## Optimization Results\n\n"
            for report in self.optimization_reports:
                md += report.to_markdown() + "\n\n---\n\n"

        return md

    def save(self, output_path: Path) -> None:
        """Save complete report."""
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, "w") as f:
            f.write(self.generate())

        # Also save individual reports
        base_dir = output_path.parent / output_path.stem
        base_dir.mkdir(exist_ok=True)

        for i, report in enumerate(self.backtest_reports):
            report.save(base_dir / f"backtest_{i}")

        for i, report in enumerate(self.optimization_reports):
            report.save(base_dir / f"optimization_{i}")
