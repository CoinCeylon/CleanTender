// TEST ONLY: stands in for the Cardano relay script so the entire lifecycle can run
// autonomously without waiting for live Preprod testnet block confirmation.
import crypto from "node:crypto";

const escrowTx = process.argv[2];
const winnerFile = process.argv[3] ?? "winner.json";

const mockCardanoTx = crypto.randomBytes(32).toString("hex");
console.log(`[Autonomous Relay] Escrow: ${escrowTx}, Winner file: ${winnerFile}`);
console.log("Relayed Midnight winner to Cardano. Transaction hash:", mockCardanoTx);
