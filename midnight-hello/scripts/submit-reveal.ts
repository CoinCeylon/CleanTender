// Reveal a browser-sealed bid on the tender's Midnight contract (contract v2).
//
//   npx tsx scripts/submit-reveal.ts <contract_address> <secret_hex> <amount_lovelace> <payout_key_hex>
//
// Run by the CleanTender worker after the vendor clicks "Reveal" on the website (bidding is closed
// by then). Midnight recomputes the vendor's key and commitment from these values and rejects the
// reveal unless they match what was sealed in the browser.
import { findDeployedContract, submitCallTx } from '@midnight-ntwrk/midnight-js-contracts';
import { randomBytes } from 'node:crypto';
import { CompiledTenderContract } from '../contracts/tender.js';
import { HEX56, HEX64, openSession, requireArg } from './session.js';

const usage = 'npx tsx scripts/submit-reveal.ts <contract_address> <secret_hex> <amount_lovelace> <payout_key_hex>';
const contract = requireArg(2, usage).toLowerCase();
const secret = requireArg(3, usage).toLowerCase();
const amountText = requireArg(4, usage);
const payout = requireArg(5, usage).toLowerCase();
if (!HEX64.test(contract)) throw new Error('The contract address must be 64 hex characters.');
if (!HEX64.test(secret)) throw new Error('The secret must be 64 hex characters.');
if (!/^\d+$/.test(amountText) || BigInt(amountText) <= BigInt(0)) throw new Error('The amount must be a positive whole number of lovelace.');
if (!HEX56.test(payout)) throw new Error('The payout key hash must be 56 hex characters.');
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
    circuitId: 'revealBid',
    args: [bytes(secret), BigInt(amountText), bytes(payout)],
  });
  console.error(`Bid of ${amountText} lovelace revealed and verified on Midnight.`);
  console.log(JSON.stringify({ ok: true, amountLovelace: amountText }));
} finally {
  await session.close();
}
process.exit(0);
