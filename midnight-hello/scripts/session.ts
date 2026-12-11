// Shared setup for the tender CLI scripts. Uses the same wallet and providers as src/test/tender.test.ts.
import { WebSocket } from 'ws';
import pino from 'pino';
import { type EnvironmentConfiguration } from '@midnight-ntwrk/testkit-js';
import { getConfig } from '../src/config.js';
import { buildWallet, syncWallet, type MidnightWalletProvider, type WalletSecret } from '../src/wallet.js';
import { buildProviders, type HelloWorldProviders } from '../src/providers.js';
import { tenderZkConfigPath } from '../contracts/tender.js';

// @ts-expect-error WebSocket global assignment for apollo
globalThis.WebSocket = WebSocket;

export const logger = pino({
  level: process.env['LOG_LEVEL'] ?? 'warn',
  transport: { target: 'pino-pretty' },
});

const LOCAL_DEV_SEED = '0000000000000000000000000000000000000000000000000000000000000001';

export const HEX64 = /^[0-9a-f]{64}$/i;
export const HEX56 = /^[0-9a-f]{56}$/i;

/** Wallet seed from MIDNIGHT_SEED. The local dev network falls back to the test seed. */
function walletSecret(): WalletSecret {
  const seed = process.env['MIDNIGHT_SEED'];
  if (seed) return { kind: 'seed', value: seed };
  if ((process.env['MIDNIGHT_NETWORK'] ?? 'local') === 'local') return { kind: 'seed', value: LOCAL_DEV_SEED };
  throw new Error('Set MIDNIGHT_SEED to your wallet seed (64 hex) for this network.');
}

export type Session = { wallet: MidnightWalletProvider; providers: HelloWorldProviders; close: () => Promise<void> };

export async function openSession(): Promise<Session> {
  const config = getConfig();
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
  const wallet = await buildWallet(logger, envConfig, walletSecret());
  await wallet.start(false);
  console.error('Syncing wallet… (this can take a few minutes the first time)');
  try { await syncWallet(logger, wallet.wallet, 10 * 60_000); } catch (error) {
    // SDK errors can stringify as [object Object]. Print only selected diagnostic fields,
    // not the complete wallet/error object (which may contain sensitive data).
    const e = error as { name?: unknown; message?: unknown; code?: unknown; cause?: { message?: unknown; code?: unknown } } | null;
    const detail = [e?.name, e?.message, e?.code, e?.cause?.message, e?.cause?.code]
      .filter((v): v is string | number => typeof v === 'string' || typeof v === 'number')
      .map(String).join(' | ').slice(0, 400);
    console.error(`Midnight wallet sync failed: ${detail || 'SDK returned no structured message; inspect node/indexer/proof-server logs.'}`);
    await wallet.stop(); throw error;
  }
  const providers = buildProviders(wallet, tenderZkConfigPath, config);
  return { wallet, providers, close: () => wallet.stop() };
}

export function requireArg(index: number, usage: string): string {
  const value = process.argv[index];
  if (!value) {
    console.error(`Usage: ${usage}`);
    process.exit(1);
  }
  return value;
}

/** ADA text -> lovelace, the unit the backend and the contract use. */
export function adaToLovelace(ada: string): bigint {
  const n = Number(ada);
  if (!Number.isFinite(n) || n <= 0) throw new Error(`Not a positive ADA amount: ${ada}`);
  return BigInt(Math.round(n * 1_000_000));
}
