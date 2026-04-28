// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/**
 * @title RiskManager
 * @notice Institutional-grade risk controls for Squeeth arbitrage
 * @dev Implements position limits, drawdown stops, and circuit breakers
 */
contract RiskManager {
    // ========================================================================
    // State Variables
    // ========================================================================

    /// @notice Risk admin
    address public admin;

    /// @notice Addresses authorized to query risk checks
    mapping(address => bool) public authorizedCallers;

    /// @notice Emergency pause state
    bool public paused;

    /// @notice Circuit breaker triggered timestamp
    uint256 public circuitBreakerTime;

    /// @notice Circuit breaker duration
    uint256 public circuitBreakerDuration;

    // Position limits
    uint256 public maxPositionSize;
    uint256 public maxOpenExposure;
    uint256 public maxLeverage;

    // Drawdown limits
    uint256 public maxDrawdown;
    uint256 public dailyLossLimit;
    uint256 public peakEquity;

    // Greeks limits
    int256 public maxGamma;
    int256 public maxVega;
    int256 public maxDelta;

    // State tracking
    int256 public currentDelta;
    int256 public currentGamma;
    int256 public currentVega;
    uint256 public currentExposure;

    // Daily tracking
    uint256 public dailyPnL;
    uint256 public dayStartTimestamp;

    // Volatility regime limits
    mapping(uint256 => uint256) public regimeMaxPosition; // regime -> max position

    // ========================================================================
    // Enums & Structs
    // ========================================================================

    enum RiskCheckResult {
        APPROVED,
        POSITION_LIMIT,
        EXPOSURE_LIMIT,
        LEVERAGE_LIMIT,
        DRAWDOWN_LIMIT,
        DAILY_LOSS_LIMIT,
        GREEKS_LIMIT,
        VOLATILITY_REGIME,
        CIRCUIT_BREAKER,
        PAUSED
    }

    struct RiskLimits {
        uint256 maxPositionSize;
        uint256 maxOpenExposure;
        uint256 maxLeverage;
        uint256 maxDrawdown;
        uint256 dailyLossLimit;
        int256 maxGamma;
        int256 maxVega;
        int256 maxDelta;
    }

    struct PositionRisk {
        int256 delta;
        int256 gamma;
        int256 vega;
        uint256 notional;
        uint256 leverage;
    }

    struct RiskCheck {
        RiskCheckResult result;
        string reason;
        uint256 limit;
        uint256 current;
    }

    // ========================================================================
    // Events
    // ========================================================================

    event RiskLimitsUpdated(RiskLimits limits);

    event PositionChecked(
        address indexed caller,
        RiskCheckResult result,
        string reason
    );

    event CircuitBreakerTriggered(uint256 duration);
    event CircuitBreakerReset();

    event DailyLossLimitBreached(uint256 loss, uint256 limit);
    event DrawdownLimitBreached(uint256 drawdown, uint256 limit);

    event PausedUpdated(bool paused);
    event GreeksUpdated(int256 delta, int256 gamma, int256 vega);

    event CallerAuthorized(address indexed caller, bool authorized);

    // ========================================================================
    // Errors
    // ========================================================================

    error Unauthorized();
    error CircuitBreakerActive();
    error ContractPaused();
    error InvalidLimit();

    // ========================================================================
    // Modifiers
    // ========================================================================

    modifier onlyAdmin() {
        if (msg.sender != admin) revert Unauthorized();
        _;
    }

    modifier onlyAuthorized() {
        if (!authorizedCallers[msg.sender]) revert Unauthorized();
        _;
    }

    modifier whenNotPaused() {
        if (paused) revert ContractPaused();
        _;
    }

    modifier notInCircuitBreaker() {
        if (block.timestamp < circuitBreakerTime + circuitBreakerDuration) {
            revert CircuitBreakerActive();
        }
        _;
    }

    // ========================================================================
    // Constructor
    // ========================================================================

    constructor(
        RiskLimits memory _limits,
        uint256 _circuitBreakerDuration
    ) {
        admin = msg.sender;
        authorizedCallers[msg.sender] = true;
        paused = false;
        circuitBreakerTime = 0;
        circuitBreakerDuration = _circuitBreakerDuration;

        _setLimits(_limits);

        // Initialize regime limits
        regimeMaxPosition[0] = _limits.maxPositionSize;      // LOW
        regimeMaxPosition[1] = _limits.maxPositionSize;      // NORMAL
        regimeMaxPosition[2] = _limits.maxPositionSize / 2;  // ELEVATED
        regimeMaxPosition[3] = _limits.maxPositionSize / 4;  // EXTREME

        dayStartTimestamp = block.timestamp;
        peakEquity = 100000 * 1e18; // $100K starting
    }

    // ========================================================================
    // External Functions
    // ========================================================================

    /**
     * @notice Check if a trade is allowed under risk limits
     * @param tradePosition Position risk of the trade
     * @param volatilityRegime Current volatility regime (0-3)
     */
    function checkTrade(
        PositionRisk calldata tradePosition,
        uint256 volatilityRegime
    ) external onlyAuthorized whenNotPaused notInCircuitBreaker
        returns (RiskCheck memory)
    {
        // Update daily tracking
        _updateDay();

        // Check position size
        uint256 regimeLimit = regimeMaxPosition[volatilityRegime];
        if (tradePosition.notional > regimeLimit) {
            emit PositionChecked(
                msg.sender,
                RiskCheckResult.POSITION_LIMIT,
                "Position size exceeds regime limit"
            );
            return RiskCheck({
                result: RiskCheckResult.POSITION_LIMIT,
                reason: "Position size exceeds regime limit",
                limit: regimeLimit,
                current: tradePosition.notional
            });
        }

        // Check exposure
        if (currentExposure + tradePosition.notional > maxOpenExposure) {
            emit PositionChecked(
                msg.sender,
                RiskCheckResult.EXPOSURE_LIMIT,
                "Exceeds max open exposure"
            );
            return RiskCheck({
                result: RiskCheckResult.EXPOSURE_LIMIT,
                reason: "Exceeds max open exposure",
                limit: maxOpenExposure,
                current: currentExposure + tradePosition.notional
            });
        }

        // Check leverage
        if (tradePosition.leverage > maxLeverage) {
            emit PositionChecked(
                msg.sender,
                RiskCheckResult.LEVERAGE_LIMIT,
                "Leverage too high"
            );
            return RiskCheck({
                result: RiskCheckResult.LEVERAGE_LIMIT,
                reason: "Leverage exceeds limit",
                limit: maxLeverage,
                current: tradePosition.leverage
            });
        }

        // Check Greeks
        if (tradePosition.gamma > 0 && currentGamma + tradePosition.gamma > maxGamma) {
            emit PositionChecked(
                msg.sender,
                RiskCheckResult.GREEKS_LIMIT,
                "Gamma exposure too high"
            );
            return RiskCheck({
                result: RiskCheckResult.GREEKS_LIMIT,
                reason: "Gamma exposure exceeds limit",
                limit: uint256(maxGamma),
                current: uint256(currentGamma + tradePosition.gamma)
            });
        }

        if (tradePosition.vega > 0 && currentVega + tradePosition.vega > maxVega) {
            emit PositionChecked(
                msg.sender,
                RiskCheckResult.GREEKS_LIMIT,
                "Vega exposure too high"
            );
            return RiskCheck({
                result: RiskCheckResult.GREEKS_LIMIT,
                reason: "Vega exposure exceeds limit",
                limit: uint256(maxVega),
                current: uint256(currentVega + tradePosition.vega)
            });
        }

        // Update current exposure
        currentExposure += tradePosition.notional;
        currentGamma += tradePosition.gamma;
        currentVega += tradePosition.vega;
        currentDelta += tradePosition.delta;

        emit GreeksUpdated(currentDelta, currentGamma, currentVega);

        emit PositionChecked(msg.sender, RiskCheckResult.APPROVED, "");

        return RiskCheck({
            result: RiskCheckResult.APPROVED,
            reason: "",
            limit: 0,
            current: 0
        });
    }

    /**
     * @notice Record realized PnL
     * @param realizedPnL Positive for profit, negative for loss (as signed int)
     */
    function recordPnL(int256 realizedPnL) external onlyAuthorized {
        _updateDay();

        if (realizedPnL >= 0) {
            // Profit: reduce daily loss
            uint256 profit = uint256(realizedPnL);
            if (profit > dailyPnL) {
                dailyPnL = 0;
            } else {
                dailyPnL -= profit;
            }

            // Update peak equity
            uint256 totalEquity = peakEquity + profit; // Simplified
            if (totalEquity > peakEquity) {
                peakEquity = totalEquity;
            }
        } else {
            // Loss
            uint256 loss = uint256(-realizedPnL);
            dailyPnL += loss;

            // Check daily loss limit
            if (dailyPnL > dailyLossLimit) {
                emit DailyLossLimitBreached(dailyPnL, dailyLossLimit);
                _triggerCircuitBreaker();
            }

            // Check drawdown limit
            uint256 currentEquity = peakEquity; // Simplified
            uint256 drawdown = peakEquity - currentEquity;
            uint256 drawdownPct = (drawdown * 100) / peakEquity;

            if (drawdownPct > maxDrawdown) {
                emit DrawdownLimitBreached(drawdownPct, maxDrawdown);
                _triggerCircuitBreaker();
            }
        }
    }

    /**
     * @notice Update current Greeks (for hedging)
     */
    function updateGreeks(
        int256 delta,
        int256 gamma,
        int256 vega
    ) external onlyAuthorized {
        currentDelta = delta;
        currentGamma = gamma;
        currentVega = vega;

        emit GreeksUpdated(delta, gamma, vega);
    }

    /**
     * @notice Close position and reduce exposure
     */
    function closePosition(uint256 notional) external onlyAuthorized {
        if (notional > currentExposure) {
            currentExposure = 0;
        } else {
            currentExposure -= notional;
        }
    }

    // ========================================================================
    // View Functions
    // ========================================================================

    /**
     * @notice Get current risk limits
     */
    function getRiskLimits() external view returns (RiskLimits memory) {
        return RiskLimits({
            maxPositionSize: maxPositionSize,
            maxOpenExposure: maxOpenExposure,
            maxLeverage: maxLeverage,
            maxDrawdown: maxDrawdown,
            dailyLossLimit: dailyLossLimit,
            maxGamma: maxGamma,
            maxVega: maxVega,
            maxDelta: maxDelta
        });
    }

    /**
     * @notice Get current risk state
     */
    function getRiskState()
        external
        view
        returns (
            uint256 exposure,
            int256 delta,
            int256 gamma,
            int256 vega,
            uint256 dailyLoss,
            bool inCircuitBreaker
        )
    {
        return (
            currentExposure,
            currentDelta,
            currentGamma,
            currentVega,
            dailyPnL,
            block.timestamp < circuitBreakerTime + circuitBreakerDuration
        );
    }

    /**
     * @notice Check if circuit breaker is active
     */
    function isCircuitBreakerActive() external view returns (bool) {
        return block.timestamp < circuitBreakerTime + circuitBreakerDuration;
    }

    // ========================================================================
    // Admin Functions
    // ========================================================================

    function setRiskLimits(RiskLimits calldata _limits) external onlyAdmin {
        _setLimits(_limits);
        emit RiskLimitsUpdated(_limits);
    }

    function setRegimeMaxPosition(
        uint256 regime,
        uint256 maxPosition
    ) external onlyAdmin {
        require(regime <= 3, "Invalid regime");
        regimeMaxPosition[regime] = maxPosition;
    }

    function setPaused(bool _paused) external onlyAdmin {
        paused = _paused;
        emit PausedUpdated(_paused);
    }

    function triggerCircuitBreaker(uint256 duration) external onlyAdmin {
        circuitBreakerDuration = duration;
        _triggerCircuitBreaker();
    }

    function resetCircuitBreaker() external onlyAdmin {
        circuitBreakerTime = 0;
        emit CircuitBreakerReset();
    }

    function authorizeCaller(address caller, bool authorized) external onlyAdmin {
        authorizedCallers[caller] = authorized;
        emit CallerAuthorized(caller, authorized);
    }

    function resetDailyTracking() external onlyAdmin {
        dailyPnL = 0;
        dayStartTimestamp = block.timestamp;
    }

    // ========================================================================
    // Internal Functions
    // ========================================================================

    function _setLimits(RiskLimits memory _limits) internal {
        maxPositionSize = _limits.maxPositionSize;
        maxOpenExposure = _limits.maxOpenExposure;
        maxLeverage = _limits.maxLeverage;
        maxDrawdown = _limits.maxDrawdown;
        dailyLossLimit = _limits.dailyLossLimit;
        maxGamma = _limits.maxGamma;
        maxVega = _limits.maxVega;
        maxDelta = _limits.maxDelta;
    }

    function _triggerCircuitBreaker() internal {
        circuitBreakerTime = block.timestamp;
        emit CircuitBreakerTriggered(circuitBreakerDuration);
    }

    function _updateDay() internal {
        // Reset daily tracking if new day
        uint256 currentDay = block.timestamp / 1 days;
        uint256 startDay = dayStartTimestamp / 1 days;

        if (currentDay > startDay) {
            dailyPnL = 0;
            dayStartTimestamp = block.timestamp;
        }
    }
}
