"""Database-only provider for an explicitly bound test profile. Never invokes a blockchain.

Simulated events have no transaction hash; real chain synchronization remains disabled.
"""
from datetime import UTC, datetime
from sqlalchemy import select
from app.core.config import settings
from app.core.errors import AppError
from app.models.tender import Tender
from app.models.bid_index import BidIndex
from app.models.chain_event import ChainEvent
from app.schemas.common import to_utc
from app.services import tender_lifecycle as lifecycle, chain_actions, settlement, auditor_assignment
from app.services.contracts import resolve_winner
from app.services.chain_events import record_event


def require_test():
    if settings.profile != 'test' or not settings.placeholders_allowed or settings.midnight_mode:
        raise AppError(409,'test_only','Simulation is only available in the isolated test profile.')


def prepare(db,tender):
    require_test()
    try: settlement.minimum_bid([m.amount_lovelace for m in tender.milestones])
    except ValueError as e: raise AppError(422,'invalid_plan',str(e)) from e
    tender.escrow_version=2
    auditor_assignment.assign(db,tender)


def is_simulated(db,tender):
    if not tender.escrow_tx or not tender.midnight_contract or chain_actions.escrow_is_real(db,tender): return False
    event=db.scalar(select(ChainEvent).where(ChainEvent.tender_id==tender.id,ChainEvent.event_type=="tender_published").order_by(ChainEvent.id.desc()).limit(1))
    return bool(event and event.payload.get("placeholder_escrow") is True and event.payload.get("placeholder_contract") is True)


def award_due(db,now=None):
    require_test()
    now=now or datetime.now(UTC)
    ids=list(db.scalars(select(Tender.id).where(Tender.status=='reveal',Tender.reveal_end<=now)))
    awarded=[]
    for tid in ids:
        t=lifecycle.get_tender(db,tid,lock=True)
        if t.status!='reveal' or to_utc(t.reveal_end)>now or not is_simulated(db,t) or t.escrow_version!=2:
            db.rollback();continue
        plan=[m.amount_lovelace for m in t.milestones]
        bids=db.scalars(select(BidIndex).where(BidIndex.tender_id==tid,BidIndex.identity_reveal_verified.is_(True),BidIndex.revealed_at>=t.bidding_end,BidIndex.revealed_at<t.reveal_end,BidIndex.revealed_amount>=settlement.minimum_bid(plan),BidIndex.revealed_amount<=t.budget_lovelace,BidIndex.payout_key.is_not(None)).order_by(BidIndex.revealed_amount,BidIndex.revealed_at,BidIndex.id)).all()
        if not bids:
            from app.services.outcomes import counts, reason_from_counts, record_no_winner, record_cancelled
            reason = reason_from_counts(*counts(db,tid))
            record_no_winner(db,tid,source='simulation',reason=reason)
            lifecycle.transition(t,'cancelled')
            record_cancelled(db,tid,reason)
            record_event(db,chain='cardano',event_type='simulated_no_winner',tender_id=tid,tx_hash=None,payload={'simulated':True})
            db.commit();continue
        winner=bids[0]
        t.winner_bidder_key=winner.bidder_key
        t.winning_vendor_id=resolve_winner(db,t,winner.revealed_amount)
        if t.winning_vendor_id is None: db.rollback();continue
        t.winner_payout_key=winner.payout_key;t.winning_bid=winner.revealed_amount
        for m,amount in zip(t.milestones,settlement.settlement_plan(plan,winner.revealed_amount)): m.amount_lovelace=amount
        lifecycle.transition(t,'awarded')
        record_event(db,chain='cardano',event_type='simulated_award',tender_id=tid,tx_hash=None,payload={'simulated':True,'winning_bid':t.winning_bid,'budget_surplus':t.budget_lovelace-t.winning_bid})
        db.commit();awarded.append(tid)
    return awarded


def pay(db,tender,position,who):
    require_test()
    if who.role!='buyer' or who.user_id!=tender.creator_id: raise AppError(403,'buyer_required','Only the contract buyer can simulate payment.')
    if not is_simulated(db,tender) or tender.escrow_version!=2: raise AppError(409,'not_simulated','This is not a simulated V2 escrow.')
    m=lifecycle._get_milestone(tender,position)
    if not m.auditor_approved_at: raise AppError(409,'auditor_required','Independent authorization is required.')
    if m.status=='released': return m
    from app.services.integrity import require_payment_clear
    require_payment_clear(db,tender.id)
    return lifecycle.mark_milestone_released(db,tender.id,position,None,simulated=True)
