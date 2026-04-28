"""
Backtest Metrics
================

Performance metrics and analytics for backtest results.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from scipy import stats


@dataclass
class BacktestMetrics:
    """
    Complete backtest metrics.

    Return Metrics:
        - total_return: Total return over period
        - annualized_return: CAGR
        - monthly_returns: Monthly return series

    Risk Metrics:
        - volatility: Annualized volatility
        - max_drawdown: Maximum peak-to-trough decline
        - avg_drawdown: Average drawdown
        - max_drawdown_duration: Longest drawdown period (days)

    Risk-Adjusted Returns:
        - sharpe_ratio: Return/volatility (annualized)
        - sortino_ratio: Return/downside_deviation
        - calmar_ratio: Return/max_drawdown
        - information_ratio: Excess return/tracking_error

    Trade Metrics:
        - total_trades: Number of trades
        - win_rate: Percentage of profitable trades
        - avg_win: Average winning trade
        - avg_loss: Average losing trade
        - profit_factor: Total wins / total losses
        - expectancy: Expected value per trade

    Statistical:
        - skewness: Return distribution skew
        - kurtosis: Return distribution kurtosis
        - var_95: Value at risk at 95% confidence
        - cvar_95: Conditional VaR at 95%
    """
    # Returns
    total_return: float
    annualized_return: float
    monthly_returns: pd.Series

    # Risk
    volatility: float
    max_drawdown: float
    avg_drawdown: float
    max_drawdown_duration: int

    # Risk-adjusted
    sharpe_ratio: float
    sortino_ratio: float
    calmar_ratio: float

    # Trades
    total_trades: int
    win_rate: float
    avg_win: float
    avg_loss: float
    profit_factor: float
    expectancy: float

    # Statistical
    skewness: float
    kurtosis: float
    var_95: float
    cvar_95: float

    # Optional with defaults (must be at the end)
    information_ratio: float = 0.0

    def to_dict(self) -> Dict:
        """Convert to dictionary."""
        return {
            "total_return": self.total_return,
            "annualized_return": self.annualized_return,
            "volatility": self.volatility,
            "max_drawdown": self.max_drawdown,
            "sharpe_ratio": self.sharpe_ratio,
            "sortino_ratio": self.sortino_ratio,
            "calmar_ratio": self.calmar_ratio,
            "total_trades": self.total_trades,
            "win_rate": self.win_rate,
            "profit_factor": self.profit_factor,
            "expectancy": self.expectancy,
            "var_95": self.var_95,
            "cvar_95": self.cvar_95,
        }

    def summary(self) -> str:
        """Generate formatted summary."""
        return f"""
Backtest Results Summary
========================

Returns:
  Total Return:        {self.total_return:>10.2%}
  Annualized Return:   {self.annualized_return:>10.2%}

Risk:
  Volatility:          {self.volatility:>10.2%}
  Max Drawdown:        {self.max_drawdown:>10.2%}
  Avg Drawdown:        {self.avg_drawdown:>10.2%}

Risk-Adjusted:
  Sharpe Ratio:        {self.sharpe_ratio:>10.2f}
  Sortino Ratio:       {self.sortino_ratio:>10.2f}
  Calmar Ratio:        {self.calmar_ratio:>10.2f}

Trading:
  Total Trades:        {self.total_trades:>10d}
  Win Rate:            {self.win_rate:>10.2%}
  Profit Factor:       {self.profit_factor:>10.2f}
  Expectancy:          ${self.expectancy:>10.2f}
