"""
Cost Models
===========

Models for trading costs: fees, gas, slippage, funding.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Dict, Optional

import numpy as np


@dataclass
class TradeCost:
    """
    Breakdown of trading costs for a single trade.

    Attributes:
        fee: Exchange fee (taker fee usually)
        gas: Blockchain gas cost (in USD)
        slippage: Price slippage (in USD)
        total: Total cost (fee + gas + slippage)
    """
    fee: float
    gas: float
    slippage: float

    @property
    def total(self) -> float:
        return self.fee + self.gas + self.slippage


class CostModel(ABC):
    """Abstract base class for cost models."""

    @abstractmethod
    def calculate_cost(
        self,
        quantity: float,
        price: float,
        is_taker: bool = True,
    ) -> TradeCost:
        """Calculate total cost for a trade."""
        pass

    @abstractmethod
    def calculate_funding_cost(
        self,
        position_size: float,
        funding_rate: float,
        mark_price: float,
    ) -> float:
        """Calculate funding payment/receipt."""
        pass


class StandardCostModel(CostModel):
    """
    Standard cost model for DEX perpetual trading.

    Assumptions:
    - Exchange fee: 0.05% (maker) or 0.05% (taker)
    - Gas cost: $2-10 per transaction (mainnet)
    - Slippage: 0.01-0.05% depending on size
    - Funding: Applied hourly
    """

    def __init__(
        self,
        maker_fee: float = 0.0005,
        taker_fee: float = 0.0005,
        gas_cost_usd: float = 5.0,
        slippage_bps: float = 5.0,
        size_penalty_threshold: float = 100000.0,
        size_penalty_rate: float = 0.0001,
    ):
        """
        Initialize cost model.

        Args:
            maker_fee: Maker fee as decimal (0.0005 = 0.05%)
            taker_fee: Taker fee as decimal
            gas_cost_usd: Fixed gas cost in USD
            slippage_bps: Slippage in basis points (5 = 0.05%)
            size_penalty_threshold: Trade size above which penalty applies
            size_penalty_rate: Additional slippage per dollar over threshold
        """
        self.maker_fee = maker_fee
        self.taker_fee = taker_fee
        self.gas_cost_usd = gas_cost_usd
        self.slippage_bps = slippage_bps
        self.size_penalty_threshold = size_penalty_threshold
        self.size_penalty_rate = size_penalty_rate

    def calculate_cost(
        self,
        quantity: float,
        price: float,
        is_taker: bool = True,
    ) -> TradeCost:
        """
        Calculate total cost for a trade.

        Args:
            quantity: Position size (can be negative)
            price: Execution price
            is_taker: Whether order is taker (True) or maker (False)

        Returns:
            TradeCost with breakdown
        """
        notional = abs(quantity) * price

        # Exchange fee
        fee_rate = self.taker_fee if is_taker else self.maker_fee
        fee = notional * fee_rate

        # Gas cost (fixed per transaction)
        gas = self.gas_cost_usd

        # Slippage (increases with size)
        base_slippage = notional * self.slippage_bps / 10000

        size_penalty = 0.0
        if notional > self.size_penalty_threshold:
            excess = notional - self.size_penalty_threshold
            size_penalty = excess * self.size_penalty_rate

        slippage = base_slippage + size_penalty

        return TradeCost(
            fee=fee,
            gas=gas,
            slippage=slippage,
        )

    def calculate_funding_cost(
        self,
        position_size: float,
        funding_rate: float,
        mark_price: float,
    ) -> float:
        """
        Calculate funding payment.

        Positive = received, Negative = paid

        Args:
            position_size: Position size (positive = long, negative = short)
            funding_rate: Hourly funding rate (decimal)
            mark_price: Current mark price

        Returns:
            Funding payment in USD
        """
        return position_size * mark_price * funding_rate

    def calculate_total_cost(
        self,
        quantity: float,
        price: float,
        is_taker: bool = True,
    ) -> float:
        """Convenience method to get total cost."""
        cost = self.calculate_cost(quantity, price, is_taker)
        return cost.total


class ZeroCostModel(CostModel):
    """
    Zero-cost model for testing/benchmarking.

    Useful for comparing strategy performance without costs.
    """

    def calculate_cost(
        self,
        quantity: float,
        price: float,
        is_taker: bool = True,
    ) -> TradeCost:
        return TradeCost(fee=0.0, gas=0.0, slippage=0.0)

    def calculate_funding_cost(
        self,
        position_size: float,
        funding_rate: float,
        mark_price: float,
    ) -> float:
        return 0.0


class TieredCostModel(CostModel):
    """
    Tiered cost model based on trade size.

    Larger trades get worse execution.
    """

    def __init__(
        self,
        tiers: list[tuple[float, float]],
        base_fee: float = 0.0005,
        gas_cost: float = 5.0,
    ):
        """
        Initialize tiered cost model.

        Args:
            tiers: List of (threshold, slippage_bps) tuples
                Example: [(10000, 5), (50000, 10), (100000, 20)]
            base_fee: Base exchange fee
            gas_cost: Fixed gas cost
        """
        self.tiers = sorted(tiers, key=lambda x: x[0])
        self.base_fee = base_fee
        self.gas_cost = gas_cost

    def calculate_cost(
        self,
        quantity: float,
        price: float,
        is_taker: bool = True,
    ) -> TradeCost:
        notional = abs(quantity) * price

        # Find applicable tier
        slippage_bps = self.tiers[0][1]
        for threshold, bps in self.tiers:
            if notional >= threshold:
                slippage_bps = bps

        fee = notional * self.base_fee
        slippage = notional * slippage_bps / 10000

        return TradeCost(
            fee=fee,
            gas=self.gas_cost,
            slippage=slippage,
        )

    def calculate_funding_cost(
        self,
        position_size: float,
        funding_rate: float,
        mark_price: float,
    ) -> float:
        return position_size * mark_price * funding_rate


class DynamicSlippageModel(CostModel):
    """
    Dynamic slippage based on market conditions.

    Slippage increases with:
    - Volatility
    - Trade size relative to volume
    - Bid-ask spread
    """

    def __init__(
        self,
        base_fee: float = 0.0005,
        gas_cost: float = 5.0,
        base_slippage_bps: float = 5.0,
        vol_sensitivity: float = 0.5,
        spread_sensitivity: float = 0.1,
    ):
        """
        Initialize dynamic slippage model.

        Args:
            base_fee: Base exchange fee
            gas_cost: Fixed gas cost
            base_slippage_bps: Base slippage
            vol_sensitivity: How much slippage increases with vol
            spread_sensitivity: How much slippage increases with spread
        """
        self.base_fee = base_fee
        self.gas_cost = gas_cost
        self.base_slippage_bps = base_slippage_bps
        self.vol_sensitivity = vol_sensitivity
        self.spread_sensitivity = spread_sensitivity

    def calculate_cost(
        self,
        quantity: float,
        price: float,
        is_taker: bool = True,
        volatility: float = 0.5,
        spread_pct: float = 0.01,
        volume_24h: float = 1000000.0,
    ) -> TradeCost:
        notional = abs(quantity) * price

        # Dynamic slippage
        vol_adjustment = (volatility - 0.5) * self.vol_sensitivity
        spread_adjustment = (spread_pct - 0.01) * self.spread_sensitivity

        # Size impact (square root price impact)
        size_impact = np.sqrt(notional / volume_24h) * 10

        slippage_bps = (
            self.base_slippage_bps +
            vol_adjustment * 100 +
            spread_adjustment * 100 +
            size_impact * 100
        )
        slippage_bps = max(slippage_bps, 1.0)  # Minimum 1 bp

        fee = notional * self.base_fee
        slippage = notional * slippage_bps / 10000

        return TradeCost(
            fee=fee,
            gas=self.gas_cost,
            slippage=slippage,
        )

    def calculate_funding_cost(
        self,
        position_size: float,
        funding_rate: float,
        mark_price: float,
    ) -> float:
        return position_size * mark_price * funding_rate
