"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { API_URL, authHeaders } from "@/lib/api";
import { postJson } from "./bidReceipt";

export type ActionState = { state: "idle" | "queued" | "running" | "failed"; error: string | null; position: number | null };
export type TenderActions = {
  escrow_locked: boolean;
  can_audit?: boolean;
  no_winner: boolean;
  finality_pending?: boolean;
  refund_request_blocked?: boolean;
  payment_held?: boolean;
  revealed_bids: number;
  refund_enabled: boolean;
  release_enabled: boolean;
  simulated_payment?: boolean;
  payment_plan_mismatch?: boolean;
  refund: ActionState;
  release: ActionState;
};

const busy = (a?: ActionState) => a?.state === "queued" || a?.state === "running";

/**
 * Status of the tender's Cardano buttons (Cancel & refund, Pay on Cardano). Polls every 5 s while
 * something runs, and calls onSettled once it finishes so the page can reload its data.
 */
export function useTenderActions(tenderId: number, onSettled?: () => void) {
  const [actions, setActions] = useState<TenderActions | null>(null);
  const [statusError,setStatusError] = useState("");
  const wasBusy = useRef(false);

  const refresh = useCallback(async () => {
    try {
      const res = await fetch(`${API_URL}/tenders/${tenderId}/actions`, { cache: "no-store", headers:authHeaders(), signal:AbortSignal.timeout(10000) });
      if (!res.ok) throw new Error("Action status unavailable");
      const a = (await res.json()) as TenderActions;
      setActions(a);
      setStatusError("");
      const nowBusy = busy(a.refund) || busy(a.release);
      if (wasBusy.current && !nowBusy) onSettled?.();
      wasBusy.current = nowBusy;
    } catch {
      setStatusError("Action status could not be refreshed. Controls are paused until the next successful check.");
      setActions(null);
    }
  }, [tenderId, onSettled]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const anyBusy = busy(actions?.refund) || busy(actions?.release);
  useEffect(() => {
    const t = setInterval(refresh, 5000);
    return () => clearInterval(t);
  }, [refresh]);

  const start = useCallback(
    async (path: string) => {
      await postJson(`${API_URL}/tenders/${tenderId}${path}`, {});
      wasBusy.current = true;
      await refresh();
    },
    [tenderId, refresh],
  );

  return { actions, refresh, start, busy: anyBusy, statusError };
}
