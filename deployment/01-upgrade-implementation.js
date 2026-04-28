/**
 * Upgrade Script - For contract upgrades
 *
 * Usage:
 *   hardhat deploy --network sepolia --tags upgrade
 */

const { ethers, upgrades } = require("hardhat");
const fs = require("fs");

module.exports = async function ({ deployments, getNamedAccounts, network }) {
  const { execute } = deployments;
  const { deployer } = await getNamedAccounts();

  // Load existing deployment
  const deploymentPath = `./deployments/${network.name}.json`;
  let existingDeployment;

  try {
    existingDeployment = JSON.parse(fs.readFileSync(deploymentPath, "utf8"));
  } catch (e) {
    console.error(`No existing deployment found at ${deploymentPath}`);
    return;
  }

  console.log("\n==================== CONTRACT UPGRADE ====================");
  console.log(`Network: ${network.name}`);
  console.log(`Deployer: ${deployer}`);
  console.log("================================================================\n");

  // Example: Upgrade VolatilityOracle with new implementation
  // Commented out - uncomment when actually upgrading
  /*
  const VolatilityOracleV2 = await ethers.getContractFactory("VolatilityOracleV2");

  const proxyAddress = existingDeployment.contracts.VolatilityOracle;

  console.log(`Upgrading VolatilityOracle at ${proxyAddress}...`);

  const upgraded = await upgrades.upgradeProxy(proxyAddress, VolatilityOracleV2);
  await upgraded.deployed();

  console.log(`✅ VolatilityOracle upgraded to V2`);

  // Update deployment file
  existingDeployment.contracts.VolatilityOracle = upgraded.address;
  existingDeployment.upgradeHistory = existingDeployment.upgradeHistory || [];
  existingDeployment.upgradeHistory.push({
    contract: "VolatilityOracle",
    from: "V1",
    to: "V2",
    timestamp: new Date().toISOString(),
    txHash: upgraded.deployTransaction.hash,
  });

  fs.writeFileSync(deploymentPath, JSON.stringify(existingDeployment, null, 2));
  */
};

module.exports.tags = ["upgrade"];
