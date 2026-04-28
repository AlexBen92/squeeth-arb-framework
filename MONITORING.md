# Monitoring et Alerting - Sepolia

## Architecture de Monitoring

```
┌─────────────────────────────────────────────────────────────┐
│                    METRICS SOURCES                          │
│                                                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │ On-chain     │  │ Off-chain    │  │  System      │      │
│  │ Events       │  │  Signals     │  │  Metrics     │      │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘      │
└─────────┼──────────────────┼──────────────────┼──────────────┘
          │                  │                  │
          ▼                  ▼                  ▼
┌─────────────────────────────────────────────────────────────┐
│                    PROMETHEUS                                 │
│  • Stockage des métriques temporelles                       │
│  • Agrégation et requêtes                                    │
└───────────────────────────────┬─────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────┐
│                    GRAFANA                                   │
│  • Dashboards visuels                                       │
│  • Alertes                                                   │
└─────────────────────────────────────────────────────────────┘
```

## Métriques à Suivre

### On-chain (Contrats)

| Métrique | Type | Description | Alerte |
|----------|------|-------------|--------|
| `volatility_regime` | gauge | Régime de volatilité (0-3) | > 2 |
| `oracle_fresh` | gauge | Données Oracle fraîches? | false |
| `current_exposure` | gauge | Exposition actuelle (USD) | > limit |
| `daily_pnl` | counter | PnL quotidien (USD) | < -limit |
| `circuit_breaker_active` | gauge | Circuit breaker actif? | true |
| `total_trades` | counter | Nombre total de trades | - |
| `trade_success_rate` | gauge | Taux de réussite des trades | < 0.9 |

### Off-chain (Python)

| Métrique | Type | Description | Alerte |
|----------|------|-------------|--------|
| `signal_generation_time` | histogram | Temps de génération signal | > 10s |
| `model_prediction_time` | histogram | Temps prédiction modèles | > 30s |
| `data_fetch_errors` | counter | Erreurs récupération données | > 5/min |
| `active_positions` | gauge | Nombre de positions ouvertes | > 10 |
| `portfolio_delta` | gauge | Delta du portefeuille | > limit |
| `portfolio_gamma` | gauge | Gamma du portefeuille | > limit |
| `model_ensemble_weights` | gauge | Poids des modèles fusion | - |

### Système

| Métrique | Type | Description | Alerte |
|----------|------|-------------|--------|
| `python_process_uptime` | gauge | Uptime du process | < 1min |
| `memory_usage` | gauge | Utilisation mémoire | > 80% |
| `cpu_usage` | gauge | Utilisation CPU | > 90% |
| `disk_usage` | gauge | Utilisation disque | > 85% |
| `rpc_call_latency` | histogram | Latence appels RPC | > 5s |
| `rpc_call_errors` | counter | Erreurs appels RPC | > 10/min |

## Configuration Prometheus

```yaml
# prometheus.yml
global:
  scrape_interval: 15s
  evaluation_interval: 15s

scrape_configs:
  # Python application metrics
  - job_name: 'squeeth_arb_python'
    static_configs:
      - targets: ['localhost:8000']
        labels:
          app: 'squeeth_arb'
          component: 'python'

  # Node exporter for system metrics
  - job_name: 'node'
    static_configs:
      - targets: ['localhost:9100']

  # Web3 metrics exporter
  - job_name: 'web3_metrics'
    static_configs:
      - targets: ['localhost:9200']
```

## Alertes Critiques

### Niveau Critique

```yaml
# Alertes qui nécessitent une intervention immédiate

groups:
  - name: critical_alerts
    rules:
      # Circuit breaker activé
      - alert: CircuitBreakerTriggered
        expr: circuit_breaker_active == 1
        for: 0m
        labels:
          severity: critical
        annotations:
          summary: "Circuit breaker activé!"
          description: "Le circuit breaker est actif. Plus aucun trade ne peut être exécuté."

      # Oracle stale
      - alert: OracleDataStale
        expr: oracle_fresh == 0
        for: 5m
        labels:
          severity: critical
        annotations:
          summary: "Oracle données périmées"
          description: "Les données de l'oracle n'ont pas été mises à jour depuis > 1h."

      # Perte journalière excessive
      - alert: DailyLossLimitBreached
        expr: abs(daily_pnl) > daily_loss_limit
        for: 0m
        labels:
          severity: critical
        annotations:
          summary: "Limite de perte journalière dépassée"
          description: "Perte: ${{ $value }} > Limite: ${{ $daily_loss_limit }}"

      # Exposition excessive
      - alert: ExposureLimitExceeded
        expr: current_exposure > max_exposure
        for: 0m
        labels:
          severity: critical
        annotations:
          summary: "Limite d'exposition dépassée"
          description: "Exposition: ${{ $value }} > Limite: ${{ $max_exposure }}"
```

