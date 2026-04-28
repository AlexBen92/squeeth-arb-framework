
# Backtest Report: aggressive

**Run Date**: 2026-04-22 12:58:07

## Summary

| Metric | Value |
|--------|-------|
| Total Return | -0.01% |
| Annualized Return | -0.00% |
| Sharpe Ratio | -0.15 |
| Sortino Ratio | -0.10 |
| Calmar Ratio | -0.04 |
| Max Drawdown | 0.01% |
| Volatility | 0.00% |

## Trading Statistics

| Metric | Value |
|--------|-------|
| Total Trades | 11 |
| Winning Trades | 0 |
| Losing Trades | 1 |
| Win Rate | 0.00% |
| Avg Trade PnL | $-2.12 |
| Median Trade PnL | $0.00 |
| Best Trade | $0.00 |
| Worst Trade | $0.00 |
| Profit Factor | 0.00 |

## Capital

| Stage | Value |
|-------|-------|
| Initial | $200,000 |
| Final | $199,976 |
| Peak | $100,000 |

## Configuration

```yaml
name: aggressive
description: High-frequency strategy with lower entry thresholds
signal:
  entry_threshold: 0.01
  exit_threshold: 0.003
  min_confidence: 0.5
  zscore_window: 12
position:
  max_position_size: 100.0
  base_size: 15.0
  max_leverage: 3.0
  kelly_fraction: 0.75
costs:
  taker_fee: 0.0005
  gas_cost_usd: 2.0
  slippage_bps: 2.0
  hedge_cost_bps: 1.5
  total_cost_threshold: 0.0015
volatility:
  min_volatility: 0.2
  max_volatility: 2.5
  regime_filter: True
  stress_threshold: 2.0
liquidity:
  min_liquidity_usd: 250000
  max_position_ratio: 0.03
  depth_check: True
execution:
  rebalance_frequency: 1800
  cooldown_blocks: 10
  execution_delay: 0
  slippage_tolerance: 0.003
risk:
  max_drawdown: 0.25
  daily_loss_limit: 0.1
  max_open_exposure: 0.6
  position_limit_per_side: 0.3
  gamma_limit: 200.0
  vega_limit: 100.0
hedge:
  hedge_ratio: 0.9
  delta_tolerance: 0.15
  rebalance_threshold: 0.05
stop_loss:
  enabled: True
  trailing_stop: True
  drawdown_stop: 0.2
  timeout_stop: 72
research:
  backtest_start: 2024-01-01
  backtest_end: 2024-12-31
  min_trades: 20
  validation_split: 0.15
mev:
  use_private_tx: True
  commit_reveal: True
  max_slippage: 0.003
  deadline_blocks: 2
```
