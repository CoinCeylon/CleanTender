// Deploy the sealed-bid contract for one CleanTender tender, using that tender's budget and deadlines.
//
// It reads the tender from the backend so the contract and the website always agree, then prints the
// contract address. Paste it into the tender page's "Publish" form together with the Cardano escrow
// transaction from lock.mjs.
import { randomBytes } from 'node:crypto';
import { createConnection } from 'node:net';
import { deployContract } from '@midnight-ntwrk/midnight-js-contracts';
import { CompiledTenderContract, type TenderPrivateState } from '../contracts/tender.js';
import { openSession, requireArg } from './session.js';

// Two ways to call it:
//   npx tsx scripts/deploy-tender.ts <tender_id> [api_url]          reads the tender from the backend
//   npx tsx scripts/deploy-tender.ts --params <tender_id> <budget_lovelace> <bidding_end_unix> <reveal_end_unix> <minimum_bid_lovelace>
// The second form is what open-tender.mjs uses from Windows: inside WSL, "localhost" is not the
// Windows API, so it passes the values in directly.
const usage =
  'npx tsx scripts/deploy-tender.ts <tender_id> [api_url]\n' +
  '   or: npx tsx scripts/deploy-tender.ts --params <tender_id> <budget_lovelace> <bidding_end_unix> <reveal_end_unix> <minimum_bid_lovelace>';
const nowSec = BigInt(Math.floor(Date.now() / 1000));
let tenderId: string;
let budget: bigint;
let biddingEnd: bigint;
let revealEnd: bigint;
let minimum: bigint;

if (process.argv[2] === '--params') {
  tenderId = requireArg(3, usage);
  budget = BigInt(requireArg(4, usage));
  biddingEnd = BigInt(requireArg(5, usage));
  revealEnd = BigInt(requireArg(6, usage));
  minimum = BigInt(requireArg(7, usage));
} else {
  tenderId = requireArg(2, usage);
  const api = (process.argv[3] ?? process.env['API_URL'] ?? 'http://localhost:8000').replace(/\/$/, '');
  const res = await fetch(`${api}/tenders/${tenderId}`);
  if (!res.ok) throw new Error(`Could not load tender ${tenderId} from ${api} (HTTP ${res.status})`);
  const tender = (await res.json()) as { status: string; budget_lovelace: number; minimum_bid_lovelace: number; bidding_end: string; reveal_end: string };
  if (tender.status !== 'draft') throw new Error(`Tender ${tenderId} is ${tender.status}; only a draft can be deployed.`);
  const seconds = (iso: string) => BigInt(Math.floor(new Date(iso).getTime() / 1000));
  budget = BigInt(tender.budget_lovelace);
  minimum = BigInt(tender.minimum_bid_lovelace);
  biddingEnd = seconds(tender.bidding_end);
  revealEnd = seconds(tender.reveal_end);
}
if (budget <= BigInt(0)) throw new Error('The budget must be positive.');
if (revealEnd <= biddingEnd) throw new Error('The reveal deadline must be after the bidding deadline.');
if (biddingEnd <= nowSec + BigInt(120)) {
  throw new Error('The bidding deadline is less than 2 minutes away. Edit the tender dates first.');
}

// Check from inside the actual WSL/Linux runtime, not the Windows host.
// TCP reachability is a preflight, not proof of full service health.
if ((process.env['MIDNIGHT_NETWORK'] ?? 'local') === 'local') {
  await Promise.all(([['node', 9944], ['indexer', 8088], ['proof-server', 6300]] as const).map(([name, port]) =>
    new Promise<void>((resolve, reject) => {
      const socket = createConnection({ host: '127.0.0.1', port });
      socket.setTimeout(2500);
      socket.once('connect', () => { socket.destroy(); resolve(); });
      socket.once('error', () => { socket.destroy(); reject(new Error(`Midnight preflight: ${name} port ${port} unreachable. Run docker compose ps -a and start existing services.`)); });
      socket.once('timeout', () => { socket.destroy(); reject(new Error(`Midnight preflight: ${name} port ${port} timed out.`)); });
    })
  ));
  console.error('Midnight local service ports reachable.');
}
const session = await openSession();
try {
  // The buyer does not bid; this private state only satisfies the contract's witness.
  const initial: TenderPrivateState = { secretKey: randomBytes(32) };
  const deployed = await deployContract(session.providers, {
    compiledContract: CompiledTenderContract,
    privateStateId: `tender-${tenderId}-deployer`,
    initialPrivateState: initial,
    args: [budget, biddingEnd, revealEnd, BigInt(tenderId), minimum], // contract v2 binds bids to the tender number
  });
  const address = deployed.deployTxData.public.contractAddress;
  console.error(`Tender ${tenderId} deployed on Midnight.`);
  console.error(`Contract address: ${address}`);
  console.error('Next: lock the escrow on Cardano (lock.mjs), then publish the tender with both ids.');
  console.log(JSON.stringify({ tenderId: Number(tenderId), contractAddress: address }));
} finally {
  await session.close();
}
process.exit(0);
