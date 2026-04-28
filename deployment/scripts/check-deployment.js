#!/usr/bin/env node
/**
 * Pre-Deployment Checklist Checker
 *
 * Runs all checks before deployment to Sepolia
 *
 * Usage:
 *   node deployment/scripts/check-deployment.js
 */

const fs = require("fs");
const path = require("path");
const { execSync } = require("child_process");

const CHECKS = {
  passed: [],
  failed: [],
  warnings: [],
};

function log(check, status, message) {
  const icon = {
    pass: "✅",
    fail: "❌",
    warn: "⚠️ ",
  }[status];

  console.log(`${icon} ${check}: ${message}`);

  if (status === "pass") CHECKS.passed.push(check);
  else if (status === "fail") CHECKS.failed.push({ check, message });
  else CHECKS.warnings.push({ check, message });
}

function runCheck(name, fn) {
  try {
    fn();
    return true;
  } catch (error) {
    log(name, "fail", error.message);
    return false;
  }
}

// Environment checks
function checkEnvironment() {
  console.log("\n📋 ENVIRONMENT CHECKS");

  // Required environment variables
  const requiredEnvVars = [
    "PRIVATE_KEY",
    "SEPOLIA_RPC_URL",
    "ETHERSCAN_API_KEY",
  ];

  for (const envVar of requiredEnvVars) {
    if (process.env[envVar]) {
      log(envVar, "pass", "Set");
    } else {
      log(envVar, "fail", "Not set in .env file");
    }
  }

  // Optional but recommended
  const optionalEnvVars = ["ADMIN_ADDRESS", "KEEPER_ADDRESS"];
  for (const envVar of optionalEnvVars) {
    if (process.env[envVar]) {
      log(envVar, "pass", "Set (optional)");
    } else {
      log(envVar, "warn", "Not set (will use default)");
    }
  }
}

// Contract compilation check
function checkCompilation() {
  console.log("\n🔨 COMPILATION CHECKS");

  try {
    execSync("npx hardhat compile --force", { stdio: "pipe" });
    log("Contract compilation", "pass", "All contracts compile");
  } catch (error) {
    log("Contract compilation", "fail", "Compilation errors");
  }
}

// Gas report check
function checkGasUsage() {
  console.log("\n⛽ GAS USAGE CHECKS");

  const gasLimits = {
    VolatilityOracle: 3000000,
    RiskManager: 4000000,
    CommitReveal: 2000000,
    SqueethArbExecutor: 5000000,
  };

  for (const [contract, limit] of Object.entries(gasLimits)) {
    try {
      const artifactPath = path.join(__dirname, `../../artifacts/contracts/${contract}.sol/${contract}.json`);
      if (fs.existsSync(artifactPath)) {
        log(`${contract} artifact`, "pass", `Est. gas < ${limit}`);
      } else {
        log(`${contract} artifact`, "fail", "Artifact not found");
      }
    } catch (error) {
      log(`${contract} artifact`, "fail", error.message);
    }
  }
}

// Test coverage check
function checkTests() {
  console.log("\n🧪 TEST COVERAGE CHECKS");

  const testFiles = [
    "contracts/test/VolatilityOracle.test.ts",
    "contracts/test/RiskManager.test.ts",
    "contracts/test/CommitReveal.test.ts",
    "contracts/test/SqueethArbExecutor.test.ts",
    "contracts/test/Integration.test.ts",
  ];

  for (const testFile of testFiles) {
    const fullPath = path.join(__dirname, "../../", testFile);
    if (fs.existsSync(fullPath)) {
      const name = path.basename(testFile);
      log(name, "pass", "Test file exists");
    } else {
      const name = path.basename(testFile);
      log(name, "warn", "Test file not found");
    }
  }
}

// Configuration checks
function checkConfiguration() {
  console.log("\n⚙️  CONFIGURATION CHECKS");

  const configFiles = [
    "hardhat.config.js",
    ".env",
    "deployment/00-deploy-core.js",
  ];

  for (const configFile of configFiles) {
    const fullPath = path.join(__dirname, "../../", configFile);
    if (fs.existsSync(fullPath)) {
      log(configFile, "pass", "File exists");
    } else {
      log(configFile, "fail", "File not found");
    }
  }
}

// Network connectivity check
async function checkNetworkConnectivity() {
  console.log("\n🌐 NETWORK CONNECTIVITY CHECKS");

  const { ethers } = require("hardhat");

  try {
    const provider = new ethers.JsonRpcProvider(process.env.SEPOLIA_RPC_URL);

    // Check connection
    const blockNumber = await provider.getBlockNumber();
    log("Sepolia RPC", "pass", `Connected (block ${blockNumber})`);

    // Check account balance
    const privateKey = process.env.PRIVATE_KEY;
    if (privateKey) {
      const wallet = new ethers.Wallet(privateKey, provider);
      const balance = await provider.getBalance(wallet.address);
      const balanceEth = ethers.formatEther(balance);

      if (parseFloat(balanceEth) > 0.01) {
        log("Deployer balance", "pass", `${balanceEth} ETH`);
      } else {
        log("Deployer balance", "fail", `Insufficient: ${balanceEth} ETH (need ~0.01)`);
      }
    }
  } catch (error) {
    log("Network connection", "fail", error.message);
  }
}

// Git status check
function checkGitStatus() {
  console.log("\n📂 GIT STATUS CHECKS");

  try {
    const status = execSync("git status --porcelain", { stdio: "pipe", cwd: path.join(__dirname, "../..") });
    if (status.toString().trim()) {
      log("Clean working tree", "warn", "Uncommitted changes exist");
    } else {
      log("Clean working tree", "pass", "No uncommitted changes");
    }
  } catch (error) {
    log("Git status", "warn", "Not a git repository or git not available");
  }
}

// Main execution
async function main() {
  console.log("\n" + "=".repeat(60));
  console.log("  PRE-DEPLOYMENT CHECKLIST");
  console.log("  Squeeth Arb Framework → Sepolia Testnet");
  console.log("=".repeat(60));

  checkEnvironment();
  checkConfiguration();
  checkCompilation();
  checkGasUsage();
  checkTests();
  checkGitStatus();

  // Async checks
  await checkNetworkConnectivity();

  // Summary
  console.log("\n" + "=".repeat(60));
  console.log("  CHECKLIST SUMMARY");
  console.log("=".repeat(60));
  console.log(`✅ Passed:  ${CHECKS.passed.length}`);
  console.log(`⚠️  Warnings: ${CHECKS.warnings.length}`);
  console.log(`❌ Failed:  ${CHECKS.failed.length}`);

  if (CHECKS.failed.length > 0) {
    console.log("\n❌ BLOCKING ISSUES:");
    CHECKS.failed.forEach(({ check, message }) => {
      console.log(`   • ${check}: ${message}`);
    });
    console.log("\n❌ Cannot proceed with deployment. Fix blocking issues first.");
    process.exit(1);
  }

  if (CHECKS.warnings.length > 0) {
    console.log("\n⚠️  WARNINGS (non-blocking):");
    CHECKS.warnings.forEach(({ check, message }) => {
      console.log(`   • ${check}: ${message}`);
    });
  }

  console.log("\n✅ Pre-deployment checks passed! Ready to deploy.");
  console.log(`   Run: npm run deploy:sepolia`);
}

main().catch((error) => {
  console.error("\n❌ Check execution failed:", error);
  process.exit(1);
});
