import type {Tender, Bid} from "./api";

export type Phase = "draft" | "open" | "reveal" | "waiting" | "awarded" | "completed" | "cancelled";

/** Display deadlines without inventing a blockchain outcome. Only a recorded award can celebrate. */
export function phaseOf(tender: Pick<Tender, "status" | "bidding_end" | "reveal_end">, now: number): Phase {
  if (tender.status === "open" || tender.status === "reveal") {
    if (now >= Date.parse(tender.reveal_end)) return "waiting";
    if (now >= Date.parse(tender.bidding_end)) return "reveal";
  }
  return tender.status;
}

/** Presentation defence in depth, not a replacement for the API privacy policy. */
export function visibleBidAmount(bid: Bid, tender: Pick<Tender, "status" | "bidding_end" | "reveal_end">, now: number): number | null {
  if (tender.status === "draft") return null;
  const start = Date.parse(tender.bidding_end);
  const revealed = Date.parse(bid.revealed_at ?? "");
  if (!Number.isFinite(start) || !Number.isFinite(revealed) || now < start || revealed < start || revealed > now) return null;
  // revealed_at is an index observation time, not necessarily the on-chain execution time.
  // An observation after reveal_end can represent an earlier valid on-chain reveal.
  return typeof bid.revealed_amount === "number" && bid.revealed_amount > 0 ? bid.revealed_amount : null;
}
