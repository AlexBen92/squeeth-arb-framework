"""
Multi-Objective Optimization
============================

Ranking strategies using multiple metrics simultaneously.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
from enum import Enum
import numpy as np
import pandas as pd


class RankingMethod(Enum):
    """Method for ranking strategies."""
    SHARPE_PRIMARY = "sharpe_primary"           # Sharpe first, then others
    WEIGHTED_SCORE = "weighted_score"           # Custom weighted average
    PARETO = "pareto"                           # Pareto frontier
    UCB = "ucb"                                 # Upper Confidence Bound
    RISK_ADJUSTED = "risk_adjusted"             # Risk-adjusted return


@dataclass
class MetricWeights:
    """Weights for multi-metric scoring."""
    sharpe_ratio: float = 0.4
    sortino_ratio: float = 0.2
    total_return: float = 0.15
    max_drawdown: float = -0.15  # Negative because lower is better
    win_rate: float = 0.1

    def normalize(self) -> "MetricWeights":
        """Normalize weights to sum to 1."""
        total = (
            self.sharpe_ratio + self.sortino_ratio +
            self.total_return + abs(self.max_drawdown) + self.win_rate
        )
        return MetricWeights(
            sharpe_ratio=self.sharpe_ratio / total,
            sortino_ratio=self.sortino_ratio / total,
            total_return=self.total_return / total,
            max_drawdown=self.max_drawdown / total,
            win_rate=self.win_rate / total,
        )


@dataclass
class StrategyRank:
    """Ranking information for a strategy."""
    params: Dict
    metrics: Dict
    score: float
    rank: int
    strengths: List[str]
    weaknesses: List[str]


class MultiObjectiveOptimizer:
    """
    Ranks strategies using multiple objectives.

    Handles trade-offs between:
    - Return vs Risk
    - Win rate vs Profit per trade
    - Sharpe vs Drawdown
    """

    def __init__(
        self,
        weights: Optional[MetricWeights] = None,
        method: RankingMethod = RankingMethod.WEIGHTED_SCORE,
    ):
        """
        Initialize multi-objective optimizer.

        Args:
            weights: Metric weights (default if None)
            method: Ranking method
        """
        self.weights = (weights or MetricWeights()).normalize()
        self.method = method

    def rank(
        self,
        results: List[Dict],
        return_df: bool = True,
    ) -> Tuple[List[StrategyRank], Optional[pd.DataFrame]]:
        """
        Rank strategies by multiple objectives.

        Args:
            results: List of strategy results with metrics
            return_df: Also return DataFrame

        Returns:
            List of StrategyRank and optional DataFrame
        """
        if not results:
            return [], None

        scores = []
        ranks = []

        for i, result in enumerate(results):
            score = self._compute_score(result)
            scores.append(score)

            # Analyze strengths and weaknesses
            strengths, weaknesses = self._analyze_profile(result)

            ranks.append(StrategyRank(
                params=result.get("params", {}),
                metrics=result.get("metrics", {}),
                score=score,
                rank=0,  # Will be filled
                strengths=strengths,
                weaknesses=weaknesses,
            ))

        # Sort by score
        ranks.sort(key=lambda x: x.score, reverse=True)
        for i, rank in enumerate(ranks):
            rank.rank = i + 1

        if return_df:
            df_data = []
            for rank in ranks:
                row = {
                    "rank": rank.rank,
                    "score": rank.score,
                    **rank.params,
                    **rank.metrics,
                    "strengths": ", ".join(rank.strengths),
                    "weaknesses": ", ".join(rank.weaknesses),
                }
                df_data.append(row)

            df = pd.DataFrame(df_data)
            return ranks, df

        return ranks, None

    def _compute_score(self, result: Dict) -> float:
        """Compute composite score."""
        metrics = result.get("metrics", {})

        if self.method == RankingMethod.WEIGHTED_SCORE:
            return self._weighted_score(metrics)
        elif self.method == RankingMethod.SHARPE_PRIMARY:
            return self._sharpe_primary_score(metrics)
        elif self.method == RankingMethod.RISK_ADJUSTED:
            return self._risk_adjusted_score(metrics)
        else:
            return self._weighted_score(metrics)

    def _weighted_score(self, metrics: Dict) -> float:
        """Compute weighted score."""
        # Normalize metrics to 0-1 scale for comparison
        sharpe = self._normalize_metric(metrics, "sharpe_ratio", 0, 3)
        sortino = self._normalize_metric(metrics, "sortino_ratio", 0, 4)
        ret = self._normalize_metric(metrics, "total_return", -0.5, 2)
        dd = self._normalize_metric(metrics, "max_drawdown", 0.5, 0, reverse=True)
        win_rate = self._normalize_metric(metrics, "win_rate", 0, 1)

        score = (
            self.weights.sharpe_ratio * sharpe +
            self.weights.sortino_ratio * sortino +
            self.weights.total_return * ret +
            abs(self.weights.max_drawdown) * dd +
            self.weights.win_rate * win_rate
        )

        return score

    def _sharpe_primary_score(self, metrics: Dict) -> float:
        """Sharpe-primary scoring."""
        sharpe = metrics.get("sharpe_ratio", 0)

        # Apply penalties
        penalty = 0
        if metrics.get("max_drawdown", 0) > 0.3:
            penalty += 0.5
        if metrics.get("total_trades", 0) < 20:
            penalty += 0.3

        return sharpe - penalty

    def _risk_adjusted_score(self, metrics: Dict) -> float:
        """Risk-adjusted score."""
        ret = metrics.get("total_return", 0)
        dd = max(metrics.get("max_drawdown", 0.01), 0.01)

        # Calmar-like ratio with adjustments
        calmar = ret / dd

        # Adjust for win rate
        win_rate = metrics.get("win_rate", 0.5)
        adjustment = 1 + (win_rate - 0.5)

        return calmar * adjustment

    def _normalize_metric(
        self,
        metrics: Dict,
        key: str,
        min_val: float,
        max_val: float,
        reverse: bool = False,
    ) -> float:
        """Normalize metric to 0-1 range."""
        value = metrics.get(key, 0)

        if reverse:
            normalized = 1 - (value - min_val) / (max_val - min_val)
        else:
            normalized = (value - min_val) / (max_val - min_val)

        return max(0, min(1, normalized))

    def _analyze_profile(self, result: Dict) -> Tuple[List[str], List[str]]:
        """Analyze strategy strengths and weaknesses."""
        metrics = result.get("metrics", {})
        strengths = []
        weaknesses = []

        # Analyze Sharpe
        sharpe = metrics.get("sharpe_ratio", 0)
        if sharpe > 1.5:
            strengths.append("Excellent Sharpe ratio")
        elif sharpe < 0.5:
            weaknesses.append("Low Sharpe ratio")

        # Analyze drawdown
        dd = metrics.get("max_drawdown", 1)
        if dd < 0.15:
            strengths.append("Low drawdown")
        elif dd > 0.3:
            weaknesses.append("High drawdown")

        # Analyze win rate
        win_rate = metrics.get("win_rate", 0)
        if win_rate > 0.6:
            strengths.append("High win rate")
        elif win_rate < 0.4:
            weaknesses.append("Low win rate")

        # Analyze returns
        ret = metrics.get("total_return", 0)
        if ret > 1.0:
            strengths.append("High returns")
        elif ret < 0:
            weaknesses.append("Negative returns")

        # Analyze trade count
        trades = metrics.get("total_trades", 0)
        if trades > 50:
            strengths.append("High trade count")
        elif trades < 20:
            weaknesses.append("Low trade count")

        return strengths, weaknesses

    def get_pareto_frontier(
        self,
        results: List[Dict],
        x_metric: str = "max_drawdown",
        y_metric: str = "sharpe_ratio",
    ) -> List[Dict]:
        """
        Get Pareto-optimal strategies.

        Args:
            results: List of strategy results
            x_metric: X-axis metric (lower is better)
            y_metric: Y-axis metric (higher is better)

        Returns:
            List of Pareto-optimal strategies
        """
        points = []
        for result in results:
            metrics = result.get("metrics", {})
            x = metrics.get(x_metric, float('inf'))
            y = metrics.get(y_metric, -float('inf'))
            points.append((x, y, result))

        # Sort by x (lower is better)
        points.sort(key=lambda p: p[0])

        pareto = []
        best_y = -float('inf')

        for x, y, result in points:
            if y > best_y:
                pareto.append(result)
                best_y = y

        return pareto

    def compute_comparison_table(
        self,
        results: List[Dict],
        presets: List[str] = None,
    ) -> pd.DataFrame:
        """
        Create a comparison table for strategies.

        Args:
            results: List of strategy results
            presets: Optional preset names

        Returns:
            Comparison DataFrame
        """
        ranks, df = self.rank(results, return_df=True)

        if df is None:
            return pd.DataFrame()

        # Select key columns for comparison
        key_cols = [
            "rank",
            "score",
            "sharpe_ratio",
            "sortino_ratio",
            "total_return",
            "max_drawdown",
            "win_rate",
            "total_trades",
            "avg_trade_pnl",
        ]

        # Filter columns that exist
        available_cols = [c for c in key_cols if c in df.columns]

        comparison = df[available_cols].copy()

        # Format for display
        comparison["sharpe_ratio"] = comparison["sharpe_ratio"].round(2)
        comparison["sortino_ratio"] = comparison["sortino_ratio"].round(2)
        comparison["total_return"] = (comparison["total_return"] * 100).round(1)
        comparison["max_drawdown"] = (comparison["max_drawdown"] * 100).round(1)
        comparison["win_rate"] = (comparison["win_rate"] * 100).round(1)

        return comparison


def compare_strategies(
    results: List[Dict],
    weights: Optional[MetricWeights] = None,
) -> pd.DataFrame:
    """
    Compare multiple strategies with detailed metrics.

    Args:
        results: List of strategy results
        weights: Optional metric weights

    Returns:
        Comparison DataFrame
    """
    optimizer = MultiObjectiveOptimizer(weights=weights)
    return optimizer.compute_comparison_table(results)
