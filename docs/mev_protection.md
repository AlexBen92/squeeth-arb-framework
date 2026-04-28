# MEV Protection Design
# =====================

## Overview

This document describes the MEV (Maximal Extractable Value) protection mechanisms implemented in the ArbitrageX system. Power perpetual arbitrage is particularly susceptible to MEV due to the predictable nature of arbitrage signals and the large position sizes often involved.

## Threat Model

### Primary MEV Attacks

1. **Front-running**
   - Attackers see our transaction in the mempool
   - Copy our trade and execute before us
   - Profit from the price impact we create

2. **Sandwich Attacks**
   - Attacker buys before our transaction
   - Our transaction executes (worse price)
   - Attacker sells after our transaction

3. **Back-running**
   - Attacker sees our profitable arbitrage
   - Executes same trade immediately after us
   - Reduces our profit by competing for the same opportunity

4. **Oracle Manipulation**
   - Attackers manipulate price oracles
   - Trigger our signals with false data
   - Profit from our resulting bad trades

### Specific Risks for Power Perpetual Arbitrage

- **Slippage Sensitivity**: Squeeth positions have high gamma, meaning slippage impacts are magnified
- **Predictable Signals**: Statistical arbitrage signals can be anticipated
- **Large Notional**: Power perpetual positions can have large notional values
- **Hedge Leg Exposure**: The delta hedge leg is also vulnerable to MEV

## Protection Mechanisms

### 1. Commit-Reveal Scheme

The primary protection is a commit-reveal mechanism:

```
Phase 1 (Commit):
  Trader -> Contract: Commit(signalHash)
  Contract: Store commitment, wait N blocks

Phase 2 (Reveal):
  Trader -> Contract: Reveal(signal, secret)
  Contract: Verify commitment matches, execute immediately
```

**Benefits**:
- Signal content hidden until execution
- No time for front-running after reveal
- Attacker cannot predict trade direction

**Implementation**: `CommitReveal.sol`

**Parameters**:
- `minRevealDelay`: 3-5 blocks (45-75 seconds on L2)
- `maxRevealDelay`: 100 blocks

**Trade-offs**:
- Pros: Strong protection against front-running
- Cons: Delay between signal generation and execution

### 2. Private Transaction Routing

Route transactions through private pools:

**Options**:
- Flashbots Protect
- Eden Network
- bloXroute
- RPC private mempools

**Configuration**:
```yaml
mev:
  use_private_tx: true
  private_rpc_url: "https://rpc.flashbots.net"
  max_block_wait: 3
```

**Benefits**:
- Transactions never hit public mempool
- Direct inclusion by miners/validators
- Prevents most MEV attacks

### 3. Time-Based Execution Windows

Execute trades in random windows:

```python
def add_execution_jitter(signal, base_delay=1):
    """Add random delay to execution timing."""
    jitter = random.randint(0, 12)  # 0-12 blocks
    execute_at = current_block + base_delay + jitter
    schedule_execution(signal, execute_at)
```

**Benefits**:
- Harder to time attacks
- Reduces predictability

### 4. Slippage Protection

Implement strict slippage limits:

```yaml
execution:
  slippage_tolerance: 0.005  # 0.5%
  slippage_mode: "smart"     # Adjust based on volatility
```

**Dynamic Slippage**:
```python
def calculate_slippage(volatility, position_size):
    """Adjust slippage based on conditions."""
    base_slippage = 0.005
    vol_adjustment = min(volatility * 0.1, 0.01)
    size_adjustment = min(position_size * 0.0001, 0.005)
    return base_slippage + vol_adjustment + size_adjustment
```

### 5. Order Splitting

Split large orders into smaller pieces:

```python
def split_order(total_size, max_piece_size):
    """Split order into MEV-resistant pieces."""
    pieces = []
    remaining = total_size

    while remaining > 0:
        piece = min(remaining, max_piece_size)
        pieces.append(piece)
        remaining -= piece

    # Execute with delays
    for i, piece in enumerate(pieces):
        execute_piece(piece, delay=i*10)  # 10 block delay between pieces
```

