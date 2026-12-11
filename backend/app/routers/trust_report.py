"""Public procurement evidence snapshot. No private account, receipt or delivery data."""
import re
from datetime import UTC, datetime
from typing import Annotated
from fastapi import APIRouter, Depends
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app.core.security import public_tender_clause, is_private_tender
from app.core.errors import AppError
from app.db.session import get_db
from app.models.bid_index import BidIndex
from app.models.chain_event import ChainEvent
from app.schemas.common import to_utc
from app.services.tender_lifecycle import get_tender

router = APIRouter(tags=['verification'])
HEX = re.compile(r'^[0-9a-fA-F]{64}$')

@router.get('/tenders/{tender_id}/trust-report')
def trust_report(tender_id: int, db: Annotated[Session, Depends(get_db)]):
    t = get_tender(db, tender_id)
    if is_private_tender(t):
        raise AppError(404, 'not_found', 'No published report for this tender.')
    now = datetime.now(UTC)
    events = list(db.scalars(select(ChainEvent).where(ChainEvent.tender_id == t.id,
        ChainEvent.event_type.in_(['tender_published','winner_relayed','simulated_award','milestone_released','simulated_milestone_released','escrow_refunded','simulated_no_winner','relay_preflight_verified'])).order_by(ChainEvent.id)))
    published = next((e for e in events if e.event_type == 'tender_published'), None)
    if t.status == 'cancelled' and not published and not t.escrow_tx:
        raise AppError(404, 'not_found', 'No published report for this tender.')
    if published and (published.payload.get('placeholder_escrow') or published.payload.get('placeholder_contract')):
        mode = 'placeholder'
    elif published and published.payload.get('placeholder_escrow') is False and published.payload.get('placeholder_contract') is False:
        mode = 'testnet'
    else:
        mode = 'unknown'
    def tx(value):
        return value if mode == 'testnet' and isinstance(value, str) and HEX.fullmatch(value) else None
    def evidence(kind, reference=None, position=None):
        return next((e for e in events if e.chain == 'cardano' and e.event_type == kind and (reference is None or e.tx_hash == reference)
            and (position is None or e.payload.get('position') == position)), None)
    closed = now >= to_utc(t.bidding_end)
    count = db.scalar(select(func.count(BidIndex.id)).where(BidIndex.tender_id == t.id)) or 0
    reveals = (db.scalar(select(func.count(BidIndex.id)).where(BidIndex.tender_id == t.id,
        BidIndex.revealed_at >= t.bidding_end, BidIndex.revealed_at <= now,
        BidIndex.revealed_amount > 0, BidIndex.revealed_amount <= t.budget_lovelace)) or 0) if closed else 0
    award_visible = closed and t.status in ('awarded','completed') and t.winning_bid is not None and 0 < t.winning_bid <= t.budget_lovelace
    award = evidence('winner_relayed', t.awarded_tx) if award_visible and tx(t.awarded_tx) else None
    award_tx = tx(award.tx_hash) if award else None
    simulated_award = mode == 'placeholder' and award_visible and evidence('simulated_award') is not None
    milestones = []
    for m in (t.milestones if closed or t.status not in ('awarded','completed') else []):
        release_event = evidence('milestone_released', m.release_tx, m.position) if tx(m.release_tx) else None
        recorded = m.status == 'released' and release_event is not None and release_event.payload.get('amount_lovelace') == m.amount_lovelace
        simulated = mode == 'placeholder' and m.status == 'released' and evidence('simulated_milestone_released', position=m.position)
        milestones.append({'position': m.position, 'amount_lovelace': m.amount_lovelace,
            'buyer_approval_recorded': m.approved_at is not None, 'auditor_approval_recorded': m.auditor_approved_at is not None,
            'payment_state': 'not_applicable' if t.status == 'cancelled' else 'recorded' if recorded else 'simulated' if simulated else 'unverified_record' if m.status == 'released' else 'pending',
            'transaction': tx(m.release_tx) if recorded and t.status != 'cancelled' else None})
    preflight = next((e for e in reversed(events) if e.event_type=='relay_preflight_verified' and award and award.payload.get('job_id') is not None and e.payload.get('job_id')==award.payload.get('job_id') and e.id<award.id),None)
    from app.services.outcomes import snapshot
    outcome = snapshot(db,t,now)
    return {'report_version': 3, 'outcome':outcome, 'relay_preflight_recorded':bool(preflight), 'relay_preflight_digest':preflight.payload.get('reader_digest') if preflight else None, 'tender_id': t.id, 'title': t.title, 'status': t.status,
        'generated_at': now.isoformat(), 'mode': mode, 'budget_lovelace': t.budget_lovelace,
        'winning_bid': t.winning_bid if award_visible else None,
        'budget_difference_lovelace': t.budget_lovelace-t.winning_bid if award_visible else None,
        'indexed_commitments': count, 'indexed_reveals': reveals,
        'midnight_contract': tx(t.midnight_contract), 'escrow_transaction': tx(t.escrow_tx) if published and published.tx_hash == t.escrow_tx else None,
        'award_transaction': award_tx, 'award_state': 'not_awarded' if t.status == 'cancelled' else 'recorded' if award_tx else 'simulated' if simulated_award else 'unverified_record' if award_visible else 'pending',
        'winner_source': award.payload.get('verified_by') if award and award.payload.get('verified_by') in ('midnight','database') else None,
        'milestones': milestones, 'refund_transaction': outcome['refund_transaction'],
        'note': 'Indexed application evidence, not an independent blockchain audit. Testnet only. Indexed reveal timestamps may lag the chain. Private identities, bid secrets and delivery evidence are excluded.'}
