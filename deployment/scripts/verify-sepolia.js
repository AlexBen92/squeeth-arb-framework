#!/usr/bin/env node
/**
 * Verification Script for Sepolia Deployment
 *
 * Verifies all deployed contracts on Etherscan and runs validation checks
 *
 * Usage:
 *   node deployment/scripts/verify-sepolia.js
 */

const { ethers } = require("hardhat");
const fs = require("fs");
const path = require("path");

const NETWORK_NAME = "sepolia";
const ETHERSCAN_API_KEY = process.env.ETHERSCAN_API_KEY;
const DEPLOYMENT_FILE = path.join(__dirname, `../../deployments/${NETWORK_NAME}.json`);

// Verification status
const verificationStatus = {
  total: 0,
  verified: 0,
  failed: [],
};

// Check if deployment file exists
function checkDeploymentFile() {
  console.log("\n📋 Checking deployment file...");

  if (!fs.existsSync(DEPLOYMENT_FILE)) {
    console.error(`❌ Deployment file not found: ${DEPLOYMENT_FILE}`);
    console.log(`   Run deployment first: npm run deploy:sepolia`);
    process.exit(1);
  }

  const deployment = JSON.parse(fs.readFileSync(DEPLOYMENT_FILE, "utf8"));
  console.log(`✅ Deployment file found: ${DEPLOYMENT_FILE}`);
  console.log(`   Deployed at: ${deployment.deployedAt}`);

  return deployment;
}

// Verify contract on Etherscan
async function verifyContract(address, contractPath, constructorArgs = []) {
  console.log(`\n🔍 Verifying ${contractPath}...`);
  console.log(`   Address: ${address}`);

  try {
    await hre.run("verify:verify", {
      address: address,
      constructorArguments: constructorArgs,
    });

    console.log(`✅ Verified on Etherscan`);
    verificationStatus.verified++;
    return true;
  } catch (error) {
    if (error.message.includes("Already Verified")) {
      console.log(`✅ Already verified on Etherscan`);
      verificationStatus.verified++;
      return true;
    }

    console.error(`❌ Verification failed: ${error.message}`);
    verificationStatus.failed.push({ address, contractPath, error: error.message });
    return false;
  }
}

// Run contract validation checks
async function validateContract(name, address, abi) {
  console.log(`\n🧪 Validating ${name}...`);

  try {
    const contract = await ethers.getContractAt(abi, address);

    // Check contract has code
    const code = await ethers.provider.getCode(address);
    if (code === "0x") {
      console.error(`❌ No contract code at ${address}`);
      return false;
    }
    console.log(`✅ Contract code exists`);

    // Test basic function call
    if (name === "VolatilityOracle") {
      const variance = await contract.getLatestVolatility();
      console.log(`✅ Oracle responding - variance: ${variance}`);
    }

    if (name === "RiskManager") {
      const limits = await contract.getRiskLimits();
      console.log(`✅ RiskManager responding - maxPosition: ${limits.maxPositionSize}`);
    }

    return true;
  } catch (error) {
    console.error(`❌ Validation failed: ${error.message}`);
    return false;
  }
}

// Main verification flow
async function main() {
  console.log("\n" + "=".repeat(60));
  console.log("  SEPOLIA DEPLOYMENT VERIFICATION");
  console.log("=".repeat(60));

  // Check API key
  if (!ETHERSCAN_API_KEY) {
    console.error("\n❌ ETHERSCAN_API_KEY not set in .env");
    process.exit(1);
  }

  // Load deployment
  const deployment = checkDeploymentFile();

  console.log("\n📦 Contracts to verify:");
  Object.entries(deployment.contracts).forEach(([name, address]) => {
    console.log(`   ${name}: ${address}`);
    verificationStatus.total++;
  });

  // Verify each contract
  console.log("\n" + "=".repeat(60));
  console.log("  CONTRACT VERIFICATION");
  console.log("=".repeat(60));

  const contractConfigs = [
    {
      name: "VolatilityOracle",
      address: deployment.contracts.VolatilityOracle,
      constructorArgs: [
        3600,  // maxDataAge
        300,   // minUpdateInterval
        1,     // version
      ],
    },
    {
      name: "RiskManager",
      address: deployment.contracts.RiskManager,
      constructorArgs: [
        {
          maxPositionSize: ethers.parseEther("100"),
          maxOpenExposure: ethers.parseEther("1000"),
          maxLeverage: 5,
          maxDrawdown: 20,
          dailyLossLimit: ethers.parseEther("50"),
          maxGamma: ethers.parseEther("150"),
          maxVega: ethers.parseEther("75"),
          maxDelta: ethers.parseEther("200"),
        },
        3600,  // circuitBreakerDuration
      ],
    },
    {
      name: "CommitReveal",
      address: deployment.contracts.CommitReveal,
      constructorArgs: [
        3,    // minRevealDelay
        100,  // maxRevealDelay
      ],
    },
    {
      name: "SqueethArbExecutor",
      address: deployment.contracts.SqueethArbExecutor,
      constructorArgs: [
        ethers.ZeroAddress,  // squeethPool (mock)
        ethers.ZeroAddress,  // ethPool (mock)
        deployment.contracts.RiskManager,
        deployment.contracts.VolatilityOracle,
        ethers.parseEther("100"),  // maxPositionSize
        60,                      // cooldownPeriod
      ],
    },
  ];

  for (const config of contractConfigs) {
    await verifyContract(config.address, `contracts/${config.name}.sol:${config.name}`, config.constructorArgs);
  }

  // Run validation checks
  console.log("\n" + "=".repeat(60));
  console.log("  CONTRACT VALIDATION");
  console.log("=".repeat(60));

  for (const config of contractConfigs) {
    const artifact = await hre.artifacts.readArtifact(config.name);
    await validateContract(config.name, config.address, artifact.abi);
  }

  // Print summary
  console.log("\n" + "=".repeat(60));
  console.log("  VERIFICATION SUMMARY");
  console.log("=".repeat(60));
  console.log(`Total contracts:    ${verificationStatus.total}`);
  console.log(`Verified:           ${verificationStatus.verified}`);
  console.log(`Failed:             ${verificationStatus.failed.length}`);

  if (verificationStatus.failed.length > 0) {
    console.log("\n❌ Failed verifications:");
    verificationStatus.failed.forEach(({ address, contractPath, error }) => {
      console.log(`   ${address} (${contractPath}): ${error}`);
    });
  }

  // Generate verification report
  const report = {
    network: NETWORK_NAME,
    verifiedAt: new Date().toISOString(),
    summary: {
      total: verificationStatus.total,
      verified: verificationStatus.verified,
      failed: verificationStatus.failed.length,
    },
    contracts: deployment.contracts,
  };

  const reportPath = `./deployments/${NETWORK_NAME}-verification.json`;
  fs.writeFileSync(reportPath, JSON.stringify(report, null, 2));
  console.log(`\n📄 Verification report saved: ${reportPath}`);

  if (verificationStatus.verified === verificationStatus.total) {
    console.log("\n✅ All contracts verified successfully!");
    process.exit(0);
  } else {
    console.log("\n⚠️  Some contracts could not be verified");
    process.exit(1);
  }
}

// Run
main().catch((error) => {
  console.error("\n❌ Verification failed:", error);
  process.exit(1);
});
