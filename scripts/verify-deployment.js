const hre = require("hardhat");

async function main() {
  const deployment = require("../deployments/sepolia.json");

  console.log("\n=== SEPOLIA DEPLOYMENT VERIFICATION ===\n");

  for (const [name, address] of Object.entries(deployment.contracts)) {
    const code = await hre.ethers.provider.getCode(address);
    const isDeployed = code !== "0x";

    console.log(`${name}:`);
    console.log(`  Address: ${address}`);
    console.log(`  Status: ${isDeployed ? "✅ Deployed" : "❌ Not found"}`);
    console.log(`  Etherscan: https://sepolia.etherscan.io/address/${address}`);
    console.log("");
  }

  console.log("Deployer:", deployment.deployer);
  console.log("Deployed at:", deployment.deployedAt);
}

main().catch(console.error);
