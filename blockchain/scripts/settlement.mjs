// Integer-only settlement; no float rounding of money.
export const MIN_PAYOUT = 1_000_000n;
export const RESERVE = 2_000_000n;
export function minimumBid(plan) {
  if (!plan.length || plan.some(m => m < MIN_PAYOUT)) throw new Error("Every milestone must be at least 1 ADA");
  const budget = plan.reduce((a,b) => a+b, 0n);
  return plan.reduce((min,m) => { const n = (MIN_PAYOUT * budget + m - 1n) / m; return n > min ? n : min; }, 0n);
}
export function settlementPlan(plan, bid) {
  const budget = plan.reduce((a,b) => a+b, 0n);
  if (bid < minimumBid(plan) || bid > budget) throw new Error("Winning bid is outside the feasible settlement range");
  let remaining = bid;
  return plan.map((m,i) => { const amount = i === plan.length-1 ? remaining : m*bid/budget; remaining -= amount; return amount; });
}
