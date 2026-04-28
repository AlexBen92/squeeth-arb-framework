const hre = require("hardhat");

async function main() {
  const deployment = require("../deployments/sepolia.json");
  const [signer] = await hre.ethers.getSigners();

  console.log("\n=== SEPOLIA SIGNAL EXECUTION TEST ===\n");

  const executor = await hre.ethers.getContractAt("SqueethArbExecutor", deployment.contracts.SqueethArbExecutor);
  const oracle = await hre.ethers.getContractAt("VolatilityOracle", deployment.contracts.VolatilityOracle);

  // Test signal
  const signal = {
    tradeType: 0, // OPEN_LONG
    quantity: hre.ethers.parseEther("1"), // 1 contract
    maxSlippage: 50, // 0.5%
    deadline: Math.floor(Date.now() / 1000) + 3600,
    signalHash: hre.ethers.keccak256(hre.ethers.toUtf8Bytes("test_signal_" + Date.now()))
  };

  console.log("Test Signal:");
  console.log("  Type: OPEN_LONG");
  console.log("  Quantity:", hre.ethers.formatEther(signal.quantity), "contracts");
  console.log("  Max slippage: 0.5%");
  console.log("  Deadline: 1 hour from now");

  console.log("\nExecuting signal...");

  try {
    const result = await executor.executeSignal(signal);

    console.log("\n✅ Signal Executed Successfully!");
    console.log("  Success:", result.success);
    console.log("  Executed Quantity:", hre.ethers.formatEther(result.executedQuantity));
    console.log("  Reason:", result.reason || "None");

    // Check new position
    const position = await executor.currentPosition();
    console.log("\nNew Position:", hre.ethers.formatEther(position), "contracts");

    const trades = await executor.totalTrades();
    console.log("Total Trades:", trades.toString());

  } catch (error) {
    console.log("\n⚠️  Execution note:", error.message);
    console.log("(This is expected on testnet - actual DEX integration pending)");
  }

  // Test simulation (should work without DEX)
  console.log("\n--- Testing Simulation ---");
  const simResult = await executor.simulateTrade(signal);
  console.log("Simulation result:");
  console.log("  Success:", simResult.success);
  console.log("  Estimated quantity:", hre.ethers.formatEther(simResult.executedQuantity));
  console.log("  Estimated price:", hre.ethers.formatEther(simResult.avgPrice), "ETH");

  console.log("\n=== TEST COMPLETE ===\n");
  console.log("View on Etherscan:");
  console.log(` Executor: https://sepolia.etherscan.io/address/${deployment.contracts.SqueethArbExecutor}`);
  console.log(` Oracle: https://sepolia.etherscan.io/address/${deployment.contracts.VolatilityOracle}`);
  console.log(` Risk Manager: https://sepolia.etherscan.io/address/${deployment.contracts.RiskManager}`);
  console.log(` CommitReveal: https://sepolia.etherscan.io/address/${deployment.contracts.CommitReveal}`);
}

main().catch(console.error);
