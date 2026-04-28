// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/**
 * @title CommitReveal
 * @notice Commit-reveal scheme for MEV-resistant signal execution
 * @dev Allows traders to commit to a signal before revealing it
 */
contract CommitReveal {
    // ========================================================================
    // State Variables
    // ========================================================================

    /// @notice Contract admin
    address public admin;

    /// @notice Minimum time between commit and reveal (blocks)
    uint256 public minRevealDelay;

    /// @notice Maximum time to reveal after commit (blocks)
    uint256 public maxRevealDelay;

    /// @notice Commitment nonce
    uint256 public nonce;

    /// @notice Commitment storage
    mapping(bytes32 => Commitment) public commitments;

    /// @notice Revealed signals
    mapping(bytes32 => RevealedSignal) public revealedSignals;

    /// @notice Used commitment hashes (prevent replay)
    mapping(bytes32 => bool) public usedCommitments;

    // ========================================================================
    // Structs
    // ========================================================================

    struct Commitment {
        address committer;      // Who made the commitment
        uint256 commitBlock;    // Block number of commitment
        uint256 revealDeadline; // Block deadline for reveal
        bool revealed;          // Whether commitment was revealed
    }

    struct RevealedSignal {
        address revealer;       // Who revealed the signal
        uint256 revealBlock;    // Block number of reveal
        bytes signalData;       // The actual signal data
        bool executed;          // Whether signal was executed
    }

    struct SignalParams {
        address targetToken;    // Token to trade
        bool isBuy;             // True for buy, false for sell
        uint256 quantity;       // Quantity to trade
        uint256 minPrice;       // Minimum price for buy / max for sell
        uint256 maxPrice;       // Maximum price for buy / min for sell
        uint256 deadline;       // Execution deadline
    }

    // ========================================================================
    // Events
    // ========================================================================

    event Committed(
        bytes32 indexed commitmentHash,
        address indexed committer,
        uint256 revealBlock,
        uint256 revealDeadline
    );

    event Revealed(
        bytes32 indexed commitmentHash,
        address indexed revealer,
        bytes signalData
    );

    event Executed(
        bytes32 indexed commitmentHash,
        bool success,
        bytes result
    );

    event ParametersUpdated(
        uint256 minRevealDelay,
        uint256 maxRevealDelay
    );

    // ========================================================================
    // Errors
    // ========================================================================

    error Unauthorized();
    error InvalidCommitment();
    error TooEarlyToReveal();
    error TooLateToReveal();
    error InvalidReveal();
    error AlreadyRevealed();
    error CommitmentExpired();
    error InvalidSignature();

    // ========================================================================
    // Modifiers
    // ========================================================================

    modifier onlyAdmin() {
        if (msg.sender != admin) revert Unauthorized();
        _;
    }

    // ========================================================================
    // Constructor
    // ========================================================================

    constructor(
        uint256 _minRevealDelay,
        uint256 _maxRevealDelay
    ) {
        admin = msg.sender;
        minRevealDelay = _minRevealDelay;
        maxRevealDelay = _maxRevealDelay;
        nonce = 0;
    }

    // ========================================================================
    // External Functions
    // ========================================================================

    /**
     * @notice Commit to a signal without revealing it
     * @param commitmentHash Hash of (signalData || nonce || secret)
     * @param revealDelay Number of blocks to wait before reveal
     */
    function commit(
        bytes32 commitmentHash,
        uint256 revealDelay
    ) external {
        // Validate reveal delay
        if (revealDelay < minRevealDelay) revert InvalidCommitment();
        if (revealDelay > maxRevealDelay) revert InvalidCommitment();

        // Check commitment not already used
        if (usedCommitments[commitmentHash]) revert InvalidCommitment();

        uint256 currentBlock = block.number;
        uint256 deadline = currentBlock + revealDelay;

        // Store commitment
        commitments[commitmentHash] = Commitment({
            committer: msg.sender,
            commitBlock: currentBlock,
            revealDeadline: deadline,
            revealed: false
        });

        // Increment nonce
        nonce++;

        emit Committed(
            commitmentHash,
            msg.sender,
            currentBlock + minRevealDelay,
            deadline
        );
    }

    /**
     * @notice Reveal a previously committed signal
     * @param signalData The actual signal data
     * @param secret The secret used in commitment
     */
    function reveal(
        bytes calldata signalData,
        bytes32 secret
    ) external {
        // Recreate commitment hash
        bytes32 commitmentHash = keccak256(
            abi.encodePacked(signalData, nonce - 1, secret)
        );

        Commitment storage commitment = commitments[commitmentHash];

        // Validate commitment exists
        if (commitment.committer == address(0)) revert InvalidReveal();
        if (commitment.revealed) revert AlreadyRevealed();

        // Check timing
        if (block.number < commitment.commitBlock + minRevealDelay) {
            revert TooEarlyToReveal();
        }
        if (block.number > commitment.revealDeadline) {
            revert TooLateToReveal();
        }

        // Verify committer (optional - could allow anyone to reveal)
        // if (msg.sender != commitment.committer) revert Unauthorized();

        // Mark as revealed
        commitment.revealed = true;
        usedCommitments[commitmentHash] = true;

        // Store revealed signal
        revealedSignals[commitmentHash] = RevealedSignal({
            revealer: msg.sender,
            revealBlock: block.number,
            signalData: signalData,
            executed: false
        });

        emit Revealed(commitmentHash, msg.sender, signalData);
    }

    /**
     * @notice Execute a revealed signal
     * @param commitmentHash The commitment hash
     * @param executionData Additional execution parameters
     */
    function execute(
        bytes32 commitmentHash,
        bytes calldata executionData
    ) external returns (bool success, bytes memory result) {
        RevealedSignal storage signal = revealedSignals[commitmentHash];

        // Validate signal exists and not executed
        if (signal.revealBlock == 0) revert InvalidReveal();
        if (signal.executed) revert InvalidReveal();

        // Mark as executed
        signal.executed = true;

        // Decode signal data
        SignalParams memory params = abi.decode(signal.signalData, (SignalParams));

        // Check deadline
        if (block.timestamp > params.deadline) {
            emit Executed(commitmentHash, false, abi.encode("Deadline exceeded"));
            return (false, abi.encode("Deadline exceeded"));
        }

        // Execute trade (this would interface with actual DEX/executor)
        (success, result) = _executeTrade(params, executionData);

        emit Executed(commitmentHash, success, result);
    }

    /**
     * @notice Commit and execute in one transaction (less MEV protection)
     * @dev Only use when speed is more important than MEV protection
     */
    function commitAndExecute(
        SignalParams calldata params,
        bytes calldata executionData
    ) external returns (bool success, bytes memory result) {
        // Encode signal data
        bytes memory signalData = abi.encode(params);

        // Create commitment with empty secret (no protection)
        bytes32 commitmentHash = keccak256(
            abi.encodePacked(signalData, nonce, bytes32(0))
        );

        // Store commitment (immediately revealed)
        commitments[commitmentHash] = Commitment({
            committer: msg.sender,
            commitBlock: block.number,
            revealDeadline: block.number,
            revealed: true
        });

        revealedSignals[commitmentHash] = RevealedSignal({
            revealer: msg.sender,
            revealBlock: block.number,
            signalData: signalData,
            executed: false
        });

        nonce++;

        emit Committed(commitmentHash, msg.sender, block.number, block.number);
        emit Revealed(commitmentHash, msg.sender, signalData);

        // Execute immediately
        (success, result) = _executeTrade(params, executionData);

        revealedSignals[commitmentHash].executed = true;

        emit Executed(commitmentHash, success, result);
    }

    // ========================================================================
    // View Functions
    // ========================================================================

    /**
     * @notice Get commitment details
     */
    function getCommitment(
        bytes32 commitmentHash
    ) external view returns (Commitment memory) {
        return commitments[commitmentHash];
    }

    /**
     * @notice Get revealed signal details
     */
    function getRevealedSignal(
        bytes32 commitmentHash
    ) external view returns (RevealedSignal memory) {
        return revealedSignals[commitmentHash];
    }

    /**
     * @notice Check if commitment can be revealed now
     */
    function canReveal(
        bytes32 commitmentHash
    ) external view returns (bool canRevealNow, uint256 blocksUntilReveal) {
        Commitment memory commitment = commitments[commitmentHash];

        if (commitment.committer == address(0)) {
            return (false, 0);
        }

        if (commitment.revealed) {
            return (false, 0);
        }

        uint256 currentBlock = block.number;
        uint256 revealBlock = commitment.commitBlock + minRevealDelay;

        if (currentBlock < revealBlock) {
            return (false, revealBlock - currentBlock);
        }

        if (currentBlock > commitment.revealDeadline) {
            return (false, 0);
        }

        return (true, 0);
    }

    // ========================================================================
    // Admin Functions
    // ========================================================================

    function setRevealDelays(
        uint256 _minRevealDelay,
        uint256 _maxRevealDelay
    ) external onlyAdmin {
        minRevealDelay = _minRevealDelay;
        maxRevealDelay = _maxRevealDelay;
        emit ParametersUpdated(_minRevealDelay, _maxRevealDelay);
    }

    // ========================================================================
    // Internal Functions
    // ========================================================================

    function _executeTrade(
        SignalParams memory params,
        bytes calldata executionData
    ) internal returns (bool success, bytes memory result) {
        // This would interface with actual DEX/executor contract
        // Placeholder implementation

        // In production, this would:
        // 1. Call SqueethArbExecutor
        // 2. Execute trade on DEX
        // 3. Handle slippage and reverts
        // 4. Return execution result

        return (true, abi.encode("Executed"));
    }

    /**
     * @notice Create commitment hash off-chain
     * @dev Helper for frontends
     */
    function createCommitmentHash(
        bytes calldata signalData,
        uint256 nonceValue,
        bytes32 secret
    ) external pure returns (bytes32) {
        return keccak256(abi.encodePacked(signalData, nonceValue, secret));
    }
}
