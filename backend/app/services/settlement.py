"""Deterministic escrow v2 settlement in integer lovelace."""
MIN_PAYOUT = 1_000_000

def minimum_bid(plan: list[int]) -> int:
    if not plan or any(m < MIN_PAYOUT for m in plan):
        raise ValueError("Every milestone must be at least 1 ADA")
    budget = sum(plan)
    return max((MIN_PAYOUT * budget + m - 1) // m for m in plan)

def settlement_plan(plan: list[int], bid: int) -> list[int]:
    budget = sum(plan)
    if not minimum_bid(plan) <= bid <= budget:
        raise ValueError("Winning bid is outside the feasible settlement range")
    result = [m * bid // budget for m in plan[:-1]]
    return [*result, bid - sum(result)]

def payment_mismatch(tender) -> bool:
    if getattr(tender, "escrow_version", 1) == 1:
        return tender.winning_bid != tender.budget_lovelace
    return tender.winning_bid != sum(m.amount_lovelace for m in tender.milestones)
