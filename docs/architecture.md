# ArbitrageX Architecture
# =======================

## System Overview

ArbitrageX is an institutional-grade research and execution framework for ETH² / Squeeth power perpetual arbitrage. The system is designed as a quantitative research platform first, with production execution capabilities.

## Core Philosophy

1. **Research-First**: All trading decisions are backed by rigorous backtesting
2. **Modularity**: Each component can be developed, tested, and deployed independently
3. **Config-Driven**: Strategy parameters are externalized in YAML configs
4. **Risk-Aware**: Multiple layers of risk controls at every level
5. **MEV-Resistant**: Built-in protections against MEV attacks

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────┐
│                          Research Layer                             │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐              │
│  │  Heston      │  │  EGARCH      │  │  IV Surface  │              │
│  │  Model       │  │  Model       │  │  Provider    │              │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘              │
│         │                 │                 │                        │
│         └─────────────────┼─────────────────┘                        │
│                           ▼                                          │
│                   ┌──────────────┐                                  │
│                   │  Volatility  │                                  │
│                   │  Fusion      │                                  │
│                   │  Engine      │                                  │
│                   └──────┬───────┘                                  │
└──────────────────────────┼──────────────────────────────────────────┘
                           │
┌──────────────────────────┼──────────────────────────────────────────┐
│                   Signal Layer │                                     │
│  ┌──────────────────────────┴──────────────────────────────────┐    │
│  │               Fair Value Engine                              │    │
│  │  - Theoretical pricing (Heston)                              │    │
│  │  - Mark-up estimation                                       │    │
│  │  - Spread calculation                                       │    │
│  └──────────────────────────┬──────────────────────────────────┘    │
│                           ▼                                          │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │                    Signal Engine                             │   │
│  │  - Z-score normalization                                    │   │
│  │  - Regime filtering                                         │   │
│  │  - Liquidity checks                                         │   │
│  │  - Entry/exit logic                                         │   │
│  └──────────────────────────┬───────────────────────────────────┘   │
└────────────────────────────┼────────────────────────────────────────┘
                             │
┌────────────────────────────┼────────────────────────────────────────┐
│                    Risk Layer │                                     │
│  ┌──────────────────────────┴──────────────────────────────────┐    │
│  │                  Risk Manager                               │    │
│  │  - Position limits                                          │    │
│  │  - Greeks exposure                                          │    │
│  │  - Drawdown monitoring                                      │    │
│  │  - Volatility regime classification                         │    │
│  │  - Circuit breaker                                          │    │
│  └──────────────────────────┬──────────────────────────────────┘    │
└────────────────────────────┼────────────────────────────────────────┘
                             │
