"""Midnight mode: copy the public bid list from the ledger into bids_index.

The ledger is the source of truth. It holds anonymous bidder keys, commitments and, once a vendor
reveals on Midnight, the amount. It does not store times, so placed_at / revealed_at are the
moments the backend first saw each value.
"""

import logging
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.bid_index import BidIndex
from app.models.tender import Tender
from app.models.midnight_job import MidnightJob
from app.services import midnight
from app.services.chain_events import record_event

logger = logging.getLogger(__name__)


def apply_bids(db: Session, tender_id: int, rows: list[midnight.MidnightBid]) -> list[str]:
    """Upsert ledger rows. Returns short action notes. Caller commits."""
    now = datetime.now(UTC)
    existing = {
        b.bidder_key: b
        for b in db.scalars(select(BidIndex).where(BidIndex.tender_id == tender_id)).all()
    }
    actions: list[str] = []
    for row in rows:
        key = row.bidder_key.lower()
        commitment = row.commitment.lower()
        amount = int(row.revealed_amount) if row.revealed_amount not in (None, "") else None
        bid = existing.get(key)
        if bid is None:
            bid = BidIndex(tender_id=tender_id, bidder_key=key, commitment=commitment, placed_at=now)
            db.add(bid)
            existing[key] = bid
            actions.append(f"bid_seen:{key[:8]}")
        elif bid.commitment != commitment:
            logger.warning("tender %s: ledger commitment differs for %s; using the ledger", tender_id, key[:8])
            bid.commitment = commitment
            bid.vendor_id = None
            bid.identity_reveal_verified = False
            bid.payout_key = None
        # A ledger observation is authoritative, including jobs whose response was lost.
        for job in db.scalars(select(MidnightJob).where(MidnightJob.tender_id == tender_id,
            MidnightJob.bidder_key == key, MidnightJob.status.in_(("pending", "failed")))).all():
            if (job.kind == "bid" and job.payload.get("commitment", commitment) == commitment) or (job.kind == "reveal" and amount is not None):
                job.status, job.last_error, job.payload = "done", None, {}
        if amount is not None and bid.revealed_amount is None:
            bid.revealed_amount = amount
            bid.revealed_at = now
            actions.append(f"bid_revealed:{key[:8]}")
            record_event(
                db,
                chain="midnight",
                event_type="bid_revealed",
                tender_id=tender_id,
                tx_hash=None,
                payload={"bidder_key": key, "amount_lovelace": amount, "verified_by": "midnight"},
            )
    return actions


def sync_tender(db: Session, tender: Tender) -> list[str]:
    """Read one tender's contract and store its bids. Raises midnight.MidnightReadError."""
    if not tender.midnight_contract:
        return []
    info = midnight.read_state(tender.midnight_contract)
    actions = apply_bids(db, tender.id, info.bids)
    db.commit()
    return actions
