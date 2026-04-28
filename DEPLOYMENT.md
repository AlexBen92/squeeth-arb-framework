# PLAN DE DÉPLOIEMENT SEPOLIA - ARBITRAGEX/SQUEETH

## 1. OBJECTIF SEPOLIA

Le déploiement sur Sepolia a pour but de:
- ✅ Valider les contrats Solidity sur un réseau public
- ✅ Tester l'intégration de bout en bout (off-chain → on-chain)
- ✅ Valider les flux de données et d'exécution
- ✅ Identifier les problèmes avant mainnet
- ✅ Avoir un environnement de test pour les développements futurs

**Ce qui NE sera PAS fait sur Sepolia**:
- ❌ Trading avec des fonds réels (utiliser des faux montants)
- ❌ Optimisation de gas (pas priorité sur testnet)
- ❌ Haute disponibilité (les tests peuvent interrompre le service)

## 2. FICHIERS À CRÉER

### Structure créée:
```
squeeth_arb_framework/
├── hardhat.config.js                    [✓ CRÉÉ]
├── package.json                         [✓ CRÉÉ]
├── .env.sepolia.example                 [✓ CRÉÉ]
├── RUNBOOK.md                           [✓ CRÉÉ]
├── deployment/
│   ├── 00-deploy-core.js                [✓ CRÉÉ]
│   ├── 01-upgrade-implementation.js     [✓ CRÉÉ]
│   └── scripts/
│       ├── verify-sepolia.js            [✓ CRÉÉ]
│       ├── check-deployment.js          [✓ CRÉÉ]
│       ├── init-oracle.js               [À CRÉER]
│       └── update-params.js             [À CRÉER]
├── contracts/test/
│   ├── VolatilityOracle.test.ts         [✓ CRÉÉ]
│   ├── RiskManager.test.ts              [✓ CRÉÉ]
│   ├── CommitReveal.test.ts             [À CRÉER]
│   ├── SqueethArbExecutor.test.ts       [À CRÉER]
│   └── Integration.test.ts              [À CRÉER]
└── squeeth_arb/data/
    └── opyn_real_source.py              [✓ CRÉÉ]
```

## 3. FICHIERS À MODIFIER

| Fichier | Modification | Priorité |
|---------|--------------|----------|
| `squeeth_arb/data/__init__.py` | Exporter `OpynSqueethRealProvider` | haute |
| `.gitignore` | Ajouter `deployments/`, `.env` | haute |
| `README.md` | Ajouter section déploiement | moyenne |
| `pyproject.toml` | Ajouter scripts de déploiement | moyenne |

## 4. ARCHITECTURE DE DÉPLOIEMENT

```
┌─────────────────────────────────────────────────────────────┐
│                    OFF-CHAIN (Python)                       │
│                                                              │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐ │
│  │ Volatility   │    │  Signal      │    │    Risk      │ │
│  │  Models      │───▶│  Generator   │───▶│   Manager    │ │
│  │ (Heston,     │    │              │    │   (Python)   │ │
│  │  EGARCH)     │    │              │    │              │ │
│  └──────────────┘    └──────────────┘    └──────────────┘ │
│                                                  │          │
│                                                  ▼          │
│  ┌──────────────────────────────────────────────────────┐ │
│  │            Web3.py Signer                          │ │
│  └──────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────┘
                            │
                            │ Sign & Send TX
                            ▼
┌─────────────────────────────────────────────────────────────┐
│                     ON-CHAIN (Sepolia)                      │
│                                                              │
│  ┌───────────────────────────────────────────────────────┐  │
│  │           VolatilityOracle                             │  │
│  │  • Stocke les prévisions de volatilité               │  │
│  │  • Valide la fraîcheur des données                   │  │
│  └───────────────────┬───────────────────────────────────┘  │
│                      │                                       │
│                      ▼                                       │
│  ┌───────────────────────────────────────────────────────┐  │
│  │           SqueethArbExecutor                          │  │
│  │  • Reçoit les signaux off-chain                      │  │
│  │  • Valide avec RiskManager                           │  │
│  │  • Exécute les trades                                │  │
│  └───────────────────┬───────────────────────────────────┘  │
│                      │                                       │
│                      ▼                                       │
│  ┌───────────────────────────────────────────────────────┐  │
│  │           RiskManager                                 │  │
│  │  • Position limits                                   │  │
│  │  • Greeks limits                                     │  │
│  │  • Circuit breaker                                   │  │
│  └───────────────────────────────────────────────────────┘  │
│                                                              │
│  (Optionnel) CommitReveal pour MEV protection              │
└─────────────────────────────────────────────────────────────┘
                            │
                            │ Events
                            ▼
┌─────────────────────────────────────────────────────────────┐
│                    MONITORING                                │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │  Grafana     │  │  Telegram    │  │   Logs       │      │
│  │  Dashboard   │  │  Alerts      │  │  (File/Cloud)│      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
└─────────────────────────────────────────────────────────────┘
```

## 5. TESTS À AJOUTER

### Tests Solidity (Hardhat)