┌────────────────────────────┼────────────────────────────────────────┐
│                 Execution Layer │                                   │
│  ┌──────────────────────────┴──────────────────────────────────┐    │
│  │              Backtest Engine (Research)                     │    │
│  │  - Event-driven simulation                                  │    │
│  │  - Realistic cost modeling                                  │    │
│  │  - Performance metrics                                      │    │
│  └──────────────────────────┬──────────────────────────────────┘    │
│                           │                                          │
│  ┌──────────────────────────┴──────────────────────────────────┐    │
│  │              Solidity Contracts (Production)                 │    │
│  │  ┌─────────────┐ ┌──────────────┐ ┌──────────────┐         │    │
│  │  │  Executor   │ │  Risk Mgr    │ │  Oracle      │         │    │
│  │  └─────────────┘ └──────────────┘ └──────────────┘         │    │
│  │  ┌─────────────┐                                            │    │
│  │  │ Commit-     │                                            │    │
│  │  │ Reveal      │                                            │    │
│  │  └─────────────┘                                            │    │
│  └─────────────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────────────┘
```

## File Structure

```
squeeth_arb_framework/
├── contracts/                      # Solidity contracts
│   ├── SqueethArbExecutor.sol      # Main execution contract
│   ├── VolatilityOracle.sol        # On-chain volatility data
│   ├── RiskManager.sol             # Risk controls
│   └── CommitReveal.sol            # MEV protection
│
├── configs/                        # YAML configurations
│   └── presets/
│       ├── conservative.yaml       # Conservative strategy
│       ├── balanced.yaml           # Balanced strategy
│       └── aggressive.yaml         # Aggressive strategy
│
├── squeeth_arb/                    # Main package
│   ├── config/
│   │   └── loader.py               # Config loader
│   │
│   ├── models/
│   │   ├── heston/                 # Heston stochastic vol
│   │   │   ├── __init__.py
│   │   │   └── heston.py
│   │   ├── egarch.py               # EGARCH model
│   │   ├── garch.py                # GARCH model
│   │   ├── iv_surface/             # IV surface
│   │   │   ├── surface.py
│   │   │   ├── skew.py
│   │   │   └── interpolation.py
│   │   └── fusion/                 # Volatility fusion
│   │       └── fusion.py
│   │
│   ├── risk/                       # Risk management
│   │   ├── manager.py              # Main risk manager
│   │   ├── regime.py               # Regime classification
│   │   ├── greeks.py               # Greeks calculator
│   │   └── limits.py               # Exposure limits
│   │
│   ├── optimization/               # Parameter optimization
│   │   ├── optimizer.py            # Grid search
│   │   └── metrics.py              # Multi-objective ranking
│   │
│   ├── research/                   # Research outputs
│   │   ├── reports.py              # Report generation
│   │   └── diagnostics.py          # Diagnostics
│   │
│   ├── backtest/                   # Backtesting
│   │   ├── engine.py               # Event-driven engine
│   │   ├── events.py               # Event types
│   │   ├── costs.py                # Cost models
│   │   └── metrics.py              # Performance metrics
│   │
│   ├── signals/                    # Signal generation
│   │   ├── arb_signal.py           # Arbitrage signals
│   │   ├── filters.py              # Signal filters
│   │   └── position_sizer.py       # Position sizing
│   │
│   ├── pricing/                    # Pricing models
│   │   ├── squeeth.py              # Squeeth pricing
│   │   ├── power_perp.py           # Power perpetual pricing
│   │   └── markup.py               # Mark-up estimation
│   │
│   └── data/                       # Data providers
│       ├── base.py                 # Base interfaces
│       ├── mock_source.py          # Mock data
│       ├── binance_source.py       # Binance data
│       ├── opyn_source.py          # Opyn Squeeth
│       └── deribit_source.py       # Deribit options
│
├── experiments/                    # Research experiments
│   ├── config_base.py              # Base config
│   ├── run_001_baseline.py         # Baseline backtest
│   ├── run_002_aggressive.py       # Aggressive preset
│   ├── run_003_simple.py           # Simple strategy
│   ├── run_004_optimization.py    # Parameter optimization
│   └── run_005_with_config.py     # Config-based run
│
├── reports/                        # Generated reports
├── data/                           # Data storage
├── notebooks/                      # Jupyter notebooks
├── tests/                          # Unit tests
├── scripts/                        # Utility scripts
├── docs/                           # Documentation
│   └── mev_protection.md           # MEV protection design
│
├── pyproject.toml                  # Project config
├── requirements.txt                # Dependencies
└── README.md                       # Project overview
```

## Component Details

### Quant Models

**Heston Model** (`models/heston/`)
- Stochastic volatility model
- Mean-reverting variance process
- Vol of vol parameterization
- Fair value calculation for power perpetuals

**EGARCH Model** (`models/egarch.py`)
- Asymmetric volatility response
- Leverage effect capture
- Clustering and fat tails

**IV Surface** (`models/iv_surface/`)
- Deribit-style IV data integration
- ATM term structure
- Skew modeling
- SVI and cubic spline interpolation

**Fusion Engine** (`models/fusion/`)
- Combines Heston, EGARCH, and IV forecasts
- Dynamic weighting based on regime
- Accuracy-based adjustment
- Volatility regime classification

### Signal Engine

**Fair Value Calculation**
1. Get forecast variance from fusion engine
2. Compute theoretical Squeeth price
3. Compare to observed market price
4. Calculate mark-up (premium)

**Signal Generation**
1. Normalize spread using rolling volatility
2. Compute z-score
3. Apply regime filter (adjust thresholds)
4. Check liquidity and edge after costs
5. Generate entry/exit signals

### Risk System

**Position Limits**
- Max position size per regime
- Max open exposure
- Per-side limits
- Leverage caps

**Greeks Monitoring**
- Delta exposure
- Gamma exposure
- Vega exposure
- Theta decay

**Drawdown Controls**
- Real-time drawdown calculation
- Peak-to-trough tracking
- Drawdown-based circuit breaker

**Volatility Regimes**
- LOW: < 30% vol (increase size, lower threshold)
- NORMAL: 30-60% vol (baseline)
- ELEVATED: 60-100% vol (reduce size 40%, higher threshold)
- EXTREME: > 100% vol (reduce size 80%, 2x threshold)

### Execution

**Backtest Engine** (Research)
- Event-driven architecture
- Realistic cost modeling
- Proper signal causality
- Comprehensive metrics

**Solidity Contracts** (Production)
- SqueethArbExecutor: Main trade execution
- VolatilityOracle: On-chain volatility data
- RiskManager: On-chain risk controls
- CommitReveal: MEV protection

**MEV Protection**
1. Commit-reveal scheme
2. Private transaction routing (Flashbots)
3. Time-based execution windows
4. Order splitting
5. Dynamic slippage limits

## Configuration System

All strategy parameters are configured via YAML files:

```yaml
strategy:
  name: "balanced"
  description: "Balanced risk/reward"

