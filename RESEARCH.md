# Squeeth Arb Research Notes

## Economic Hypothesis

### The Core Premise

Power perpetuals trade at a persistent premium to their theoretical Black-Scholes value because:

1. **Embedded Optionality**: Long power perps provide pure volatility exposure without downside limits
2. **Convenience Yield**: Traders pay premium for this exposure
3. **Liquidity Premium**: Illiquid markets demand higher returns
4. **Counterparty Risk**: Small but non-zero protocol risk

### The Arbitrage Opportunity

```
Mark-up = Observed Price - Theoretical Price
Mark-up = λ × (σ²_implied - σ²_forecast)

where:
- λ: Risk/liquidity premium factor
- σ²_implied: Variance implied by market price
- σ²_forecast: Our variance forecast

Entry Condition:
|Mark-up| > Costs + Margin

Exit Condition:
|Mark-up| < Exit Threshold
```

### Why This Should Work

1. **Mean Reversion**: Volatility and risk premia are mean-reverting
2. **Forecast Edge**: EGARCH captures asymmetric volatility dynamics
3. **Structural Premium**: Market consistently pays for vol exposure
4. **Market Inefficiency**: Power perps are relatively illiquid

## Pricing Theory

### Power Perpetual Valuation

For a power perpetual with exponent **p** tracking **(S/S_0)^p**:

Under risk-neutral Black-Scholes:
```
V_t = E_t[(S_T/S_0)^p] - 1
```

For **p = 2** (Squeeth):
```
V_t ≈ 2 × σ² × τ
```

where:
- **σ²**: Annualized variance
- **τ**: Funding period (1 hour = 1/24 year)

### The Mark-up Component

Empirically, observed prices include:
```
P_obs = P_th + μ
```

where **μ** includes:
1. Convenience yield (primary)
2. Liquidity premium (20-50% of mark-up)
3. Protocol risk (small, ~5 bps)
4. Market sentiment (variable)

### Hedge Dynamics

Delta of Squeeth:
```
Δ = dP/dS = 2 × (S / S_0)
```

Hedge ratio (for $1 notional):
- **Short Squeeth**: Long 2×(S/S_0) ETH
- **Long Squeeth**: Short 2×(S/S_0) ETH

## Volatility Modeling

### Why EGARCH?

Standard GARCH assumes symmetric response to shocks. Crypto shows **asymmetry**:

| Property | GARCH | EGARCH |
|----------|-------|-------|
| Symmetric shocks | ✅ | ❌ (captures asymmetry) |
| Leverage effect | ❌ | ✅ |
| Fat tails | Partial | ✅ |
| Positive variance | Enforced | ✅ (log-form) |

### EGARCH(1,1,1) Specification

```
log(σ_t²) = ω + β × log(σ_{t-1}²) + α × |z_{t-1}| + γ × z_{t-1}
```

**Interpretation**:
- **β**: Volatility persistence (closer to 1 = more persistent)
- **α**: Magnitude effect (size of shocks)
- **γ**: Sign effect (negative = leverage effect)

### Expected Parameters for ETH

Based on historical data:
- **β**: 0.85 - 0.95 (highly persistent)
- **α**: 0.1 - 0.2 (moderate shock response)
- **γ**: -0.05 to -0.15 (leverage effect)

## Signal Logic

### Entry Signal

```python
normalized_markup = (P_obs - P_th) / P_th

# Short Squeeth (overpriced)
if normalized_markup > entry_threshold:
    signal = SHORT

# Long Squeeth (underpriced)
elif normalized_markup < -entry_threshold:
    signal = LONG
```

### Exit Signal

```python
# Close when converges
if abs(normalized_markup) < exit_threshold:
    signal = CLOSE

# Stop loss
if unrealized_pnl < -max_loss:
    signal = CLOSE
```

### Position Sizing

Kelly Criterion (fractional):
```
f* = (μ - r) / σ² × K

where:
- μ: Expected return (edge)
- r: Risk-free rate (~0)
- σ²: Variance of returns
- K: Kelly fraction (0.25 for quarter-Kelly)
```

## Backtest Methodology

### Causal Design

1. **Train/Test Split**: Chronological, no leakage
2. **Rolling Forecast**: Re-fit EGARCH every N periods
3. **Realistic Costs**: Fees, gas, slippage, hedge cost
4. **No Look-Ahead**: All signals based on historical data only

### Cost Breakdown

| Component | Typical Value | Notes |
|-----------|---------------|-------|
| Taker Fee | 0.05% | Exchange fee |
| Gas | $5-10 | Ethereum mainnet |
| Slippage | 0.01-0.05% | Size-dependent |
| Hedge Cost | 0.01% | ETH spot/futures |
| **Total** | **~0.1-0.2%** | Round-trip |

### Performance Metrics

Primary:
- **Sharpe Ratio**: Risk-adjusted return (target > 1.5)
- **Max Drawdown**: Worst peak-to-trough (target < 20%)
- **Win Rate**: % profitable trades (target > 55%)

Secondary:
- **Sortino Ratio**: Downside-adjusted return
- **Calmar Ratio**: Return / max DD
- **Hit Ratio**: Signal accuracy

## Risk Considerations

### Model Risk

1. **EGARCH Breakdown**: May fail in regime shifts
2. **Variance Underestimation**: Fat tails not captured
3. **Correlation Breakdown**: Hedge may not work in stress

### Market Risk

1. **Volatility Spikes**: Can cause large losses
2. **Liquidity Crisis**: Cannot exit in extreme moves
3. **Funding Gaps**: Unexpected funding payments

### Operational Risk

1. **Gas Price Spikes**: Execution costs surge
2. **Oracle Failures**: Bad price data
3. **Smart Contract Risk**: Protocol bugs/hacks

## Next Research Steps

1. **Data Validation**: Verify mock vs real Squeeth data
2. **Model Comparison**: EGARCH vs GARCH vs HAR-RV
3. **Horizon Analysis**: Optimal forecast horizon?
4. **Hedge Optimization**: Dynamic delta hedging?
5. **Regime Detection**: Volatility regime switching?

## References

1. [Power Perpetuals - Paradigm](https://www.paradigm.xyz/2021/05/power-perpetuals/)
2. [Squeeth - Opyn](https://www.opyn.co/blog/squeeth)
3. EGARCH: Nelson (1991)
4. GARCH: Bollerslev (1986)
5. Realized Vol: Andersen et al. (2003)
