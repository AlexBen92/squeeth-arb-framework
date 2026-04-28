const { expect } = require("chai");
const { ethers } = require("hardhat");

describe("SqueethArbExecutor", function () {
  let executor, riskManager, oracle;
  let owner, signalCaller, user;

  const MAX_POSITION_SIZE = ethers.parseEther("100");
  const COOLDOWN_PERIOD = 300;

  const VALID_SIGNAL = {
    tradeType: 0,
    quantity: ethers.parseEther("10"),
    maxSlippage: 50,
    deadline: Math.floor(Date.now() / 1000) + 3600,
    signalHash: ethers.ZeroHash,
  };

  beforeEach(async function () {
    [owner, signalCaller, user] = await ethers.getSigners();

    const RiskManagerFactory = await ethers.getContractFactory("RiskManager");
    const riskLimits = {
      maxPositionSize: MAX_POSITION_SIZE,
      maxOpenExposure: ethers.parseEther("1000"),
      maxLeverage: 5,
      maxDrawdown: 20,
      dailyLossLimit: ethers.parseEther("50"),
      maxGamma: ethers.parseEther("150"),
      maxVega: ethers.parseEther("75"),
      maxDelta: ethers.parseEther("200"),
    };
    riskManager = await RiskManagerFactory.deploy(riskLimits, 3600);
    await riskManager.waitForDeployment();
    await riskManager.authorizeCaller(owner.address, true);

    const VolatilityOracleFactory = await ethers.getContractFactory("VolatilityOracle");
    oracle = await VolatilityOracleFactory.deploy(3600, 300, 1);
    await oracle.waitForDeployment();
    await oracle.updateVolatility({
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
    }, "0x");

    const ExecutorFactory = await ethers.getContractFactory("SqueethArbExecutor");
    executor = await ExecutorFactory.deploy(
      user.address,
      user.address,
      await riskManager.getAddress(),
      await oracle.getAddress(),
      MAX_POSITION_SIZE,
      COOLDOWN_PERIOD
    );
    await executor.waitForDeployment();
  });

  describe("Deployment", function () {
    it("Should set the correct owner", async function () {
      expect(await executor.owner()).to.equal(owner.address);
    });

    it("Should start with zero position", async function () {
      expect(await executor.currentPosition()).to.equal(0);
    });

    it("Should start unpaused", async function () {
      expect(await executor.paused()).to.be.false;
    });
  });

  describe("Execute Signal", function () {
    beforeEach(async function () {
      await executor.setSignalCaller(owner.address);
    });

    it("Should execute a valid open long signal", async function () {
      const signal = { ...VALID_SIGNAL };

      const tx = await executor.executeSignal(signal);
      const receipt = await tx.wait();

      // Vérifier l'event plutôt que le retour (car c'est une transaction)
      await expect(tx).to.emit(executor, "TradeExecuted");
    });

    it("Should update position after opening long", async function () {
      await executor.executeSignal(VALID_SIGNAL);

      expect(await executor.currentPosition()).to.equal(VALID_SIGNAL.quantity);
    });

    it("Should close long position", async function () {
      await executor.executeSignal(VALID_SIGNAL);

      // Attendre cooldown
      await ethers.provider.send("evm_increaseTime", [COOLDOWN_PERIOD + 1]);
      await ethers.provider.send("evm_mine", []);

      const closeSignal = { ...VALID_SIGNAL, tradeType: 2 };
      await executor.executeSignal(closeSignal);

      expect(await executor.currentPosition()).to.equal(0);
    });

    it("Should enforce cooldown period", async function () {
      await executor.executeSignal(VALID_SIGNAL);

      await expect(
        executor.executeSignal(VALID_SIGNAL)
      ).to.be.revertedWithCustomError(executor, "CooldownNotMet");
    });

    it("Should allow signal after cooldown expires", async function () {
      await executor.executeSignal(VALID_SIGNAL);

      await ethers.provider.send("evm_increaseTime", [COOLDOWN_PERIOD + 1]);
      await ethers.provider.send("evm_mine", []);

      const tx = await executor.executeSignal(VALID_SIGNAL);
      await tx.wait();

      // Vérifier que la position a été mise à jour (doublée)
      expect(await executor.currentPosition()).to.equal(VALID_SIGNAL.quantity * 2n);
    });
  });

  describe("Position Limits", function () {
    beforeEach(async function () {
      await executor.setSignalCaller(owner.address);
    });

    it("Should respect max position size", async function () {
      const signal = {
        ...VALID_SIGNAL,
        quantity: MAX_POSITION_SIZE + 1n,
      };

      // Le contrat revert maintenant avec RiskLimitExceeded
      await expect(
        executor.executeSignal(signal)
      ).to.be.revertedWithCustomError(executor, "RiskLimitExceeded");
    });

    it("Should allow position up to max size", async function () {
      const signal = {
        ...VALID_SIGNAL,
        quantity: MAX_POSITION_SIZE,
      };

      const tx = await executor.executeSignal(signal);
      await tx.wait();

      expect(await executor.currentPosition()).to.equal(MAX_POSITION_SIZE);
    });
  });

  describe("Get Position Details", function () {
    beforeEach(async function () {
      await executor.setSignalCaller(owner.address);
    });

    it("Should return zero position initially", async function () {
      const [position, maxPos, cooldown] = await executor.getPositionDetails();

      expect(position).to.equal(0);
      expect(maxPos).to.equal(MAX_POSITION_SIZE);
      expect(cooldown).to.equal(0);
    });

    it("Should return time until cooldown", async function () {
      await executor.executeSignal(VALID_SIGNAL);

      const [, , cooldown] = await executor.getPositionDetails();
      expect(cooldown).to.be.gt(0);
    });
  });

  describe("Simulate Trade", function () {
    it("Should return success for valid signal", async function () {
      const result = await executor.simulateTrade(VALID_SIGNAL);
      expect(result.success).to.be.true;
    });

    it("Should not modify state", async function () {
      const tradesBefore = await executor.totalTrades();
      await executor.simulateTrade(VALID_SIGNAL);
      const tradesAfter = await executor.totalTrades();

      expect(tradesAfter).to.equal(tradesBefore);
    });
  });

  describe("Emergency Close", function () {
    beforeEach(async function () {
      await executor.setSignalCaller(owner.address);
    });

    it("Should close long position", async function () {
      await executor.executeSignal(VALID_SIGNAL);
      await executor.emergencyClose();

      expect(await executor.currentPosition()).to.equal(0);
    });

    it("Should only allow owner to call", async function () {
      await expect(
        executor.connect(user).emergencyClose()
      ).to.be.revertedWithCustomError(executor, "Unauthorized");
    });
  });

  describe("Admin Functions", function () {
    it("Should allow owner to set paused", async function () {
      await executor.setPaused(true);
      expect(await executor.paused()).to.be.true;
    });

    it("Should allow owner to set signal caller", async function () {
      await executor.setSignalCaller(signalCaller.address);
      expect(await executor.signalCaller()).to.equal(signalCaller.address);
    });

    it("Should reject non-owner from admin functions", async function () {
      await expect(
        executor.connect(user).setPaused(true)
      ).to.be.revertedWithCustomError(executor, "Unauthorized");
    });
  });
});
