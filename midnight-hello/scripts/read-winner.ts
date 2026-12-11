import { WebSocket } from 'ws';
import { writeFileSync } from 'node:fs';
import { indexerPublicDataProvider } from '@midnight-ntwrk/midnight-js-indexer-public-data-provider';
import { ContractState } from '@midnight-ntwrk/midnight-js-protocol/v9/compact-runtime';
import { getConfig } from '../src/config.js';
import { ledger } from '../contracts/tender.js';
import { collectBids } from './bids.js';

// @ts-expect-error WebSocket global assignment for apollo
globalThis.WebSocket = WebSocket;

// Usage: npx tsx scripts/read-winner.ts <contract_address> [out_file]
// The backend passes both (RELAYER_READ_COMMAND="npx tsx scripts/read-winner.ts {contract} {out}").
// The command-line argument wins over CONTRACT_ADDRESS, so the backend always reads the tender it asked for.
const address = (process.argv[2] ?? process.env['CONTRACT_ADDRESS'])?.toLowerCase();
const out = process.argv[3] ?? process.env['OUT'];
if (!address) throw new Error('Set CONTRACT_ADDRESS (or pass the address as the first argument).');

const config = getConfig();
const publicData = indexerPublicDataProvider(config.indexer, config.indexerWS);

const read = await publicData.queryContractState(address);
if (!read) throw new Error('Contract not found. Is the Midnight network running?');

const state = ledger(read.contractState.deserialize({ v9: ContractState }).data);
const hex = (b: Uint8Array) => Buffer.from(b).toString('hex');
const now = BigInt(Math.floor(Date.now() / 1000));

const result = {
  contractAddress: address,
  tenderId: state.tenderId.toString(),
  maxBudget: state.maxBudget.toString(),
  minBid: state.minBid.toString(),
  revealEnd: state.revealEnd.toString(),
  checkedAt: now.toString(),
  revealClosed: now >= state.revealEnd,
  hasWinner: state.hasWinner,
  lowestBid: state.lowestBid.toString(),
  winnerKey: hex(state.winnerKey),
  winnerPayout: hex(state.winnerPayout),
  // Public data only: anonymous bidder keys, commitments and, once revealed, amounts.
  bids: collectBids(state),
};
console.error({ ...result, bids: `${result.bids.length} bid(s)` }); // human summary on stderr

// The file is written in every case, so the backend can read the public bids even while the reveal
// window is open or when nobody revealed. relay.mjs and the backend still refuse to act on a file
// unless revealClosed and hasWinner are both true.
if (out) writeFileSync(out, JSON.stringify(result, null, 2));
// Machine-readable copy as the only stdout line, in case the file cannot be read.
console.log(JSON.stringify(result));

if (!result.revealClosed) {
  console.error(`Reveal window is still open. It closes at Unix time ${result.revealEnd}. Try again after that.`);
  process.exit(2);
}
if (!result.hasWinner) {
  console.error('No bids were revealed, so there is no winner.');
  process.exit(3);
}

console.error(out ? `Winner written to ${out}` : "Winner returned on stdout");
