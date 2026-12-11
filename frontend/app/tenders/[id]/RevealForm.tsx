"use client";
import { refreshTender } from "@/lib/api";
import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { API_URL } from "@/lib/api";
import { useWallet } from "@/lib/walletContext";
import {
  adaToLovelace, loadReceipt, parseReceipt, importReceipt, paymentKeyHash, postJson, type BidReceipt, type MidnightStatus,
} from "./bidReceipt";

type Mode = "receipt" | "legacy";

export default function RevealForm({
  tenderId,
  revealEnd,
  midnight = false,
  cutoffMinutes = 10,
}: {
  tenderId: number;
  revealEnd: string;
  midnight?: boolean;
  cutoffMinutes?: number;
}) {
  const router = useRouter();
  const [chainStatus, setChainStatus] = useState<MidnightStatus | null>(null);
  const onlineClosed = midnight && Date.now() >= new Date(revealEnd).getTime() - cutoffMinutes * 60_000;
  const { address, isConnected, openModal, walletKey: connectedWalletKey } = useWallet();
  const walletKey = connectedWalletKey === "demo" ? null : paymentKeyHash(address);
  const [mode, setMode] = useState<Mode>("receipt");
  const [receipt, setReceipt] = useState<BidReceipt | null>(null);
  const [legacyKey, setLegacyKey] = useState("");
  const [legacyAda, setLegacyAda] = useState("");
  const [payoutKey, setPayoutKey] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [statusError,setStatusError]=useState("");
  const [done, setDone] = useState("");

  useEffect(() => {
    setReceipt(loadReceipt(tenderId));
  }, [tenderId]);

  async function onReceiptFile(e: React.ChangeEvent<HTMLInputElement>) {
    setError("");
    const file = e.target.files?.[0];
    if (!file) return;
    try {if(file.size>64000)throw new Error("Receipt is too large.");const text=await file.text();const r=parseReceipt(text,tenderId);if(!r)throw new Error("That file is not a bid receipt for this tender.");setReceipt(r.version===3?await importReceipt(text):r);}catch(err){setError(err instanceof Error?err.message:"Invalid receipt");}
  }

  // Midnight mode: follow the reveal until Midnight has verified it.
  const sealedPayout = receipt?.version === 3 ? receipt.payoutKey ?? null : null;
  const checkChain = useCallback(async () => {
    if (!receipt) return;
    try {
      const res = await fetch(`${API_URL}/tenders/${tenderId}/bids/${receipt.bidderKey}/status`, { cache: "no-store", signal:AbortSignal.timeout(10000) });
      if (!res.ok) throw new Error("Reveal status unavailable");
      {
        const st = (await res.json()) as MidnightStatus;
        setChainStatus(st);setStatusError("");
        if (st.revealed) refreshTender();
      }
    } catch {
      setStatusError("Reveal status could not be refreshed. Keep the original receipt and check the recorded outcome before retrying.");
    }
  }, [receipt, tenderId, router]);
  const revealBusy = chainStatus?.reveal.state === "pending" || chainStatus?.reveal.state === "running";
  useEffect(() => {
    if (receipt) checkChain();
  }, [midnight, receipt, checkChain]);
  useEffect(() => {
    if (!receipt||chainStatus?.revealed) return;
    const t = setInterval(checkChain, 5000);
    return () => clearInterval(t);
  }, [receipt, checkChain, chainStatus?.revealed]);

  async function handleReveal(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setDone("");

    const payout = (sealedPayout ?? payoutKey).trim().toLowerCase();
    if (!/^[0-9a-f]{56}$/.test(payout)) {
      return setError("Enter your Cardano payment key hash: exactly 56 hex characters.");
    }

    let body: Record<string, unknown>;
    if (mode === "receipt") {
      if (!receipt) return setError("Load your bid receipt first.");
      body = { secret: receipt.secret, amount_lovelace: receipt.amountLovelace, payout_key: payout };
    } else {
      const key = legacyKey.trim().toLowerCase();
      const lovelace = adaToLovelace(legacyAda);
      if (!/^[0-9a-f]{16,64}$/.test(key)) return setError("Enter the vendor key you bid with (hex).");
      if (lovelace === null) return setError("Enter the ADA amount exactly as you typed it when bidding.");
      body = { secret: key, amount_lovelace: lovelace, amount_text: legacyAda.trim(), payout_key: payout };
    }

    setSubmitting(true);
    try {
      await postJson(`${API_URL}/tenders/${tenderId}/bids/reveal`, body);
      if (midnight) {
        await checkChain();
      } else {
        setDone("✔ Bid revealed and verified against your sealed commitment.");
        refreshTender();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reveal the bid.");
    } finally {
      setSubmitting(false);
    }
  }

  const ends = new Date(revealEnd).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });

  return (
    <section className="panel">
      <div className="panel-head">
        <div>
          <span className="pill">Reveal phase</span>
          <h2>Reveal Your Bid</h2>
        </div>
        <span className="pill2">Reveal closes {ends}</span>
      </div>
      <p className="muted sm" style={{ maxWidth: 640, marginTop: 8 }}>
        Bids that are not revealed before the deadline cannot win. The lowest valid revealed bid wins and
        {midnight ? " is paid to the wallet sealed into it." : " is paid to the payment key hash you enter here."}
      </p>

      {statusError&&<p className="callout info" role="status">{statusError}</p>}
      {chainStatus?.revealed || done ? (
        <div className="callout ok" role="status"><b>✔ Your bid is revealed and recorded.</b></div>
      ) : midnight && revealBusy ? (
        <div className="callout info" role="status">
          <b>⏳ Revealing on Midnight…</b> Midnight checks your price against your sealed bid. Processing time varies;
          this page updates by itself.
        </div>
      ) : onlineClosed ? (
        <div className="callout info">
          Online reveals have closed: they stop {cutoffMinutes} minutes before the reveal deadline.
        </div>
      ) : (<>
      {midnight && chainStatus?.reveal.state === "failed" && (
        <div className="callout" role="alert" style={{ background: "rgba(179,38,30,.08)", color: "#7f1d1d" }}>
          <b>The reveal failed on Midnight.</b>
          <pre style={{ whiteSpace: "pre-wrap", margin: "6px 0 0", fontSize: ".76rem" }}>{chainStatus.reveal.error}</pre>
        </div>
      )}
      {!midnight && <div style={{ display: "flex", gap: 16, marginTop: 12 }}>
        <label className="sm"><input type="radio" checked={mode === "receipt"} onChange={() => setMode("receipt")} /> I have a bid receipt</label>
        <label className="sm"><input type="radio" checked={mode === "legacy"} onChange={() => setMode("legacy")} /> I bid with the old form (vendor key)</label>
      </div>}

      <form onSubmit={handleReveal} className="form" style={{ marginTop: 16 }} noValidate>
        {mode === "receipt" ? (
          receipt ? (
            <div style={{ background: "rgba(46,42,92,.04)", padding: "12px 16px", borderRadius: 8, fontSize: ".85rem" }}>
              Receipt loaded: <b>{receipt.amountAda} ADA</b> · key <code>{receipt.bidderKey.slice(0, 12)}…</code>
            </div>
          ) : (
            <label className="field">
              <span>Bid receipt (.json)</span>
              <input type="file" accept="application/json,.json" onChange={onReceiptFile} />
            </label>
          )
        ) : (
          <>
            <label className="field">
              <span>Vendor key you bid with</span>
              <input value={legacyKey} onChange={(e) => setLegacyKey(e.target.value)} spellCheck={false} autoComplete="off" />
            </label>
            <label className="field">
              <span>Bid amount (ADA), exactly as typed when bidding</span>
              <input value={legacyAda} onChange={(e) => setLegacyAda(e.target.value)} inputMode="decimal" />
            </label>
          </>
        )}

        {sealedPayout ? (
          <p className="sm" style={{ margin: 0 }}>
            Paid to <code>{sealedPayout}</code> (sealed into your bid).
          </p>
        ) : (
        <div className="field">
          <div style={{ display: "flex", justifyContent: "space-between", gap: 12 }}>
            <label htmlFor="payout-key">Cardano payment key hash for payout (56 hex)</label>
            {isConnected && walletKey ? (
              <button type="button" className="btn-plain" onClick={() => setPayoutKey(walletKey)}>Use my wallet</button>
            ) : (
              <button type="button" className="btn-plain" onClick={openModal}>Connect wallet</button>
            )}
          </div>
          <input
            id="payout-key"
            value={payoutKey}
            onChange={(e) => setPayoutKey(e.target.value)}
            placeholder="e.g. 1bcc78a54d78f27cfd41ce102d41970f293565a45d50947ab3475dd1"
            spellCheck={false}
            autoComplete="off"
          />
        </div>
        )}

        {error && <p role="alert" className="err">{error}</p>}
        {done && <p role="status" style={{ color: "#166534", fontWeight: 600 }}>{done}</p>}

        <button className="btn" type="submit" disabled={submitting||Boolean(statusError)||revealBusy||onlineClosed||(midnight&&mode==="receipt"&&!!receipt&&!chainStatus)} style={{ justifySelf: "start" }}>
          {submitting ? "Revealing…" : "Reveal Bid"}
        </button>
      </form>
      </>)}
    </section>
  );
}