signal:
  entry_threshold: 0.015
  exit_threshold: 0.005
  min_confidence: 0.65

position:
  max_position_size: 50.0
  max_leverage: 2.5

costs:
  taker_fee: 0.0005
  gas_cost_usd: 3.0
  slippage_bps: 3.0

risk:
  max_drawdown: 0.20
  daily_loss_limit: 0.08
  max_gamma: 150.0
```

Three presets provided:
- **conservative**: High threshold, low leverage, strict limits
- **balanced**: Moderate parameters across the board
- **aggressive**: Lower threshold, higher size, faster execution

## Research Workflow

1. **Define Strategy**: Select/configure preset
2. **Fetch Data**: Get price and volatility data
3. **Run Backtest**: Execute backtest with config
4. **Analyze Results**: Review metrics and diagnostics
5. **Optimize**: Grid search for better parameters
6. **Validate**: Test on holdout data
7. **Deploy**: Move to production (optional)

## Performance Metrics

Primary metrics:
- Sharpe Ratio: Risk-adjusted return
- Sortino Ratio: Downside-adjusted return
- Max Drawdown: Worst peak-to-trough
- Win Rate: Percentage of profitable trades
- Total Return: Final ROI

Secondary metrics:
- Calmar Ratio: Return / max DD
- Profit Factor: Gross profit / gross loss
- Average Trade PnL: Expectation per trade
- Hit Ratio: Signal accuracy

## Assumptions and Limitations

### Assumptions
1. Heston model approximates Squeeth dynamics
2. EGARCH captures asymmetric volatility
3. IV surface reflects market expectations
4. Funding follows standard perpetual mechanism
5. Hedge execution is possible at quoted prices

### Limitations
1. Models may not capture extreme events
2. Funding assumptions may not match protocol reality
3. Slippage model is approximation
4. No liquidity impact modeling
5. Limited historical data for power perpetuals

### Risks
1. **Model Risk**: Models may misprice in regime shifts
2. **Market Risk**: Volatility spikes can cause large losses
3. **Liquidity Risk**: Cannot exit in extreme conditions
4. **Execution Risk**: MEV, slippage, failed transactions
5. **Protocol Risk**: Smart contract bugs, protocol changes

## Next Steps

### Research
1. Validate models against historical Squeeth data
2. Test regime classification accuracy
3. Optimize parameters for different market conditions
4. Compare fusion weights across time periods

### Development
1. Complete Opyn Squeeth integration
2. Implement real-time data pipelines
3. Add more sophisticated signal filters
4. Build monitoring and alerting

### Deployment
1. Test on Sepolia testnet
2. Gradual ramp-up on mainnet
3. Continuous monitoring and adjustment
4. Regular model recalibration

## References

1. [Power Perpetuals - Paradigm](https://www.paradigm.xyz/2021/05/power-perpetuals/)
2. [Squeeth - Opyn](https://www.opyn.co/blog/squeeth)
3. Heston, S. (1993). "A Closed-Form Solution for Options with Stochastic Volatility"
4. Nelson, D.B. (1991). "Conditional Heteroskedasticity in Asset Returns"
5. Flashbots: https://docs.flashbots.net/
