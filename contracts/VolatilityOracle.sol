// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/**
 * @title VolatilityOracle
 * @notice Stores and validates volatility forecasts from off-chain models
 * @dev Provides time-stamped volatility data for on-chain consumption
 */
contract VolatilityOracle {
    // ========================================================================
    // State Variables
    // ========================================================================

    /// @notice Oracle admin
    address public admin;

    /// @notice Authorized updater addresses
    mapping(address => bool) public isUpdater;

    /// @notice Latest volatility data
    VolatilityData public latestData;

    /// @notice Historical data storage
    VolatilityData[] public history;

    /// @notice Maximum age of data before considered stale
    uint256 public maxDataAge;

    /// @notice Minimum update interval
    uint256 public minUpdateInterval;

    /// @notice Last update timestamp
    uint256 public lastUpdateTime;

    /// @notice Oracle version for compatibility tracking
    uint256 public version;

    // ========================================================================
    // Structs
    // ========================================================================

    struct VolatilityData {
        uint256 timestamp;           // When forecast was generated
        uint256 variance;            // Forecasted variance (scaled 1e18)
        uint256 volatility;          // Forecasted volatility (scaled 1e18)
        uint256 confidence;          // Confidence score (0-100, scaled 1e2)
        uint256 regime;              // Volatility regime (0=low, 1=normal, 2=elevated, 3=extreme)
        uint256 hestonVariance;      // Heston model variance
        uint256 egarchVariance;      // EGARCH model variance
        uint256 ivVariance;          // IV surface variance
        uint256 ethPrice;            // ETH price at forecast time
        bytes32 modelHash;           // Hash of model configuration
    }

    struct FusionWeights {
        uint256 hestonWeight;        // Heston weight (scaled 1e18)
        uint256 egarchWeight;        // EGARCH weight (scaled 1e18)
        uint256 ivWeight;            // IV surface weight (scaled 1e18)
    }

    // ========================================================================
    // Events
    // ========================================================================

    event VolatilityUpdated(
        uint256 indexed timestamp,
        uint256 variance,
        uint256 volatility,
        uint256 regime,
        bytes32 indexed modelHash
    );

    event UpdaterAdded(address indexed updater);
    event UpdaterRemoved(address indexed updater);

    event AdminTransferred(address indexed oldAdmin, address indexed newAdmin);

    event ParametersUpdated(
        uint256 maxDataAge,
        uint256 minUpdateInterval
    );

    event VersionUpdated(uint256 oldVersion, uint256 newVersion);

    // ========================================================================
    // Errors
    // ========================================================================

    error Unauthorized();
    error StaleData();
    error InvalidVariance();
    error InvalidConfidence();
    error TooSoonToUpdate();

    // ========================================================================
    // Modifiers
    // ========================================================================

    modifier onlyAdmin() {
        if (msg.sender != admin) revert Unauthorized();
        _;
    }

    modifier onlyUpdater() {
        if (!isUpdater[msg.sender]) revert Unauthorized();
        _;
    }

    // ========================================================================
    // Constructor
    // ========================================================================

    constructor(
        uint256 _maxDataAge,
        uint256 _minUpdateInterval,
        uint256 _version
    ) {
        admin = msg.sender;
        isUpdater[msg.sender] = true;
        maxDataAge = _maxDataAge;
        minUpdateInterval = _minUpdateInterval;
        version = _version;
        lastUpdateTime = 0;
    }

    // ========================================================================
    // External Functions
    // ========================================================================

    /**
     * @notice Update volatility forecast
     * @param data New volatility data
     * @param signature Signature from authorized updater
     */
    function updateVolatility(
        VolatilityData calldata data,
        bytes calldata signature
    ) external onlyUpdater {
        // Check minimum update interval
        if (block.timestamp < lastUpdateTime + minUpdateInterval) {
            revert TooSoonToUpdate();
        }

        // Validate data
        if (data.variance == 0) revert InvalidVariance();
        if (data.confidence > 100) revert InvalidConfidence();

        // Store latest data
        latestData = data;
        lastUpdateTime = block.timestamp;

        // Add to history
        history.push(data);

        emit VolatilityUpdated(
            data.timestamp,
            data.variance,
            data.volatility,
            data.regime,
            data.modelHash
        );
    }

    /**
     * @notice Batch update with historical data
     * @param dataList Array of historical volatility data points
     */
    function batchUpdateVolatility(
        VolatilityData[] calldata dataList
    ) external onlyUpdater {
        for (uint256 i = 0; i < dataList.length; i++) {
            VolatilityData calldata data = dataList[i];

            if (data.variance == 0) revert InvalidVariance();
            if (data.confidence > 100) revert InvalidConfidence();

            history.push(data);
        }

        // Update latest with most recent
        if (dataList.length > 0) {
            latestData = dataList[dataList.length - 1];
            lastUpdateTime = block.timestamp;
        }
    }

    // ========================================================================
    // View Functions
    // ========================================================================

    /**
     * @notice Get latest volatility data
     * @dev Reverts if data is stale
     */
    function getLatestVolatility()
        external
        view
        returns (VolatilityData memory)
    {
        if (block.timestamp > lastUpdateTime + maxDataAge) {
            revert StaleData();
        }
        return latestData;
    }

    /**
     * @notice Get variance with staleness check
     * @return variance Current variance
     * @return isStale Whether data is stale
     */
    function getVarianceWithCheck()
        external
        view
        returns (uint256 variance, bool isStale)
    {
        isStale = block.timestamp > lastUpdateTime + maxDataAge;
        variance = latestData.variance;
    }

    /**
     * @notice Get volatility regime
     * @return regime Current regime (0-3)
     */
    function getRegime() external view returns (uint256 regime) {
        return latestData.regime;
    }

    /**
     * @notice Get historical data point
     * @param index Index in history array
     */
    function getHistoricalData(uint256 index)
        external
        view
        returns (VolatilityData memory)
    {
        require(index < history.length, "Index out of bounds");
        return history[index];
    }

    /**
     * @notice Get historical data count
     */
    function getHistoryCount() external view returns (uint256) {
        return history.length;
    }

    /**
     * @notice Get average variance over last N data points
     * @param n Number of data points to average
     */
    function getAverageVariance(uint256 n)
        external
        view
        returns (uint256)
    {
        uint256 count = history.length;
        if (count == 0) return 0;

        uint256 startIndex = count > n ? count - n : 0;
        uint256 sum = 0;
        uint256 dataPoints = 0;

        for (uint256 i = startIndex; i < count; i++) {
            sum += history[i].variance;
            dataPoints++;
        }

        return dataPoints > 0 ? sum / dataPoints : 0;
    }

    /**
     * @notice Check if oracle data is fresh
     * @return isFresh Whether data is within max age
     * @return ageSeconds Age of data in seconds
     */
    function isFresh()
        external
        view
        returns (bool isFresh, uint256 ageSeconds)
    {
        if (lastUpdateTime == 0) {
            return (false, type(uint256).max);
        }

        ageSeconds = block.timestamp - lastUpdateTime;
        isFresh = ageSeconds <= maxDataAge;
    }

    /**
     * @notice Get fusion weights used for latest forecast
     * @dev Calculated from individual model contributions
     */
    function getFusionWeights()
        external
        view
        returns (FusionWeights memory weights)
    {
        uint256 total = latestData.hestonVariance +
                       latestData.egarchVariance +
                       latestData.ivVariance;

        if (total == 0) {
            return FusionWeights({
                hestonWeight: 333333333333333333,
                egarchWeight: 333333333333333333,
                ivWeight: 333333333333333334
            });
        }

        weights.hestonWeight = (latestData.hestonVariance * 1e18) / total;
        weights.egarchWeight = (latestData.egarchVariance * 1e18) / total;
        weights.ivWeight = (latestData.ivVariance * 1e18) / total;

        return weights;
    }

    // ========================================================================
    // Admin Functions
    // ========================================================================

    function addUpdater(address updater) external onlyAdmin {
        isUpdater[updater] = true;
        emit UpdaterAdded(updater);
    }

    function removeUpdater(address updater) external onlyAdmin {
        isUpdater[updater] = false;
        emit UpdaterRemoved(updater);
    }

    function transferAdmin(address newAdmin) external onlyAdmin {
        admin = newAdmin;
        emit AdminTransferred(admin, newAdmin);
    }

    function setMaxDataAge(uint256 _maxDataAge) external onlyAdmin {
        maxDataAge = _maxDataAge;
        emit ParametersUpdated(_maxDataAge, minUpdateInterval);
    }

    function setMinUpdateInterval(uint256 _minUpdateInterval) external onlyAdmin {
        minUpdateInterval = _minUpdateInterval;
        emit ParametersUpdated(maxDataAge, _minUpdateInterval);
    }

    function updateVersion(uint256 newVersion) external onlyAdmin {
        uint256 oldVersion = version;
        version = newVersion;
        emit VersionUpdated(oldVersion, newVersion);
    }

    /**
     * @notice Clear historical data (gas optimization)
     * @param keepLast Number of recent entries to keep
     */
    function clearHistory(uint256 keepLast) external onlyAdmin {
        uint256 total = history.length;

        if (total <= keepLast) return;

        // Create new array with last N entries
        VolatilityData[] memory newHistory = new VolatilityData[](keepLast);

        for (uint256 i = 0; i < keepLast; i++) {
            newHistory[i] = history[total - keepLast + i];
        }

        // Replace history (in actual implementation, would use more efficient method)
        delete history;
        for (uint256 i = 0; i < keepLast; i++) {
            history.push(newHistory[i]);
        }
    }
}
