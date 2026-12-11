"use client";
import { refreshTender } from "@/lib/api";
import { useCallback, useState } from "react";
import { useRouter } from "next/navigation";
import { API_URL } from "@/lib/api";
import { useAuth } from "@/lib/authContext";
import { canManageTender } from "@/lib/permissions";
import { postJson } from "./bidReceipt";
import { useTenderActions } from "./useTenderActions";

/**
 * Buyer controls for stopping a tender.
 *  - During bidding: "Cancel tender" (with a refund when ADA is locked on Cardano).
 *  - After a reveal with no valid bids: explains it and offers "Cancel & refund".
 * Everyone else sees the no-winner explanation only.
 */
export default function CancelPanel({
  tenderId,
  status,
  creatorId,
}: {
  tenderId: number;
  status: string;
  creatorId?: number | null;
}) {
  const router = useRouter();
  const { user } = useAuth();
  const onSettled = useCallback(() => refreshTender(), [router]);
  const { actions, start, busy, statusError } = useTenderActions(tenderId, onSettled);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState("");
  const [working, setWorking] = useState(false);

  if (!actions) return <p className="callout info" role="status">{statusError||"Checking cancellation and refund availability…"}</p>;
  const owner = canManageTender(user, creatorId);
  const noWinner = actions.no_winner;
  if (status === "open" && !owner) return null;
  if (status === "reveal" && !noWinner) return <p className="callout info">Cancellation is unavailable while reveal is active or a revealed bid is recorded. Wait for the verified competition outcome.</p>;
  if (status !== "open" && status !== "reveal") return null;

  const needsRefund = actions.escrow_locked;
  const refund = actions.refund;

  async function confirm() {
    setError("");
    setWorking(true);
    try {
      if (needsRefund) {
        await start("/refund");
      } else {
        await postJson(`${API_URL}/tenders/${tenderId}/cancel`, {});
        refreshTender();
      }
      setConfirming(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not cancel the tender.");
    } finally {
      setWorking(false);
    }
  }

  return (
    <section className="panel" style={noWinner ? undefined : { borderColor: "rgba(46,42,92,.12)" }}>
      <div className="panel-head">
        <div>
          <span className="pill">{noWinner ? "No valid bids" : "Buyer controls"}</span>
          <h2>{noWinner ? "No indexed reveals after the deadline" : "Cancel this tender"}</h2>
        </div>
      </div>

      <p className="muted sm" style={{ maxWidth: 660, marginTop: 10 }}>
        {noWinner
          ? "The local index contains no reveals. Final ledger verification is required before any eligible refund can proceed."
          : "Stops bidding for everyone. " +
            (needsRefund ? "An eligible refund must complete before the budget is returned to the buyer’s wallet." : "Nothing is locked on Cardano for this tender.")}
      </p>

      {owner && (
        <>
          {busy && refund.state !== "idle" ? (
            <div className="callout info" role="status">
              <b>Returning the budget on Cardano…</b> This page updates by itself.
            </div>
          ) : (
            <>
              {refund.state === "failed" && (
                <div className="callout" role="alert" style={{ background: "rgba(179,38,30,.08)", color: "#7f1d1d" }}>
                  <b>The refund failed.</b>
                  <pre style={{ whiteSpace: "pre-wrap", margin: "6px 0 0", fontSize: ".76rem" }}>{refund.error}</pre>
                </div>
              )}
              {refund.state === "failed" ? (
                <p className="callout info">Ask the platform operator to reconcile the recorded transaction before retrying. No new refund will be submitted from this screen.</p>
              ) : actions.finality_pending || actions.refund_request_blocked ? (
                <p className="callout info">Refund unavailable while finality checks, pending submissions or winner processing are unresolved.</p>
              ) : needsRefund && !actions.refund_enabled ? (
                <div className="callout info">Website refunds are not configured. Contact the operator to reconcile the escrow and configure the refund service; do not submit a manual transaction blindly.</div>
              ) : confirming ? (
                <div style={{ display: "flex", gap: 12, alignItems: "center", marginTop: 16, flexWrap: "wrap" }}>
                  <b className="sm">Cancel tender{needsRefund ? " and refund the budget" : ""}? This cannot be undone.</b>
                  <button className="btn btn-sm" type="button" disabled={working} onClick={confirm}>
                    {working ? "Working…" : "Yes, cancel"}
                  </button>
                  <button className="btn-plain" type="button" onClick={() => setConfirming(false)}>Keep it</button>
                </div>
              ) : (
                <button className="btn btn-sm" type="button" style={{ marginTop: 16 }} onClick={() => setConfirming(true)}>
                  {needsRefund ? "Cancel & refund" : "Cancel tender"}
                </button>
              )}
            </>
          )}
          {error && <p role="alert" className="err" style={{ marginTop: 12 }}>{error}</p>}
        </>
      )}
    </section>
  );
}