| Test | Priorité | Description |
|------|----------|-------------|
| `VolatilityOracle.test.ts` | ✓ Créé | Oracle CRUD, validation |
| `RiskManager.test.ts` | ✓ Créé | Limits, PnL tracking, circuit breaker |
| `CommitReveal.test.ts` | À créer | Commit/reveal flow |
| `SqueethArbExecutor.test.ts` | À créer | Signal execution |
| `Integration.test.ts` | À créer | Full workflow |
| `Gas.test.ts` | À créer | Gas usage validation |

### Tests Python

| Test | Priorité | Description |
|------|----------|-------------|
| `test_opyn_provider.py` | haute | Connexion Uniswap/Subgraph |
| `test_oracle_updates.py` | haute | Mise à jour Oracle |
| `test_signal_execution.py` | haute | Exécution signal E2E |
| `test_risk_validation.py` | moyenne | Validation hors-limite |

## 6. BLOCAGES RESTANTS

### Critiques (Doivent être résolus)

| Blocker | Complexité | Estimation | Responsable |
|---------|-----------|------------|--------------|
| **Opyn Data Provider réel** | Moyenne | 2-3 jours | Dev |
| **Tests Solidity manquants** | Faible | 1-2 jours | Dev |
| **Script init Oracle** | Faible | 0.5 jour | Dev |
| **Installation deps Node** | Faible | 0.5 jour | Dev |

### Secondaires (Peuvent être faits après déploiement)

| Item | Complexité | Estimation |
|------|-----------|------------|
| Monitoring Grafana | Moyenne | 2-3 jours |
| Bot de trading Python | Moyenne | 2-3 jours |
| Documentation API | Faible | 1 jour |
| Script upgrade automatique | Faible | 1 jour |

## 7. CHECKLIST PRÉ-SEPOLIA

### Configuration (30 min)

- [ ] Installer Node.js 18+
- [ ] Copier `.env.sepolia.example` vers `.env`
- [ ] Remplir `PRIVATE_KEY`
- [ ] Remplir `SEPOLIA_RPC_URL`
- [ ] Remplir `ETHERSCAN_API_KEY`
- [ ] Obtenir des Sepolia ETH (faucet)

### Compilation (15 min)

- [ ] `npm install`
- [ ] `npm run compile`
- [ ] Vérifier que tous les contrats compilent
- [ ] `npm run test` (tests locaux)

### Validation (15 min)

- [ ] `node deployment/scripts/check-deployment.js`
- [ ] Corriger les erreurs éventuelles
- [ ] Relancer la validation

### Déploiement (15-30 min)

- [ ] `npm run deploy:sepolia`
- [ ] Attendre la confirmation
- [ ] Vérifier sur Etherscan

### Post-Déploiement (30 min)

- [ ] `node deployment/scripts/verify-sepolia.js`
- [ ] Configurer les autorisations
- [ ] Tester une transaction complète

## 8. ORDRE D'EXÉCUTION RECOMMANDÉ

### Jour 1: Setup et Tests

1. **Installation** (1h)
   ```bash
   npm install
   cp .env.sepolia.example .env
   # Éditer .env avec les vraies valeurs
   ```

2. **Tests locaux** (2h)
   ```bash
   npm run compile
   npm run test
   npm run test:coverage
   ```

3. **Completion tests** (3h)
   - Créer `CommitReveal.test.ts`
   - Créer `SqueethArbExecutor.test.ts`
   - Créer `Integration.test.ts`

### Jour 2: Opyn Provider

1. **Implémentation** (4h)
   - Finaliser `opyn_real_source.py`
   - Tests de connexion Uniswap
   - Tests de requêtes Subgraph

2. **Validation** (2h)
   - Backtest avec données réelles (30j)
   - Comparaison mock vs réel

### Jour 3: Déploiement

1. **Pré-déploiement** (1h)
   ```bash
   node deployment/scripts/check-deployment.js
   ```

2. **Déploiement** (1h)
   ```bash
   npm run deploy:sepolia
   ```

3. **Vérification** (1h)
   ```bash
   node deployment/scripts/verify-sepolia.js
   ```

4. **Tests on-chain** (3h)
   - Configuration Oracle
   - Test signal complet
   - Validation RiskManager

### Jour 4: Monitoring

1. **Setup monitoring** (4h)
   - Métriques Prometheus
   - Dashboard Grafana
   - Alerts Telegram

2. **Documentation** (2h)
   - Runbook
   - Architecture diagram
   - Runbooks d'urgence

## 9. RÉSUMÉ

**Temps total estimé**: 3-4 jours de travail

**Points critiques**:
1. L'Opyn Data Provider doit fonctionner avec des données réelles
2. Les tests Solidity doivent couvrir tous les scénarios
3. L'Oracle doit pouvoir être mis à jour depuis Python

**Risques**:
- Données Opyn/Squeeth non disponibles ou incomplètes
- Gas spikes sur Sepolia
- Bugs dans les contrats non détectés

**Mitigations**:
- Avoir un fallback sur les données mockées
- Utiliser des gas prices élevés
- Tests complets avant déploiement

**Prochaine étape**: Commencer par l'installation des dépendances Node.js et les tests locaux.
