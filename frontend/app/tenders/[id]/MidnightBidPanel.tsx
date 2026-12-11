"use client";
import { useState } from "react";

/**
 * Midnight mode: bids are placed and revealed on the tender's Midnight contract with the vendor's own
 * Midnight wallet, so the secret never touches this website. This panel gives the exact commands.
 */
export default function MidnightBidPanel({
  contract,
  phase,
  closesAt,
}: {
  contract: string;
  phase: "bidding" | "reveal";
  closesAt: string;
}) {
  const [copied, setCopied] = useState("");
  const closes = new Date(closesAt).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
  const command =
    phase === "bidding"
      ? `npx tsx scripts/place-bid.ts ${contract} <amount_ada>`
      : `npx tsx scripts/reveal-bid.ts ${contract} <your_payout_key_hash>`;

  function copy(text: string, what: string) {
    navigator.clipboard?.writeText(text).then(
      () => {
        setCopied(what);
        setTimeout(() => setCopied(""), 1600);
      },
      () => setCopied(""),
    );
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <div>
          <span className="pill">Sealed on Midnight</span>
          <h2>{phase === "bidding" ? "Place a sealed bid" : "Reveal your bid"}</h2>
        </div>
        <span className="pill2 approved">{phase === "bidding" ? "Bidding" : "Reveal"} closes {closes}</span>
      </div>

      <p className="muted sm" style={{ maxWidth: 660, marginTop: 10 }}>
        {phase === "bidding"
          ? "Your price is sealed with a zero-knowledge proof on your own computer. Only an anonymous key and a commitment reach the ledger. Amounts are in ADA; the contract stores lovelace."
          : "Midnight checks your revealed price against the commitment you placed. Unrevealed bids cannot win. The lowest valid bid wins and is paid to the Cardano key hash you give."}
      </p>

      <div style={{ marginTop: 18 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <b className="sm">Tender contract</b>
          <button type="button" className="btn-plain" onClick={() => copy(contract, "address")}>
            {copied === "address" ? "✔ Copied" : "Copy address"}
          </button>
        </div>
        <code className="cmd">{contract}</code>
      </div>

      <div style={{ marginTop: 18 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <b className="sm">Run in your midnight-hello folder</b>
          <button type="button" className="btn-plain" onClick={() => copy(command, "command")}>
            {copied === "command" ? "✔ Copied" : "Copy command"}
          </button>
        </div>
        <code className="cmd">{command}</code>
      </div>

      <div className="callout info">
        {phase === "bidding"
          ? "Your bid secret is saved in bid-secrets/ on that computer. Keep it: you need it to reveal."
          : "Use the same computer you bid from (it holds your bid secret in bid-secrets/)."}
      </div>
    </section>
  );
}
