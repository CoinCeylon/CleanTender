import { MeshWallet, deserializeAddress } from "@meshsdk/core";
import { writeFileSync } from "fs";

const words = MeshWallet.brew();
writeFileSync("vendor.json", JSON.stringify(words));
const w = new MeshWallet({ networkId: 0, key: { type: "mnemonic", words } });
const addr = await w.getChangeAddress();
console.log("Vendor address:", addr);
console.log("Vendor key hash:", deserializeAddress(addr).pubKeyHash);