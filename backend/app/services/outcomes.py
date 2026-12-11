"""Public-safe lifecycle evidence and event writers. No chain calls or state transitions.

Cancellation and refund are separate facts. Old records may not carry a reason;
never manufacture a decision or transaction from a status or a local bid count.
"""
import re
from datetime import UTC, datetime
from sqlalchemy import select, func
from app.models.chain_event import ChainEvent
from app.models.bid_index import BidIndex
from app.models.relay_job import RelayJob
from app.schemas.common import to_utc
from app.services.chain_events import record_event

REASONS = {'no_bids', 'no_reveals', 'no_valid_bids', 'no_winner', 'buyer_cancelled', 'draft_cancelled', 'operator_cancelled'}
NO_WINNER = {'no_bids', 'no_reveals', 'no_valid_bids', 'no_winner'}
HEX = re.compile(r'^[0-9a-fA-F]{64}$')

def counts(db, tender_id):
    return db.execute(select(func.count(BidIndex.id), func.count(BidIndex.revealed_at)).where(BidIndex.tender_id == tender_id)).one()

def reason_from_counts(committed, revealed):
    return 'no_bids' if committed == 0 else 'no_reveals' if revealed == 0 else 'no_valid_bids'

def record_no_winner(db, tender_id, *, source, reason='no_winner'):
    # One decision observation per source/reason; repeated polling must not flood the timeline.
    rows = db.scalars(select(ChainEvent).where(ChainEvent.tender_id == tender_id, ChainEvent.event_type == 'no_winner_verified')).all()
    if any(e.payload.get('source') == source and e.payload.get('reason') == reason for e in rows):
        return
    record_event(db, chain='midnight' if source == 'midnight' else 'cardano', event_type='no_winner_verified', tender_id=tender_id, tx_hash=None, payload={'source':source, 'reason':reason})

def record_cancelled(db, tender_id, reason):
    record_event(db, chain='cardano', event_type='tender_cancelled', tender_id=tender_id, tx_hash=None, payload={'reason':reason if isinstance(reason,str) and reason in REASONS else 'unknown'})

def latest_no_winner(db, tender_id):
    return db.scalar(select(ChainEvent).where(ChainEvent.tender_id == tender_id, ChainEvent.event_type == 'no_winner_verified').order_by(ChainEvent.id.desc()).limit(1))

def snapshot(db, tender, now=None):
    from app.services import chain_actions
    now = now or datetime.now(UTC)
    closed = now >= to_utc(tender.reveal_end)
    rows = list(db.scalars(select(ChainEvent).where(ChainEvent.tender_id == tender.id, ChainEvent.event_type.in_(('tender_published','tender_cancelled','no_winner_verified','simulated_no_winner','escrow_refunded','refund_requested','refund_started','refund_failed'))).order_by(ChainEvent.id)))
    def last(kind): return next((e for e in reversed(rows) if e.event_type == kind), None)
    publication = last('tender_published')
    matched = publication and publication.tx_hash == tender.escrow_tx
    simulated = bool(matched and publication.payload.get('placeholder_escrow') is True and publication.payload.get('placeholder_contract') is True)
    real = bool(matched and publication.payload.get('placeholder_escrow') is False and publication.payload.get('placeholder_contract') is False)
    refund = last('escrow_refunded')
    refund_tx = refund.tx_hash if tender.status == 'cancelled' and refund and refund.chain == 'cardano' and real and isinstance(refund.tx_hash,str) and HEX.fullmatch(refund.tx_hash) else None
    cancel = last('tender_cancelled'); no_winner = last('no_winner_verified'); sim = last('simulated_no_winner')
    reason = 'unknown'; evidence = 'not_recorded'; source = None
    relay = None
    if tender.status in ('reveal','cancelled') and closed:
        relay = db.scalar(select(RelayJob).where(RelayJob.tender_id == tender.id).order_by(RelayJob.id.desc()).limit(1))
    historical = bool(relay and relay.status == 'failed' and relay.last_error == 'no bids were revealed, so there is no winner')
    if tender.status == 'cancelled':
        if cancel and isinstance(cancel.payload.get('reason'),str) and cancel.payload.get('reason') in REASONS:
            reason = cancel.payload['reason']; evidence = 'recorded'
        elif sim:
            reason = 'no_winner'; evidence = 'historical'; source = 'simulation'
        elif refund and historical and last('refund_requested') and to_utc(last('refund_requested').observed_at) >= to_utc(tender.reveal_end):
            # Older automatic no-winner flows recorded this exact relay result and a later refund request.
            reason = 'no_winner'; evidence = 'historical'
    if closed and tender.status in ('reveal','cancelled') and no_winner and isinstance(no_winner.payload.get('reason'),str) and no_winner.payload.get('reason') in NO_WINNER:
        if tender.status == 'reveal' or reason in NO_WINNER:
            reason = no_winner.payload['reason'] if reason in ('unknown','no_winner') else reason
            source = no_winner.payload.get('source') if no_winner.payload.get('source') in ('midnight','database','simulation') else None
            if tender.status == 'reveal': evidence = 'recorded'
    if tender.status == 'reveal' and closed and historical and reason == 'unknown':
        reason = 'no_winner'; evidence = 'historical'
    state = chain_actions.state_of(db,tender,'refund').state if tender.status in ('open','reveal') else 'idle'
    if refund_tx and tender.status == 'cancelled': refund_state = 'recorded'
    elif state in ('queued','running','failed'): refund_state = state
    elif simulated and tender.status == 'cancelled': refund_state = 'simulated'
    elif tender.status == 'cancelled' and not tender.escrow_tx: refund_state = 'not_required' if reason in ('draft_cancelled','buyer_cancelled','operator_cancelled') else 'not_recorded'
    elif tender.status == 'cancelled': refund_state = 'not_recorded'
    else: refund_state = 'not_requested'
    waiting = None
    if tender.status in ('open','reveal') and closed:
        if state in ('queued','running','failed'): waiting = 'refund_' + state
        elif reason in NO_WINNER: waiting = 'no_winner'
        elif chain_actions.finality_pending(db,tender): waiting = 'finality'
        elif relay and relay.status == 'failed': waiting = 'review_required'
        elif relay and relay.status == 'running': waiting = 'verifying'
        elif relay and relay.status == 'pending': waiting = 'queued'
        elif relay and relay.status == 'done': waiting = 'recording'
        else: waiting = 'awaiting_verification'
    # Local counts can lag; never use them to assign a historical cancellation reason.
    indexed, revealed = counts(db,tender.id)
    return {'reason':reason,'reason_evidence':evidence,'source':source,'refund_state':refund_state,'refund_transaction':refund_tx,
            'waiting_state':waiting,'indexed_commitments':indexed,'indexed_reveals':revealed if now >= to_utc(tender.bidding_end) else None,
            'cancelled_at':to_utc(cancel.observed_at) if cancel else to_utc(refund.observed_at) if refund and tender.status=='cancelled' else to_utc(sim.observed_at) if sim else None}
