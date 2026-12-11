// Record a browser-sealed bid on the tender's Midnight contract (contract v2).
//
//   npx tsx scripts/submit-bid.ts <contract_address> <bidder_key_hex> <commitment_hex>
//
// Run by the CleanTender worker when a vendor clicks "Seal & submit" on the website. Both values
// were computed in the vendor's browser; this script never sees the price or the secret.
import { findDeployedContract, submitCallTx } from '@midnight-ntwrk/midnight-js-contracts';
import { randomBytes } from 'node:crypto';
import { CompiledTenderContract } from '../contracts/tender.js';
import { HEX64, openSession, requireArg } from './session.js';

const usage = 'npx tsx scripts/submit-bid.ts <contract_address> <bidder_key_hex> <commitment_hex>';
const contract = requireArg(2, usage).toLowerCase();
const bidder = requireArg(3, usage).toLowerCase();
const commitment = requireArg(4, usage).toLowerCase();
for (const [name, v] of [['contract address', contract], ['bidder key', bidder], ['commitment', commitment]]) {
  if (!HEX64.test(v)) throw new Error(`The ${name} must be 64 hex characters.`);
}
const bytes = (h: string) => Uint8Array.from(Buffer.from(h, 'hex'));

const session = await openSession();
try {
  const privateStateId = 'cleantender-platform';
  await findDeployedContract(session.providers, {
    compiledContract: CompiledTenderContract,
    contractAddress: contract,
    privateStateId,
    initialPrivateState: { secretKey: randomBytes(32) }, // unused by contract v2
  });
  await submitCallTx(session.providers, {
    compiledContract: CompiledTenderContract,
    contractAddress: contract,
    privateStateId,
    circuitId: 'placeBid',
    args: [bytes(bidder), bytes(commitment)],
  });
  console.error(`Sealed bid ${bidder.slice(0, 12)}… recorded on Midnight.`);
  console.log(JSON.stringify({ ok: true, bidder }));
} finally {
  await session.close();
}
process.exit(0);
