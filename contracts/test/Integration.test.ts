const { expect } = require("chai");
const { ethers } = require("hardhat");

describe("Integration Tests", function () {
  let executor, riskManager, oracle, commitReveal;
  let owner, signalCaller, trader;

  const MAX_POSITION_SIZE = ethers.parseEther("100");
  const COOLDOWN_PERIOD = 60;
  const MIN_REVEAL_DELAY = 3;
  const MAX_REVEAL_DELAY = 50;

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
    [owner, signalCaller, trader] = await ethers.getSigners();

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
    await oracle.addUpdater(owner.address);

    const CommitRevealFactory = await ethers.getContractFactory("CommitReveal");
    commitReveal = await CommitRevealFactory.deploy(MIN_REVEAL_DELAY, MAX_REVEAL_DELAY);
    await commitReveal.waitForDeployment();

    const ExecutorFactory = await ethers.getContractFactory("SqueethArbExecutor");
    executor = await ExecutorFactory.deploy(
      trader.address,
      trader.address,
      await riskManager.getAddress(),
      await oracle.getAddress(),
      MAX_POSITION_SIZE,
      COOLDOWN_PERIOD
    );
    await executor.waitForDeployment();
    await executor.setSignalCaller(owner.address);
  });

  describe("Full Workflow: Oracle → Risk → Execution", function () {
    it("Should complete full signal execution workflow", async function () {
      await oracle.updateVolatility(VALID_VOLATILITY_DATA, "0x");

      const volData = await oracle.getLatestVolatility();
      expect(volData.regime).to.equal(1);

      const signal = {
        tradeType: 0,
        quantity: ethers.parseEther("10"),
        maxSlippage: 50,
        deadline: Math.floor(Date.now() / 1000) + 3600,
        signalHash: ethers.keccak256(ethers.toUtf8Bytes("full_workflow_test")),
      };

      const result = await executor.executeSignal(signal);
      expect(result.success).to.be.true;

      const position = await executor.currentPosition();
      expect(position).to.equal(signal.quantity);
    });

    it("Should enforce risk limits based on regime", async function () {
      const elevatedData = { ...VALID_VOLATILITY_DATA, regime: 2 };
      await oracle.updateVolatility(elevatedData, "0x");

      const largeSignal = {
        tradeType: 0,
        quantity: MAX_POSITION_SIZE,
        maxSlippage: 50,
        deadline: Math.floor(Date.now() / 1000) + 3600,
        signalHash: ethers.ZeroHash,
      };

      const result = await executor.executeSignal(largeSignal);
      expect(result.success).to.be.false;
    });
  });

  describe("Commit-Reveal Integration", function () {
    it("Should execute signal through commit-reveal", async function () {
      await oracle.updateVolatility(VALID_VOLATILITY_DATA, "0x");

      const signalParams = {
        targetToken: trader.address,
        isBuy: true,
        quantity: ethers.parseEther("10"),
        minPrice: ethers.parseEther("2900"),
        maxPrice: ethers.parseEther("3100"),
        deadline: Math.floor(Date.now() / 1000) + 3600,
      };

      const signalData = ethers.AbiCoder.defaultAbiCoder().encode(
        ["(address,bool,uint256,uint256,uint256,uint256)"],
        [signalParams]
      );

      const nonce = await commitReveal.nonce();
      const secret = ethers.hexlify(ethers.randomBytes(32));
      const commitmentHash = ethers.keccak256(
        ethers.AbiCoder.defaultAbiCoder().encode(
          ["bytes", "uint256", "bytes32"],
          [signalData, nonce, secret]
        )
      );

      await commitReveal.connect(owner).commit(commitmentHash, 5);

      for (let i = 0; i < MIN_REVEAL_DELAY; i++) {
        await ethers.provider.send("evm_mine", []);
      }

      await commitReveal.connect(owner).reveal(signalData, secret);

      const canReveal = await commitReveal.canReveal(commitmentHash);
      expect(canReveal[0]).to.be.true;
    });

    it("Should use fast path for urgent signals", async function () {
      const signalParams = {
        targetToken: trader.address,
        isBuy: true,
        quantity: ethers.parseEther("5"),
        minPrice: ethers.parseEther("2900"),
        maxPrice: ethers.parseEther("3100"),
        deadline: Math.floor(Date.now() / 1000) + 3600,
      };

      await expect(commitReveal.connect(owner).commitAndExecute(signalParams, "0x"))
        .to.emit(commitReveal, "Committed")
        .and.to.emit(commitReveal, "Revealed")
        .and.to.emit(commitReveal, "Executed");
    });
  });

  describe("Circuit Breaker Integration", function () {
    it("Should halt trading when circuit breaker triggered", async function () {
      await oracle.updateVolatility(VALID_VOLATILITY_DATA, "0x");

      await riskManager.triggerCircuitBreaker(1800);

      const signal = {
        tradeType: 0,
        quantity: ethers.parseEther("10"),
        maxSlippage: 50,
        deadline: Math.floor(Date.now() / 1000) + 3600,
        signalHash: ethers.ZeroHash,
      };

      const result = await executor.executeSignal(signal);
      expect(result.success).to.be.false;
    });
  });

  describe("Regime-Based Trading", function () {
    it("Should allow full position in LOW regime", async function () {
      const lowRegimeData = { ...VALID_VOLATILITY_DATA, regime: 0 };
      await oracle.updateVolatility(lowRegimeData, "0x");

      const signal = {
        tradeType: 0,
        quantity: MAX_POSITION_SIZE,
        maxSlippage: 50,
        deadline: Math.floor(Date.now() / 1000) + 3600,
        signalHash: ethers.ZeroHash,
      };

      const result = await executor.executeSignal(signal);
      expect(result.success).to.be.true;
    });

    it("Should reduce position in ELEVATED regime", async function () {
      const elevatedData = { ...VALID_VOLATILITY_DATA, regime: 2 };
      await oracle.updateVolatility(elevatedData, "0x");

      const signal = {
        tradeType: 0,
        quantity: MAX_POSITION_SIZE / 2n + 1n,
        maxSlippage: 50,
        deadline: Math.floor(Date.now() / 1000) + 3600,
        signalHash: ethers.ZeroHash,
      };

      const result = await executor.executeSignal(signal);
      expect(result.success).to.be.false;
    });
  });

  describe("End-to-End Workflow", function () {
    it("Should complete full trading cycle", async function () {
      await oracle.updateVolatility(VALID_VOLATILITY_DATA, "0x");

      let signal = {
        tradeType: 0,
        quantity: ethers.parseEther("30"),
        maxSlippage: 50,
        deadline: Math.floor(Date.now() / 1000) + 3600,
        signalHash: ethers.keccak256(ethers.toUtf8Bytes("open_long")),
      };

      let result = await executor.executeSignal(signal);
      expect(result.success).to.be.true;
      expect(await executor.currentPosition()).to.equal(ethers.parseEther("30"));

      await ethers.provider.send("evm_increaseTime", [COOLDOWN_PERIOD + 1]);
      await ethers.provider.send("evm_mine", []);

      signal = {
        tradeType: 2,
        quantity: ethers.parseEther("30"),
        maxSlippage: 50,
        deadline: Math.floor(Date.now() / 1000) + 3600,
        signalHash: ethers.keccak256(ethers.toUtf8Bytes("close_long")),
      };

      result = await executor.executeSignal(signal);
      expect(result.success).to.be.true;
      expect(await executor.currentPosition()).to.equal(0);

      expect(await executor.totalTrades()).to.equal(2);
    });
  });
});
