"""Private contract identity. Never expose vendor_id through public tender or bid schemas."""
from sqlalchemy import select
from app.models.bid_index import BidIndex
from app.models.user import User


def resolve_winner(db, tender, amount):
    if not tender.winner_bidder_key:
        return None
    db.flush()
    row = db.scalar(select(BidIndex).where(BidIndex.tender_id == tender.id, BidIndex.bidder_key == tender.winner_bidder_key))
    if not row or row.revealed_at is None or row.revealed_amount != amount or not row.identity_reveal_verified or not row.vendor_id:
        return None
    user = db.get(User, row.vendor_id)
    return user.id if user and user.role == 'vendor' else None


def participant(who, tender):
    if not who.user_id or tender.status not in ('awarded', 'completed'):
        return False
    return (who.role == 'buyer' and who.user_id == tender.creator_id) or (who.role == 'vendor' and who.user_id == tender.winning_vendor_id) or (who.role == 'auditor' and who.user_id == tender.assigned_auditor_id) or who.role == 'admin'
