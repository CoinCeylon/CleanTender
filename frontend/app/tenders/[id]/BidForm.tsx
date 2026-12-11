"use client";
import { refreshTender } from "@/lib/api";
import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { participationFor } from "@/lib/participation";
import { API_URL, request } from "@/lib/api";
import { useAuth } from "@/lib/authContext";
import { useWallet } from "@/lib/walletContext";
import {
  adaToLovelace,
  downloadReceipt,
  loadReceipt,
  importReceipt,
  midnightBidderKey,
  midnightCommitment,
  paymentKeyHash,
  postJson,
  type MidnightStatus,
  randomSecret,
  saveReceipt,
  type BidReceipt,
} from "./bidReceipt";

/**
 * Sealed bid. Database mode: sealed and later checked by the backend.
 * Midnight mode (midnight=true, contract v2): sealed here with the payout wallet inside the seal,
 * then recorded on Midnight by the platform; the price and secret never leave this browser.
 */
export default function BidForm({
  tenderId,
  midnight = false,
  simulated = false,
  biddingEnd,
  cutoffMinutes = 10,
  minimumBid = 1,
  budget = Number.MAX_SAFE_INTEGER,
  requiresQualification = false,
}: {
  tenderId: number;
  midnight?: boolean;
  simulated?: boolean;
  biddingEnd?: string;
  cutoffMinutes?: number;
  minimumBid?: number;
  budget?: number;
  requiresQualification?: boolean;
}) {
  const router = useRouter();
  const { user } = useAuth();
  const { address, isConnected, openModal, walletKey: connectedWalletKey } = useWallet();
  const walletKey = connectedWalletKey === "demo" ? null : paymentKeyHash(address);
  const [payoutKey, setPayoutKey] = useState("");
  const [chainStatus, setChainStatus] = useState<MidnightStatus | null>(null);
  const closesAt = biddingEnd ? new Date(biddingEnd).getTime() - cutoffMinutes * 60_000 : null;
  const onlineClosed = midnight && closesAt !== null && Date.now() >= closesAt;
  const [bidAda, setBidAda] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [statusError,setStatusError]=useState("");
  const [receipt, setReceipt] = useState<BidReceipt | null>(null);
  const [stored, setStored] = useState(true);
  const [linked,setLinked]=useState<boolean|null>(null);
  const [lookupError,setLookupError]=useState("");
  const [lookupRev,setLookupRev]=useState(0);
  const [eligible,setEligible]=useState<boolean|null>(null);
  useEffect(()=>{if(!requiresQualification)return;let live=true;const load=()=>request<{items:{status:string}[]}>(`/tenders/${tenderId}/qualifications`).then(r=>{if(live)setEligible(r.items.some(q=>q.status==="approved"))}).catch(()=>{if(live)setEligible(null)});void load();const timer=setInterval(load,5000);return()=>{live=false;clearInterval(timer)}},[requiresQualification,tenderId,user?.id]);
  useEffect(()=>{let live=true;if(user?.role!=="vendor")return;setLinked(null);setLookupError("");participationFor(tenderId).then(r=>{if(live)setLinked(r.bid_states.length>0)}).catch(e=>{if(live)setLookupError(e.message)});return()=>{live=false}},[tenderId,user?.id,lookupRev]);

  // A vendor who already bid from this browser sees their receipt instead of a second form.
  useEffect(() => {
    setReceipt(loadReceipt(tenderId));
  }, [tenderId]);

  // Midnight mode: follow the bid until it is recorded on the ledger.
  const checkChain = useCallback(async (key: string) => {
    try {
      const res = await fetch(`${API_URL}/tenders/${tenderId}/bids/${key}/status`, { cache: "no-store", signal:AbortSignal.timeout(10000) });
      if (!res.ok) throw new Error("Bid status unavailable");
      setChainStatus((await res.json()) as MidnightStatus);setStatusError("");
    } catch {
      setStatusError("Bid status could not be refreshed. Keep your original receipt; the transaction outcome may be unknown.");
    }
  }, [tenderId]);
  const chainBusy = chainStatus?.bid.state === "pending" || chainStatus?.bid.state === "running";
  useEffect(() => {
    if (receipt) checkChain(receipt.bidderKey);
  }, [midnight, receipt, checkChain]);
  useEffect(() => {
    if (!receipt) return;
    const t = setInterval(() => checkChain(receipt.bidderKey), 5000);
    return () => clearInterval(t);
  }, [receipt, checkChain]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if(requiresQualification&&eligible!==true)return setError("Wait for the assigned auditor to approve your supplier declaration.");
    if(linked!==false)return setError("Check your existing participation before creating a new sealed bid.");

    const amountAda = bidAda.trim();
    const lovelace = adaToLovelace(amountAda);
    if (lovelace === null) return setError("Please enter a valid bid amount greater than 0 ADA.");
    if (lovelace < minimumBid || lovelace > budget) return setError(`Enter a bid between ${minimumBid / 1e6} and ${budget / 1e6} ADA.`);
    if (!window.crypto?.subtle) return setError("This browser cannot seal bids (Web Crypto is unavailable). Use HTTPS or localhost.");
    const payout = payoutKey.trim().toLowerCase();
    if (!/^[0-9a-f]{56}$/.test(payout)) {
      return setError("Enter the Cardano payment key hash you want to be paid to (56 hex), or use your wallet.");
    }

    setSubmitting(true);
    try {
      const secret = randomSecret();
      const bidderKey = await midnightBidderKey(secret);
      const commitment = await midnightCommitment(tenderId, secret, lovelace, payout);

      const r: BidReceipt = {
        version: 3,
        payoutKey: payout,
        tenderId,
        secret,
        bidderKey,
        commitment,
        amountLovelace: lovelace,
        amountAda,
        placedAt: new Date().toISOString(),
      };
      // Save before submitting: a lost response must not destroy the only reveal secret.
      setStored(saveReceipt(r));
      setReceipt(r);
      await postJson(`${API_URL}/tenders/${tenderId}/bids`, { bidder_key: bidderKey, commitment });
      await checkChain(r.bidderKey);
      setBidAda("");
      refreshTender();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit sealed bid.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="panel">
      <p className="muted sm">Valid bid: {minimumBid / 1e6}–{budget / 1e6} ADA. Save your receipt; you must reveal it after bidding closes.</p>
      <div className="panel-head">
        <div>
          <span className="pill">Sealed bid</span>
          <h2>Submit Sealed Bid</h2>
        </div>
        <span className="pill2 approved">Status: Bidding Open</span>
      </div>

      <p className="muted sm" style={{ maxWidth: 640, marginTop: 8 }}>
        Your price is sealed in this browser with a random secret. Only an anonymous key and a commitment
        are sent. After bidding closes you reveal the price with the same secret, and it is checked against
        the commitment. Your account association is restricted and used to identify the verified winning supplier after award. The database operator can access this mapping.
      </p>

      {user && user.role === "vendor" && (
        <div style={{ background: "rgba(16,185,129,.1)", color: "#065f46", padding: "8px 12px", borderRadius: 8, marginTop: 12, fontSize: ".8rem", fontWeight: 600 }}>
          🏢 Bidding on behalf of: <b>{user.organization || user.full_name}</b> (Vendor account)
        </div>
      )}


      {!user || user.role !== "vendor" ? (
        <div className="callout info">
          {user ? (
            <>You are signed in as a <b>{user.role}</b>. Only vendors can bid.</>
          ) : (
            <>
              <a className="link" href="/login">Sign in</a> or <a className="link" href="/register">register</a> as a
              vendor to place a bid. Your price is sealed and your identity is hidden from other participants before award. The platform records a restricted account association to identify the verified winner.
            </>
          )}
        </div>
      ) : receipt ? (
        <div className={`callout ${!statusError&&!error&&chainStatus?.exists&&(!midnight||chainStatus.bid.state==="done"||chainStatus.bid.state==="none")?"ok":"info"}`} style={{ padding: "16px 18px" }}>
          <p style={{ fontWeight: 700, color: "#166534", margin: 0 }}>
            {statusError ? "Bid status temporarily unavailable." : error || chainStatus?.exists === false ? "Submission not confirmed. Retry using the same receipt." : midnight && receipt.version === 3
              ? chainStatus?.bid.state === "done"
                ? "✔ Your sealed bid is recorded on Midnight."
                : chainStatus?.exists && chainStatus.bid.state === "none" ? "Sealed commitment indexed; no website submission job recorded."
                : chainStatus?.bid.state === "failed"
                  ? "✖ Your bid could not be recorded on Midnight."
                  : chainBusy?"Your sealed bid is queued or processing on Midnight…":"Checking whether the sealed bid is recorded…"
              : chainStatus?.exists ? "✔ Your sealed bid is recorded." : "Checking bid submission…"}
          </p>
          {statusError&&<p role="status">{statusError}</p>}
          {midnight && chainStatus?.bid.state === "failed" && (
            <pre className="sm" style={{ whiteSpace: "pre-wrap", color: "#7f1d1d", margin: "8px 0" }}>{chainStatus.bid.error}</pre>
          )}
          <p className="sm" style={{ margin: "8px 0" }}>
            Sealed price: <b>{receipt.amountAda} ADA</b> · Anonymous key <code>{receipt.bidderKey.slice(0, 12)}…</code>
            {receipt.payoutKey && <> · Paid to <code>{receipt.payoutKey.slice(0, 10)}…</code></>}
          </p>
          <p className="sm" style={{ margin: "8px 0" }}>
            <b>Download your bid receipt now.</b> It holds the secret you need to reveal this bid. Without it
            the bid cannot be revealed and cannot win.
            {!stored && " This browser could not save it, so the download is your only copy."}
          </p>
          { (error || chainStatus?.exists === false || chainStatus?.bid.state === "failed") && (
            <button className="btn" type="button" disabled={submitting||!chainStatus||Boolean(statusError)||chainBusy||onlineClosed} onClick={async () => {
              setSubmitting(true); setError("");
              try {
                await postJson(`${API_URL}/tenders/${tenderId}/bids`, { bidder_key: receipt.bidderKey, commitment: receipt.commitment });
                await checkChain(receipt.bidderKey);
                refreshTender();
              } catch (err) { setError(err instanceof Error ? err.message : "Submission failed"); }
              finally { setSubmitting(false); }
            }}>Retry same sealed bid</button>
          )}
          {receipt && error && <p className="err" role="alert">{error}</p>}
          <button className="btn" type="button" onClick={() => downloadReceipt(receipt)} >
            ⬇ Download bid receipt
          </button>
        </div>
      ) : linked===true ? (
        <div className="callout info"><b>A bid already belongs to this account.</b><p>Restore the original receipt instead of creating a second bid on this device.</p><label className="field">Restore receipt (.json)<input type="file" accept=".json,application/json" onChange={async e=>{const file=e.currentTarget.files?.[0];if(!file)return;try{if(file.size>64000)throw new Error("Receipt is too large.");const raw=await file.text();if(JSON.parse(raw)?.tenderId!==tenderId)throw new Error("Choose the receipt for this tender.");setReceipt(await importReceipt(raw));setError("")}catch(err){setError(err instanceof Error?err.message:"Invalid receipt")}}}/></label>{error&&<p role="alert" className="err">{error}</p>}<Link className="dash-secondary" href="/dashboard/vendor#participation">My tenders →</Link></div>
      ) : linked===null ? (<div className="callout info" role="status">{lookupError||"Checking whether this account already has a bid…"}{lookupError&&<button type="button" className="dash-secondary" onClick={()=>setLookupRev(x=>x+1)}>Retry check</button>}</div>
      ) : requiresQualification&&eligible!==true ? (
        <div className="callout info">Submit your supplier declaration above and wait for approval before creating a new bid. <a href="#qualifications">Review eligibility</a></div>
      ) : onlineClosed ? (
        <div className="callout info">
          Online bidding has closed: it stops {cutoffMinutes} minutes before the deadline so every bid can be
          recorded on Midnight in time.
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="form" style={{ marginTop: 20 }} noValidate>
          <label className="field">
            <span>Bid Amount (ADA)</span>
            <input
              type="number"
              step="any"
              value={bidAda}
              onChange={(e) => setBidAda(e.target.value)}
              placeholder="e.g. 50000"
              inputMode="decimal"
            />
          </label>

          {
            <div className="field">
              <div style={{ display: "flex", justifyContent: "space-between", gap: 12 }}>
                <label htmlFor="bid-payout-key">{simulated?"Simulated payout key (56 hex)":"Cardano payment key hash to be paid to (56 hex)"}</label>
                {simulated&&<button className="dash-secondary" type="button" onClick={()=>setPayoutKey(randomSecret().slice(0,56))}>Generate test key</button>}
                {isConnected && walletKey ? (
                  <button type="button" className="btn-plain" onClick={() => setPayoutKey(walletKey)}>Use my wallet</button>
                ) : (
                  <button type="button" className="btn-plain" onClick={openModal}>Connect wallet</button>
                )}
              </div>
              <input
                id="bid-payout-key"
                value={payoutKey}
                onChange={(e) => setPayoutKey(e.target.value)}
                spellCheck={false}
                autoComplete="off"
                placeholder="Sealed into your bid: it cannot be changed later"
              />
            </div>
          }

          {error && <p role="alert" className="err">{error}</p>}
          {midnight && closesAt && (
            <p className="muted sm" style={{ margin: 0 }}>
              Online bidding closes {new Date(closesAt).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })}.
            </p>
          )}

          <button className="btn" type="submit" disabled={submitting} style={{ justifySelf: "start" }}>
            {submitting ? "Sealing & Submitting…" : "Seal & Submit Bid"}
          </button>
        </form>
      )}
    </section>
  );
}
