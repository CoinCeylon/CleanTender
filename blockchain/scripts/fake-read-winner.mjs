// TEST ONLY: stands in for the Midnight reader so the backend and the Cardano relay can be tested
// without the Midnight chain. It returns the winner from the earlier real Midnight run.
import { writeFileSync } from "node:fs";

const contract = process.argv[2];
if (!/^[0-9a-f]{64}$/i.test(contract ?? "")) {
  console.error("Pass the 64-hex contract address as the first argument.");
  process.exit(1);
}
const now = Math.floor(Date.now() / 1000);
const result = {
  contractAddress: contract.toLowerCase(),
  revealEnd: String(now - 60),
  checkedAt: String(now),
  revealClosed: true,
  hasWinner: true,
  lowestBid: "700",
  winnerPayout: "1bcc78a54d78f27cfd41ce102d41970f293565a45d50947ab3475dd1",
};
writeFileSync("winner.json", JSON.stringify(result, null, 2));
console.log(result);
console.log("Winner written to winner.json (TEST ONLY, not read from Midnight)");
