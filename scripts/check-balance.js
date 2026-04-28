const hre = require("hardhat");

async function main() {
  const [deployer] = await hre.ethers.getSigners();
  const balance = await hre.ethers.provider.getBalance(deployer.address);

  console.log("Deployer address:", deployer.address);
  console.log("Balance:", hre.ethers.formatEther(balance), "ETH");

  if (balance < hre.ethers.parseEther("0.01")) {
    console.log("⚠️  WARNING: Low balance! Get more Sepolia ETH from:");
    console.log("   https://sepoliafaucet.com/");
  } else {
    console.log("✅ Sufficient balance for deployment");
  }
}

main().catch(console.error);
