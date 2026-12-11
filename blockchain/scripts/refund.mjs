// Return the whole escrow to the buyer (redeemer Cancel).
//
//   node --experimental-wasm-modules refund.mjs <escrow_tx>
//
// The validator allows this only while NO winner is set and only with the buyer's signature, so it
// is used when a tender is cancelled during bidding or when nobody revealed a valid bid.
// The backend's "Cancel & refund" button runs it; you can also run it by hand.
import { MeshTxBuilder, mConStr2 } from "@meshsdk/core";
import {
  HEX64, ada, collateralOf, findVersionedEscrow, keyHashOf, provider, walletFrom, waitForConfirmation,
} from "./escrow-common.mjs";

const ESCROW_TX = process.argv[2] ?? process.env.ESCROW_TX;
if (!HEX64.test(ESCROW_TX ?? "")) throw new Error("Usage: node refund.mjs <escrow_tx>");

const prov = provider();
const wallet = walletFrom("wallet.json", prov);
const myHash = await keyHashOf(wallet);
const { script, address, version, utxo, lovelace, datum } = await findVersionedEscrow(prov, ESCROW_TX);

if (datum.vendor) throw new Error("A winner is already set on this escrow, so it can no longer be cancelled.");
if (datum.buyer !== myHash) throw new Error("wallet.json is not the buyer recorded in this escrow.");

console.log(`Refunding ${ada(lovelace)} ADA to the buyer…`);
const utxos = await wallet.getUtxos();
const collateral = await collateralOf(wallet, utxos);
const unsigned = await new MeshTxBuilder({ fetcher: prov, submitter: prov })
  .spendingPlutusScriptV3()
  .txIn(utxo.input.txHash, utxo.input.outputIndex, utxo.output.amount, utxo.output.address)
  .txInInlineDatumPresent()
  .txInRedeemerValue(mConStr2([])) // Cancel
  .txInScript(script.code)
  .txOut(await wallet.getChangeAddress(), [{ unit: "lovelace", quantity: lovelace.toString() }])
  .requiredSignerHash(myHash)
  .txInCollateral(
    collateral.input.txHash, collateral.input.outputIndex,
    collateral.output.amount, collateral.output.address,
  )
  .changeAddress(await wallet.getChangeAddress()) // the escrow's ADA comes back here
  .selectUtxosFrom(utxos.filter(u => u.input.txHash !== collateral.input.txHash || u.input.outputIndex !== collateral.input.outputIndex))
  .complete();

const hash = await wallet.submitTx(await wallet.signTx(unsigned));
console.log("Submitted Cardano transaction. Transaction hash:", hash);
await waitForConfirmation(hash);
console.log(`Refunded ${ada(lovelace)} ADA. Transaction hash:`, hash);
