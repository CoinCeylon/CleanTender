import { createHash } from "node:crypto";
import { describe, it, expect, beforeAll, afterAll } from 'vitest';
import { WebSocket } from 'ws';
import { randomBytes } from 'node:crypto';
import {
  deployContract,
  findDeployedContract,
  submitCallTx,
} from '@midnight-ntwrk/midnight-js-contracts';
import { ContractState, type ContractAddress } from '@midnight-ntwrk/midnight-js-protocol/v9/compact-runtime';
import {
  type EnvironmentConfiguration,
  waitForFunds,
} from '@midnight-ntwrk/testkit-js';
import pino from 'pino';

import { getConfig } from '../config.js';
import {
  type MidnightWalletProvider,
  syncWallet,
  type WalletSecret,
  buildWallet,
} from '../wallet.js';
import { buildProviders, type HelloWorldProviders } from '../providers.js';
import {
  CompiledTenderContract,
  ledger,
  tenderZkConfigPath,
  type TenderPrivateState,
} from '../../contracts/tender.js';

// @ts-expect-error WebSocket global assignment for apollo
globalThis.WebSocket = WebSocket;

const ALICE_LOCAL_SEED =
  '0000000000000000000000000000000000000000000000000000000000000001';
const ALICE = 'AliceTenderState';
const BOB = 'BobTenderState';

const logger = pino({
  level: process.env['LOG_LEVEL'] ?? 'info',
  transport: { target: 'pino-pretty' },
});

const network = process.env['MIDNIGHT_NETWORK'] ?? 'local';
const hex = (b: Uint8Array) => Buffer.from(b).toString('hex');
const nowSec = () => BigInt(Math.floor(Date.now() / 1000));

function resolveSecret(net: string): WalletSecret {
  if (net === 'local') return { kind: 'seed', value: ALICE_LOCAL_SEED };
  throw new Error('This test only supports the local network.');
}

