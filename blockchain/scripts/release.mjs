// Pay the next milestone from the escrow to the tender's winner (redeemer Release).
//
//   node release.mjs <latest_escrow_tx> [vendor_address]
//
// <latest_escrow_tx> is the transaction that holds the escrow NOW: the winner relay for the first
// milestone, then each release's hash for the next one (the tender page lists them).
// Everything else comes from the on-chain datum: who won, the milestone amounts, how many are paid.
// The old version paid the wallet in vendor.json and assumed 2 + 3 + 5 ADA, so it failed for any
// other winner or budget.
//
// vendor_address (optional): the winner's full wallet address, so the payment shows up in their
// wallet app. It must belong to the winner's key. Without it the payment goes to the winner's
// enterprise address (same key, no staking part) — valid, but some wallets only show it after a rescan.
//
// The validator needs BOTH the buyer and the auditor to sign. wallet.json is the buyer; if the escrow
// names a different auditor, put that auditor's mnemonic in auditor.json next to this script.
import { MeshTxBuilder, deserializeAddress, mConStr1 } from "@meshsdk/core";
import {
  HEX64, ada, addressForKeyHash, buildDatum, collateralOf, findVersionedEscrow, keyHashOf,
  provider, walletFrom, waitForConfirmation,
} from "./escrow-common.mjs";

const PREV_TX = process.argv[2] ?? process.env.PREV_TX;
const VENDOR_ADDRESS = process.argv[3] ?? process.env.VENDOR_ADDRESS;
if (!HEX64.test(PREV_TX ?? "")) {
  throw new Error("Usage: node release.mjs <latest_escrow_tx> [vendor_address]");
}

const prov = provider();
const wallet = walletFrom("wallet.json", prov);
const myHash = await keyHashOf(wallet);
const { script, address, version, utxo, lovelace, datum } = await findVersionedEscrow(prov, PREV_TX);

if (!datum.vendor) throw new Error("No winner is set on this escrow yet (the relay has not run).");
if (datum.buyer !== myHash) throw new Error("wallet.json is not the buyer recorded in this escrow.");
if (datum.paid >= datum.milestones.length) throw new Error("Every milestone is already paid.");

const payout = datum.milestones[datum.paid];
const isLast = datum.paid + 1 === datum.milestones.length;
const remaining = lovelace - payout;
if (remaining < 0n) throw new Error("The escrow holds less than this milestone.");

let vendorAddress = addressForKeyHash(datum.vendor);
if (VENDOR_ADDRESS) {
  if (deserializeAddress(VENDOR_ADDRESS).pubKeyHash !== datum.vendor) {
    throw new Error("That address does not belong to the winner's key.");
  }
  vendorAddress = VENDOR_ADDRESS;
}

// Auditor co-signature
let auditorWallet = null;
if (datum.auditor !== myHash) {
  auditorWallet = walletFrom("auditor.json", prov);
  if ((await keyHashOf(auditorWallet)) !== datum.auditor) {
    throw new Error("auditor.json is not the auditor recorded in this escrow.");
  }
}

console.log(
  `Releasing milestone ${datum.paid + 1} of ${datum.milestones.length}: ${ada(payout)} ADA to ${vendorAddress}`,
);

const utxos = await wallet.getUtxos();
const collateral = await collateralOf(wallet, utxos);

let b = new MeshTxBuilder({ fetcher: prov, submitter: prov })
  .spendingPlutusScriptV3()
  .txIn(utxo.input.txHash, utxo.input.outputIndex, utxo.output.amount, utxo.output.address)
  .txInInlineDatumPresent()
  .txInRedeemerValue(mConStr1([])) // Release
  .txInScript(script.code)
  .txOut(vendorAddress, [{ unit: "lovelace", quantity: payout.toString() }]);

if (!isLast) {
  // Keep the rest locked: same terms, paid + 1
  b = b
    .txOut(address, [{ unit: "lovelace", quantity: remaining.toString() }])
    .txOutInlineDatumValue(buildDatum({ ...datum, paid: datum.paid + 1 }));
}

if (isLast && version === 2 && remaining > 0n) {
  b = b.txOut(await wallet.getChangeAddress(), [{ unit: "lovelace", quantity: remaining.toString() }]);
}
b = b.requiredSignerHash(myHash);
if (auditorWallet) b = b.requiredSignerHash(datum.auditor);

const unsigned = await b
  .txInCollateral(
    collateral.input.txHash, collateral.input.outputIndex,
    collateral.output.amount, collateral.output.address,
  )
  .changeAddress(await wallet.getChangeAddress())
  .selectUtxosFrom(utxos.filter(u => u.input.txHash !== collateral.input.txHash || u.input.outputIndex !== collateral.input.outputIndex))
  .complete();

let signed = await wallet.signTx(unsigned, true);
if (auditorWallet) signed = await auditorWallet.signTx(signed, true);
const hash = await wallet.submitTx(signed);
console.log("Submitted Cardano transaction. Transaction hash:", hash);
await waitForConfirmation(hash);
console.log(`Released milestone ${datum.paid + 1} (${ada(payout)} ADA). Transaction hash:`, hash);
if (!isLast) console.log(`Next milestone: node release.mjs ${hash}`);
else console.log("That was the last milestone. The escrow is now empty.");
