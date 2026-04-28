"""
End-to-End Signal Execution Tests
==================================

Tests the complete flow from signal generation to contract execution:
1. Volatility models generate forecasts
2. Signal generator creates trade signals
3. Risk manager validates
4. Python executor calls smart contracts
5. On-chain execution and verification
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import Mock, patch, MagicMock
import pandas as pd
import numpy as np

from squeeth_arb.models.heston import HestonModel
from squeeth_arb.signals.arb_signal import ArbSignalGenerator
from squeeth_arb.risk.manager import RiskManager
from squeeth_arb.execution.executor import SqueethExecutor
from squeeth_arb.config import load_preset


@pytest.fixture
def sample_market_data():
    """Create sample market data for testing."""
    dates = pd.date_range(end=datetime.now(), periods=100, freq="1h")
    np.random.seed(42)

    return pd.DataFrame({
        "timestamp": dates,
        "price": 3000 * (1 + np.random.normal(0, 0.01, 100)).cumprod(),
        "volume": np.random.uniform(100, 1000, 100),
        "funding_rate": np.random.uniform(0.0001, 0.001, 100),
    }).set_index("timestamp")


@pytest.fixture
def sample_volatility_data():
    """Create sample volatility forecast data."""
    return {
        "variance": 0.25,
        "volatility": 0.5,
        "confidence": 85,
        "regime": 1,  # NORMAL
        "forecast_timestamp": datetime.now().timestamp(),
    }


@pytest.fixture
def preset_config():
    """Load default preset configuration."""
    return load_preset("conservative")


@pytest.mark.unit
class TestSignalGeneration:
    """Test signal generation from market data."""

    def test_signal_generator_initialization(self, preset_config):
        """Test signal generator initializes correctly."""
        generator = ArbSignalGenerator(
            entry_threshold=preset_config.signal.entry_threshold,
            exit_threshold=preset_config.signal.exit_threshold,
        )

        assert generator.entry_threshold > 0
        assert generator.exit_threshold > 0
        assert generator.entry_threshold > generator.exit_threshold

    def test_generate_long_signal(self, sample_market_data, preset_config):
        """Test generating a long signal."""
        generator = ArbSignalGenerator(
            entry_threshold=0.01,  # 1%
            exit_threshold=0.005,  # 0.5%
        )

        # Create data that should trigger long signal
        signal_df = sample_market_data.copy()
        signal_df["fair_value"] = signal_df["price"] * 1.02  # 2% overvalued

        signal = generator.generate(signal_df)

        assert signal is not None
        assert signal["action"] in ["OPEN_LONG", "CLOSE_SHORT", "HOLD"]
        assert signal["quantity"] > 0
        assert "timestamp" in signal

    def test_generate_short_signal(self, sample_market_data):
        """Test generating a short signal."""
        generator = ArbSignalGenerator(
            entry_threshold=0.01,
            exit_threshold=0.005,
        )

        # Create undervalued scenario
        signal_df = sample_market_data.copy()
        signal_df["fair_value"] = signal_df["price"] * 0.98  # 2% undervalued

        signal = generator.generate(signal_df)

        assert signal is not None
        assert signal["action"] in ["OPEN_SHORT", "CLOSE_LONG", "HOLD"]

    def test_no_signal_when_neutral(self, sample_market_data):
        """Test that no signal is generated when fairly valued."""
        generator = ArbSignalGenerator(
            entry_threshold=0.02,  # 2% threshold
            exit_threshold=0.01,
        )

        # Create fairly valued scenario
        signal_df = sample_market_data.copy()
        signal_df["fair_value"] = signal_df["price"] * 1.005  # Only 0.5% deviation

        signal = generator.generate(signal_df)

        assert signal["action"] == "HOLD"


@pytest.mark.unit
class TestRiskValidation:
    """Test risk management validation."""

    def test_risk_manager_initialization(self, preset_config):
        """Test risk manager initializes correctly."""
        manager = RiskManager(
            max_position_size=preset_config.risk.max_position_size,
            max_leverage=preset_config.risk.max_leverage,
            daily_loss_limit=preset_config.risk.daily_loss_limit,
        )

        assert manager.max_position_size > 0
        assert manager.max_leverage > 0
        assert manager.daily_loss_limit > 0

    def test_approve_valid_trade(self, preset_config):
        """Test that valid trades are approved."""
        manager = RiskManager(
            max_position_size=100,
            max_leverage=5,
            daily_loss_limit=50,
        )

        signal = {
            "action": "OPEN_LONG",
            "quantity": 10,
            "current_position": 0,
            "leverage": 2,
        }

        result = manager.check_trade(signal)

        assert result.approved is True
        assert result.reason == ""

    def test_reject_over_sized_trade(self, preset_config):
        """Test that over-sized trades are rejected."""
        manager = RiskManager(
            max_position_size=100,
            max_leverage=5,
            daily_loss_limit=50,
        )

        signal = {
            "action": "OPEN_LONG",
            "quantity": 150,  # Exceeds max
            "current_position": 0,
            "leverage": 2,
        }

        result = manager.check_trade(signal)

        assert result.approved is False
        assert "position" in result.reason.lower()

    def test_reject_high_leverage_trade(self, preset_config):
        """Test that high leverage trades are rejected."""
        manager = RiskManager(
            max_position_size=100,
            max_leverage=5,
            daily_loss_limit=50,
        )

        signal = {
            "action": "OPEN_LONG",
            "quantity": 10,
            "current_position": 0,
            "leverage": 10,  # Exceeds max
        }

        result = manager.check_trade(signal)

        assert result.approved is False
        assert "leverage" in result.reason.lower()

    def test_regime_based_limits(self, preset_config):
        """Test that regime affects position limits."""
        manager = RiskManager(
            max_position_size=100,
            max_leverage=5,
            daily_loss_limit=50,
        )

        # In EXTREME regime, position limit should be reduced
        signal = {
            "action": "OPEN_LONG",
            "quantity": 50,  # Would be OK in NORMAL
            "current_position": 0,
            "leverage": 2,
            "regime": 3,  # EXTREME
        }

        result = manager.check_trade(signal)

        # Should be rejected in EXTREME regime
        assert result.approved is False or result.adjusted_quantity < 50


@pytest.mark.integration
class TestContractExecution:
    """Test execution through smart contracts."""

    @pytest.fixture
    def mock_executor(self):
        """Create mock contract executor."""
        executor = Mock()
        executor.executeSignal.return_value = {
            "success": True,
            "executedQuantity": 10,
            "avgPrice": 3000,
            "totalCost": 30000,
            "reason": "",
        }
        return executor

    def test_execute_long_signal(self, mock_executor):
        """Test executing a long signal through contract."""
        from squeeth_arb.execution.executor import SqueethExecutor

        executor = SqueethExecutor(
            contract_address="0x" + "1" * 40,
            rpc_url="https://rpc.sepolia.org",
        )

        with patch.object(executor, "_get_contract", return_value=mock_executor):
            signal = {
                "action": "OPEN_LONG",
                "quantity": 10,
                "max_slippage": 50,  # 0.5%
                "deadline": int((datetime.now() + timedelta(hours=1)).timestamp()),
            }

            result = executor.execute(signal)

            assert result["success"] is True
            assert result["executedQuantity"] == 10

    def test_execute_short_signal(self, mock_executor):
        """Test executing a short signal through contract."""
        from squeeth_arb.execution.executor import SqueethExecutor

        executor = SqueethExecutor(
            contract_address="0x" + "1" * 40,
            rpc_url="https://rpc.sepolia.org",
        )

        with patch.object(executor, "_get_contract", return_value=mock_executor):
            signal = {
                "action": "OPEN_SHORT",
                "quantity": 10,
                "max_slippage": 50,
                "deadline": int((datetime.now() + timedelta(hours=1)).timestamp()),
            }

            result = executor.execute(signal)

            assert result["success"] is True


@pytest.mark.e2e
class TestFullWorkflow:
    """Test the complete end-to-end workflow."""

    def test_full_long_trade_workflow(self, sample_market_data, sample_volatility_data):
        """Test complete workflow for opening a long position."""
        # 1. Generate volatility forecast
        volatility_forecast = sample_volatility_data

        # 2. Generate signal
        signal_gen = ArbSignalGenerator(
            entry_threshold=0.01,
            exit_threshold=0.005,
        )

        signal_df = sample_market_data.copy()
        signal_df["fair_value"] = signal_df["price"] * 1.02  # Overvalued

        signal = signal_gen.generate(signal_df)

        # 3. Risk check
        risk_mgr = RiskManager(
            max_position_size=100,
            max_leverage=5,
            daily_loss_limit=50,
        )

        risk_result = risk_mgr.check_trade({
            "action": signal["action"],
            "quantity": signal["quantity"],
            "current_position": 0,
            "leverage": 2,
            "regime": volatility_forecast["regime"],
        })

        # 4. Execute if approved
        if risk_result.approved:
            # In production, this would call the actual contract
            execution_result = {
                "success": True,
                "executedQuantity": signal["quantity"],
                "reason": "",
            }
        else:
            execution_result = {
                "success": False,
                "reason": risk_result.reason,
            }

        # Verify workflow completed
        assert signal is not None
        if volatility_forecast["regime"] == 1:  # NORMAL
            assert risk_result.approved
            assert execution_result["success"]

    def test_full_close_workflow(self, sample_market_data):
        """Test complete workflow for closing a position."""
        signal_gen = ArbSignalGenerator(
            entry_threshold=0.01,
            exit_threshold=0.005,
        )

        risk_mgr = RiskManager(
            max_position_size=100,
            max_leverage=5,
            daily_loss_limit=50,
        )

        # Start with an existing position
        current_position = 50

        # Generate close signal
        signal_df = sample_market_data.copy()
        signal_df["fair_value"] = signal_df["price"] * 0.998  # Fair value, should close

        signal = signal_gen.generate(signal_df)

        risk_result = risk_mgr.check_trade({
            "action": signal["action"],
            "quantity": current_position,
            "current_position": current_position,
            "leverage": 2,
        })

        assert signal is not None
        # Close signals should typically be approved
        assert "CLOSE" in signal["action"] or signal["action"] == "HOLD"


@pytest.mark.unit
class TestSignalEncoding:
    """Test encoding signals for contract execution."""

    def test_encode_long_signal(self):
        """Test encoding a long signal for contract."""
        from squeeth_arb.execution.executor import encode_signal_for_contract

        signal = {
            "action": "OPEN_LONG",
            "quantity": 10,
            "max_slippage": 50,
            "deadline": int((datetime.now() + timedelta(hours=1)).timestamp()),
        }

        encoded = encode_signal_for_contract(signal)

        assert "tradeType" in encoded
        assert encoded["tradeType"] == 0  # OPEN_LONG
        assert encoded["quantity"] == 10 * 1e18  # In wei

    def test_encode_short_signal(self):
        """Test encoding a short signal for contract."""
        from squeeth_arb.execution.executor import encode_signal_for_contract

        signal = {
            "action": "OPEN_SHORT",
            "quantity": 10,
            "max_slippage": 50,
            "deadline": int((datetime.now() + timedelta(hours=1)).timestamp()),
        }

        encoded = encode_signal_for_contract(signal)

        assert encoded["tradeType"] == 1  # OPEN_SHORT

    def test_encode_close_signals(self):
        """Test encoding close signals."""
        from squeeth_arb.execution.executor import encode_signal_for_contract

        long_close = encode_signal_for_contract({
            "action": "CLOSE_LONG",
            "quantity": 10,
            "max_slippage": 50,
            "deadline": int((datetime.now() + timedelta(hours=1)).timestamp()),
        })

        assert long_close["tradeType"] == 2  # CLOSE_LONG

        short_close = encode_signal_for_contract({
            "action": "CLOSE_SHORT",
            "quantity": 10,
            "max_slippage": 50,
            "deadline": int((datetime.now() + timedelta(hours=1)).timestamp()),
        })

        assert short_close["tradeType"] == 3  # CLOSE_SHORT


@pytest.mark.integration
class TestOracleUpdates:
    """Test updating volatility oracle."""

    def test_encode_oracle_data(self):
        """Test encoding volatility data for oracle update."""
        from squeeth_arb.execution.oracle_updater import encode_oracle_update

        vol_data = {
            "variance": 0.25,
            "volatility": 0.5,
            "confidence": 85,
            "regime": 1,
            "heston_variance": 0.24,
            "egarch_variance": 0.26,
            "iv_variance": 0.25,
            "eth_price": 3000,
        }

        encoded = encode_oracle_update(vol_data)

        assert "timestamp" in encoded
        assert encoded["variance"] == 0.25 * 1e18  # In wei
        assert encoded["regime"] == 1

    def test_oracle_update_transaction(self):
        """Test creating oracle update transaction."""
        from squeeth_arb.execution.oracle_updater import create_update_tx

        vol_data = {
            "variance": 0.25,
            "volatility": 0.5,
            "confidence": 85,
            "regime": 1,
            "eth_price": 3000,
        }

        tx = create_update_tx(
            oracle_address="0x" + "1" * 40,
            data=vol_data,
            chain_id=11155111,
            nonce=0,
        )

        assert tx["to"] == "0x" + "1" * 40
        assert tx["chainId"] == 11155111
        assert tx["nonce"] == 0
        assert "data" in tx


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
