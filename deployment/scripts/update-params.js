/**
 * Update Contract Parameters
 *
 * This script updates risk limits, oracle settings, and other parameters
 * on deployed contracts. Useful for adjusting system behavior without redeploying.
 *
 * Usage:
 *   node deployment/scripts/update-params.js --network sepolia
 *   node deployment/scripts/update-params.js --network sepolia --risk
 *   node deployment/scripts/update-params.js --network sepolia --oracle
 */

const { ethers } = require("hardhat");
const fs = require("fs");
const path = require("path");

// Parse command line arguments
const args = process.argv.slice(2);
const updateRisk = args.includes("--risk") || args.includes("--all");
const updateOracle = args.includes("--oracle") || args.includes("--all");
const updateExecutor = args.includes("--executor") || args.includes("--all");

async function main() {
  console.log("\n" + "=".repeat(60));
  console.log("  PARAMETER UPDATE SCRIPT");
  console.log("=".repeat(60));

  const network = hre.network.name;
  const deploymentPath = path.join(__dirname, `../../deployments/${network}.json`);

  if (!fs.existsSync(deploymentPath)) {
    console.error(`❌ Deployment not found. Deploy first: npm run deploy:${network}`);
    process.exit(1);
  }

  const deployment = JSON.parse(fs.readFileSync(deploymentPath, "utf8"));
  const { deployer, contracts } = deployment;

  console.log(`\n📋 Network: ${network}`);
  console.log(`👤 Deployer: ${deployer}`);
  console.log(`\n📍 Deployed Contracts:`);
  console.log(`   VolatilityOracle:  ${contracts.VolatilityOracle}`);
  console.log(`   RiskManager:       ${contracts.RiskManager}`);
  console.log(`   SqueethArbExecutor: ${contracts.SqueethArbExecutor}`);

  // ========================================================================
  // Update RiskManager Parameters
  // ========================================================================

  if (updateRisk) {
    console.log("\n" + "-".repeat(60));
    console.log("  UPDATING RISK MANAGER PARAMETERS");
    console.log("-".repeat(60));

    const riskManager = await ethers.getContractAt("RiskManager", contracts.RiskManager);

    // New risk limits (customize as needed)
    const newLimits = {
      maxPositionSize: ethers.parseEther(process.env.SEPOLIA_MAX_POSITION_SIZE || "100"),
      maxOpenExposure: ethers.parseEther(process.env.SEPOLIA_MAX_OPEN_EXPOSURE || "1000"),
      maxLeverage: parseInt(process.env.SEPOLIA_MAX_LEVERAGE || "5"),
      maxDrawdown: parseInt(process.env.SEPOLIA_MAX_DRAWDOWN || "20"),
      dailyLossLimit: ethers.parseEther(process.env.SEPOLIA_DAILY_LOSS_LIMIT || "50"),
      maxGamma: ethers.parseEther(process.env.SEPOLIA_MAX_GAMMA || "150"),
      maxVega: ethers.parseEther(process.env.SEPOLIA_MAX_VEGA || "75"),
      maxDelta: ethers.parseEther(process.env.SEPOLIA_MAX_DELTA || "200"),
    };

    console.log("\n📊 New Risk Limits:");
    console.log(`   Max Position Size: ${ethers.formatEther(newLimits.maxPositionSize)} ETH`);
    console.log(`   Max Open Exposure: ${ethers.formatEther(newLimits.maxOpenExposure)} ETH`);
    console.log(`   Max Leverage:      ${newLimits.maxLeverage}x`);
    console.log(`   Max Drawdown:      ${newLimits.maxDrawdown}%`);
    console.log(`   Daily Loss Limit:  ${ethers.formatEther(newLimits.dailyLossLimit)} ETH`);

    try {
      const tx = await riskManager.setRiskLimits(newLimits);
      console.log(`\n🔄 Updating... TX: ${tx.hash}`);
      await tx.wait();
      console.log(`✅ Risk limits updated`);
    } catch (error) {
      console.error(`❌ Failed to update risk limits: ${error.message}`);
    }

    // Update regime-based limits
    const regimeLimits = {
      0: ethers.parseEther("100"), // LOW: 100% of max
      1: ethers.parseEther("100"), // NORMAL: 100% of max
      2: ethers.parseEther("50"),  // ELEVATED: 50% of max
      3: ethers.parseEther("25"),  // EXTREME: 25% of max
    };

    console.log("\n📊 Regime-Based Position Limits:");
    for (const [regime, limit] of Object.entries(regimeLimits)) {
      const regimeName = ["LOW", "NORMAL", "ELEVATED", "EXTREME"][regime];
      console.log(`   ${regimeName}: ${ethers.formatEther(limit)} ETH`);

      try {
        const tx = await riskManager.setRegimeMaxPosition(regime, limit);
        await tx.wait();
      } catch (error) {
        console.error(`   ❌ Failed to set ${regimeName} limit: ${error.message}`);
      }
    }
    console.log(`✅ Regime limits updated`);
  }

  // ========================================================================
  // Update Oracle Parameters
  // ========================================================================

  if (updateOracle) {
    console.log("\n" + "-".repeat(60));
    console.log("  UPDATING ORACLE PARAMETERS");
    console.log("-".repeat(60));

    const oracle = await ethers.getContractAt("VolatilityOracle", contracts.VolatilityOracle);

    const maxAge = parseInt(process.env.ORACLE_MAX_DATA_AGE || "3600");
    const minInterval = parseInt(process.env.ORACLE_MIN_UPDATE_INTERVAL || "300");

    console.log("\n⏱️  New Oracle Parameters:");
    console.log(`   Max Data Age:       ${maxAge}s (${maxAge / 60} minutes)`);
    console.log(`   Min Update Interval: ${minInterval}s (${minInterval / 60} minutes)`);

    try {
      const tx1 = await oracle.setMaxDataAge(maxAge);
      console.log(`\n🔄 Setting max data age... TX: ${tx1.hash}`);
      await tx1.wait();
      console.log(`✅ Max data age updated`);

      const tx2 = await oracle.setMinUpdateInterval(minInterval);
      console.log(`🔄 Setting min update interval... TX: ${tx2.hash}`);
      await tx2.wait();
      console.log(`✅ Min update interval updated`);
    } catch (error) {
      console.error(`❌ Failed to update oracle parameters: ${error.message}`);
    }
  }

  // ========================================================================
  // Update Executor Parameters
  // ========================================================================

  if (updateExecutor) {
    console.log("\n" + "-".repeat(60));
    console.log("  UPDATING EXECUTOR PARAMETERS");
    console.log("-".repeat(60));

    const executor = await ethers.getContractAt("SqueethArbExecutor", contracts.SqueethArbExecutor);

    const maxPosition = ethers.parseEther(process.env.SEPOLIA_MAX_POSITION_SIZE || "100");
    const cooldown = parseInt(process.env.EXECUTOR_COOLDOWN || "60");

    console.log("\n⚙️  New Executor Parameters:");
    console.log(`   Max Position Size: ${ethers.formatEther(maxPosition)} ETH`);
    console.log(`   Cooldown Period:   ${cooldown}s`);

    try {
      const tx1 = await executor.setMaxPositionSize(maxPosition);
      console.log(`\n🔄 Setting max position size... TX: ${tx1.hash}`);
      await tx1.wait();
      console.log(`✅ Max position size updated`);

      const tx2 = await executor.setCooldownPeriod(cooldown);
      console.log(`🔄 Setting cooldown period... TX: ${tx2.hash}`);
      await tx2.wait();
      console.log(`✅ Cooldown period updated`);
    } catch (error) {
      console.error(`❌ Failed to update executor parameters: ${error.message}`);
    }
  }

  // ========================================================================
  // Summary
  // ========================================================================

  console.log("\n" + "=".repeat(60));
  console.log("  PARAMETER UPDATE COMPLETE");
  console.log("=".repeat(60));

  if (!updateRisk && !updateOracle && !updateExecutor) {
    console.log("\n⚠️  No update flags specified. Use:");
    console.log("   --risk     Update RiskManager parameters");
    console.log("   --oracle   Update Oracle parameters");
    console.log("   --executor Update Executor parameters");
    console.log("   --all      Update all parameters");
  }

  console.log("\n");
}

main()
  .then(() => process.exit(0))
  .catch((error) => {
    console.error(error);
    process.exit(1);
  });
