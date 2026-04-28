const { expect } = require("chai");
const { ethers } = require("hardhat");

describe("CommitReveal", function () {
  let commitReveal;
  let owner, trader1, trader2;

  const MIN_REVEAL_DELAY = 3;
  const MAX_REVEAL_DELAY = 100;

  beforeEach(async function () {
    [owner, trader1, trader2] = await ethers.getSigners();

    const CommitRevealFactory = await ethers.getContractFactory("CommitReveal");
    commitReveal = await CommitRevealFactory.deploy(MIN_REVEAL_DELAY, MAX_REVEAL_DELAY);
    await commitReveal.waitForDeployment();
  });

  describe("Deployment", function () {
    it("Should set the correct admin", async function () {
      expect(await commitReveal.admin()).to.equal(owner.address);
    });

    it("Should set the correct reveal delays", async function () {
      expect(await commitReveal.minRevealDelay()).to.equal(MIN_REVEAL_DELAY);
      expect(await commitReveal.maxRevealDelay()).to.equal(MAX_REVEAL_DELAY);
    });

    it("Should start with nonce at 0", async function () {
      expect(await commitReveal.nonce()).to.equal(0);
    });
  });

  describe("Commit", function () {
    it("Should allow a valid commit", async function () {
      const signalData = ethers.AbiCoder.defaultAbiCoder().encode(
        ["address", "bool", "uint256", "uint256", "uint256"],
        [trader1.address, true, ethers.parseEther("1"), ethers.parseEther("3000"), Math.floor(Date.now() / 1000) + 3600]
      );

      const secret = ethers.ZeroHash;
      const nonce = await commitReveal.nonce();
      const commitmentHash = ethers.keccak256(
        ethers.AbiCoder.defaultAbiCoder().encode(["bytes", "uint256", "bytes32"], [signalData, nonce, secret])
      );

      await expect(commitReveal.connect(trader1).commit(commitmentHash, 5))
        .to.emit(commitReveal, "Committed");
    });

    it("Should reject commit with delay below minimum", async function () {
      const commitmentHash = ethers.ZeroHash;

      await expect(
        commitReveal.connect(trader1).commit(commitmentHash, MIN_REVEAL_DELAY - 1)
      ).to.be.revertedWithCustomError(commitReveal, "InvalidCommitment");
    });

    it("Should reject commit with delay above maximum", async function () {
      const commitmentHash = ethers.ZeroHash;

      await expect(
        commitReveal.connect(trader1).commit(commitmentHash, MAX_REVEAL_DELAY + 1)
      ).to.be.revertedWithCustomError(commitReveal, "InvalidCommitment");
    });

    it("Should reject duplicate commitment", async function () {
      const commitmentHash = ethers.ZeroHash;

      await commitReveal.connect(trader1).commit(commitmentHash, 5);

      await expect(
        commitReveal.connect(trader1).commit(commitmentHash, 5)
      ).to.be.revertedWithCustomError(commitReveal, "InvalidCommitment");
    });

    it("Should increment nonce after commit", async function () {
      const commitmentHash1 = ethers.keccak256(ethers.toUtf8Bytes("test1"));
      await commitReveal.connect(trader1).commit(commitmentHash1, 5);
      expect(await commitReveal.nonce()).to.equal(1);

      const commitmentHash2 = ethers.keccak256(ethers.toUtf8Bytes("test2"));
      await commitReveal.connect(trader1).commit(commitmentHash2, 5);
      expect(await commitReveal.nonce()).to.equal(2);
    });
  });

  describe("Reveal", function () {
    async function makeCommitAndAdvanceBlocks(signalData, secret, blocks) {
      const nonce = await commitReveal.nonce();
      const commitmentHash = ethers.keccak256(
        ethers.AbiCoder.defaultAbiCoder().encode(
          ["bytes", "uint256", "bytes32"],
          [ethers.toUtf8Bytes(signalData), nonce, secret]
        )
      );

      await commitReveal.connect(trader1).commit(commitmentHash, 10);

      for (let i = 0; i < blocks; i++) {
        await ethers.provider.send("evm_mine", []);
      }

      return { commitmentHash, signalData, secret };
    }

    it("Should allow valid reveal after min delay", async function () {
      const signalData = "open_long_1_eth";
      const secret = ethers.ZeroHash;
      await makeCommitAndAdvanceBlocks(signalData, secret, MIN_REVEAL_DELAY);

      await expect(commitReveal.connect(trader1).reveal(ethers.toUtf8Bytes(signalData), secret))
        .to.emit(commitReveal, "Revealed");
    });

    it("Should reject reveal before min delay", async function () {
      const signalData = "open_long_1_eth";
      const secret = ethers.ZeroHash;
      const nonce = await commitReveal.nonce();
      const commitmentHash = ethers.keccak256(
        ethers.AbiCoder.defaultAbiCoder().encode(
          ["bytes", "uint256", "bytes32"],
          [ethers.toUtf8Bytes(signalData), nonce, secret]
        )
      );

      await commitReveal.connect(trader1).commit(commitmentHash, 10);

      await expect(
        commitReveal.connect(trader1).reveal(ethers.toUtf8Bytes(signalData), secret)
      ).to.be.revertedWithCustomError(commitReveal, "TooEarlyToReveal");
    });

    it("Should reject duplicate reveal", async function () {
      const signalData = "open_long_1_eth";
      const secret = ethers.ZeroHash;
      const { commitmentHash } = await makeCommitAndAdvanceBlocks(signalData, secret, MIN_REVEAL_DELAY);

      await commitReveal.connect(trader1).reveal(ethers.toUtf8Bytes(signalData), secret);

      await expect(
        commitReveal.connect(trader1).reveal(ethers.toUtf8Bytes(signalData), secret)
      ).to.be.revertedWithCustomError(commitReveal, "AlreadyRevealed");
    });
  });

  describe("Execute", function () {
    async function setupCommitReveal(signalData, secret) {
      const nonce = await commitReveal.nonce();
      const commitmentHash = ethers.keccak256(
        ethers.AbiCoder.defaultAbiCoder().encode(
          ["bytes", "uint256", "bytes32"],
          [ethers.toUtf8Bytes(signalData), nonce, secret]
        )
      );

      await commitReveal.connect(trader1).commit(commitmentHash, 10);

      for (let i = 0; i < MIN_REVEAL_DELAY; i++) {
        await ethers.provider.send("evm_mine", []);
      }

      await commitReveal.connect(trader1).reveal(ethers.toUtf8Bytes(signalData), secret);

      return commitmentHash;
    }

    it("Should execute a revealed signal", async function () {
      const signalData = "open_long_1_eth";
      const secret = ethers.ZeroHash;
      const commitmentHash = await setupCommitReveal(signalData, secret);

      await expect(commitReveal.connect(trader1).execute(commitmentHash, "0x"))
        .to.emit(commitReveal, "Executed");
    });

    it("Should mark signal as executed", async function () {
      const signalData = "open_long_1_eth";
      const secret = ethers.ZeroHash;
      const commitmentHash = await setupCommitReveal(signalData, secret);

      await commitReveal.connect(trader1).execute(commitmentHash, "0x");

      const revealedSignal = await commitReveal.getRevealedSignal(commitmentHash);
      expect(revealedSignal.executed).to.be.true;
    });
  });

  describe("Commit and Execute (Fast Path)", function () {
    it("Should commit and execute in one transaction", async function () {
      const params = {
        targetToken: trader1.address,
        isBuy: true,
        quantity: ethers.parseEther("1"),
        minPrice: ethers.parseEther("2900"),
        maxPrice: ethers.parseEther("3100"),
        deadline: Math.floor(Date.now() / 1000) + 3600,
      };

      await expect(commitReveal.connect(trader1).commitAndExecute(params, "0x"))
        .to.emit(commitReveal, "Committed")
        .and.to.emit(commitReveal, "Revealed")
        .and.to.emit(commitReveal, "Executed");
    });
  });

  describe("Can Reveal", function () {
    it("Should return true when commitment can be revealed", async function () {
      const signalData = "open_long_1_eth";
      const secret = ethers.ZeroHash;
      const nonce = await commitReveal.nonce();
      const commitmentHash = ethers.keccak256(
        ethers.AbiCoder.defaultAbiCoder().encode(
          ["bytes", "uint256", "bytes32"],
          [ethers.toUtf8Bytes(signalData), nonce, secret]
        )
      );

      await commitReveal.connect(trader1).commit(commitmentHash, 10);

      for (let i = 0; i < MIN_REVEAL_DELAY; i++) {
        await ethers.provider.send("evm_mine", []);
      }

      const [canRevealNow, blocksUntil] = await commitReveal.canReveal(commitmentHash);
      expect(canRevealNow).to.be.true;
      expect(blocksUntil).to.equal(0);
    });

    it("Should return false and blocks until reveal when too early", async function () {
      const signalData = "open_long_1_eth";
      const secret = ethers.ZeroHash;
      const nonce = await commitReveal.nonce();
      const commitmentHash = ethers.keccak256(
        ethers.AbiCoder.defaultAbiCoder().encode(
          ["bytes", "uint256", "bytes32"],
          [ethers.toUtf8Bytes(signalData), nonce, secret]
        )
      );

      await commitReveal.connect(trader1).commit(commitmentHash, 10);

      const [canRevealNow, blocksUntil] = await commitReveal.canReveal(commitmentHash);
      expect(canRevealNow).to.be.false;
      expect(blocksUntil).to.be.gt(0);
    });
  });

  describe("Admin Functions", function () {
    it("Should allow admin to update reveal delays", async function () {
      const newMinDelay = 5;
      const newMaxDelay = 200;

      await expect(commitReveal.setRevealDelays(newMinDelay, newMaxDelay))
        .to.emit(commitReveal, "ParametersUpdated")
        .withArgs(newMinDelay, newMaxDelay);

      expect(await commitReveal.minRevealDelay()).to.equal(newMinDelay);
      expect(await commitReveal.maxRevealDelay()).to.equal(newMaxDelay);
    });

    it("Should reject non-admin from updating parameters", async function () {
      await expect(
        commitReveal.connect(trader1).setRevealDelays(5, 200)
      ).to.be.revertedWithCustomError(commitReveal, "Unauthorized");
    });
  });
});
