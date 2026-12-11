import { MeshWallet } from "@meshsdk/core";
import { writeFileSync } from "fs";

const words = MeshWallet.brew();
writeFileSync("wallet.json", JSON.stringify(words));

const wallet = new MeshWallet({
  networkId: 0,
  key: { type: "mnemonic", words },
});
console.log("Your address:", await wallet.getChangeAddress());