const { expect } = require("chai");
const { ethers } = require("hardhat");

describe("RiskManager", function () {
  let riskManager;
  let owner, caller, user;

  const RISK_LIMITS = {
    maxPositionSize: ethers.parseEther("100"),
    maxOpenExposure: ethers.parseEther("1000"),
    maxLeverage: 5,
    maxDrawdown: 20,
    dailyLossLimit: ethers.parseEther("50"),
    maxGamma: ethers.parseEther("150"),
    maxVega: ethers.parseEther("75"),
    maxDelta: ethers.parseEther("200"),
  };

  const CIRCUIT_BREAKER_DURATION = 3600;

  const VALID_POSITION_RISK = {
    delta: 0,
    gamma: ethers.parseEther("10"),
    vega: ethers.parseEther("20"),
    notional: ethers.parseEther("50"),
    leverage: 2,
  };

  beforeEach(async function () {
    [owner, caller, user] = await ethers.getSigners();

    const RiskManagerFactory = await ethers.getContractFactory("RiskManager");
    riskManager = await RiskManagerFactory.deploy(RISK_LIMITS, CIRCUIT_BREAKER_DURATION);
    await riskManager.waitForDeployment();

    await riskManager.authorizeCaller(caller.address, true);
  });

  describe("Deployment", function () {
    it("Should set the correct admin", async function () {
      expect(await riskManager.admin()).to.equal(owner.address);
    });

    it("Should set the correct risk limits", async function () {
      const limits = await riskManager.getRiskLimits();
      expect(limits.maxPositionSize).to.equal(RISK_LIMITS.maxPositionSize);
      expect(limits.maxLeverage).to.equal(RISK_LIMITS.maxLeverage);
    });

    it("Should start with circuit breaker inactive", async function () {
      expect(await riskManager.isCircuitBreakerActive()).to.be.false;
    });
  });

  describe("Check Trade", function () {
    it("Should approve valid trades within limits", async function () {
      const result = await riskManager.connect(caller).checkTrade(VALID_POSITION_RISK, 1);

      expect(result.result).to.equal(0);
      expect(result.reason).to.equal("");
    });

    it("Should reject trades exceeding position size limit", async function () {
      const oversizedPosition = {
        ...VALID_POSITION_RISK,
        notional: ethers.parseEther("150"),
      };

      const result = await riskManager.connect(caller).checkTrade(oversizedPosition, 1);

      expect(result.result).to.equal(1);
    });

    it("Should reject trades from unauthorized callers", async function () {
      await expect(
        riskManager.connect(user).checkTrade(VALID_POSITION_RISK, 1)
      ).to.be.revertedWithCustomError(riskManager, "Unauthorized");
    });

    it("Should track current exposure", async function () {
      await riskManager.connect(caller).checkTrade(VALID_POSITION_RISK, 1);

      const [, , , , exposure] = await riskManager.getRiskState();
      expect(exposure).to.equal(VALID_POSITION_RISK.notional);
    });
  });

  describe("PnL Recording", function () {
    it("Should record profits", async function () {
      const profit = ethers.parseEther("10");
      await riskManager.connect(caller).recordPnL(profit);

      const [, , , , dailyLoss] = await riskManager.getRiskState();
      expect(dailyLoss).to.equal(0);
    });

    it("Should trigger circuit breaker on daily loss limit breach", async function () {
      const largeLoss = -ethers.parseEther("60");
      await riskManager.connect(caller).recordPnL(largeLoss);

      expect(await riskManager.isCircuitBreakerActive()).to.be.true;
    });
  });

  describe("Circuit Breaker", function () {
    it("Should be triggered by admin", async function () {
      await riskManager.triggerCircuitBreaker(1800);
      expect(await riskManager.isCircuitBreakerActive()).to.be.true;
    });

    it("Should prevent trades when active", async function () {
      await riskManager.triggerCircuitBreaker(1800);

      await expect(
        riskManager.connect(caller).checkTrade(VALID_POSITION_RISK, 1)
      ).to.be.revertedWithCustomError(riskManager, "CircuitBreakerActive");
    });
  });

  describe("Pause", function () {
    it("Should allow admin to pause", async function () {
      await riskManager.setPaused(true);
      expect(await riskManager.paused()).to.be.true;
    });

    it("Should prevent trades when paused", async function () {
      await riskManager.setPaused(true);

      await expect(
        riskManager.connect(caller).checkTrade(VALID_POSITION_RISK, 1)
      ).to.be.revertedWithCustomError(riskManager, "ContractPaused");
    });
  });

  describe("Admin Functions", function () {
    it("Should allow admin to update risk limits", async function () {
      const newLimits = { ...RISK_LIMITS, maxLeverage: 3 };

      await riskManager.setRiskLimits(newLimits);

      const limits = await riskManager.getRiskLimits();
      expect(limits.maxLeverage).to.equal(3);
    });
  });
});
