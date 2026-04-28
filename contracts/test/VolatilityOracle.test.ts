const { expect } = require("chai");
const { ethers, network } = require("hardhat");

describe("VolatilityOracle", function () {
  let oracle;
  let owner, updater, user;

  const ORACLE_CONFIG = {
    maxDataAge: 3600,
    minUpdateInterval: 300,
    version: 1,
  };

  const VALID_VOLATILITY_DATA = {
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

  beforeEach(async function () {
    [owner, updater, user] = await ethers.getSigners();

    const VolatilityOracleFactory = await ethers.getContractFactory("VolatilityOracle");
    oracle = await VolatilityOracleFactory.deploy(
      ORACLE_CONFIG.maxDataAge,
      ORACLE_CONFIG.minUpdateInterval,
      ORACLE_CONFIG.version
    );
    await oracle.waitForDeployment();
  });

  describe("Deployment", function () {
    it("Should set the correct admin", async function () {
      expect(await oracle.admin()).to.equal(owner.address);
    });

    it("Should set the correct parameters", async function () {
      expect(await oracle.maxDataAge()).to.equal(ORACLE_CONFIG.maxDataAge);
      expect(await oracle.minUpdateInterval()).to.equal(ORACLE_CONFIG.minUpdateInterval);
      expect(await oracle.version()).to.equal(ORACLE_CONFIG.version);
    });

    it("Should authorize the deployer as updater", async function () {
      expect(await oracle.isUpdater(owner.address)).to.be.true;
    });
  });

  describe("Update Volatility", function () {
    it("Should allow authorized updater to update volatility", async function () {
      const tx = await oracle.updateVolatility(VALID_VOLATILITY_DATA, "0x");
      await expect(tx).to.emit(oracle, "VolatilityUpdated");

      const latest = await oracle.latestData();
      expect(latest.variance).to.equal(VALID_VOLATILITY_DATA.variance);
      expect(latest.volatility).to.equal(VALID_VOLATILITY_DATA.volatility);
      expect(latest.regime).to.equal(VALID_VOLATILITY_DATA.regime);
    });

    it("Should reject updates from unauthorized addresses", async function () {
      await expect(
        oracle.connect(user).updateVolatility(VALID_VOLATILITY_DATA, "0x")
      ).to.be.revertedWithCustomError(oracle, "Unauthorized");
    });

    it("Should enforce minimum update interval", async function () {
      await oracle.updateVolatility(VALID_VOLATILITY_DATA, "0x");

      await expect(
        oracle.updateVolatility(VALID_VOLATILITY_DATA, "0x")
      ).to.be.revertedWithCustomError(oracle, "TooSoonToUpdate");
    });

    it("Should reject invalid variance (zero)", async function () {
      const invalidData = { ...VALID_VOLATILITY_DATA, variance: 0 };

      await expect(
        oracle.updateVolatility(invalidData, "0x")
      ).to.be.revertedWithCustomError(oracle, "InvalidVariance");
    });

    it("Should reject invalid confidence (>100)", async function () {
      const invalidData = { ...VALID_VOLATILITY_DATA, confidence: 101 };

      await expect(
        oracle.updateVolatility(invalidData, "0x")
      ).to.be.revertedWithCustomError(oracle, "InvalidConfidence");
    });
  });

  describe("Get Volatility", function () {
    beforeEach(async function () {
      await oracle.updateVolatility(VALID_VOLATILITY_DATA, "0x");
    });

    it("Should return latest volatility data", async function () {
      const data = await oracle.getLatestVolatility();
      expect(data.variance).to.equal(VALID_VOLATILITY_DATA.variance);
    });

    it("Should revert if data is stale", async function () {
      await network.provider.send("evm_setNextBlockTimestamp", [
        Math.floor(Date.now() / 1000) + ORACLE_CONFIG.maxDataAge + 1,
      ]);
      await ethers.provider.send("evm_mine", []);

      await expect(oracle.getLatestVolatility()).to.be.revertedWithCustomError(
        oracle,
        "StaleData"
      );
    });

    it("Should return variance with staleness check", async function () {
      const [variance, isStale] = await oracle.getVarianceWithCheck();
      expect(variance).to.equal(VALID_VOLATILITY_DATA.variance);
      expect(isStale).to.be.false;
    });
  });

  describe("Regime", function () {
    it("Should return current regime", async function () {
      await oracle.updateVolatility(VALID_VOLATILITY_DATA, "0x");
      expect(await oracle.getRegime()).to.equal(1);
    });
  });

  describe("Fusion Weights", function () {
    it("Should calculate fusion weights from model outputs", async function () {
      await oracle.updateVolatility(VALID_VOLATILITY_DATA, "0x");

      const weights = await oracle.getFusionWeights();
      expect(weights.hestonWeight).to.be.closeTo(
        ethers.parseEther("0.3333"),
        ethers.parseEther("0.01")
      );
      expect(weights.egarchWeight).to.be.closeTo(
        ethers.parseEther("0.3333"),
        ethers.parseEther("0.01")
      );
      expect(weights.ivWeight).to.be.closeTo(
        ethers.parseEther("0.3333"),
        ethers.parseEther("0.01")
      );
    });
  });

  describe("Admin Functions", function () {
    it("Should allow admin to add updater", async function () {
      await oracle.addUpdater(updater.address);
      expect(await oracle.isUpdater(updater.address)).to.be.true;
    });

    it("Should allow admin to remove updater", async function () {
      await oracle.addUpdater(updater.address);
      await oracle.removeUpdater(updater.address);
      expect(await oracle.isUpdater(updater.address)).to.be.false;
    });

    it("Should reject admin actions from non-admin", async function () {
      await expect(
        oracle.connect(user).addUpdater(updater.address)
      ).to.be.revertedWithCustomError(oracle, "Unauthorized");
    });

    it("Should allow admin to update parameters", async function () {
      const newMaxAge = 7200;
      const newMinInterval = 600;

      await oracle.setMaxDataAge(newMaxAge);
      await oracle.setMinUpdateInterval(newMinInterval);

      expect(await oracle.maxDataAge()).to.equal(newMaxAge);
      expect(await oracle.minUpdateInterval()).to.equal(newMinInterval);
    });
  });

  describe("Batch Update", function () {
    it("Should accept batch volatility updates", async function () {
      const batchData = [
        { ...VALID_VOLATILITY_DATA, timestamp: VALID_VOLATILITY_DATA.timestamp - 3600 },
        { ...VALID_VOLATILITY_DATA, timestamp: VALID_VOLATILITY_DATA.timestamp - 7200 },
      ];

      await oracle.batchUpdateVolatility(batchData);

      expect(await oracle.getHistoryCount()).to.equal(2);
    });

    it("Should validate all batch data", async function () {
      const invalidBatch = [
        VALID_VOLATILITY_DATA,
        { ...VALID_VOLATILITY_DATA, variance: 0 },
      ];

      await expect(oracle.batchUpdateVolatility(invalidBatch)).to.be.revertedWithCustomError(
        oracle,
        "InvalidVariance"
      );
    });
  });

  describe("Historical Data", function () {
    it("Should store historical updates", async function () {
      const tx1 = await oracle.updateVolatility(VALID_VOLATILITY_DATA, "0x");
      await tx1.wait();

      await network.provider.send("evm_setNextBlockTimestamp", [
        VALID_VOLATILITY_DATA.timestamp + ORACLE_CONFIG.minUpdateInterval + 1,
      ]);
      await ethers.provider.send("evm_mine", []);

      const tx2 = await oracle.updateVolatility({
        ...VALID_VOLATILITY_DATA,
        timestamp: VALID_VOLATILITY_DATA.timestamp + ORACLE_CONFIG.minUpdateInterval + 1,
      }, "0x");
      await tx2.wait();

      expect(await oracle.getHistoryCount()).to.be.at.least(2);
    });

    it("Should retrieve historical data points", async function () {
      await oracle.updateVolatility(VALID_VOLATILITY_DATA, "0x");

      const historical = await oracle.getHistoricalData(0);
      expect(historical.variance).to.equal(VALID_VOLATILITY_DATA.variance);
    });

    it("Should revert for invalid historical index", async function () {
      await expect(
        oracle.getHistoricalData(999)
      ).to.be.revertedWith("Index out of bounds");
    });
  });
});
