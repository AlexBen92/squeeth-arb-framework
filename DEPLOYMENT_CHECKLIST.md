# Sepolia Deployment Checklist
# =========================

## Status Legend
- [ ] TODO
- [x] DONE
- [~] IN PROGRESS
- [!] BLOCKED

## 1. Pre-Deployment Preparation

### Environment Setup
- [x] Node.js 18+ installed
- [x] npm packages installed
- [x] Hardhat configured
- [x] .env.sepolia.example created
- [ ] .env file created with real values
- [ ] PRIVATE_KEY set in .env
- [ ] SEPOLIA_RPC_URL set in .env
- [ ] ETHERSCAN_API_KEY set in .env
- [ ] ADMIN_ADDRESS set (optional)
- [ ] KEEPER_ADDRESS set (optional)

### Account Preparation
- [ ] Deployer account has at least 0.1 Sepolia ETH
- [ ] Admin account configured (if different)
- [ ] Keeper account configured
- [ ] Private key stored securely
- [ ] Backup of deployment addresses planned

### Contract Verification
- [x] VolatilityOracle.sol compiles
- [x] RiskManager.sol compiles
- [x] SqueethArbExecutor.sol compiles
- [x] CommitReveal.sol compiles
- [ ] All contracts compile without warnings
- [ ] Gas usage within acceptable limits

## 2. Testing

### Unit Tests
- [x] VolatilityOracle.test.ts created
- [x] RiskManager.test.ts created
- [x] CommitReveal.test.ts created
- [x] SqueethArbExecutor.test.ts created
- [x] Integration.test.ts created
- [ ] All tests pass locally
- [ ] Test coverage > 80%

### Integration Tests
- [x] test_opyn_provider.py created
- [x] test_signal_execution.py created
- [ ] Python tests pass
- [ ] Contract integration verified

### Pre-Deployment Checks
- [ ] `node deployment/scripts/check-deployment.js` passes
- [ ] No security vulnerabilities detected
- [ ] Gas costs estimated
- [ ] Deployment addresses planned

## 3. Deployment Execution

### Core Contracts
- [ ] Deploy VolatilityOracle
- [ ] Deploy RiskManager
- [ ] Deploy CommitReveal
- [ ] Deploy SqueethArbExecutor
- [ ] All deployments confirmed on-chain
- [ ] deployment/sepolia.json created

### Verification
- [ ] VolatilityOracle verified on Etherscan
- [ ] RiskManager verified on Etherscan
- [ ] CommitReveal verified on Etherscan
- [ ] SqueethArbExecutor verified on Etherscan
- [ ] Source code visible on explorer

### Configuration
- [ ] Keeper authorized on RiskManager
- [ ] Executor authorized on RiskManager
- [ ] Keeper set as signal caller on Executor
- [ ] Oracle initialized with first data
- [ ] Risk limits configured correctly
- [ ] Regime-based limits set

## 4. Post-Deployment Testing

### On-Chain Tests
- [ ] Oracle can be updated
- [ ] RiskManager approves valid trades
- [ ] RiskManager rejects invalid trades
- [ ] Executor executes signals correctly
- [ ] Commit-reveal flow works
- [ ] Emergency functions work

### End-to-End Test
- [ ] Generate off-chain signal
- [ ] Validate with risk manager
- [ ] Execute on-chain trade
- [ ] Verify position opened
- [ ] Close position
- [ ] Verify PnL tracked

### Integration Tests
- [ ] Python → Solidity bridge works
- [ ] Oracle updates from Python work
- [ ] Signal execution from Python works
- [ ] Events are logged correctly

## 5. Monitoring Setup

### Logging
- [ ] Contract events monitored
- [ ] Transaction logs collected
- [ ] Error alerts configured

### Metrics
- [ ] Gas usage tracked
- [ ] Execution frequency tracked
- [ ] PnL tracked
- [ ] Position sizes tracked

### Alerts
- [ ] Circuit breaker triggers alert
- [ ] Failed trades alert
- [ ] Stale oracle data alert
- [ ] Risk limit breach alert

## 6. Documentation

### Deployment Records
- [ ] Deployment addresses documented
- [ ] Transaction hashes recorded
- [ ] Block numbers recorded
- [ ] Initial configuration recorded

### Runbooks
- [ ] Deployment runbook complete
- [ ] Emergency procedures documented
- [ ] Maintenance procedures documented
- [ ] Troubleshooting guide complete

### Configuration
- [ ] Risk limits documented
- [ ] Oracle settings documented
- [ ] Authorized addresses listed
- [ ] Contract ABIs exported

## 7. Sign-Off

### Pre-Production
- [ ] Code reviewed
- [ ] Security audit passed (if applicable)
- [ ] Stakeholder approval obtained
- [ ] Deployment window scheduled

### Production Readiness
- [ ] All checklist items complete
- [ ] No critical blockers
- [ ] Rollback plan prepared
- [ ] Support team notified

## Quick Deploy Commands

```bash
# 1. Setup environment
cp .env.sepolia.example .env
# Edit .env with real values

# 2. Install dependencies (if needed)
npm install

# 3. Compile contracts
npm run compile

# 4. Run tests
npm run test

# 5. Pre-deployment check
node deployment/scripts/check-deployment.js

# 6. Deploy to Sepolia
npm run deploy:sepolia

# 7. Verify contracts
npm run verify:sepolia

# 8. Initialize oracle
node deployment/scripts/init-oracle.js

# 9. Run on-chain tests
npx hardhat test contracts/test/Integration.test.ts --network sepolia
```

## Emergency Contacts

- Admin: [ADDRESS]
- Deployer: [ADDRESS]
- Keeper: [ADDRESS]
- Support: [CONTACT]

## Deployment URLs

- Etherscan: https://sepolia.etherscan.io/
- RPC: https://rpc.sepolia.org
- Faucet: https://sepoliafaucet.com/

---

**Last Updated**: 2026-04-22
**Version**: 1.0.0