describe(`Tender Contract (${network})`, () => {
  let wallet: MidnightWalletProvider;
  let providers: HelloWorldProviders;
  let contractAddress: ContractAddress;
  let biddingEnd: bigint;
  let revealEnd: bigint;

  const config = getConfig();
  const secret = resolveSecret(network);

  async function queryLedger(p: HelloWorldProviders) {
    const read = await p.publicDataProvider.queryContractState(contractAddress);
    expect(read).not.toBeNull();
    return ledger(read!.contractState.deserialize({ v9: ContractState }).data);
  }

  beforeAll(async () => {
    const envConfig: EnvironmentConfiguration = {
      walletNetworkId: config.networkId,
      networkId: config.networkId,
      indexer: config.indexer,
      indexerWS: config.indexerWS,
      node: config.node,
      nodeWS: config.nodeWS,
      faucet: config.faucet,
      proofServer: config.proofServer,
    };
    wallet = await buildWallet(logger, envConfig, secret);
    await wallet.start(false);
    await syncWallet(logger, wallet.wallet, 10 * 60_000);
    providers = buildProviders(wallet, tenderZkConfigPath, config);
    logger.info('Providers initialized. Ready to test!');
  }, 720_000);

  afterAll(async () => {
    if (wallet) await wallet.stop();
  });

  const BUDGET = 1000n;
  const TENDER_ID = 1n;
  const secrets = { [ALICE]: randomBytes(32), [BOB]: randomBytes(32) };
  const le = (n: bigint) => { const b=Buffer.alloc(8); b.writeBigUInt64LE(n); return b; };
  const hash = (b: Uint8Array) => createHash("sha256").update(b).digest();
  // Stand-ins for each vendor's Cardano payout key hash (28 bytes)
  const PAYOUT: Record<string, Uint8Array> = {
    [ALICE]: new Uint8Array(28).fill(1),
    [BOB]: process.env['BOB_PAYOUT'] ? Uint8Array.from(Buffer.from(process.env['BOB_PAYOUT'], 'hex')) : new Uint8Array(28).fill(2),
  };

  const call = (stateId: string, circuitId: 'placeBid' | 'revealBid', amount: bigint) =>
    submitCallTx(providers, {
      compiledContract: CompiledTenderContract,
      contractAddress,
      privateStateId: stateId,
      circuitId,
      args: circuitId === 'revealBid' ? [secrets[stateId], amount, PAYOUT[stateId]] : [hash(secrets[stateId]), hash(Buffer.concat([le(TENDER_ID), secrets[stateId], le(amount), PAYOUT[stateId]]))],
    });

  it('Deploys a tender with a budget and two deadlines', async () => {
    biddingEnd = nowSec() + 300n; // bidding open for about 3 minutes
    revealEnd = nowSec() + 600n;  // reveal window closes later

    const initial: TenderPrivateState = { secretKey: randomBytes(32) };
    const deployed = await deployContract(providers, {
      compiledContract: CompiledTenderContract,
      privateStateId: ALICE,
      initialPrivateState: initial,
      args: [BUDGET, biddingEnd, revealEnd, TENDER_ID, 1n],
    });
    contractAddress = deployed.deployTxData.public.contractAddress;
    logger.info(`Tender deployed at: ${contractAddress}`);

    // Bob is a second vendor with his own secret key
    await findDeployedContract(providers, {
      compiledContract: CompiledTenderContract,
      contractAddress,
      privateStateId: BOB,
      initialPrivateState: { secretKey: randomBytes(32) },
    });

    const state = await queryLedger(providers);
    expect(state.maxBudget).toEqual(BUDGET);
    expect(state.biddingEnd).toEqual(biddingEnd);
    expect(state.hasWinner).toBe(false);
  });


  it('Alice places a sealed bid of 900', async () => {
    await call(ALICE, 'placeBid', 900n);
    const state = await queryLedger(providers);
    expect(state.bidCommitments.size()).toEqual(1n);
    expect(state.revealedBids.isEmpty()).toBe(true);
  });

  it('Bob places a sealed bid of 700', async () => {
    await call(BOB, 'placeBid', 700n);
    const state = await queryLedger(providers);
    expect(state.bidCommitments.size()).toEqual(2n);
  });

  it('Rejects a reveal while bidding is still open', async () => {
    await expect(call(ALICE, 'revealBid', 900n)).rejects.toThrow('Bidding is still open');
  });

  it('Waits for the bidding deadline to pass', async () => {
    const target = Number(biddingEnd) + 30; // margin for block time
    while (Date.now() / 1000 < target) {
      await new Promise((r) => setTimeout(r, 5000));
    }
  }, 450_000);

  it('Rejects a late bid after the deadline', async () => {
    await expect(call(ALICE, 'placeBid', 800n)).rejects.toThrow('Bidding has closed');
  });

  it('Rejects a reveal above budget', async () => {
    await expect(call(ALICE, 'revealBid', 2000n)).rejects.toThrow('Bid is above the budget');
  });

  it('Rejects a reveal that does not match the commitment', async () => {
    await expect(call(ALICE, 'revealBid', 950n)).rejects.toThrow(
      'The revealed bid does not match the sealed commitment',
    );
  });

  it('Alice reveals 900 and is the winner so far', async () => {
    await call(ALICE, 'revealBid', 900n);
    const state = await queryLedger(providers);
    expect(state.hasWinner).toBe(true);
    expect(state.lowestBid).toEqual(900n);
  });

  it('Bob reveals 700 and becomes the winner', async () => {
    await call(BOB, 'revealBid', 700n);
    const state = await queryLedger(providers);
    expect(state.lowestBid).toEqual(700n);

    const bobEntry = [...state.revealedBids].find(([, amt]) => amt === 700n);
    expect(bobEntry).toBeDefined();
    expect(hex(state.winnerKey)).toEqual(hex(bobEntry![0]));
    expect(hex(state.winnerPayout)).toEqual(hex(PAYOUT[BOB]));
    logger.info(`Winner key: ${hex(state.winnerKey)}  Winning bid: ${state.lowestBid}`);
    logger.info(`WINNER_PAYOUT_HEX=${hex(state.winnerPayout)}`);
  });

  it('Rejects a second reveal from the same vendor', async () => {
    await expect(call(BOB, 'revealBid', 700n)).rejects.toThrow('Bid already revealed');
  });
});