### 6. TWAP Execution

Use time-weighted average price for large positions:

```python
def execute_twap(target_size, duration_blocks):
    """Execute position over time window."""
    per_block = target_size // duration_blocks

    for block in range(current_block, current_block + duration_blocks):
        schedule_order(per_block, block)
```

### 7. Oracle Validation

Validate oracle data before acting on it:

```python
def validate_oracle_data(price_change, timestamp):
    """Check for suspicious oracle updates."""
    # Price change too large?
    if abs(price_change) > 0.10:  # 10%
        return False

    # Timestamp too old?
    if block.timestamp - timestamp > 300:  # 5 minutes
        return False

    # Cross-reference with other oracles
    if not cross_check_oracles():
        return False

    return True
```

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     Signal Generation                        │
│  (Off-chain, secure environment)                            │
└─────────────────────────┬───────────────────────────────────┘
                          │
                          v
┌─────────────────────────────────────────────────────────────┐
│                    Commit Phase                              │
│  - Compute signal hash                                      │
│  - Submit commitment to contract                            │
│  - Wait minRevealDelay blocks                               │
└─────────────────────────┬───────────────────────────────────┘
                          │
                          v
┌─────────────────────────────────────────────────────────────┐
│              Private Transaction Routing                    │
│  - Route through Flashbots/Eden                             │
│  - Or use RPC private mempool                               │
└─────────────────────────┬───────────────────────────────────┘
                          │
                          v
┌─────────────────────────────────────────────────────────────┐
│                    Reveal & Execute                          │
│  - Reveal signal with proof                                 │
│  - Validate against commitment                              │
│  - Execute trade immediately                                │
└─────────────────────────────────────────────────────────────┘
```

## Configuration

### Conservative Preset
```yaml
mev:
  use_private_tx: true
  commit_reveal: false          # Skip for simplicity
  max_slippage: 0.01            # 1%
  deadline_blocks: 3
  order_splitting: true
  max_piece_size: 10            # $10K pieces
```

### Balanced Preset
```yaml
mev:
  use_private_tx: true
  commit_reveal: true
  min_reveal_delay: 3           # 3 blocks
  max_slippage: 0.005           # 0.5%
  deadline_blocks: 3
  order_splitting: true
  max_piece_size: 25            # $25K pieces
```

### Aggressive Preset
```yaml
mev:
  use_private_tx: true
  commit_reveal: true
  min_reveal_delay: 2           # 2 blocks (faster)
  max_slippage: 0.003           # 0.3%
  deadline_blocks: 2            # Faster deadline
  order_splitting: false        # Execute full size
```

## Evaluation

### Metrics to Track

1. **MEV Savings**: Difference between expected and actual slippage
2. **Execution Delay**: Time from signal to execution
3. **Success Rate**: Percentage of signals successfully executed
4. **Price Improvement**: Cases where we got better than expected prices

### Testing

Test MEV protection by:

1. **Simulation**: Run backtests with simulated MEV attacks
2. **Fork Testing**: Test on mainnet forks with realistic mempool conditions
3. **Monitor**: Track real MEV attempts on testnet deployments

## Limitations

1. **Latency**: Commit-reveal adds delay
2. **Complexity**: Additional infrastructure for private tx routing
3. **Cost**: Private transactions may have higher fees
4. **Not Universal**: Some MEV (like back-running) is still possible

## Future Improvements

1. **Intent-Based Execution**: Use intents instead of direct transactions
2. **Auctions**: Let validators compete for best execution
3. **ZK Proofs**: Prove signal validity without revealing content
4. **Coordinated Execution**: Coordinate with other arbitrageurs to reduce MEV

## References

- Flashbots: https://docs.flashbots.net/
- MEV-Blocker: https://mevblocker.io/
- Eden Network: https://edennetwork.io/
- "Ethereum is a Dark Forest" by Paradigm
- "Flash Boys 2.0" by PhiLOdel
