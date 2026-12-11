// Open a draft tender for bidding in ONE command: deploy its Midnight contract, lock its budget in
// the Cardano escrow, and publish it on the website with both ids. No copy-pasting.
//
//   node open-tender.mjs <tender_id>                     (run in blockchain/scripts on Windows)
//   node open-tender.mjs <tender_id> --contract <addr>   reuse a contract deployed earlier
//
// Needs, in backend/.env (read by env.mjs) or the terminal:
//   BLOCKFROST_PROJECT_ID   Cardano access
//   ADMIN_API_KEY           lets this script publish the tender through the API
//   API_URL                 optional, default http://localhost:8000
//   MIDNIGHT_DEPLOY_COMMAND optional, how to run deploy-tender.ts in WSL; default below.
//
// In database mode (WINNER_SOURCE=database) the Midnight step is skipped: bids are sealed in the
// browser, but the budget is still locked in a REAL escrow, so the winner can be paid on Cardano.
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { API_URL, HEX64, ada, fetchTender, waitForConfirmation } from "./escrow-common.mjs";
import { minimumBid } from "./settlement.mjs";
import { lockTender } from "./lock.mjs";
import { requireSafeOpeningJournal } from "./open-journal-guard.mjs";

const DEFAULT_DEPLOY =
  'wsl -d Ubuntu -- bash -lc "cd ~/cleantender/midnight-hello && ' +
  'yarn -s vite-node scripts/deploy-tender.ts --params {tender} {budget} {bidding_end} {reveal_end} {minimum}"';

const args = process.argv.slice(2);
const id = args[0];
const ci = args.indexOf("--contract");
let contract = ci !== -1 ? (args[ci + 1] ?? "").toLowerCase() : null;
if (!/^\d+$/.test(id ?? "")) {
  console.error("Usage: node open-tender.mjs <tender_id> [--contract <midnight_contract_address>]");
  process.exit(1);
}
if (contract !== null && !HEX64.test(contract)) throw new Error("--contract must be 64 hex characters.");
const adminKey = process.env.ADMIN_API_KEY;
if (!adminKey) throw new Error("Set ADMIN_API_KEY in backend/.env so this script can publish the tender.");

const step = (n, text) => console.log(`\n[${n}/3] ${text}`);

// --- what the backend expects
const configRes = await fetch(`${API_URL}/config/chain`);
if (!configRes.ok) throw new Error(`Could not read chain configuration: HTTP ${configRes.status}`);
const chain = await configRes.json();
if (process.env.CT_PROFILE && chain.profile !== process.env.CT_PROFILE) throw new Error("API profile does not match this chain process.");
if (!["database", "midnight"].includes(chain.winner_source)) throw new Error("Invalid chain configuration");
const useMidnight = chain.winner_source === "midnight";
const tender = await fetchTender(id);
if (tender.status !== "draft") throw new Error(`Tender ${id} is ${tender.status}; only a draft can be opened.`);
const unix = (iso) => Math.floor(new Date(iso).getTime() / 1000);
const biddingEnd = unix(tender.bidding_end);
const revealEnd = unix(tender.reveal_end);
if (biddingEnd - Date.now() / 1000 < 10 * 60) {
  throw new Error("Bidding closes in less than 10 minutes. Deploying and locking take a few minutes; move the deadline later first.");
}
console.log(`Tender ${id}: "${tender.title}", ${ada(tender.budget_lovelace)} ADA, mode: ${useMidnight ? "Midnight" : "database"}`);

// Durable local journal. Keep this directory during upgrades. Do not share or delete it while a lock is unresolved.
const dir = process.env.CT_PROFILE === "production" ? join(process.env.WALLET_DIR || (()=>{throw new Error("Separate WALLET_DIR required")})(), ".cleantender-open") : ".cleantender-open";
mkdirSync(dir, { recursive: true });
const path = join(dir, `${id}.json`);
const terms = JSON.stringify([2, API_URL, useMidnight, tender.budget_lovelace, biddingEnd, revealEnd, tender.buyer_key_hash, tender.auditor_key_hash, tender.milestones.map(m => [m.position, m.amount_lovelace])]);
if (existsSync(`${path}.tmp`)) throw new Error("Incomplete opening journal; reconcile before retrying.");
const existed = existsSync(path);
let state = existed ? JSON.parse(readFileSync(path, "utf8")) : { terms, deploySubmitting: false };
function save(update) {
  state = { ...state, ...update };
  writeFileSync(`${path}.tmp`, JSON.stringify(state, null, 2), { mode: 0o600 });
  renameSync(`${path}.tmp`, path);
}
requireSafeOpeningJournal(state, terms, contract, useMidnight, existed);
contract = contract ?? state.contract ?? null;
if (!state.escrowTx) await lockTender(tender, { preflight: true });
save({ contract });

