const { ethers } = require("hardhat");

const SEPOLIA_RISK_LIMITS = {
  maxPositionSize: ethers.parseEther("100"),
  maxOpenExposure: ethers.parseEther("1000"),
  maxLeverage: 5,
  maxDrawdown: 20,
  dailyLossLimit: ethers.parseEther("50"),
  maxGamma: ethers.parseEther("150"),
  maxVega: ethers.parseEther("75"),
  maxDelta: ethers.parseEther("200"),
};

const CIRCUIT_BREAKER_DURATION = 3600;

const ORACLE_CONFIG = {
  maxDataAge: 3600,
  minUpdateInterval: 300,
  version: 1,
};

const COMMIT_REVEAL_CONFIG = {
  minRevealDelay: 3,
  maxRevealDelay: 100,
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

  // Deploy VolatilityOracle
  const oracle = await deploy("VolatilityOracle", {
    from: deployer,
    args: [
      ORACLE_CONFIG.maxDataAge,
      ORACLE_CONFIG.minUpdateInterval,
      ORACLE_CONFIG.version,
    ],
    log: true,
  });

  log(`✅ VolatilityOracle deployed: ${oracle.address}`);

  // Initialize oracle
  const oracleContract = await ethers.getContractAt("VolatilityOracle", oracle.address);
  const initialData = {
    timestamp: Math.floor(Date.now() / 1000),
    variance: ethers.parseEther("0.25"),
    volatility: ethers.parseEther("0.5"),
    confidence: 100,
    regime: 1,
    hestonVariance: ethers.parseEther("0.24"),
    egarchVariance: ethers.parseEther("0.26"),
    ivVariance: ethers.parseEther("0.25"),
    ethPrice: ethers.parseEther("3000"),
    modelHash: ethers.ZeroHash,
  };

  try {
    const tx = await oracleContract.updateVolatility(initialData, "0x");
    await tx.wait();
    log(`✅ VolatilityOracle initialized`);
  } catch (e) {
    log(`⚠️  Failed to initialize oracle: ${e.message}`);
  }

  // Deploy RiskManager
  const riskManager = await deploy("RiskManager", {
    from: deployer,
    args: [SEPOLIA_RISK_LIMITS, CIRCUIT_BREAKER_DURATION],
    log: true,
  });

  log(`✅ RiskManager deployed: ${riskManager.address}`);

  // Deploy CommitReveal
  const commitReveal = await deploy("CommitReveal", {
    from: deployer,
    args: [COMMIT_REVEAL_CONFIG.minRevealDelay, COMMIT_REVEAL_CONFIG.maxRevealDelay],
    log: true,
  });

  log(`✅ CommitReveal deployed: ${commitReveal.address}`);

  // Deploy SqueethArbExecutor
  const executor = await deploy("SqueethArbExecutor", {
    from: deployer,
    args: [
      ethers.ZeroAddress,  // squeethPool (to be set later)
      ethers.ZeroAddress,  // ethPool (to be set later)
      riskManager.address,
      oracle.address,
      SEPOLIA_RISK_LIMITS.maxPositionSize,
      60,  // 60 second cooldown
    ],
    log: true,
  });

  log(`✅ SqueethArbExecutor deployed: ${executor.address}`);

  // Post-deployment configuration
  log(`\n==================== POST-DEPLOYMENT ====================`);

  const riskContract = await ethers.getContractAt("RiskManager", riskManager.address);

  try {
    await riskContract.authorizeCaller(keeper || deployer);
    log(`✅ Caller authorized on RiskManager`);
  } catch (e) {
    log(`⚠️  Failed to authorize caller: ${e.message}`);
  }

  try {
    await riskContract.authorizeCaller(executor.address);
    log(`✅ Executor authorized on RiskManager`);
  } catch (e) {
    log(`⚠️  Failed to authorize executor: ${e.message}`);
  }

  const executorContract = await ethers.getContractAt("SqueethArbExecutor", executor.address);

  try {
    const setCallerTx = await executorContract.setSignalCaller(keeper || deployer);
    await setCallerTx.wait();
    log(`✅ Signal caller set on Executor`);
  } catch (e) {
    log(`⚠️  Failed to set signal caller: ${e.message}`);
  }

  // Summary
  log(`\n==================== DEPLOYMENT SUMMARY ====================`);
  log(`VolatilityOracle:  ${oracle.address}`);
  log(`RiskManager:       ${riskManager.address}`);
  log(`CommitReveal:      ${commitReveal.address}`);
  log(`SqueethArbExecutor: ${executor.address}`);
  log(`=================================================================\n`);

  // Save deployment
  const deploymentAddresses = {
    network: network.name,
    chainId: network.config.chainId,
    deployer,
    admin: admin || deployer,
    keeper: keeper || deployer,
    contracts: {
      VolatilityOracle: oracle.address,
      RiskManager: riskManager.address,
      CommitReveal: commitReveal.address,
      SqueethArbExecutor: executor.address,
    },
    deployedAt: new Date().toISOString(),
  };

  const fs = require("fs");
  fs.writeFileSync(
    `./deployments/${network.name}.json`,
    JSON.stringify(deploymentAddresses, null, 2)
  );

  log(`Deployment saved to: deployments/${network.name}.json`);
};

module.exports.tags = ["core"];
module.exports.dependencies = [];
