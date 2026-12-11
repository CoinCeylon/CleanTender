import { MeshWallet, BlockfrostProvider, Transaction } from "@meshsdk/core";
import { readFileSync } from "fs";

const provider = new BlockfrostProvider(process.env.BLOCKFROST_KEY);
const words = JSON.parse(readFileSync("wallet.json", "utf8"));

const wallet = new MeshWallet({
  networkId: 0,
  fetcher: provider,
  submitter: provider,
  key: { type: "mnemonic", words },
});

const myAddress = await wallet.getChangeAddress();
console.log("Balance:", await wallet.getLovelace(), "lovelace");

const tx = new Transaction({ initiator: wallet }).sendLovelace(myAddress, "2000000");
const unsigned = await tx.build();
const signed = await wallet.signTx(unsigned);
const hash = await wallet.submitTx(signed);
console.log("Submitted! Transaction hash:", hash);