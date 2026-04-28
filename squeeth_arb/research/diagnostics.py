"""
Research Diagnostics
====================

Generates diagnostic plots and analysis for research outputs.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple
import numpy as np
import pandas as pd


@dataclass
class EquityCurveAnalysis:
    """Analysis of equity curve."""

    equity_curve: pd.DataFrame
    initial_capital: float = 100000.0

    def compute_statistics(self) -> Dict[str, Any]:
        """Compute equity curve statistics."""
        if self.equity_curve.empty:
            return {}

        equity = self.equity_curve["total_equity"]
        returns = equity.pct_change().dropna()

        stats = {
            "final_value": equity.iloc[-1],
            "total_return": (equity.iloc[-1] / self.initial_capital) - 1,
            "peak": equity.max(),
            "trough": equity.min(),
            "peak_to_trough": (equity.max() - equity.min()) / equity.max(),
            "avg_daily_return": returns.mean(),
            "std_daily_return": returns.std(),
            "skewness": returns.skew(),
            "kurtosis": returns.kurtosis(),
            "best_day": returns.max(),
            "worst_day": returns.min(),
            "positive_days": (returns > 0).sum(),
            "negative_days": (returns < 0).sum(),
            "win_rate_days": (returns > 0).sum() / len(returns),
        }

        return stats

    def find_drawdowns(self) -> pd.DataFrame:
        """Find all drawdown periods."""
        equity = self.equity_curve["total_equity"].values

        # Find peaks
        peaks = []
        peak_idx = []
        for i in range(1, len(equity) - 1):
            if equity[i] > equity[i-1] and equity[i] > equity[i+1]:
                peaks.append(equity[i])
                peak_idx.append(i)

        # Find troughs after peaks
        drawdowns = []
        for peak_i, peak_val in zip(peak_idx, peaks):
            # Find minimum after this peak
            trough_val = equity[peak_i:].min()
            trough_i = peak_i + equity[peak_i:].argmin()

            dd = (peak_val - trough_val) / peak_val
            if dd > 0.01:  # Only significant drawdowns
                drawdowns.append({
                    "start": self.equity_curve.index[peak_i],
                    "end": self.equity_curve.index[trough_i],
                    "peak_equity": peak_val,
                    "trough_equity": trough_val,
                    "drawdown_pct": dd,
                    "duration_bars": trough_i - peak_i,
                })

        return pd.DataFrame(drawdowns)

    def compute_rolling_metrics(
        self,
        window: int = 24,
    ) -> pd.DataFrame:
        """Compute rolling metrics."""
        equity = self.equity_curve["total_equity"]
        returns = equity.pct_change().dropna()

        rolling = pd.DataFrame({
            "rolling_return": returns.rolling(window).mean(),
            "rolling_vol": returns.rolling(window).std(),
            "rolling_sharpe": returns.rolling(window).mean() / returns.rolling(window).std(),
            "equity": equity,
        })

        return rolling

    def generate_summary(self) -> str:
        """Generate text summary."""
        stats = self.compute_statistics()
        drawdowns = self.find_drawdowns()

        summary = f"""
## Equity Curve Analysis

**Final Value**: ${stats.get('final_value', 0):,.2f}
**Total Return**: {stats.get('total_return', 0):.2%}
**Peak to Trough**: {stats.get('peak_to_trough', 0):.2%}

### Daily Statistics

| Metric | Value |
|--------|-------|
| Avg Daily Return | {stats.get('avg_daily_return', 0):.4%} |
| Std Daily Return | {stats.get('std_daily_return', 0):.4%} |
| Best Day | {stats.get('best_day', 0):.4%} |
| Worst Day | {stats.get('worst_day', 0):.4%} |
| Win Rate | {stats.get('win_rate_days', 0):.2%} |

### Drawdowns

