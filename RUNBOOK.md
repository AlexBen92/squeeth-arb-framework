# Sepolia Deployment Runbook

## Pré-Déploiement

### 1. Vérifier l'environnement

```bash
# Vérifier Node.js version (>= 18)
node --version

# Vérifier les dépendances installées
npm list

# Vérifier la configuration
cat .env | grep -v "PRIVATE_KEY"
```

### 2. Compiler les contrats

```bash
npm run compile
```

### 3. Lancer les tests

```bash
npm run test

# Avec couverture
npm run test:coverage
```

### 4. Exécuter la checklist

```bash
node deployment/scripts/check-deployment.js
```

### 5. Vérifier les fonds

```bash
# Vérifier le solde du compte de déploiement
cast balance $DEPLOYER_ADDRESS --rpc-url $SEPOLIA_RPC_URL
# > 0.01 ETH required

# Si insuffisant, obtenir des Sepolia ETH
# https://sepoliafaucet.com/
```

## Déploiement

### Étape 1: Déployer les contrats core

```bash
npm run deploy:sepolia
```

**Attendre**: Confirmation du déploiement (~2-5 minutes)

**Vérifier**:
- Adresses des contrats dans `deployments/sepolia.json`
- Transactions sur Etherscan: https://sepolia.etherscan.io/

### Étape 2: Vérifier les contrats

```bash
node deployment/scripts/verify-sepolia.js
```

**Attendre**: Vérification sur Etherscan (~1-2 minutes par contrat)

### Étape 3: Configurer les autorisations

```bash
# Utiliser Hardhat console
npx hardhat console --network sepolia

# Dans la console:
const deployment = require("./deployments/sepolia.json")

// Connecter aux contrats
const riskManager = await ethers.getContractAt("RiskManager", deployment.contracts.RiskManager)
const executor = await ethers.getContractAt("SqueethArbExecutor", deployment.contracts.SqueethArbExecutor)
const oracle = await ethers.getContractAt("VolatilityOracle", deployment.contracts.VolatilityOracle)

// Authoriser les addresses
await riskManager.authorizeCaller(deployment.keeper || deployment.admin)
await executor.setSignalCaller(deployment.keeper || deployment.admin)
```

### Étape 4: Tester les contrats

```bash
# Lancer les tests de validation
npx hardhat test contracts/test/Validation.test.ts --network sepolia
```

## Post-Déploiement

### 1. Configurer l'Oracle

```bash
# Déployer un script d'initialisation
npx hardhat run deployment/scripts/init-oracle.js --network sepolia
```

### 2. Configurer le Monitoring

```bash
# Démarrer le monitoring (si implémenté)
npm run monitor:sepolia
```

### 3. Enregistrer les adresses

Ajouter les adresses déployées à:
- `.env.production`
- Documentation technique
- Frontend configuration (si applicable)

## Procédures d'Urgence

### Pause d'urgence

```bash
npx hardhat console --network sepolia

const riskManager = await ethers.getContractAt("RiskManager", RISK_MANAGER_ADDRESS)
await riskManager.setPaused(true)
```

### Circuit Breaker

```bash
await riskManager.triggerCircuitBreaker(3600) // 1 heure
```

### Fermer toutes les positions

```bash
const executor = await ethers.getContractAt("SqueethArbExecutor", EXECUTOR_ADDRESS)
await executor.emergencyClose()
```

### Mise à jour des limites de risque

```bash
const newLimits = {
  maxPositionSize: ethers.parseEther("50"),  // Réduire de 100 à 50
  // ... autres limites
}

await riskManager.setRiskLimits(newLimits)
```

## Maintenance

### Mettre à jour l'Oracle

```bash
npx hardhat run deployment/scripts/update-oracle.js --network sepolia
```

### Mettre à jour les paramètres

```bash
# Via console Hardhat ou scripts dédiés
npx hardhat run deployment/scripts/update-params.js --network sepolia
```

### Upgrader un contrat

```bash
npx hardhat deploy --network sepolia --tags upgrade
```

## Validation

### Checklist de validation après déploiement

- [ ] Tous les contrats sont vérifiés sur Etherscan
- [ ] Les autorisations sont correctement configurées
- [ ] L'Oracle peut être mis à jour
- [ ] Le RiskManager fonctionne correctement
- [ ] Un test de transaction complet fonctionne
- [ ] Le monitoring capture les événements
- [ ] Les alertes fonctionnent

### Test de transaction complet

1. Mettre à jour l'Oracle avec des données de test
2. Générer un signal de test
3. Exécuter le signal via l'Executor
4. Vérifier que le RiskManager approve
5. Confirmer que la position est ouverte
6. Fermer la position
7. Vérifier le PnL

## Dépannage

### Erreur: "insufficient funds"

```bash
# Obtenir plus de Sepolia ETH
curl https://sepoliafaucet.com/
```

### Erreur: "nonce too low"

```bash
# Reset le nonce dans le RPC
cast send --nonce auto ...
```

### Erreur: "verification failed"

```bash
# Vérifier que les arguments correspondent
npx hardhat verify --network sepolia CONTRACT_ADDRESS ARG1 ARG2 ...
```

### Contrat non响应

```bash
# Vérifier que l'adresse est correcte
cast code CONTRACT_ADDRESS --rpc-url $SEPOLIA_RPC_URL

# Devrait retourner du code hex (pas 0x)
```

## Nettoyage

### Après test sur Sepolia

```bash
# Optionnel: Self-destruct les contrats de test
# Via console ou script dédié
```

## Contact Support

- Documentation: `/docs`
- Issues: GitHub Issues
- Urgence: Admin on-call
