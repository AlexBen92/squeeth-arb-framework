/**
 * SqueethArbFramework - Core Deployment Script
 *
 * Deploys all core contracts for Squeeth arbitrage on Sepolia:
 * 1. VolatilityOracle
 * 2. RiskManager
 * 3. CommitReveal
 * 4. SqueethArbExecutor
 *
 * Usage:
 *   hardhat deploy --network sepolia --tags core
 *   hardhat deploy --network sepolia --tags oracle
 *   hardhat deploy --network sepolia --tags risk
 */

const { ethers } = require("hardhat");

// Default risk limits for Sepolia testing
const SEPOLIA_RISK_LIMITS = {
  maxPositionSize: ethers.parseEther("100"),      // 100 contracts max
  maxOpenExposure: ethers.parseEther("1000"),     // 1000 DAI max exposure
  maxLeverage: 5,                                  // 5x max leverage
  maxDrawdown: 20,                                // 20% max drawdown
  dailyLossLimit: ethers.parseEther("50"),        // 50 DAI daily loss limit
  maxGamma: ethers.parseEther("150"),             // Gamma limit
  maxVega: ethers.parseEther("75"),               // Vega limit
  maxDelta: ethers.parseEther("200"),             // Delta limit
};

// Circuit breaker settings
const CIRCUIT_BREAKER_DURATION = 3600; // 1 hour in seconds

// Oracle settings
const ORACLE_CONFIG = {
  maxDataAge: 3600,        // 1 hour
  minUpdateInterval: 300,  // 5 minutes
  version: 1,
};

// Commit-reveal settings
const COMMIT_REVEAL_CONFIG = {
  minRevealDelay: 3,       // 3 blocks minimum
  maxRevealDelay: 100,     // 100 blocks maximum
};

module.exports = async function ({ deployments, getNamedAccounts, network }) {
  const { deploy, log } = deployments;
  const { deployer, admin, keeper } = await getNamedAccounts();

  log(`\n==================== SQUEETH ARB DEPLOYMENT ====================`);
  log(`Network: ${network.name}`);
  log(`Deployer: ${deployer}`);
  log(`Admin: ${admin}`);
  log(`Keeper: ${keeper}`);
  log(`=================================================================\n`);

  // Deployment tags allow selective deployment
  const tags = ["core", "all"];

  // ========================================================================
  // 1. VolatilityOracle
  // ========================================================================

  const oracle = await deploy("VolatilityOracle", {
    from: deployer,
    args: [
      ORACLE_CONFIG.maxDataAge,
      ORACLE_CONFIG.minUpdateInterval,
      ORACLE_CONFIG.version,
    ],
    log: true,
    tags: [...tags, "oracle"],
  });

  log(`✅ VolatilityOracle deployed: ${oracle.address}`);

  // Initialize oracle with default values
  const oracleContract = await ethers.getContractAt("VolatilityOracle", oracle.address);
  const initialData = {
    timestamp: Math.floor(Date.now() / 1000),
    variance: ethers.parseEther("0.25"),  // 25% annualized variance
    volatility: ethers.parseEther("0.5"),  // 50% annualized vol
    confidence: 100,                        // 100% confidence for mock
    regime: 1,                              // NORMAL regime
    hestonVariance: ethers.parseEther("0.24"),
    egarchVariance: ethers.parseEther("0.26"),
    ivVariance: ethers.parseEther("0.25"),
    ethPrice: ethers.parseEther("3000"),
    modelHash: ethers.ZeroHash,
  };

  try {
    const tx = await oracleContract.updateVolatility(initialData, "0x");
    await tx.wait();
    log(`✅ VolatilityOracle initialized with mock data`);
  } catch (e) {
    log(`⚠️  Failed to initialize oracle: ${e.message}`);
  }

  // ========================================================================
  // 2. RiskManager
  // ========================================================================

  const riskManager = await deploy("RiskManager", {
    from: deployer,
    args: [
      SEPOLIA_RISK_LIMITS,
      CIRCUIT_BREAKER_DURATION,
    ],
    log: true,
    tags: [...tags, "risk"],
  });

  log(`✅ RiskManager deployed: ${riskManager.address}`);

  // Configure risk manager
  const riskContract = await ethers.getContractAt("RiskManager", riskManager.address);
  try {
    await riskContract.authorizeCaller(keeper);
    log(`✅ Keeper authorized on RiskManager`);
  } catch (e) {
    log(`⚠️  Failed to authorize keeper: ${e.message}`);
  }

  // ========================================================================
  // 3. CommitReveal
  // ========================================================================

  const commitReveal = await deploy("CommitReveal", {
    from: deployer,
    args: [
      COMMIT_REVEAL_CONFIG.minRevealDelay,
      COMMIT_REVEAL_CONFIG.maxRevealDelay,
    ],
    log: true,
    tags: [...tags, "commit-reveal"],
  });

  log(`✅ CommitReveal deployed: ${commitReveal.address}`);

  // ========================================================================
  // 4. SqueethArbExecutor
  // ========================================================================

  // Mock addresses for Sepolia (to be replaced with real ones)
  const mockSqueethPool = ethers.ZeroAddress;  // Will be set later
  const mockEthPool = ethers.ZeroAddress;

  const executor = await deploy("SqueethArbExecutor", {
    from: deployer,
    args: [
      mockSqueethPool,
      mockEthPool,
      riskManager.address,
      oracle.address,
      SEPOLIA_RISK_LIMITS.maxPositionSize,
      60, // 60 second cooldown
    ],
    log: true,
    tags: [...tags, "executor"],
  });

  log(`✅ SqueethArbExecutor deployed: ${executor.address}`);

  // ========================================================================
  // Post-Deployment Configuration
  // ========================================================================

  log(`\n==================== POST-DEPLOYMENT ====================`);

  // Authorize executor to query risk manager
  try {
    await riskContract.authorizeCaller(executor.address);
    log(`✅ Executor authorized on RiskManager`);
  } catch (e) {
    log(`⚠️  Failed to authorize executor: ${e.message}`);
  }

  // Authorize keeper on executor
  try {
    const executorContract = await ethers.getContractAt("SqueethArbExecutor", executor.address);
    const setCallerTx = await executorContract.setSignalCaller(keeper);
    await setCallerTx.wait();
    log(`✅ Keeper set as signal caller on Executor`);
  } catch (e) {
    log(`⚠️  Failed to set signal caller: ${e.message}`);
  }

  // ========================================================================
  // Deployment Summary
  // ========================================================================

  log(`\n==================== DEPLOYMENT SUMMARY ====================`);
  log(`VolatilityOracle:  ${oracle.address}`);
  log(`RiskManager:       ${riskManager.address}`);
  log(`CommitReveal:      ${commitReveal.address}`);
  log(`SqueethArbExecutor: ${executor.address}`);
  log(`=================================================================\n`);

  // Save deployment addresses for verification script
  const deploymentAddresses = {
    network: network.name,
    chainId: network.config.chainId,
    deployer,
    admin,
    keeper,
    contracts: {
      VolatilityOracle: oracle.address,
      RiskManager: riskManager.address,
      CommitReveal: commitReveal.address,
      SqueethArbExecutor: executor.address,
    },
    deployedAt: new Date().toISOString(),
  };

  const fs = require("fs");
  const deploymentPath = `./deployments/${network.name}.json`;
  fs.writeFileSync(
    deploymentPath,
    JSON.stringify(deploymentAddresses, null, 2)
  );

  log(`Deployment addresses saved to: ${deploymentPath}`);
};

module.exports.tags = ["core"];
module.exports.dependencies = [];
