
# Backtest Report: conservative

**Run Date**: 2026-04-22 12:58:07

## Summary

| Metric | Value |
|--------|-------|
| Total Return | -0.12% |
| Annualized Return | -0.00% |
| Sharpe Ratio | -0.15 |
| Sortino Ratio | -0.10 |
| Calmar Ratio | -0.04 |
| Max Drawdown | 0.12% |
| Volatility | 0.03% |

## Trading Statistics

| Metric | Value |
|--------|-------|
| Total Trades | 11 |
| Winning Trades | 0 |
| Losing Trades | 1 |
| Win Rate | 0.00% |
| Avg Trade PnL | $-5.12 |
| Median Trade PnL | $0.00 |
| Best Trade | $0.00 |
| Worst Trade | $0.00 |
| Profit Factor | 0.00 |

## Capital

| Stage | Value |
|-------|-------|
| Initial | $50,000 |
| Final | $49,940 |
| Peak | $100,000 |

## Configuration

```yaml
name: conservative
description: Low-risk strategy with strict entry criteria
signal:
  entry_threshold: 0.025
  exit_threshold: 0.01
  min_confidence: 0.8
  zscore_window: 24
position:
  max_position_size: 25.0
  base_size: 5.0
  max_leverage: 1.5
  kelly_fraction: 0.25
costs:
  taker_fee: 0.0005
  gas_cost_usd: 5.0
  slippage_bps: 5.0
  hedge_cost_bps: 2.0
  total_cost_threshold: 0.003
volatility:
  min_volatility: 0.3
  max_volatility: 1.5
  regime_filter: True
  stress_threshold: 1.0
liquidity:
  min_liquidity_usd: 1000000
  max_position_ratio: 0.01
  depth_check: True
execution:
  rebalance_frequency: 3600
  cooldown_blocks: 30
  execution_delay: 1
  slippage_tolerance: 0.01
risk:
  max_drawdown: 0.15
  daily_loss_limit: 0.05
  max_open_exposure: 0.3
  position_limit_per_side: 0.15
  gamma_limit: 100.0
  vega_limit: 50.0
hedge:
  hedge_ratio: 1.0
  delta_tolerance: 0.05
  rebalance_threshold: 0.02
stop_loss:
  enabled: True
  trailing_stop: True
  drawdown_stop: 0.1
  timeout_stop: 168
research:
  backtest_start: 2024-01-01
  backtest_end: 2024-12-31
  min_trades: 50
  validation_split: 0.2
mev:
  use_private_tx: True
  commit_reveal: False
  max_slippage: 0.01
  deadline_blocks: 3
```
