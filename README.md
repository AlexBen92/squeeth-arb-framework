# Squeeth Arb Framework

Power Perpetual Arbitrage Research Framework for ETH² / Squeeth trading.

## Overview

This framework implements a systematic research and backtesting platform for trading Squeeth (ETH²) power perpetuals based on variance forecast arbitrage opportunities.

### Research Hypothesis

Power perpetuals trade at a persistent premium to their theoretical value due to embedded optionality. The premium depends on expected/implicit variance. Arbitrage opportunities exist when the gap between theoretical and observed prices exceeds total costs (fees + gas + slippage + hedge cost + funding).

### Theoretical Background

For Squeeth (power = 2):
- **Payoff**: (ETH_T / ETH_0)² - 1
- **Theoretical Price**: V ≈ 2 × σ² × τ
  - σ²: Annualized variance
  - τ: Funding period (1 hour = 1/24 year)
- **Mark-up**: Observed - Theoretical
- **Signal**: |Mark-up| > Entry Threshold + Costs

## Project Structure

```
squeeth_arb_framework/
├── squeeth_arb/
│   ├── data/           # Data providers (mock, real)
│   ├── models/         # EGARCH/GARCH volatility models
│   ├── pricing/        # Power perp theoretical pricing
│   ├── signals/        # Signal generation and filtering
│   ├── backtest/       # Event-driven backtest engine
│   └── utils/          # Utilities
├── experiments/        # Research experiments
├── notebooks/          # Jupyter analysis notebooks
├── tests/             # Unit tests
└── data/              # Data storage (gitignored)
```

## Installation

```bash
cd /root/squeeth_arb_framework

# Create virtual environment
python -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Or with dev dependencies
pip install -e ".[dev]"
```

### Dependencies

- Python >= 3.11
- `arch` >= 8.0 (EGARCH/GARCH models)
- `numpy`, `pandas`, `scipy`
- `statsmodels`
- `requests`, `python-dotenv`
- `matplotlib`, `seaborn`

## Quick Start

### 1. Generate Mock Data

```python
from squeeth_arb.data import MockPowerPerpProvider
from datetime import datetime, timedelta

# Create mock data provider
provider = MockPowerPerpProvider(eth_start_price=3000, seed=42)

# Fetch data
start = datetime(2024, 1, 1)
end = datetime(2024, 12, 31)

squeeth_data = provider.fetch_power_perp_price(start, end, interval="1h")
eth_data = provider.fetch_ohlcv("ETHUSDT", start, end, interval="1h")
```

### 2. Forecast Volatility with EGARCH

```python
from squeeth_arb.models import EGARCHForecaster

# Prepare returns
returns = eth_data["close"].pct_change().dropna()

# Fit EGARCH model
forecaster = EGARCHForecaster(p=1, q=1, o=1)
forecaster.fit(returns)

# Forecast variance
forecast = forecaster.forecast(horizon=24)
forecasted_variance = forecast.forecast[0]
```

### 3. Compute Theoretical Price

```python
from squeeth_arb.pricing import SqueethPricer

pricer = SqueethPricer(base_eth_price=3000)

# Get theoretical price
current_eth = eth_data["close"].iloc[-1]
theoretical_price = pricer.price_from_variance(
    variance=forecasted_variance,
    eth_price=current_eth,
)
```

### 4. Generate Trading Signals

```python
from squeeth_arb.signals import ArbSignalGenerator

signal_gen = ArbSignalGenerator(
    entry_threshold=0.02,  # 2% deviation
    exit_threshold=0.005,   # 0.5% exit
    costs=0.005,           # 0.5% total costs
)

# Prepare data for signal generation
signal = signal_gen.generate(
    prices=squeeth_data["price"],
    forecasts=squeeth_data["index"] * (1 + pd.Series([0.02])),  # Example
    eth_price=current_eth,
)
```

### 5. Run Backtest

```python
from squeeth_arb.backtest import BacktestEngine, BacktestConfig
import pandas as pd

# Prepare data
data = pd.DataFrame({
    "eth_price": eth_data["close"],
    "squeeth_price": squeeth_data["price"],
    "theoretical_price": squeeth_data["index"],
})

# Configure backtest
config = BacktestConfig(
    start_date=start,
    end_date=end,
    initial_capital=100000,
    entry_threshold=0.02,
)

# Run backtest
engine = BacktestEngine(config)
results = engine.run(data, signal_gen)

# Analyze results
print(results["metrics"])
results["equity_curve"]["total_equity"].plot()
```

## Data Providers

The framework supports multiple data backends:

| Provider | Status | Description |
|----------|--------|-------------|
| `MockPowerPerpProvider` | ✅ | Synthetic data for testing |
| `OpynSqueethProvider` | 🔲 Stubbed | Real Squeeth data (to be integrated) |
| `BinanceSource` | ✅ | ETH spot data |
| `DeribitVolProvider` | 🔲 Partial | IV data (requires historical export) |

## Key Features

### EGARCH Volatility Forecasting

- Captures leverage effect (volatility ↑ after price ↓)
- Handles fat tails and clustering
- Comparable benchmarks with GARCH

### Event-Driven Backtesting

- Realistic cost modeling (fees, gas, slippage)
- Proper signal causality (no look-ahead)
- Comprehensive metrics (Sharpe, drawdown, hit ratio)

### Signal Generation

- Threshold-based entry/exit
- Confidence weighting
- Volatility-regime scaling

## Research Notes

### Model Assumptions

1. **Geometric Brownian Motion** for ETH (approximation)
2. **EGARCH(1,1,1)** for variance dynamics
3. **Constant leverage** for delta hedging (simplified)
4. **No jumps** in price process

### Limitations

1. EGARCH may not capture extreme volatility spikes
2. Funding assumptions simplify real mechanism
3. Slippage model is approximation
4. No liquidity constraints modeled

### Future Work

- [ ] Integrate real Squeeth data from Opyn
- [ ] Add regime-switching volatility model
- [] Implement delta hedging simulation
- [ ] Add transaction cost optimization
- [] Multi-horizon forecast comparison

## Testing

```bash
# Run unit tests
pytest tests/

# Run with coverage
pytest --cov=squeeth_arb tests/
```

## License

MIT

## Disclaimer

This framework is for research purposes only. Not financial advice. Power perpetuals are highly risky derivatives. Do not trade with funds you cannot afford to lose.
