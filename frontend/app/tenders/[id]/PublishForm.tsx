"use client";
import { refreshTender } from "@/lib/api";
import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { API_URL, authHeaders } from "@/lib/api";
import { useAuth } from "@/lib/authContext";
import { canManageTender } from "@/lib/permissions";
import { postJson } from "./bidReceipt";

const HEX64 = /^[0-9a-f]{64}$/i;

type OpenState = { state: "idle" | "queued" | "running" | "failed" | "done"; error: string | null; preflight_blocked?: boolean };

/**
 * Opens bidding.
 * - autoOpen (OPEN_TENDER_COMMAND set on the backend): one click. The worker deploys the Midnight
 *   contract, locks the escrow on Cardano and publishes; this panel shows the progress.
 * - Otherwise, or as a fallback: paste the Midnight contract address and escrow transaction.
 *   In demo mode both are optional and the backend fills in placeholders.
 */
export default function PublishForm({
  tenderId,
  creatorId,
  requireChainIds = false,
  autoOpen = false,
}: {
  tenderId: number;
  creatorId?: number | null;
  requireChainIds?: boolean;
  autoOpen?: boolean;
}) {
  const router = useRouter();
  const { user } = useAuth();
  const [contract, setContract] = useState("");
  const [escrowTx, setEscrowTx] = useState("");
  const [showIds, setShowIds] = useState(requireChainIds && !autoOpen);
  const isAdmin = user?.role === "admin";
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [statusKnown,setStatusKnown]=useState(false);
  const [statusError,setStatusError]=useState("");
  const [open, setOpen] = useState<OpenState>({ state: "idle", error: null });

  const refreshState = useCallback(async () => {
    try {
      const res = await fetch(`${API_URL}/tenders/${tenderId}/auto-open`, { cache: "no-store", headers:authHeaders(), signal:AbortSignal.timeout(10000) });
      if (!res.ok) throw new Error("Opening status unavailable");
      const s = (await res.json()) as OpenState;
      setOpen(s);setStatusKnown(true);setStatusError("");
      if (s.state === "done") refreshTender();
    } catch {
      setStatusKnown(false);setStatusError("Opening status is unavailable. Check the API connection; do not resubmit until the status is known.");
    }
  }, [tenderId, router]);

  // Pick up a run already in progress (e.g. after a reload), then follow it while it runs.
  useEffect(() => {
    if (autoOpen) refreshState();
  }, [autoOpen, refreshState]);
  const busy = open.state === "queued" || open.state === "running";
  useEffect(() => {
    if (!autoOpen) return;
    const t = setInterval(refreshState, 5000);
    return () => clearInterval(t);
  }, [autoOpen, refreshState]);

  async function startAutoOpen() {
    if (!statusKnown||busy||open.state==="done")return;
    if (open.state === "failed" && !window.confirm("Confirm the operator has checked the service logs and reconciled any previous escrow submission before requesting opening again.")) return;
    setError("");
    setSaving(true);
    try {
      setOpen(await postJson<OpenState>(`${API_URL}/tenders/${tenderId}/auto-open`, {}));
    } catch (err) {
      setStatusKnown(false);
      setError(err instanceof Error ? err.message : "Could not start.");
    } finally { setSaving(false); }
  }

  async function handlePublish(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    const c = contract.trim().toLowerCase();
    const tx = escrowTx.trim().toLowerCase();
    if (requireChainIds && (!c || !tx)) return setError("Paste both the Midnight contract address and the escrow transaction.");
    if (c && !HEX64.test(c)) return setError("The Midnight contract address must be 64 hex characters.");
    if (tx && !HEX64.test(tx)) return setError("The escrow transaction hash must be 64 hex characters.");

    setSaving(true);
    try {
      await postJson(`${API_URL}/tenders/${tenderId}/publish`, { midnight_contract: c || null, escrow_tx: tx || null });
      refreshTender();setSaving(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not publish the tender.");
      setSaving(false);
    }
  }

  if (!canManageTender(user, creatorId)) {
    return (
      <section className="panel">
        <span className="pill2">Status: Draft</span>
        <p className="muted sm" style={{ marginTop: 10 }}>This tender has not been published yet. Only its buyer can open bidding.</p>
      </section>
    );
  }

  const manualForm = (
    <form onSubmit={handlePublish} className="form" style={{ marginTop: 18 }} noValidate>
      {isAdmin && !requireChainIds && !autoOpen && (
        <button type="button" className="btn-plain" style={{ justifySelf: "start" }} onClick={() => setShowIds((v) => !v)}>
          {showIds ? "− Hide chain ids" : "+ I have deployed contracts"}
        </button>
      )}
      {isAdmin && showIds && (
        <>
          <label className="field">
            <span>Midnight contract address</span>
            <input value={contract} onChange={(e) => setContract(e.target.value)} spellCheck={false} autoComplete="off" placeholder="64 hex characters" />
          </label>
          <label className="field">
            <span>Cardano escrow transaction hash</span>
            <input value={escrowTx} onChange={(e) => setEscrowTx(e.target.value)} spellCheck={false} autoComplete="off" placeholder="64 hex characters" />
          </label>
        </>
      )}
      {((isAdmin && showIds) || (!autoOpen && !requireChainIds)) && (
        <button className={autoOpen ? "btn btn-sm" : "btn"} type="submit" disabled={saving} style={{ justifySelf: "start" }}>
          {saving ? "Opening…" : autoOpen ? "Open bidding with these ids" : "Open bidding"}
        </button>
      )}
    </form>
  );

  return (
    <section className="panel">
      <div className="panel-head">
        <div>
          <span className="pill">{requireChainIds || autoOpen ? "Midnight + Cardano" : "Demo mode"}</span>
          <h2>Open bidding</h2>
        </div>
        <span className="pill2">Status: Draft</span>
      </div>

      {autoOpen ? (
        <>
          <p className="muted sm" style={{ maxWidth: 660, marginTop: 10 }}>
            One click deploys this tender&apos;s sealed-bid contract{requireChainIds ? " on Midnight" : ""}, locks the budget in
            the Cardano escrow with its milestones, and opens bidding. It takes a few minutes; you can leave this page.
          </p>

          {!statusKnown&&<p className="callout info" role="status">{statusError||"Checking opening status…"}</p>}
          {busy ? (
            <div className="operation-banner" role="status"><div className="operation-spinner" aria-hidden="true"/><div>
              <b>{open.state === "queued" ? "Starting…" : "Working on it…"}</b>
              <ol style={{ margin: 0, paddingLeft: 18 }}>
                {requireChainIds && <li>Deploy the sealed-bid contract on Midnight</li>}
                <li>Lock the budget in the Cardano escrow</li>
                <li>Open bidding</li>
              </ol>
              <span className="sm">This page updates by itself. Do not submit again while an operation is running.</span>
            </div></div>
          ) : (
            <>
              {open.state === "failed" && (
                <div className="callout" role="alert" style={{ background: "rgba(179,38,30,.08)", color: "#7f1d1d" }}>
                  <b>{open.preflight_blocked?"Opening blocked by preflight.":"Opening failed."}</b>
                  <pre style={{ whiteSpace: "pre-wrap", margin: "6px 0 0", fontSize: ".76rem" }}>{open.error}</pre>
                  <p className="sm">If deadlines have expired, contact the operator to reconcile and reset this draft before editing. Existing deployments must keep their original terms.</p>
                </div>
              )}
              <button className="btn" type="button" onClick={startAutoOpen} disabled={saving||!statusKnown||open.state==="done"} style={{ marginTop: 16 }}>
                {saving?"Requesting…":!statusKnown?"Waiting for status":open.state==="done"?"Opening recorded":open.state === "failed" ? "Request opening after operator checks" : "Open bidding automatically"}
              </button>
              {isAdmin && <div style={{ marginTop: 14 }}>
                <button type="button" className="btn-plain" onClick={() => setShowIds((v) => !v)}>
                  {showIds ? "− Hide manual entry" : "Or enter the ids by hand"}
                </button>
              </div>}
            </>
          )}
          {error && <p role="alert" className="err" style={{ marginTop: 12 }}>{error}</p>}
          {isAdmin && statusKnown && !busy && showIds && manualForm}
        </>
      ) : (
        <>
          {requireChainIds ? (
            <ol className="muted sm" style={{ maxWidth: 660, margin: "12px 0 0", paddingLeft: 18, display: "grid", gap: 4 }}>
              <li>Run <code>node open-tender.mjs {tenderId}</code> in blockchain/scripts, or:</li>
              <li>Deploy the contract with <code>npx tsx scripts/deploy-tender.ts {tenderId}</code> and lock the escrow with <code>node lock.mjs {tenderId}</code>.</li>
              <li>Ask an administrator to verify and recover any manually submitted transaction.</li>
            </ol>
          ) : (
            <p className="muted sm" style={{ maxWidth: 660, marginTop: 10 }}>
              Opens bidding straight away. Without real ids the backend uses placeholders, which is fine for a
              demo but cannot be settled on Cardano.
            </p>
          )}
          {error && <p role="alert" className="err" style={{ marginTop: 12 }}>{error}</p>}
          {manualForm}
        </>
      )}
    </section>
  );
}
