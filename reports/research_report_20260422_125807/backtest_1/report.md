
# Backtest Report: balanced

**Run Date**: 2026-04-22 12:58:07

## Summary

| Metric | Value |
|--------|-------|
| Total Return | -0.04% |
| Annualized Return | -0.00% |
| Sharpe Ratio | -0.15 |
| Sortino Ratio | -0.10 |
| Calmar Ratio | -0.04 |
| Max Drawdown | 0.04% |
| Volatility | 0.01% |

## Trading Statistics

| Metric | Value |
|--------|-------|
| Total Trades | 11 |
| Winning Trades | 0 |
| Losing Trades | 1 |
| Win Rate | 0.00% |
| Avg Trade PnL | $-3.12 |
| Median Trade PnL | $0.00 |
| Best Trade | $0.00 |
| Worst Trade | $0.00 |
| Profit Factor | 0.00 |

## Capital

| Stage | Value |
|-------|-------|
| Initial | $100,000 |
| Final | $99,964 |
| Peak | $100,000 |

## Configuration

```yaml
name: balanced
description: Balanced risk/reward strategy
signal:
  entry_threshold: 0.015
  exit_threshold: 0.005
  min_confidence: 0.65
  zscore_window: 24
position:
  max_position_size: 50.0
  base_size: 10.0
  max_leverage: 2.5
  kelly_fraction: 0.5
costs:
  taker_fee: 0.0005
  gas_cost_usd: 3.0
  slippage_bps: 3.0
  hedge_cost_bps: 2.0
  total_cost_threshold: 0.002
volatility:
  min_volatility: 0.25
  max_volatility: 2.0
  regime_filter: True
  stress_threshold: 1.5
liquidity:
  min_liquidity_usd: 500000
  max_position_ratio: 0.02
  depth_check: True
execution:
  rebalance_frequency: 3600
  cooldown_blocks: 20
  execution_delay: 1
  slippage_tolerance: 0.005
risk:
  max_drawdown: 0.2
  daily_loss_limit: 0.08
  max_open_exposure: 0.5
  position_limit_per_side: 0.25
  gamma_limit: 150.0
  vega_limit: 75.0
hedge:
  hedge_ratio: 0.95
  delta_tolerance: 0.1
  rebalance_threshold: 0.03
stop_loss:
  enabled: True
  trailing_stop: True
  drawdown_stop: 0.15
  timeout_stop: 120
research:
  backtest_start: 2024-01-01
  backtest_end: 2024-12-31
  min_trades: 30
  validation_split: 0.2
mev:
  use_private_tx: True
  commit_reveal: True
  max_slippage: 0.005
  deadline_blocks: 3
```