### Niveau Warning

```yaml
# Alertes qui demandent une attention sous 24h

groups:
  - name: warning_alerts
    rules:
      # Régime de volatilité élevé
      - alert: HighVolatilityRegime
        expr: volatility_regime >= 2
        for: 1h
        labels:
          severity: warning
        annotations:
          summary: "Régime de volatilité élevé"
          description: "Le régime est {{ $value }} (ELEVATED ou EXTREME)"

      # Taux d'échec des trades
      - alert: LowTradeSuccessRate
        expr: rate(trade_success_total[5m]) / rate(trade_total[5m]) < 0.8
        for: 10m
        labels:
          severity: warning
        annotations:
          summary: "Taux de réussite des trades faible"
          description: "Moins de 80% des trades réussissent"

      # Erreurs RPC fréquentes
      - alert: HighRPCErrors
        expr: rate(rpc_call_errors[5m]) > 10
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "Taux d'erreurs RPC élevé"
```

## Configuration Grafana

### Dashboard Principal

**Panels**:

1. **Overview**
   - Régime de volatilité (gauge)
   - Oracle fraîcheur (status)
   - Exposition actuelle (gauge)
   - PnL journalier (single stat)

2. **Performance**
   - Nombre de trades/h (graph)
   - Taux de réussite (gauge)
   - Latence moyenne (graph)
   - Gas utilisé (graph)

3. **Risques**
   - Greeks du portefeuille (gauges)
   - Drawdown actuel (graph)
   - Distance aux limites (gauges)

4. **Système**
   - CPU/Memory/Disk (graphs)
   - Uptime (stat)
   - Erreurs RPC (graph)

### Variables

```javascript
{
  "network": ["sepolia", "mainnet"],
  "contract": ["SqueethArbExecutor", "RiskManager", "VolatilityOracle"],
  "timerange": ["1h", "6h", "24h", "7d"]
}
```

## Intégration Telegram

### Bot Python

```python
import asyncio
from telegram import Bot
import os

TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

async def send_alert(message: str, level: str = "INFO"):
    """Send alert to Telegram."""
    bot = Bot(token=TELEGRAM_TOKEN)

    # Format message
    emoji = {
        "CRITICAL": "🚨",
        "WARNING": "⚠️",
        "INFO": "ℹ️",
    }

    formatted = f"{emoji.get(level, '')} [{level}] ARBITRAGEX\n\n{message}"

    await bot.send_message(chat_id=TELEGRAM_CHAT_ID, text=formatted)
```

### Types d'Alertes Telegram

| Type | Exemple |
|------|---------|
| **Trade** | "📈 Trade exécuté: OPEN_LONG 5.0 OSQTH @ 0.00123" |
| **Risk** | "⚠️ Limite gamma approchée: 90% utilisée" |
| **Error** | "❌ Erreur RPC: timeout lors de la mise à jour Oracle" |
| **System** | "🔄 Redémarrage du bot de trading" |

## Logs

### Structure

```
logs/
├── squeeth_arb.log          # Logs principaux
├── trades.log               # Logs des trades
├── errors.log               # Erreurs séparées
└── oracle_updates.log       # Mises à jour Oracle
```

### Format

```json
{
  "timestamp": "2024-04-22T14:30:00Z",
  "level": "INFO",
  "component": "executor",
  "event": "trade_executed",
  "data": {
    "trade_type": "OPEN_LONG",
    "quantity": 5.0,
    "tx_hash": "0x123...",
    "gas_used": 150000
  }
}
```

## Runbook Monitoring

### Vérification Quotidienne

- [ ] Vérifier dashboard Grafana
- [ ] Confirmer que l'Oracle est à jour
- [ ] Vérifier les trades de la dernière 24h
- [ ] Confirmer qu'aucune alerte critique n'est active

### Vérification Hebdomadaire

- [ ] Analyser les métriques de performance
- [ ] Vérifier les coûts de gas
- [ ] Revoir les limites de risque
- [ ] Mettre à jour les alertes si nécessaire

### En Cas d'Alerte Critique

1. **Arrêter les transactions**: `npm run pause`
2. **Vérifier l'état sur Etherscan**
3. **Identifier la cause**
4. **Appliquer la correction**
5. **Redémarrer**: `npm run resume`