Found {len(drawdowns)} significant drawdowns:
"""
        if not drawdowns.empty:
            for _, dd in drawdowns.nlargest(5, "drawdown_pct").iterrows():
                summary += f"\n- {dd['start']} to {dd['end']}: {dd['drawdown_pct']:.2%} ({dd['duration_bars']} bars)"

        return summary


@dataclass
class SignalDiagnostics:
    """Diagnostics for trading signals."""

    signals: pd.DataFrame
    threshold: float = 0.0

    def analyze_distribution(self) -> Dict[str, Any]:
        """Analyze signal distribution."""
        if self.signals.empty:
            return {}

        # Assuming signals have a 'z_score' or 'signal' column
        signal_col = None
        for col in ['z_score', 'signal', 'normalized_markup']:
            if col in self.signals.columns:
                signal_col = col
                break

        if signal_col is None:
            return {}

        signals = self.signals[signal_col].dropna()

        return {
            "mean": signals.mean(),
            "std": signals.std(),
            "min": signals.min(),
            "max": signals.max(),
            "skewness": signals.skew(),
            "kurtosis": signals.kurtosis(),
            "above_threshold": (signals.abs() > self.threshold).sum(),
            "above_threshold_pct": (signals.abs() > self.threshold).sum() / len(signals),
        }

    def compute_hit_rate(
        self,
        subsequent_returns: pd.Series,
        horizon: int = 1,
    ) -> Dict[str, Any]:
        """
        Compute signal hit rate.

        Args:
            subsequent_returns: Returns following each signal
            horizon: Number of periods to measure return

        Returns:
            Hit rate statistics
        """
        if self.signals.empty or len(subsequent_returns) == 0:
            return {}

        # Match signals with subsequent returns
        min_len = min(len(self.signals), len(subsequent_returns))
        signals = self.signals.iloc[:min_len]
        returns = subsequent_returns.iloc[:min_len]

        # Compute hit rate for long signals
        signal_col = None
        for col in ['z_score', 'signal', 'normalized_markup']:
            if col in signals.columns:
                signal_col = col
                break

        if signal_col is None:
            return {}

        long_signals = signals[signal_col] > self.threshold
        short_signals = signals[signal_col] < -self.threshold

        long_hits = (long_signals & (returns > 0)).sum()
        short_hits = (short_signals & (returns < 0)).sum()

        return {
            "long_signal_count": long_signals.sum(),
            "long_hit_count": long_hits,
            "long_hit_rate": long_hits / long_signals.sum() if long_signals.sum() > 0 else 0.0,
            "short_signal_count": short_signals.sum(),
            "short_hit_count": short_hits,
            "short_hit_rate": short_hits / short_signals.sum() if short_signals.sum() > 0 else 0.0,
            "total_hit_rate": (long_hits + short_hits) / (long_signals.sum() + short_signals.sum()) if (long_signals.sum() + short_signals.sum()) > 0 else 0.0,
        }

    def generate_autocorrelation(self, lags: int = 20) -> pd.Series:
        """Compute signal autocorrelation."""
        signal_col = None
        for col in ['z_score', 'signal', 'normalized_markup']:
            if col in self.signals.columns:
                signal_col = col
                break

        if signal_col is None:
            return pd.Series()

        signals = self.signals[signal_col].dropna()
        return [signals.autocorr(lag=i) for i in range(1, lags + 1)]


@dataclass
class ParameterSensitivity:
    """Analyze sensitivity to parameters."""

    results: List[Dict[str, Any]]

    def analyze_single_parameter(
        self,
        param_name: str,
        metric: str = "sharpe_ratio",
    ) -> pd.DataFrame:
        """
        Analyze sensitivity to a single parameter.

        Returns a DataFrame with parameter values and corresponding metrics.
        """
        data = []

        for result in self.results:
            params = result.get("params", {})
            metrics = result.get("metrics", {})

            if param_name in params and metric in metrics:
                data.append({
                    "param_value": params[param_name],
                    "metric_value": metrics[metric],
                })

        return pd.DataFrame(data).sort_values("param_value")

    def find_optimal_range(
        self,
        param_name: str,
        metric: str = "sharpe_ratio",
        percentile: float = 0.9,
    ) -> Tuple[float, float]:
        """
        Find the range of parameter values that produce top results.

        Args:
            param_name: Parameter to analyze
            metric: Metric to optimize
            percentile: Percentile for "top" results (0.9 = top 10%)

        Returns:
            (min_value, max_value) for optimal range
        """
        df = self.analyze_single_parameter(param_name, metric)

        if df.empty:
            return (0.0, 0.0)

        # Find threshold for top percentile
        threshold = df["metric_value"].quantile(percentile)

        # Get range of values above threshold
        top_values = df[df["metric_value"] >= threshold]["param_value"]

        return (top_values.min(), top_values.max())

    def generate_heatmap_data(
        self,
        param1: str,
        param2: str,
        metric: str = "sharpe_ratio",
    ) -> pd.DataFrame:
        """
        Generate data for heatmap visualization.

        Creates a pivot table of metric values across two parameters.
        """
        data = []

        for result in self.results:
            params = result.get("params", {})
            metrics = result.get("metrics", {})

            if param1 in params and param2 in params and metric in metrics:
                data.append({
                    param1: params[param1],
                    param2: params[param2],
                    "value": metrics[metric],
                })

        df = pd.DataFrame(data)

        if df.empty:
            return df

        # Create pivot table
        pivot = df.pivot(index=param1, columns=param2, values="value")

        return pivot


class DiagnosticsGenerator:
    """
    Generates comprehensive diagnostics for research outputs.
    """

    def __init__(
        self,
        backtest_results: Optional[Dict] = None,
        optimization_results: Optional[List[Dict]] = None,
    ):
        """
        Initialize diagnostics generator.

        Args:
            backtest_results: Results from backtest
            optimization_results: Results from optimization
        """
        self.backtest_results = backtest_results or {}
        self.optimization_results = optimization_results or []

    def generate_equity_diagnostics(self) -> EquityCurveAnalysis:
        """Generate equity curve diagnostics."""
        equity_curve = self.backtest_results.get("equity_curve")
        if equity_curve is None:
            raise ValueError("No equity curve in results")

        return EquityCurveAnalysis(
            equity_curve=equity_curve,
            initial_capital=self.backtest_results.get("initial_capital", 100000),
        )

    def generate_signal_diagnostics(
        self,
        threshold: float = 0.0,
    ) -> SignalDiagnostics:
        """Generate signal diagnostics."""
        # Extract signals from results or generate placeholder
        if "signal_history" in self.backtest_results:
            signals = pd.DataFrame(self.backtest_results["signal_history"])
        else:
            # Create placeholder
            signals = pd.DataFrame()

        return SignalDiagnostics(signals=signals, threshold=threshold)

    def generate_parameter_sensitivity(self) -> ParameterSensitivity:
        """Generate parameter sensitivity analysis."""
        return ParameterSensitivity(results=self.optimization_results)

    def generate_full_report(self) -> str:
        """Generate complete diagnostics report."""
        report = "# Diagnostics Report\n\n"
        report += f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"

        # Equity curve analysis
        try:
            equity_analysis = self.generate_equity_diagnostics()
            report += equity_analysis.generate_summary()
            report += "\n\n"
        except Exception as e:
            report += f"## Equity Curve Analysis\n\nError: {e}\n\n"

        # Signal diagnostics
        try:
            signal_diag = self.generate_signal_diagnostics()
            dist = signal_diag.analyze_distribution()
            if dist:
                report += "## Signal Distribution\n\n"
                report += f"| Metric | Value |\n"
                report += f"|--------|-------|\n"
                for key, value in dist.items():
                    if isinstance(value, float):
                        report += f"| {key} | {value:.4f} |\n"
                    else:
                        report += f"| {key} | {value} |\n"
                report += "\n"
        except Exception as e:
            report += f"## Signal Diagnostics\n\nError: {e}\n\n"

        # Parameter sensitivity
        if self.optimization_results:
            try:
                sensitivity = self.generate_parameter_sensitivity()

                # Analyze key parameters
                for param in ["entry_threshold", "exit_threshold"]:
                    df = sensitivity.analyze_single_parameter(param)
                    if not df.empty:
                        opt_range = sensitivity.find_optimal_range(param)
                        report += f"## {param} Sensitivity\n\n"
                        report += f"Optimal Range: [{opt_range[0]:.3f}, {opt_range[1]:.3f}]\n\n"
            except Exception as e:
                report += f"## Parameter Sensitivity\n\nError: {e}\n\n"

        return report

    def save_plots(self, output_dir: str) -> None:
        """
        Save diagnostic plots.

        Note: This requires matplotlib which may not be installed.
        """
        try:
            import matplotlib.pyplot as plt

            output_path = Path(output_dir)
            output_path.mkdir(parents=True, exist_ok=True)

            # Equity curve plot
            if "equity_curve" in self.backtest_results:
                equity = self.backtest_results["equity_curve"]
                plt.figure(figsize=(12, 6))
                plt.plot(equity.index, equity["total_equity"])
                plt.title("Equity Curve")
                plt.xlabel("Time")
                plt.ylabel("Equity ($)")
                plt.grid(True)
                plt.savefig(output_path / "equity_curve.png")
                plt.close()

        except ImportError:
            print("Matplotlib not available, skipping plots")
        except Exception as e:
            print(f"Error generating plots: {e}")
