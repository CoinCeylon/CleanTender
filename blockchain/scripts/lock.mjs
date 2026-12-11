// Lock a tender's budget in the Cardano escrow, with that tender's own milestones.
//
//   node lock.mjs <tender_id> [api_url]
//
// Reads the budget and milestone amounts from the backend, so the escrow always matches the tender
// (the old version always locked 10 ADA as 2 + 3 + 5). Prints the transaction hash to paste into
// "Open bidding" — or let open-tender.mjs do everything in one go.
import { MeshTxBuilder } from "@meshsdk/core";
import { pathToFileURL } from "node:url";
import {
  HEX56, ada, buildDatum, escrowScript, fetchTender, keyHashOf, provider, walletFrom,
} from "./escrow-common.mjs";

import { RESERVE } from "./settlement.mjs";
const MIN_OUTPUT = 1_000_000n; // Cardano rejects outputs below ~1 ADA, so every milestone must be at least that

export async function lockTender(tender, { preflight = false, beforeSubmit = () => {} } = {}) {
  const milestones = [...(tender.milestones ?? [])]
    .sort((a, b) => a.position - b.position)
    .map((m) => BigInt(m.amount_lovelace));
  if (milestones.length === 0) throw new Error(`Tender ${tender.id} has no milestones.`);
  const total = milestones.reduce((s, m) => s + m, 0n);
  if (total !== BigInt(tender.budget_lovelace)) {
    throw new Error("The milestones do not add up to the tender budget.");
  }
  const tooSmall = milestones.findIndex((m) => m < MIN_OUTPUT);
  if (tooSmall !== -1) {
    throw new Error(`Milestone ${tooSmall + 1} is below 1 ADA; Cardano cannot pay out such a small amount.`);
  }

  const prov = provider();
  const wallet = walletFrom("wallet.json", prov);
  const buyer = await keyHashOf(wallet);
  if (tender.buyer_key_hash && tender.buyer_key_hash.toLowerCase() !== buyer) {
    throw new Error(
      `wallet.json is not this tender's buyer (tender says ${tender.buyer_key_hash.slice(0, 10)}…).`,
    );
  }
  // Escrow v2 always uses a separate auditor signer.
  const auditorWallet = walletFrom("auditor.json", prov);
  const auditor = await keyHashOf(auditorWallet);
  if (auditor === buyer) throw new Error("Escrow v2 requires a separate auditor wallet.");
  if (tender.auditor_key_hash && tender.auditor_key_hash.toLowerCase() !== auditor) throw new Error("Auditor wallet does not match the tender.");

  const utxos = await wallet.getUtxos();
  const available = utxos.reduce((sum, u) => sum + BigInt(u.output.amount.find(a => a.unit === "lovelace")?.quantity ?? 0), 0n);
  if (available <= total + RESERVE) throw new Error(`Platform wallet has ${ada(available)} ADA, but tender ${tender.id} needs ${ada(total)} ADA plus fees. Fund wallet.json on Cardano preprod; the connected browser wallet is not the funding wallet.`);
  const { address } = escrowScript(2);

  const datum = buildDatum({ buyer, auditor, vendor: null, milestones, paid: 0 });
  const collateral = utxos.filter(u => u.output.amount.length === 1 && u.output.amount[0].unit === "lovelace" && BigInt(u.output.amount[0].quantity) >= 5_000_000n).sort((a,b) => Number(BigInt(a.output.amount[0].quantity) - BigInt(b.output.amount[0].quantity)))[0];
  if (!collateral) throw new Error("Create a separate pure ADA collateral UTxO of at least 5 ADA.");
  const spendable = utxos.filter(u => u.input.txHash !== collateral.input.txHash || u.input.outputIndex !== collateral.input.outputIndex);
  let unsigned;
  try {
    unsigned = await new MeshTxBuilder({ fetcher: prov, submitter: prov })
    .txOut(address, [{ unit: "lovelace", quantity: (total + RESERVE).toString() }])
    .txOutInlineDatumValue(datum)
    .changeAddress(await wallet.getChangeAddress())
    .selectUtxosFrom(spendable)
    .complete();
  } catch (error) {
    throw new Error(`Could not build escrow transaction: ${error?.message ?? error?.failure ?? String(error)}. Platform wallet: ${ada(available)} ADA; budget: ${ada(total)} ADA. Check fees, minimum output and spendable UTxOs.`, { cause: error });
  }
  if (preflight) return { available, total };
  const signed = await wallet.signTx(unsigned);
  beforeSubmit();
  const txHash = await wallet.submitTx(signed);
  return { txHash, total, milestones, auditor, buyer };
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  const id = process.argv[2];
  if (!id) {
    console.error("Usage: node lock.mjs <tender_id> [api_url]");
    process.exit(1);
  }
  const tender = await fetchTender(id, process.argv[3]);
  const r = await lockTender(tender);
  console.log(`Locked ${ada(r.total)} ADA for tender ${id} in ${r.milestones.length} milestones: ${r.milestones.map(ada).join(" + ")} ADA`);
  if (r.auditor === r.buyer) console.log("Auditor = buyer (no auditor key on the tender).");
  console.log("Locked tender budget in escrow. Transaction hash:", r.txHash);
}