"""


def compute_metrics(
    equity_curve: pd.DataFrame,
    trades: pd.DataFrame,
    initial_capital: float = 100000.0,
    risk_free_rate: float = 0.0,
    benchmark_returns: Optional[pd.Series] = None,
) -> BacktestMetrics:
    """
    Compute comprehensive backtest metrics.

    Args:
        equity_curve: DataFrame with total_equity column and datetime index
        trades: DataFrame with trade history (must have pnl column)
        initial_capital: Starting capital
        risk_free_rate: Annual risk-free rate (for Sharpe)
        benchmark_returns: Optional benchmark returns for Information Ratio

    Returns:
        BacktestMetrics object
    """
    if equity_curve.empty:
        raise ValueError("Equity curve is empty")

    equity = equity_curve["total_equity"]
    returns = equity.pct_change().dropna()

    # Time parameters
    n_periods = len(equity)
    periods_per_year = 24 * 365  # Hourly data
    years = n_periods / periods_per_year

    # Return metrics
    total_return = equity.iloc[-1] / initial_capital - 1
    annualized_return = (equity.iloc[-1] / initial_capital) ** (1 / years) - 1

    # Monthly returns
    monthly_returns = equity.resample("M").last().pct_change().dropna()

    # Risk metrics
    volatility = returns.std() * np.sqrt(periods_per_year)

    drawdowns = compute_drawdowns(equity)
    max_drawdown = drawdowns["drawdown"].max()
    avg_drawdown = drawdowns[drawdowns["drawdown"] < 0]["drawdown"].mean()
    max_dd_duration = compute_max_dd_duration(drawdowns)

    # Risk-adjusted returns
    excess_returns = returns - (risk_free_rate / periods_per_year)
    sharpe_ratio = (
        excess_returns.mean() * periods_per_year / volatility
        if volatility > 0 else 0.0
    )

    downside_returns = returns[returns < 0]
    downside_dev = (
        downside_returns.std() * np.sqrt(periods_per_year)
        if len(downside_returns) > 0 else 0.01
    )
    sortino_ratio = (
        annualized_return / downside_dev if downside_dev > 0 else 0.0
    )

    calmar_ratio = (
        annualized_return / max_drawdown if max_drawdown > 0 else 0.0
    )

    # Information ratio
    information_ratio = 0.0
    if benchmark_returns is not None:
        aligned_returns, aligned_bench = returns.align(benchmark_returns, join="inner")
        if len(aligned_returns) > 0:
            excess = aligned_returns - aligned_bench
            tracking_error = excess.std() * np.sqrt(periods_per_year)
            information_ratio = (
                excess.mean() * periods_per_year / tracking_error
                if tracking_error > 0 else 0.0
            )

    # Trade metrics
    total_trades = len(trades) if not trades.empty and "pnl" in trades.columns else 0

    if total_trades > 0 and "pnl" in trades.columns:
        pnls = trades["pnl"].dropna()
        winning = pnls[pnls > 0]
        losing = pnls[pnls < 0]

        win_rate = len(winning) / total_trades if total_trades > 0 else 0
        avg_win = winning.mean() if len(winning) > 0 else 0
        avg_loss = losing.mean() if len(losing) > 0 else 0
        profit_factor = (
            winning.sum() / abs(losing.sum())
            if len(losing) > 0 and losing.sum() != 0 else float("inf")
        )
        expectancy = pnls.mean()
    else:
        win_rate = 0.0
        avg_win = 0.0
        avg_loss = 0.0
        profit_factor = 0.0
        expectancy = 0.0

    # Statistical metrics
    skewness = float(stats.skew(returns)) if len(returns) > 2 else 0.0
    kurtosis = float(stats.kurtosis(returns)) if len(returns) > 3 else 0.0

    var_95 = np.percentile(returns, 5)
    cvar_95 = returns[returns <= var_95].mean()

    return BacktestMetrics(
        total_return=total_return,
        annualized_return=annualized_return,
        monthly_returns=monthly_returns,
        volatility=volatility,
        max_drawdown=max_drawdown,
        avg_drawdown=avg_drawdown,
        max_drawdown_duration=max_dd_duration,
        sharpe_ratio=sharpe_ratio,
        sortino_ratio=sortino_ratio,
        calmar_ratio=calmar_ratio,
        information_ratio=information_ratio,
        total_trades=total_trades,
        win_rate=win_rate,
        avg_win=avg_win,
        avg_loss=avg_loss,
        profit_factor=profit_factor,
        expectancy=expectancy,
        skewness=skewness,
        kurtosis=kurtosis,
        var_95=var_95,
        cvar_95=cvar_95,
    )


def compute_drawdowns(equity: pd.Series) -> pd.DataFrame:
    """
    Compute drawdown series.

    Args:
        equity: Equity series

    Returns:
        DataFrame with columns:
            - peak: Running peak
            - drawdown: Drawdown from peak (as %, negative)
            - duration: Drawdown duration in periods
    """
    peak = equity.expanding().max()
    drawdown = (equity - peak) / peak

    # Calculate drawdown duration
    in_drawdown = drawdown < 0
    duration = in_drawdown.astype(int)

    df = pd.DataFrame({
        "equity": equity,
        "peak": peak,
        "drawdown": drawdown,
        "in_drawdown": in_drawdown,
    })

    # Compute durations
    df["duration"] = 0
    current_duration = 0
    for i in range(len(df)):
        if df["in_drawdown"].iloc[i]:
            current_duration += 1
        else:
            current_duration = 0
        df.loc[df.index[i], "duration"] = current_duration

    return df


def compute_max_dd_duration(drawdowns: pd.DataFrame) -> int:
    """Compute maximum drawdown duration in periods."""
    return drawdowns["duration"].max()


def compute_rolling_metrics(
    returns: pd.Series,
    window: int = 168,  # 1 week for hourly
) -> pd.DataFrame:
    """
    Compute rolling performance metrics.

    Args:
        returns: Return series
        window: Rolling window size

    Returns:
        DataFrame with rolling sharpe, volatility, etc.
    """
    return pd.DataFrame({
        "rolling_sharpe": returns.rolling(window).mean() / returns.rolling(window).std() * np.sqrt(24 * 365),
        "rolling_vol": returns.rolling(window).std() * np.sqrt(24 * 365),
        "rolling_return": returns.rolling(window).sum(),
    })


def analyze_trades(trades: pd.DataFrame) -> Dict:
    """
    Detailed trade analysis.

    Args:
        trades: DataFrame with trades (must have pnl, entry_price, exit_price)

    Returns:
        Dict with trade statistics
    """
    if trades.empty or "pnl" not in trades.columns:
        return {}

    pnls = trades["pnl"].dropna()

    analysis = {
        "total_trades": len(pnls),
        "gross_profit": pnls[pnls > 0].sum(),
        "gross_loss": pnls[pnls < 0].sum(),
        "net_profit": pnls.sum(),
        "avg_trade": pnls.mean(),
        "median_trade": pnls.median(),
        "largest_win": pnls.max(),
        "largest_loss": pnls.min(),
        "avg_win": pnls[pnls > 0].mean() if len(pnls[pnls > 0]) > 0 else 0,
        "avg_loss": pnls[pnls < 0].mean() if len(pnls[pnls < 0]) > 0 else 0,
        "win_rate": (pnls > 0).sum() / len(pnls),
        "profit_factor": (
            pnls[pnls > 0].sum() / abs(pnls[pnls < 0].sum())
            if pnls[pnls < 0].sum() != 0 else float("inf")
        ),
    }

    # Consecutive wins/losses
    if len(pnls) > 0:
        win_streaks = []
        loss_streaks = []
        current_streak = 0
        is_win = None

        for pnl in pnls:
            if pnl > 0:
                if is_win == False:
                    loss_streaks.append(current_streak)
                    current_streak = 0
                is_win = True
                current_streak += 1
            elif pnl < 0:
                if is_win == True:
                    win_streaks.append(current_streak)
                    current_streak = 0
                is_win = False
                current_streak += 1

        # Add final streak
        if is_win == True:
            win_streaks.append(current_streak)
        elif is_win == False:
            loss_streaks.append(current_streak)

        analysis["max_consecutive_wins"] = max(win_streaks) if win_streaks else 0
        analysis["max_consecutive_losses"] = max(loss_streaks) if loss_streaks else 0
        analysis["avg_consecutive_wins"] = np.mean(win_streaks) if win_streaks else 0
        analysis["avg_consecutive_losses"] = np.mean(loss_streaks) if loss_streaks else 0

    return analysis


def print_metrics(metrics: BacktestMetrics) -> None:
    """Print formatted metrics."""
    print(metrics.summary())
