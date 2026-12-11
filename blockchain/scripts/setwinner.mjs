import {
  MeshWallet, BlockfrostProvider, MeshTxBuilder,
  serializePlutusScript, deserializeAddress, mConStr0,
} from "@meshsdk/core";
import { applyParamsToScript } from "@meshsdk/core-csl";
import { readFileSync } from "fs";

const LOCK_TX = process.env.LOCK_TX;           // transaction that locked the escrow
const WINNER_HASH = process.env.WINNER_HASH;   // winner's payout key hash from Midnight

if (!process.env.BLOCKFROST_KEY || !LOCK_TX || !/^[0-9a-f]{56}$/i.test(WINNER_HASH ?? "")) {
  throw new Error("Set BLOCKFROST_KEY, LOCK_TX and WINNER_HASH (56 hex characters) first.");
}

const provider = new BlockfrostProvider(process.env.BLOCKFROST_KEY);
const wallet = new MeshWallet({
  networkId: 0, fetcher: provider, submitter: provider,
  key: { type: "mnemonic", words: JSON.parse(readFileSync("wallet.json", "utf8")) },
});

const blueprint = JSON.parse(readFileSync("../escrow/plutus.json", "utf8"));
const validator =
  blueprint.validators.find((v) => v.title.endsWith(".spend")) ?? blueprint.validators[0];
const script = { code: applyParamsToScript(validator.compiledCode, []), version: "V3" };
const scriptAddress = serializePlutusScript(script, undefined, 0).address;

const myAddress = await wallet.getChangeAddress();
const myHash = deserializeAddress(myAddress).pubKeyHash;

const utxo = (await provider.fetchAddressUTxOs(scriptAddress)).find(
  (u) => u.input.txHash === LOCK_TX,
);
if (!utxo) throw new Error("Escrow UTxO not found. Wait a minute and try again.");

const utxos = await wallet.getUtxos();
const collateral =
  (await wallet.getCollateral())[0] ??
  utxos.find((u) => u.output.amount.length === 1 && Number(u.output.amount[0].quantity) >= 5000000);

// Same terms, vendor = Some(winner from Midnight)
const newDatum = mConStr0([
  myHash, myHash, mConStr0([WINNER_HASH]), [2000000, 3000000, 5000000], 0,
]);

const unsigned = await new MeshTxBuilder({ fetcher: provider, submitter: provider })
  .spendingPlutusScriptV3()
  .txIn(utxo.input.txHash, utxo.input.outputIndex, utxo.output.amount, utxo.output.address)
  .txInInlineDatumPresent()
  .txInRedeemerValue(mConStr0([WINNER_HASH])) // SetWinner { vendor }
  .txInScript(script.code)
  .txOut(scriptAddress, utxo.output.amount)
  .txOutInlineDatumValue(newDatum)
  .requiredSignerHash(myHash)
  .txInCollateral(
    collateral.input.txHash, collateral.input.outputIndex,
    collateral.output.amount, collateral.output.address,
  )
  .changeAddress(myAddress)
  .selectUtxosFrom(utxos)
  .complete();

const signed = await wallet.signTx(unsigned);
console.log("Winner set from Midnight result. Transaction hash:", await wallet.submitTx(signed));