"use client";
import { request, refreshTender } from "@/lib/api";
import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { approveMilestone, auditMilestone, listMilestones, releaseMilestone, type Milestone } from "@/lib/api";
import { useTenderActions } from "./useTenderActions";
import { useAuth } from "@/lib/authContext";
import { canManageTender } from "@/lib/permissions";

const HEX64 = /^[0-9a-fA-F]{64}$/;
const ada = (n: number) => (n / 1_000_000).toLocaleString("en-US", { maximumFractionDigits: 2 });
const short = (h: string) => `${h.slice(0, 10)}…${h.slice(-6)}`;

function generateTxHash(): string {
  if (typeof window === "undefined" || !window.crypto) {
    return Array.from({ length: 64 }, () => Math.floor(Math.random() * 16).toString(16)).join("");
  }
  const bytes = new Uint8Array(32);
  window.crypto.getRandomValues(bytes);
  return Array.from(bytes)
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

export default function MilestonesList({
  tenderId,
  initialMilestones,
  tenderStatus,
  budgetLovelace,
  creatorId,
  demoMode = false,
  escrowVersion = 1,
}: {
  tenderId: number;
  initialMilestones: Milestone[];
  tenderStatus: string;
  budgetLovelace: number;
  creatorId?: number | null;
  demoMode?: boolean;
  escrowVersion?: number;
}) {
  const router = useRouter();
  const { user } = useAuth();
  const [milestones, setMilestones] = useState(initialMilestones);
  useEffect(() => setMilestones(initialMilestones), [initialMilestones]);
  const [actionLoading, setActionLoading] = useState<number | null>(null);
  const [releaseTxInputs, setReleaseTxInputs] = useState<Record<number, string>>({});
  const [openReleaseForm, setOpenReleaseForm] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [reviewPosition,setReviewPosition]=useState<number|null>(null);const [reviewReason,setReviewReason]=useState("");
  // "Pay on Cardano": the worker runs release.mjs; when it finishes, reload the milestones.
  const reloadMilestones = useCallback(() => {
    listMilestones(tenderId).then(setMilestones).catch(() => undefined);
    refreshTender();
  }, [tenderId, router]);
  const { actions, start: startAction, statusError } = useTenderActions(tenderId, reloadMilestones);
  const payOnChain = Boolean(actions?.escrow_locked && actions?.release_enabled);
  const release = actions?.release;
  async function payMilestone(position: number) {
    setError("");
    try {
      await startAction(`/milestones/${position}/pay`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start the payment.");
    }
  }

  const releasedLovelace = milestones
    .filter((m) => m.status === "released")
    .reduce((sum, m) => sum + m.amount_lovelace, 0);
  const percentReleased = budgetLovelace > 0 ? Math.round((releasedLovelace / budgetLovelace) * 100) : 0;
  const isAwarded = tenderStatus === "awarded";
  // Only the tender's buyer (or an admin) sees approve / release; everyone else gets a read-only view.
  const canManage = isAwarded && canManageTender(user, creatorId) && (escrowVersion !== 2 || user?.role === "buyer");
  const isCompleted = tenderStatus === "completed";
  const awaitingCompletion = !isCompleted && milestones.length > 0 && milestones.every(m=>m.status === "released");

  async function handleApprove(position: number) {
    setError("");
    setActionLoading(position);
    try {
      const updated = await approveMilestone(tenderId, position);
      setMilestones((prev) => prev.map((m) => (m.position === position ? updated : m)));
      setOpenReleaseForm(position);
      refreshTender();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to approve milestone.");
    } finally {
      setActionLoading(null);
    }
  }

  async function handleRelease(position: number) {
    setError("");
    const tx = (releaseTxInputs[position] || "").trim();
    if (!HEX64.test(tx)) {
      return setError("Please provide a valid 64-character hex Cardano transaction hash.");
    }

    setActionLoading(position);
    try {
      const updated = await releaseMilestone(tenderId, position, tx);
      setMilestones((prev) => prev.map((m) => (m.position === position ? updated : m)));
      setOpenReleaseForm(null);
      refreshTender();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to release milestone.");
    } finally {
      setActionLoading(null);
    }
  }

  function fillDemoTx(position: number) {
    const tx = generateTxHash();
    setReleaseTxInputs((prev) => ({ ...prev, [position]: tx }));
    setError("");
  }

  if (tenderStatus === "cancelled") return <section className="block"><h2>Original milestone plan</h2><p className="callout info">This tender was cancelled before award. The planned milestones are not active payment obligations. Review the outcome and refund evidence in Overview.</p><ul className="list">{milestones.map(m=><li key={m.position}>Milestone {m.position+1} · {ada(m.amount_lovelace)} ADA (planned)</li>)}</ul></section>;

  if (milestones.length === 0) {
    return (
      <section className="block">
        <h2>Milestones & Escrow Releases</h2>
        <p className="muted">No milestones defined for this tender.</p>
      </section>
    );
  }

  return (
    <section className="block">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", flexWrap: "wrap", gap: 8, marginBottom: 16 }}>
        <h2>Milestones & Escrow Releases</h2>
        <span className="muted sm">
          <b>{ada(releasedLovelace)}</b> of {ada(budgetLovelace)} ADA Released ({percentReleased}%)
        </span>
      </div>

      <div style={{ height: 8, background: "rgba(46,42,92,.1)", borderRadius: 99, overflow: "hidden", marginBottom: 24 }}>
        <div
          style={{
            height: "100%",
            width: `${percentReleased}%`,
            background: "linear-gradient(90deg, var(--o1), var(--o2))",
            transition: "width .4s ease",
          }}
        />
      </div>

      {isCompleted && (
        <div style={{ background: "rgba(74,222,128,.15)", color: "#166534", padding: "12px 18px", borderRadius: 10, marginBottom: 20, fontWeight: 600 }}>
          🎉 {actions?.simulated_payment?"All simulated milestones are complete. No funds moved.":"All milestones are marked released. Tender is fully completed."}
        </div>
      )}

      {awaitingCompletion&&<div className="callout info" role="status">All milestones are marked released. Awaiting the recorded final completion state.</div>}
      {isAwarded&&!actions&&<p className="callout info" role="status">{statusError||"Checking payment availability…"}</p>}
      {isAwarded&&actions?.escrow_locked&&!actions.release_enabled&&<p className="callout info">Website payments are not configured. Ask the operator to check settlement configuration.</p>}
      {actions?.payment_held && <p role="alert" className="callout info">New payments suspended: an unresolved formal dispute must be resolved by an authorized administrator. Already dispatched transactions cannot be reversed.</p>}
      {actions?.payment_plan_mismatch && <p role="alert" className="err">Payment blocked: the confirmed winning price does not match the escrow payment plan. Operator reconciliation is required.</p>}
      {error && <p role="alert" className="err" style={{ marginBottom: 16 }}>{error}</p>}

      <div style={{ display: "grid", gap: 14 }}>
        {milestones.map((m, idx) => {
          const prevReleased = idx === 0 || milestones[idx - 1].status === "released";
          const isLoading = actionLoading === m.position;

          return (
            <article
              key={m.position}
              className="card"
              style={{
                padding: "18px 22px",
                border: m.status === "released" ? "1.5px solid rgba(74,222,128,.3)" : m.status === "approved" ? "1.5px solid rgba(255,127,30,.3)" : "1px solid rgba(46,42,92,.08)",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
                <div>
                  <span className="eyebrow" style={{ display: "block", marginBottom: 4 }}>
                    Milestone {m.position + 1}
                  </span>
                  <h3 style={{ margin: 0, fontSize: "1.1rem" }}>{ada(m.amount_lovelace)} ADA</h3>
                </div>

                <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <span className={`pill2 ${m.status}`}>
                    {m.status === "released" ? "✔ Released" : m.status === "approved" ? "⏳ Approved" : "Pending"}
                  </span>

                  {canManage && m.status === "pending" && (
                    <button
                      type="button"
                      className="btn btn-sm"
                      disabled={isLoading || !prevReleased}
                      onClick={() => handleApprove(m.position)}
                      title={!prevReleased ? "Release previous milestone first" : "Verify deliverables and approve milestone"}
                      style={{
                        padding: "6px 14px",
                        fontSize: ".7rem",
                        cursor: prevReleased ? "pointer" : "not-allowed",
                        opacity: prevReleased ? 1 : 0.5,
                      }}
                    >
                      {isLoading ? "Approving…" : "Approve Milestone"}
                    </button>
                  )}

                  {escrowVersion===2&&m.status==="approved"&&!m.auditor_approved_at&&isAwarded&&user?.role==="auditor"&&actions?.can_audit&&<button type="button" className="dash-secondary" onClick={()=>{setReviewPosition(m.position);setReviewReason("");}}>Request changes</button>}
                  {escrowVersion === 2 && m.status === "approved" && !m.auditor_approved_at && (
                    isAwarded && user?.role === "auditor" && actions?.can_audit ? <button type="button" className="btn btn-sm" onClick={async () => { try { await auditMilestone(tenderId, m.position); setMilestones(await listMilestones(tenderId)); refreshTender(); } catch (err) { setError(err instanceof Error ? err.message : "Audit failed"); } }}>Authorize payment</button> : <span className="muted sm">Waiting for auditor</span>
                  )}
                  {canManage && m.status === "approved" && actions?.simulated_payment && !!m.auditor_approved_at && <button className="btn" disabled={actionLoading!==null||Boolean(actions?.payment_held)} onClick={async()=>{setActionLoading(m.position);setError("");try{await request(`/tenders/${tenderId}/milestones/${m.position}/simulate-payment`,{method:"POST"});reloadMilestones()}catch(e){setError(e instanceof Error?e.message:"Simulation failed")}finally{setActionLoading(null)}}}>Simulate payment (no funds)</button>}
                  {canManage && m.status === "approved" && payOnChain && (escrowVersion === 1 || !!m.auditor_approved_at) && (
                    release && (release.state === "queued" || release.state === "running") && release.position === m.position ? (
                      <span className="pill2 approved" role="status">Paying on Cardano…</span>
                    ) : (
                      <button
                        type="button"
                        className="btn btn-sm"
                        disabled={Boolean(actions?.payment_held || actions?.payment_plan_mismatch || (release && (release.state === "queued" || release.state === "running" || release.state === "failed")) || (m.position > 0 && milestones.find(previous => previous.position === m.position - 1)?.status !== "released"))}
                        onClick={() => payMilestone(m.position)}
                        style={{ padding: "6px 14px", fontSize: ".7rem", background: "linear-gradient(135deg, #10b981, #059669)" }}
                      >
                        {release?.state === "failed" && release.position === m.position ? "Needs reconciliation" : "Pay now"}
                      </button>
                    )
                  )}
                  {canManage && m.status === "approved" && !payOnChain && !actions?.simulated_payment && actions?.escrow_locked === false && (
                    <button
                      type="button"
                      className="btn btn-sm"
                      disabled={Boolean(actions?.payment_held)}
                      onClick={() => setOpenReleaseForm(openReleaseForm === m.position ? null : m.position)}
                      style={{
                        padding: "6px 14px",
                        fontSize: ".7rem",
                        cursor: "pointer",
                        background: "linear-gradient(135deg, #10b981, #059669)",
                      }}
                    >
                      {openReleaseForm === m.position ? "Close" : "Release Payment"}
                    </button>
                  )}
                </div>
              {m.review_note&&<div className="callout info"><strong>Latest auditor feedback</strong><p>{m.review_note}</p><small>{m.status==="pending"?"Buyer must review the feedback and approve again.":"Feedback retained for reference."} Do not include private or personal information.</small></div>}
              {reviewPosition===m.position&&<form className="form" onSubmit={async e=>{e.preventDefault();setError("");setActionLoading(m.position);try{await request(`/tenders/${tenderId}/milestones/${m.position}/request-changes`,{method:"POST",body:JSON.stringify({reason:reviewReason})});setReviewPosition(null);reloadMilestones();}catch(e){setError(e instanceof Error?e.message:"Unable to request changes");}finally{setActionLoading(null);}}}><label className="field">Public review note (no private information)<textarea required minLength={5} maxLength={1000} value={reviewReason} onChange={e=>setReviewReason(e.target.value)}/></label><button className="btn" disabled={actionLoading!==null}>Return to buyer for review</button><button type="button" className="dash-secondary" onClick={()=>setReviewPosition(null)}>Cancel</button></form>}

              </div>

              {m.release_tx && (
                <div style={{ marginTop: 12, paddingTop: 10, borderTop: "1px solid rgba(46,42,92,.06)", fontSize: ".82rem" }}>
                  <span className="muted">Cardano Escrow Payout Tx: </span>
                  <a
                    className="link sm"
                    href={`https://preprod.cardanoscan.io/transaction/${m.release_tx}`}
                    target="_blank"
                    rel="noreferrer"
                  >
                    {short(m.release_tx)} ↗
                  </a>
                </div>
              )}

              {canManage && m.status === "approved" && payOnChain && release?.state === "failed" && release.position === m.position && (
                <div className="callout" role="alert" style={{ background: "rgba(179,38,30,.08)", color: "#7f1d1d" }}>
                  <b>The payment failed.</b>
                  <pre style={{ whiteSpace: "pre-wrap", margin: "6px 0 0", fontSize: ".76rem" }}>{release.error}</pre>
                </div>
              )}
              {canManage && m.status === "approved" && !payOnChain && !actions?.simulated_payment && !actions?.payment_held && actions?.escrow_locked === false && openReleaseForm === m.position && (
                <div style={{ marginTop: 16, paddingTop: 14, borderTop: "1px dashed rgba(46,42,92,.15)" }}>
                  <div className="field" style={{ fontSize: ".82rem" }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <label htmlFor={`release-tx-${m.position}`}><b>Cardano Payout Transaction Hash (64-hex)</b></label>
                      {demoMode && <button
                        type="button"
                        onClick={() => fillDemoTx(m.position)}
                        className="link sm"
                        style={{ background: "none", border: 0, cursor: "pointer", color: "var(--o2)" }}
                      >
                        🎲 Demo tx hash
                      </button>}
                    </div>
                    <input
                      id={`release-tx-${m.position}`}
                      value={releaseTxInputs[m.position] || ""}
                      onChange={(e) => setReleaseTxInputs({ ...releaseTxInputs, [m.position]: e.target.value })}
                      placeholder="e.g. 9b72...4a10"
                      spellCheck={false}
                    />
                  </div>
                  <button
                    type="button"
                    className="btn btn-sm"
                    disabled={isLoading}
                    onClick={() => handleRelease(m.position)}
                    style={{
                      marginTop: 10,
                      cursor: "pointer",
                      background: "linear-gradient(135deg, #10b981, #059669)",
                    }}
                  >
                    {isLoading ? "Releasing…" : `Confirm Release of ${ada(m.amount_lovelace)} ADA`}
                  </button>
                </div>
              )}
            </article>
          );
        })}
      </div>
    </section>
  );
}
