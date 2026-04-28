// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/**
 * @title SqueethArbExecutor
 * @notice Executes arbitrage trades for Squeeth power perpetuals
 * @dev Receives off-chain signals and executes trades with safety checks
 */
contract SqueethArbExecutor {
    // ========================================================================
    // State Variables
    // ========================================================================

    /// @notice Owner/admin of the contract
    address public owner;

    /// @notice Approved signal caller
    address public signalCaller;

    /// @notice Squeeth pool address
    address public squeethPool;

    /// @notice ETH/USDC pool for hedging
    address public ethPool;

    /// @notice Risk manager contract
    address public riskManager;

    /// @notice Volatility oracle contract
    address public volatilityOracle;

    /// @notice Minimum time between signals (anti-spam)
    uint256 public cooldownPeriod;

    /// @notice Last signal timestamp
    uint256 public lastSignalTime;

    /// @notice Maximum position size
    uint256 public maxPositionSize;

    /// @notice Current position (positive = long, negative = short)
    int256 public currentPosition;

    /// @notice Total executed trades
    uint256 public totalTrades;

    /// @notice Whether the contract is paused
    bool public paused;

    // ========================================================================
    // Enums & Structs
    // ========================================================================

    enum TradeType { OPEN_LONG, OPEN_SHORT, CLOSE_LONG, CLOSE_SHORT }

    struct TradeSignal {
        TradeType tradeType;
        uint256 quantity;
        uint256 maxSlippage;
        uint256 deadline;
        bytes32 signalHash;
    }

    struct TradeResult {
        bool success;
        uint256 executedQuantity;
        uint256 avgPrice;
        uint256 totalCost;
        string reason;
    }

    // ========================================================================
    // Events
    // ========================================================================

    event SignalReceived(
        bytes32 indexed signalHash,
        TradeType tradeType,
        uint256 quantity,
        uint256 timestamp
    );

    event TradeExecuted(
        bytes32 indexed signalHash,
        TradeType tradeType,
        uint256 executedQuantity,
        uint256 avgPrice,
        uint256 totalCost
    );

    event TradeFailed(
        bytes32 indexed signalHash,
        string reason
    );

    event PositionUpdated(
        int256 oldPosition,
        int256 newPosition,
        uint256 timestamp
    );

    event RiskLimitBreached(
        string metric,
        uint256 currentValue,
        uint256 limit
    );

    event PausedUpdated(bool paused);

    // ========================================================================
    // Errors
    // ========================================================================

    error Unauthorized();
    error ContractPaused();
    error InvalidSignal();
    error CooldownNotMet();
    error RiskLimitExceeded();
    error OracleStale();
    error SlippageExceeded();
    error DeadlineExceeded();

    // ========================================================================
    // Modifiers
    // ========================================================================

    modifier onlyOwner() {
        if (msg.sender != owner) revert Unauthorized();
        _;
    }

    modifier onlySignalCaller() {
        if (msg.sender != signalCaller) revert Unauthorized();
        _;
    }

    modifier whenNotPaused() {
        if (paused) revert ContractPaused();
        _;
    }

    // ========================================================================
    // Constructor
    // ========================================================================

    constructor(
        address _squeethPool,
        address _ethPool,
        address _riskManager,
        address _volatilityOracle,
        uint256 _maxPositionSize,
        uint256 _cooldownPeriod
    ) {
        owner = msg.sender;
        signalCaller = msg.sender;
        squeethPool = _squeethPool;
        ethPool = _ethPool;
        riskManager = _riskManager;
        volatilityOracle = _volatilityOracle;
        maxPositionSize = _maxPositionSize;
        cooldownPeriod = _cooldownPeriod;
        paused = false;
    }

    // ========================================================================
    // External Functions
    // ========================================================================

    /**
     * @notice Execute an arbitrage signal
     * @param signal The trade signal to execute
     */
    function executeSignal(
        TradeSignal calldata signal
    ) external onlySignalCaller whenNotPaused returns (TradeResult memory) {
        // Check cooldown
        if (block.timestamp < lastSignalTime + cooldownPeriod) {
            revert CooldownNotMet();
        }

        // Validate signal
        if (!_validateSignal(signal)) {
            emit TradeFailed(signal.signalHash, "Invalid signal");
            return TradeResult({
                success: false,
                executedQuantity: 0,
                avgPrice: 0,
                totalCost: 0,
                reason: "Invalid signal"
            });
        }

        // Check oracle freshness
        if (!_isOracleFresh()) {
            revert OracleStale();
        }

        // Check risk limits
        if (!_checkRiskLimits(signal)) {
            emit RiskLimitBreached("position", uint256(currentPosition), maxPositionSize);
            revert RiskLimitExceeded();
        }

        // Execute the trade
        TradeResult memory result = _executeTrade(signal);

        if (result.success) {
            lastSignalTime = block.timestamp;
            totalTrades++;
            emit TradeExecuted(
                signal.signalHash,
                signal.tradeType,
                result.executedQuantity,
                result.avgPrice,
                result.totalCost
            );
        } else {
            emit TradeFailed(signal.signalHash, result.reason);
        }

        return result;
    }

    /**
     * @notice Emergency close all positions
     */
    function emergencyClose() external onlyOwner {
        if (currentPosition > 0) {
            _closeLong(uint256(currentPosition));
        } else if (currentPosition < 0) {
            _closeShort(uint256(-currentPosition));
        }
        currentPosition = 0;
    }

    // ========================================================================
    // View Functions
    // ========================================================================

    /**
     * @notice Get current position details
     */
    function getPositionDetails()
        external
        view
        returns (
            int256 position,
            uint256 maxPosition,
            uint256 timeUntilCooldown
        )
    {
        position = currentPosition;
        maxPosition = maxPositionSize;

        if (block.timestamp > lastSignalTime + cooldownPeriod) {
            timeUntilCooldown = 0;
        } else {
            timeUntilCooldown = (lastSignalTime + cooldownPeriod) - block.timestamp;
        }
    }

    /**
     * @notice Simulate trade execution (gas-free preview)
     */
    function simulateTrade(
        TradeSignal calldata signal
    ) external view returns (TradeResult memory) {
        if (!_validateSignal(signal)) {
            return TradeResult({
                success: false,
                executedQuantity: 0,
                avgPrice: 0,
                totalCost: 0,
                reason: "Invalid signal"
            });
        }

        uint256 estimatedPrice = _getEstimatedPrice(signal.tradeType);
        uint256 estimatedCost = signal.quantity * estimatedPrice;

        return TradeResult({
            success: true,
            executedQuantity: signal.quantity,
            avgPrice: estimatedPrice,
            totalCost: estimatedCost,
            reason: ""
        });
    }

    // ========================================================================
    // Admin Functions
    // ========================================================================

    function setPaused(bool _paused) external onlyOwner {
        paused = _paused;
        emit PausedUpdated(_paused);
    }

    function setSignalCaller(address _signalCaller) external onlyOwner {
        signalCaller = _signalCaller;
    }

    function setMaxPositionSize(uint256 _maxPositionSize) external onlyOwner {
        maxPositionSize = _maxPositionSize;
    }

    function setCooldownPeriod(uint256 _cooldownPeriod) external onlyOwner {
        cooldownPeriod = _cooldownPeriod;
    }

    function setRiskManager(address _riskManager) external onlyOwner {
        riskManager = _riskManager;
    }

    function setVolatilityOracle(address _volatilityOracle) external onlyOwner {
        volatilityOracle = _volatilityOracle;
    }

    // ========================================================================
    // Internal Functions
    // ========================================================================

    function _validateSignal(TradeSignal calldata signal) internal view returns (bool) {
        return (
            signal.quantity > 0 &&
            signal.deadline > block.timestamp &&
            signal.maxSlippage <= 1000 // 10% max
        );
    }

    function _isOracleFresh() internal view returns (bool) {
        // Check if oracle was updated recently
        // This would interface with the actual oracle contract
        return true; // Placeholder
    }

    function _checkRiskLimits(TradeSignal calldata signal) internal view returns (bool) {
        // Check position size limits
        int256 newPosition = currentPosition;

        if (signal.tradeType == TradeType.OPEN_LONG) {
            newPosition += int256(signal.quantity);
        } else if (signal.tradeType == TradeType.OPEN_SHORT) {
            newPosition -= int256(signal.quantity);
        } else if (signal.tradeType == TradeType.CLOSE_LONG) {
            newPosition = 0;
        } else if (signal.tradeType == TradeType.CLOSE_SHORT) {
            newPosition = 0;
        }

        return abs(newPosition) <= int256(maxPositionSize);
    }

    function _executeTrade(TradeSignal calldata signal) internal returns (TradeResult memory) {
        int256 oldPosition = currentPosition;

        if (signal.tradeType == TradeType.OPEN_LONG) {
            _openLong(signal.quantity);
            currentPosition += int256(signal.quantity);
        } else if (signal.tradeType == TradeType.OPEN_SHORT) {
            _openShort(signal.quantity);
            currentPosition -= int256(signal.quantity);
        } else if (signal.tradeType == TradeType.CLOSE_LONG) {
            _closeLong(signal.quantity);
            currentPosition = 0;
        } else if (signal.tradeType == TradeType.CLOSE_SHORT) {
            _closeShort(signal.quantity);
            currentPosition = 0;
        }

        emit PositionUpdated(oldPosition, currentPosition, block.timestamp);

        return TradeResult({
            success: true,
            executedQuantity: signal.quantity,
            avgPrice: 0, // Would be filled by actual trade
            totalCost: 0,
            reason: ""
        });
    }

    function _openLong(uint256 quantity) internal {
        // Actual implementation would interact with DEX
        // This is a scaffold
    }

    function _openShort(uint256 quantity) internal {
        // Actual implementation would interact with DEX
    }

    function _closeLong(uint256 quantity) internal {
        // Actual implementation would interact with DEX
    }

    function _closeShort(uint256 quantity) internal {
        // Actual implementation would interact with DEX
    }

    function _getEstimatedPrice(TradeType tradeType) internal pure returns (uint256) {
        // Placeholder - would query actual DEX prices
        return 3000 * 1e18; // $3000
    }

    function abs(int256 x) internal pure returns (int256) {
        return x >= 0 ? x : -x;
    }
}
