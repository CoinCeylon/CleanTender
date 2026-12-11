import { MeshWallet, deserializeAddress } from "@meshsdk/core";
import { readFileSync } from "fs";

const w = new MeshWallet({
  networkId: 0,
  key: { type: "mnemonic", words: JSON.parse(readFileSync("vendor.json", "utf8")) },
});
const addr = await w.getChangeAddress();
console.log("Vendor payout key hash:", deserializeAddress(addr).pubKeyHash);