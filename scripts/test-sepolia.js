const hre = require("hardhat");

async function main() {
  const deployment = require("../deployments/sepolia.json");
  const [signer] = await hre.ethers.getSigners();

  console.log("\n=== SEPOLIA CONTRACT TESTING ===\n");
  console.log("Testing from account:", signer.address);

  // Test VolatilityOracle
  console.log("\n--- VolatilityOracle ---");
  const oracle = await hre.ethers.getContractAt("VolatilityOracle", deployment.contracts.VolatilityOracle);

  const latest = await oracle.latestData();
  console.log("Latest volatility:");
  console.log("  Variance:", hre.ethers.formatEther(latest.variance));
  console.log("  Volatility:", hre.ethers.formatEther(latest.volatility));
  console.log("  Regime:", latest.regime);

  const regime = await oracle.getRegime();
  console.log("  Current regime:", ["LOW", "NORMAL", "ELEVATED", "EXTREME"][regime]);

  // Test RiskManager
  console.log("\n--- RiskManager ---");
  const riskMgr = await hre.ethers.getContractAt("RiskManager", deployment.contracts.RiskManager);

  const limits = await riskMgr.getRiskLimits();
  console.log("Risk limits:");
  console.log("  Max position:", hre.ethers.formatEther(limits.maxPositionSize), "ETH");
  console.log("  Max leverage:", limits.maxLeverage.toString());

  const isPaused = await riskMgr.paused();
  console.log("  Paused:", isPaused);

  const isCircuitBreaker = await riskMgr.isCircuitBreakerActive();
  console.log("  Circuit breaker active:", isCircuitBreaker);

  // Test SqueethArbExecutor
  console.log("\n--- SqueethArbExecutor ---");
  const executor = await hre.ethers.getContractAt("SqueethArbExecutor", deployment.contracts.SqueethArbExecutor);

  const position = await executor.currentPosition();
  console.log("Current position:", position.toString());

  const [pos, maxPos, cooldown] = await executor.getPositionDetails();
  console.log("Position details:");
  console.log("  Position:", pos.toString());
  console.log("  Max position:", hre.ethers.formatEther(maxPos));
  console.log("  Cooldown remaining:", cooldown.toString(), "seconds");

  const signalCaller = await executor.signalCaller();
  console.log("  Signal caller:", signalCaller);

  // Test CommitReveal
  console.log("\n--- CommitReveal ---");
  const commitReveal = await hre.ethers.getContractAt("CommitReveal", deployment.contracts.CommitReveal);

  const minDelay = await commitReveal.minRevealDelay();
  const maxDelay = await commitReveal.maxRevealDelay();
  const nonce = await commitReveal.nonce();

  console.log("Commit-reveal config:");
  console.log("  Min reveal delay:", minDelay.toString(), "blocks");
  console.log("  Max reveal delay:", maxDelay.toString(), "blocks");
  console.log("  Current nonce:", nonce.toString());

  console.log("\n=== ALL TESTS PASSED ===\n");
}

main().catch(console.error);
