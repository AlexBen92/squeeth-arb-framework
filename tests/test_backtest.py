"""
Unit tests for backtest engine.
"""

import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

from squeeth_arb.backtest import BacktestEngine, BacktestConfig, StandardCostModel
from squeeth_arb.backtest.events import MarketEvent, EventType, OrderEvent, Side
from squeeth_arb.backtest.costs import TradeCost


class TestBacktestConfig:
    """Test backtest configuration."""

    def test_config_creation(self):
        """Test creating backtest config."""
        config = BacktestConfig(
            start_date=datetime(2024, 1, 1),
            end_date=datetime(2024, 12, 31),
            initial_capital=100000.0,
        )

        assert config.initial_capital == 100000.0
        assert config.max_position == 10.0
        assert config.fee_rate == 0.0005


class TestStandardCostModel:
    """Test standard cost model."""

    @pytest.fixture
    def cost_model(self):
        return StandardCostModel(
            taker_fee=0.0005,
            gas_cost_usd=5.0,
            slippage_bps=5.0,
        )

    def test_calculate_cost(self, cost_model):
        """Test cost calculation."""
        cost = cost_model.calculate_cost(
            quantity=10.0,
            price=3000.0,
            is_taker=True,
        )

        assert cost.fee == 10.0 * 3000.0 * 0.0005  # $15
        assert cost.gas == 5.0
        assert cost.slippage > 0
        assert cost.total > 0

    def test_cost_vs_notional(self, cost_model):
        """Test costs scale with notional."""
        cost_small = cost_model.calculate_cost(1.0, 3000.0, True)
        cost_large = cost_model.calculate_cost(10.0, 3000.0, True)

        assert cost_large.fee == 10 * cost_small.fee
        # Gas is fixed
        assert cost_large.gas == cost_small.gas


class TestEvents:
    """Test event system."""

    def test_market_event_creation(self):
        """Test market event."""
        event = MarketEvent(
            timestamp=datetime.now(),
            type=EventType.MARKET,
            eth_price=3000.0,
            squeeth_price=0.001,
            theoretical_price=0.0009,
            variance=0.25,
            volatility=0.5,
        )

        assert event.type == EventType.MARKET
        assert event.eth_price == 3000.0

    def test_order_event_creation(self):
        """Test order event."""
        event = OrderEvent(
            timestamp=datetime.now(),
            type=EventType.ORDER,
            symbol="SQUEETH",
            side=Side.BUY,
            quantity=10.0,
            reason="Test signal",
        )

        assert event.side == Side.BUY
        assert event.abs_quantity == 10.0

    def test_event_sorting(self):
        """Test events sort by timestamp."""
        from squeeth_arb.backtest.events import EventQueue

        queue = EventQueue()

        t1 = datetime(2024, 1, 1, 12, 0)
        t2 = datetime(2024, 1, 1, 11, 0)
        t3 = datetime(2024, 1, 1, 13, 0)

        queue.push(MarketEvent(t1, EventType.MARKET, 3000, 0.001, 0.001, 0.25, 0.5))
        queue.push(MarketEvent(t2, EventType.MARKET, 3000, 0.001, 0.001, 0.25, 0.5))
        queue.push(MarketEvent(t3, EventType.MARKET, 3000, 0.001, 0.001, 0.25, 0.5))

        # Should come out in chronological order
        first = queue.pop()
        assert first.timestamp == t2

        second = queue.pop()
        assert second.timestamp == t1


class TestBacktestEngine:
    """Test backtest engine."""

    @pytest.fixture
    def sample_data(self):
        """Create sample backtest data."""
        np.random.seed(42)

        dates = pd.date_range(start="2024-01-01", periods=1000, freq="1h")

        # Generate random walk prices
        eth_returns = np.random.normal(0, 0.01, 1000)
        eth_prices = 3000 * np.exp(eth_returns.cumsum())

        # Squeeth with mark-up
        squeeth_prices = (eth_prices / 3000) ** 2 * (1 + 0.02)

        # Theoretical (no mark-up)
        theoretical = (eth_prices / 3000) ** 2

        return pd.DataFrame({
            "eth_price": eth_prices,
            "squeeth_price": squeeth_prices,
            "theoretical_price": theoretical,
        }, index=dates)

    @pytest.fixture
    def engine(self):
        """Create backtest engine."""
        config = BacktestConfig(
            start_date=datetime(2024, 1, 1),
            end_date=datetime(2024, 12, 31),
            initial_capital=100000.0,
            entry_threshold=0.015,  # Lower threshold for more trades
        )
        return BacktestEngine(config)

    def test_engine_initialization(self, engine):
        """Test engine initializes correctly."""
        assert engine.state.capital == 100000.0
        assert engine.state.position == 0.0
        assert len(engine.trade_history) == 0

    def test_state_update(self, engine):
        """Test state updates."""
        engine.state.position = 10.0
        engine.state.entry_price = 0.001
        engine.state.capital = 99000.0

        engine._update_unrealized_pnl(0.0015)
        assert engine.state.unrealized_pnl > 0

        engine._update_unrealized_pnl(0.0005)
        assert engine.state.unrealized_pnl < 0


@pytest.mark.integration
class TestFullBacktest:
    """Integration tests for full backtest."""

    @pytest.fixture
    def mock_signal_generator(self):
        """Create a simple mock signal generator."""
        from squeeth_arb.signals.base import Signal, SignalType, SignalGenerator

        class MockGen(SignalGenerator):
            def __init__(self):
                super().__init__("Mock")

            def generate(self, prices, forecasts, current_position=0, **kwargs):
                # Just return None for this test
                return None

        return MockGen()

    def test_backtest_runs(self, mock_signal_generator):
        """Test that backtest executes without errors."""
        np.random.seed(42)

        # Create simple data
        dates = pd.date_range(start="2024-01-01", periods=100, freq="1h")
        data = pd.DataFrame({
            "eth_price": np.random.uniform(2800, 3200, 100),
            "squeeth_price": np.random.uniform(0.0008, 0.0012, 100),
            "theoretical_price": np.random.uniform(0.0008, 0.0012, 100),
        }, index=dates)

        config = BacktestConfig(
            start_date=dates[0],
            end_date=dates[-1],
            initial_capital=10000,
        )

        engine = BacktestEngine(config)
        results = engine.run(data, mock_signal_generator)

        assert "final_capital" in results
        assert "metrics" in results
        assert "equity_curve" in results
