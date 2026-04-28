/**
 * Initialize VolatilityOracle with First Data
 *
 * This script initializes the VolatilityOracle with the first
 * set of volatility data after deployment.
 *
 * Usage:
 *   node deployment/scripts/init-oracle.js
 */

const { ethers } = require("hardhat");
const fs = require("fs");
const path = require("path");

async function main() {
  console.log("\n" + "=".repeat(60));
  console.log("  VOLATILITY ORACLE INITIALIZATION");
  console.log("=".repeat(60));

  // Load deployment
  const network = hre.network.name;
  const deploymentPath = path.join(__dirname, `../../deployments/${network}.json`);

  if (!fs.existsSync(deploymentPath)) {
    console.error(`❌ Deployment not found. Deploy first: npm run deploy:${network}`);
    process.exit(1);
  }

  const deployment = JSON.parse(fs.readFileSync(deploymentPath, "utf8"));
  const oracleAddress = deployment.contracts.VolatilityOracle;

  console.log(`\n📡 Connecting to Oracle at ${oracleAddress}`);

  const oracle = await ethers.getContractAt("VolatilityOracle", oracleAddress);

  // Generate initial volatility data
  const now = Math.floor(Date.now() / 1000);

  const initialData = {
    timestamp: now,
    variance: ethers.parseEther("0.25"),  // 25% annualized variance
    volatility: ethers.parseEther("0.5"),  // 50% annualized vol
    confidence: 80,                         // 80% confidence
    regime: 1,                              // NORMAL regime
    hestonVariance: ethers.parseEther("0.24"),
    egarchVariance: ethers.parseEther("0.26"),
    ivVariance: ethers.parseEther("0.25"),
    ethPrice: ethers.parseEther("3000"),
    modelHash: ethers.ZeroHash,
  };

  console.log("\n📊 Initial Volatility Data:");
  console.log(`   Variance:     ${ethers.formatEther(initialData.variance)} (25%)`);
  console.log(`   Volatility:   ${ethers.formatEther(initialData.volatility)} (50%)`);
  console.log(`   Regime:       ${["LOW", "NORMAL", "ELEVATED", "EXTREME"][initialData.regime]}`);
  console.log(`   ETH Price:    $${ethers.formatEther(initialData.ethPrice)}`);

  // Update oracle
  console.log("\n🔄 Updating Oracle...");

  try {
    const tx = await oracle.updateVolatility(initialData, "0x");
    console.log(`   TX hash: ${tx.hash}`);

    const receipt = await tx.wait();
    console.log(`✅ Oracle initialized in block ${receipt.blockNumber}`);

    // Verify update
    const latest = await oracle.latestData();
    console.log("\n✅ Verification:");
    console.log(`   Variance: ${ethers.formatEther(latest.variance)}`);
    console.log(`   Regime:   ${latest.regime}`);

    // Check freshness
    const [isFresh, age] = await oracle.isFresh();
    console.log(`   Fresh:    ${isFresh} (${age}s old)`);

  } catch (error) {
    console.error(`❌ Failed to initialize oracle: ${error.message}`);

    if (error.message.includes("TooSoonToUpdate")) {
      console.log("\n⚠️  Oracle was just updated. Wait 5 minutes before updating again.");
    }

    process.exit(1);
  }

  // Create update script for Python integration
  const updateScript = `
#!/usr/bin/env python3
"""
Update VolatilityOracle from Python

This script demonstrates how to update the on-chain oracle
from the Python volatility models.
"""

from web3 import Web3
import os
from dotenv import load_dotenv

# Load environment
load_dotenv()

# Connect to Sepolia
w3 = Web3(Web3.HTTPProvider(os.getenv("SEPOLIA_RPC_URL")))
private_key = os.getenv("PRIVATE_KEY")

# Oracle address
ORACLE_ADDRESS = "${oracleAddress}"

# Oracle ABI (minimal needed for update)
ORACLE_ABI = [
    {
        "inputs": [
            {"components": [
                {"name": "timestamp", "type": "uint256"},
                {"name": "variance", "type": "uint256"},
                {"name": "volatility", "type": "uint256"},
                {"name": "confidence", "type": "uint256"},
                {"name": "regime", "type": "uint256"},
                {"name": "hestonVariance", "type": "uint256"},
                {"name": "egarchVariance", "type": "uint256"},
                {"name": "ivVariance", "type": "uint256"},
                {"name": "ethPrice", "type": "uint256"},
                {"name": "modelHash", "type": "bytes32"}
            ], "name": "data", "type": "tuple"},
            {"name": "signature", "type": "bytes"}
        ],
        "name": "updateVolatility",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function"
    }
]

def update_oracle(variance, volatility, regime, eth_price):
    """Update the on-chain oracle with new volatility data."""
    # Setup account
    account = w3.eth.account.from_key(private_key)

    # Create contract instance
    oracle = w3.eth.contract(
        address=Web3.to_checksum_address(ORACLE_ADDRESS),
        abi=ORACLE_ABI
    )

    # Prepare data
    data = (
        int(w3.eth.get_block('latest')['timestamp']),
        w3.to_wei(variance, 'ether'),
        w3.to_wei(volatility, 'ether'),
        80,  # confidence
        regime,
        w3.to_wei(variance * 0.96, 'ether'),  # heston
        w3.to_wei(variance * 1.04, 'ether'),  # egarch
        w3.to_wei(variance, 'ether'),         # iv
        w3.to_wei(eth_price, 'ether'),
        b'\\x00' * 32  # model hash
    )

    # Build transaction
    tx = oracle.functions.updateVolatility(
        data,
        b'\\x00'  # No signature for now
    ).build_transaction({
        'from': account.address,
        'nonce': w3.eth.get_transaction_count(account.address),
        'gas': 500000,
        'gasPrice': w3.eth.gas_price,
        'chainId': 11155111  # Sepolia
    })

    # Sign and send
    signed_tx = w3.eth.account.sign_transaction(tx, private_key)
    tx_hash = w3.eth.send_raw_transaction(signed_tx.raw_transaction)

    print(f"✅ Oracle update sent: {tx_hash.hex()}")
    return tx_hash.hex()

if __name__ == "__main__":
    # Example usage
    update_oracle(
        variance=0.25,
        volatility=0.5,
        regime=1,  # NORMAL
        eth_price=3000
    )
`;

  const scriptPath = path.join(__dirname, "../../scripts/update_oracle.py");
  fs.writeFileSync(scriptPath, updateScript);
  console.log(`\n📄 Python update script created: ${scriptPath}`);

  console.log("\n" + "=".repeat(60));
  console.log("  ORACLE INITIALIZATION COMPLETE");
  console.log("=".repeat(60) + "\n");
}

main()
  .then(() => process.exit(0))
  .catch((error) => {
    console.error(error);
    process.exit(1);
  });