// --- 1. Midnight contract
if (!useMidnight) {
  step(1, "Midnight: skipped (database mode, bids are sealed in the browser)");
} else if (contract) {
  step(1, `Midnight: reusing contract ${contract}`);
} else {
  step(1, "Midnight: deploying the sealed-bid contract (proofs take a few minutes)…");
  const template = process.env.MIDNIGHT_DEPLOY_COMMAND || DEFAULT_DEPLOY;
  if (!template.includes("{minimum}")) throw new Error("Update MIDNIGHT_DEPLOY_COMMAND to include {minimum} after {reveal_end}.");
  const command = template
    .replace("{tender}", String(Number(id)))
    .replace("{budget}", String(BigInt(tender.budget_lovelace)))
    .replace("{bidding_end}", String(biddingEnd))
    .replace("{reveal_end}", String(revealEnd))
    .replace("{minimum}", String(minimumBid(tender.milestones.map(m => BigInt(m.amount_lovelace)))));
  // Only digits are substituted above, so running through the shell cannot inject anything.
  // Durable uncertainty marker BEFORE launching the deployment process.
  save({ deploySubmitting: true });
  const run = spawnSync(command, {
    shell: true,
    encoding: "utf8",
    stdio: ["ignore", "pipe", "inherit"], // progress (stderr) shows live
    timeout: 20 * 60 * 1000,
    maxBuffer: 10 * 1024 * 1024,
  });
  const line = (run.stdout ?? "").trim().split(/\r?\n/).reverse().find((l) => l.startsWith("{"));
  contract = line ? JSON.parse(line).contractAddress?.toLowerCase() : null;
  if (run.status !== 0 || !HEX64.test(contract ?? "")) {
    throw new Error(`Midnight deploy failed (exit ${run.status ?? run.signal}). Nothing was locked on Cardano.`);
  }
  save({ contract, deploySubmitting: false });
  console.log(`      contract: ${contract}`);
}

// --- 2. Cardano escrow
step(2, `Cardano: locking ${ada(tender.budget_lovelace)} ADA in the escrow…`);
let escrowTx = state.escrowTx;
try {
  if (!escrowTx) {
    if (biddingEnd - Date.now() / 1000 < 10 * 60) {
      throw new Error("Insufficient bidding time remains after deployment. No new escrow submitted; reconcile the existing contract.");
    }
    const r = await lockTender(tender, { beforeSubmit: () => save({ lockSubmitting: true }) });
    escrowTx = r.txHash;
    save({ escrowTx, lockSubmitting: false });
    console.log(`      milestones: ${r.milestones.map(ada).join(" + ")} ADA`);
  }
  console.log(`      escrow tx: ${escrowTx}`);
} catch (err) {
  if (contract) {
    console.error(`\nThe Midnight contract IS deployed. To retry without deploying again:\n  node open-tender.mjs ${id} --contract ${contract}`);
  }
  throw err;
}

await waitForConfirmation(escrowTx);

// --- 3. Publish
step(3, "Website: opening bidding…");
const res = await fetch(`${API_URL}/tenders/${id}/publish`, {
  method: "POST",
  headers: { "Content-Type": "application/json", "X-API-Key": adminKey },
  body: JSON.stringify({ escrow_tx: escrowTx, midnight_contract: contract, escrow_version: 2 }),
});
if (!res.ok) {
  const body = await res.json().catch(() => ({}));
  console.error(`\nPublishing failed: ${body?.error?.message ?? res.status}`);
  console.error("The escrow submission is recorded. Retry automatic opening to reuse it, or ask an administrator to verify and recover these IDs:");
  if (contract) console.error(`  Midnight contract: ${contract}`);
  console.error(`  Escrow transaction: ${escrowTx}`);
  process.exit(1);
}
save({ published: true });
console.log(`\nDone. Tender ${id} is open for bidding: ${API_URL.replace(":8000", ":3000")}/tenders/${id}`);
console.log("The escrow transaction has been indexed on Cardano.");
