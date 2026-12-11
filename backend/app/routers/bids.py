import re
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import AppError, ConflictError, NotFoundError
from app.core.security import ensure_can_view, get_principal, Principal, require_roles
from app.db.session import get_db
from app.models.bid_index import BidIndex
from app.schemas.chain import BidCreate, BidOut, BidRevealRequest
from app.schemas.common import to_utc
from app.models.midnight_job import MidnightJob
from app.services import bid_commitments, midnight_jobs, settlement
from app.services import tender_lifecycle as lifecycle
from app.services.chain_events import record_event

router = APIRouter(tags=["bids"])
# Procurement operators must not submit or reveal on behalf of vendors.
Vendor = Annotated[Principal, Depends(require_roles("vendor"))]

_HEX = re.compile(r"^[0-9a-fA-F]+$")
_HEX64 = re.compile(r"^[0-9a-fA-F]{64}$")


def _now() -> datetime:
    return datetime.now(UTC)


def _public_bid(bid: BidIndex, tender, now: datetime) -> BidOut:
    """Never disclose a price before bidding ends or without a valid reveal observation.

    Work on a response copy: do not change on-chain/index records while reading.
    """
    item = BidOut.model_validate(bid)
    if (now < to_utc(tender.bidding_end) or item.revealed_at is None
            or to_utc(item.revealed_at) < to_utc(tender.bidding_end)
            or to_utc(item.revealed_at) > now
            or item.revealed_amount is None or not 0 < item.revealed_amount <= tender.budget_lovelace):
        item.revealed_amount = None
        item.revealed_at = None
        item.payout_key = None
    return item


def _on_midnight() -> bool:
    """True when bids go to Midnight through the website (contract v2)."""
    return settings.midnight_mode and midnight_jobs.enabled()


def _require_database_mode(action: str) -> None:
    if settings.midnight_mode and not midnight_jobs.enabled():
        raise AppError(
            409,
            "use_midnight",
            f"This deployment runs sealed bids on Midnight: {action} with the tender's Midnight "
            "contract. The bid list here updates from the ledger.",
        )


@router.get("/tenders/{tender_id}/bids", response_model=list[BidOut])
def list_bids(
    tender_id: int,
    db: Annotated[Session, Depends(get_db)],
    who: Annotated[Principal, Depends(get_principal)],
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[BidOut]:
    tender = lifecycle.get_tender(db, tender_id)
    ensure_can_view(who, tender)
    stmt = (
        select(BidIndex)
        .where(BidIndex.tender_id == tender_id)
        .order_by(BidIndex.placed_at, BidIndex.id)
        .limit(limit)
        .offset(offset)
    )
    return [_public_bid(bid, tender, _now()) for bid in db.scalars(stmt).all()]


@router.get("/tenders/{tender_id}/bid-summary")
def bid_summary(tender_id: int, db: Annotated[Session, Depends(get_db)], who: Annotated[Principal, Depends(get_principal)]):
    tender=lifecycle.get_tender(db,tender_id)
    ensure_can_view(who,tender)
    now=_now()
    total=db.scalar(select(func.count(BidIndex.id)).where(BidIndex.tender_id==tender_id)) or 0
    revealed=0
    if now>=to_utc(tender.bidding_end):
        revealed=db.scalar(select(func.count(BidIndex.id)).where(BidIndex.tender_id==tender_id,BidIndex.revealed_at>=tender.bidding_end,BidIndex.revealed_at<=now,BidIndex.revealed_amount>0,BidIndex.revealed_amount<=tender.budget_lovelace)) or 0
    return {"indexed":total,"revealed":revealed}


@router.post(
    "/tenders/{tender_id}/bids",
    response_model=BidOut,
    status_code=status.HTTP_201_CREATED,
)
def submit_bid(
    tender_id: int,
    bid_in: BidCreate,
    db: Annotated[Session, Depends(get_db)],
    _vendor: Vendor,
) -> BidOut:
    _require_database_mode("place your bid")
    tender = lifecycle.get_tender(db, tender_id, lock=True)
    now = _now()
    if tender.status != "open":
        raise AppError(
            status_code=400,
            code="invalid_state",
            message=f"Cannot submit bid: tender is currently in '{tender.status}' status, must be 'open'.",
        )
    # The worker moves the status every few seconds; the deadline itself is what counts.
    if now >= to_utc(tender.bidding_end):
        raise AppError(400, "bidding_closed", "Bidding has closed for this tender.")

    bidder_key = bid_in.bidder_key.strip().lower()
    if not _HEX.match(bidder_key):
        raise AppError(
            status_code=400,
            code="invalid_key",
            message="Bidder key must be a valid hex string of at least 16 characters.",
        )

    commitment = bid_in.commitment.strip().lower()
    if not _HEX64.match(commitment):
        raise AppError(
            status_code=400,
            code="invalid_commitment",
            message="Commitment must be a 64-hex SHA-256 hash.",
        )

    existing = db.scalar(
        select(BidIndex).where(
            BidIndex.tender_id == tender_id,
            BidIndex.bidder_key == bidder_key,
        )
    )
    if existing and getattr(tender,"integrity_policy",False) is True and existing.vendor_id is None:
        raise ConflictError("bid_exists", "This ledger bidder key has no account association; contact the operator.")
    if existing and existing.vendor_id is not None and existing.vendor_id != _vendor.user_id:
        raise ConflictError("bid_exists", "This bidder key is already reserved.")
    if existing and existing.commitment != commitment:
        raise ConflictError("bid_exists", "This bidder key already has a different commitment.")

    if _on_midnight():
        if len(bidder_key) != 64:
            raise AppError(400, "invalid_key", "Bidder key must be 64 hex characters.")
        if not tender.midnight_contract:
            raise AppError(409, "no_contract", "This tender has no Midnight contract.")
        if now >= to_utc(tender.bidding_end) - midnight_jobs.cutoff():
            raise AppError(
                400, "online_bidding_closed",
                f"Online bidding closes {settings.midnight_cutoff_minutes} minutes before the deadline "
                "so every bid can be recorded on Midnight in time.",
            )

    if existing:
        if _on_midnight() and midnight_jobs.job_state(db, tender_id, bidder_key, "bid")["state"] == "failed":
            db.add(MidnightJob(tender_id=tender_id, bidder_key=bidder_key, kind="bid", payload={"commitment": commitment}))
            db.commit()
        return _public_bid(existing, tender, now)

    from app.services.integrity import require_new_bid
    require_new_bid(db,tender,_vendor.user_id,bidder_key)
    bid = BidIndex(
        tender_id=tender_id,
        bidder_key=bidder_key,
        commitment=commitment,
        placed_at=now,
        vendor_id=_vendor.user_id,
    )
    db.add(bid)
    if _on_midnight():
        db.add(MidnightJob(tender_id=tender_id, bidder_key=bidder_key, kind="bid",
                           payload={"commitment": commitment}))
    try:
        db.commit()
        db.refresh(bid)
    except IntegrityError:
        db.rollback()
        raise ConflictError(
            "bid_exists",
            "This bidder key has already submitted a sealed bid for this tender.",
        ) from None

    return _public_bid(bid, tender, now)


@router.post("/tenders/{tender_id}/bids/reveal", response_model=BidOut)
def reveal_bid(
    tender_id: int,
    body: BidRevealRequest,
    db: Annotated[Session, Depends(get_db)],
    _vendor: Vendor,
) -> BidIndex:
    """Open a sealed bid. The commitment is recomputed from the secret and must match exactly."""
    _require_database_mode("reveal your bid")
    tender = lifecycle.get_tender(db, tender_id, lock=True)
    now = _now()

    if tender.status not in ("open", "reveal"):
        raise AppError(
            400, "invalid_state", f"Bids cannot be revealed while the tender is '{tender.status}'."
        )
    if now < to_utc(tender.bidding_end):
        raise AppError(400, "bidding_open", "Bidding is still open. Reveal after it closes.")
    if now >= to_utc(tender.reveal_end):
        raise AppError(400, "reveal_closed", "The reveal period has ended.")

    secret = body.secret.strip().lower()
    if not _HEX.match(secret):
        raise AppError(400, "invalid_secret", "The bid secret must be a hex string.")
    if _on_midnight():
        return _reveal_on_midnight(db, tender, secret, body, now, _vendor.user_id)

    # Find the bid: new bids by the key derived from the secret, old bids by the key itself.
    candidates = {bid_commitments.bidder_key_for(secret), secret}
    if len(secret) == 64:
        candidates.add(bid_commitments.midnight_bidder_key(secret))
    bid = db.scalars(
        select(BidIndex)
        .where(BidIndex.tender_id == tender_id, BidIndex.bidder_key.in_(candidates))
        .with_for_update()
    ).first()
    if bid is None:
        raise NotFoundError("Sealed bid for this secret")
    if bid.revealed_at is not None:
        raise ConflictError("already_revealed", "This bid has already been revealed.")

    if bid.vendor_id is not None and bid.vendor_id != _vendor.user_id:
        raise AppError(403, "bid_owner", "Only the original bidder may reveal this bid.")

    # New receipts bind the payout and tender ID in both modes.
    secure = len(secret) == 64 and bid.bidder_key == bid_commitments.midnight_bidder_key(secret)
    if secure:
        scheme = "v3" if bid.commitment == bid_commitments.midnight_commitment(
            tender_id, secret, body.amount_lovelace, body.payout_key) else None
    else:
        # Older unbound receipts are unsafe for real payments.
        from app.services import chain_actions
        if chain_actions.escrow_is_real(db, tender):
            raise AppError(409, "legacy_receipt", "Legacy bids do not bind the payout key; contact the administrator.")
        scheme = bid_commitments.verify_reveal(
            stored_bidder_key=bid.bidder_key,
            stored_commitment=bid.commitment,
            secret=secret,
            amount_lovelace=body.amount_lovelace,
            amount_text=body.amount_text,
        )
    if scheme is None:
        raise AppError(
            400,
            "commitment_mismatch",
            "The amount does not match the sealed bid. Use the exact amount from your bid receipt.",
        )
    if scheme == "legacy":
        # The old form sent bid_amount = round(ADA * 1e6); make sure the text gives the same value.
        if bid_commitments.ada_text_to_lovelace(body.amount_text or "") != body.amount_lovelace:
            raise AppError(400, "commitment_mismatch", "ADA text and lovelace amount disagree.")

    if tender.escrow_version == 2 and body.amount_lovelace < settlement.minimum_bid([m.amount_lovelace for m in tender.milestones]):
        raise AppError(400, "below_minimum", "Bid is below the minimum payable milestone plan.")
    if body.amount_lovelace > tender.budget_lovelace:
        raise AppError(400, "over_budget", "This bid is above the tender budget and is not valid.")

    bid.identity_reveal_verified = bid.vendor_id is not None and secure
    bid.revealed_amount = body.amount_lovelace
    bid.revealed_at = now
    bid.payout_key = body.payout_key
    record_event(
        db,
        chain="midnight",
        event_type="bid_revealed",
        tender_id=tender_id,
        tx_hash=None,
        payload={
            "bidder_key": bid.bidder_key,
            "amount_lovelace": body.amount_lovelace,
            "scheme": scheme,
            "verified_by": "backend",
        },
    )
    db.commit()
    db.refresh(bid)
    return bid


def _reveal_on_midnight(db: Session, tender, secret: str, body: BidRevealRequest, now: datetime, vendor_id: int | None = None) -> BidIndex:
    """Check the reveal here (friendly errors), then queue it; Midnight re-checks it on-chain."""
    if now >= to_utc(tender.reveal_end) - midnight_jobs.cutoff():
        raise AppError(
            400, "online_reveal_closed",
            f"Online reveals close {settings.midnight_cutoff_minutes} minutes before the reveal deadline.",
        )
    if len(secret) != 64:
        raise AppError(400, "invalid_secret", "The bid secret must be 64 hex characters.")
    key = bid_commitments.midnight_bidder_key(secret)
    bid = db.scalars(
        select(BidIndex).where(BidIndex.tender_id == tender.id, BidIndex.bidder_key == key).with_for_update()
    ).first()
    if bid is None:
        raise NotFoundError("Sealed bid for this secret")
    if bid.revealed_at is not None:
        raise ConflictError("already_revealed", "This bid has already been revealed.")
    if bid.vendor_id is not None and bid.vendor_id != vendor_id:
        raise AppError(403, "bid_owner", "Only the original bidder may reveal this bid.")
    pending = db.scalars(
        select(MidnightJob).where(
            MidnightJob.tender_id == tender.id, MidnightJob.bidder_key == key, MidnightJob.kind == "reveal",
            MidnightJob.status.in_(("pending", "running")),
        )
    ).first()
    if pending is not None:
        raise ConflictError("reveal_in_progress", "This bid is already being revealed on Midnight.")
    expected = bid_commitments.midnight_commitment(tender.id, secret, body.amount_lovelace, body.payout_key)
    if expected != bid.commitment:
        raise AppError(
            400, "commitment_mismatch",
            "This does not match the sealed bid. Use the receipt from when you bid (amount and payout wallet).",
        )
    if tender.escrow_version == 2 and body.amount_lovelace < settlement.minimum_bid([m.amount_lovelace for m in tender.milestones]):
        raise AppError(400, "below_minimum", "Bid is below the minimum payable milestone plan.")
    if body.amount_lovelace > tender.budget_lovelace:
        raise AppError(400, "over_budget", "This bid is above the tender budget and is not valid.")
    bid.identity_reveal_verified = bid.vendor_id is not None and bid.vendor_id == vendor_id
    # The verified commitment binds this payout before the external command.
    # Public serializers still suppress it until a valid reveal is observed.
    bid.payout_key = body.payout_key.lower()
    db.add(MidnightJob(tender_id=tender.id, bidder_key=key, kind="reveal",
                       payload={"secret": secret, "amount": body.amount_lovelace, "payout": body.payout_key.lower()}))
    db.commit()
    db.refresh(bid)
    return bid


@router.get("/tenders/{tender_id}/bids/{bidder_key}/status")
def bid_status(tender_id: int, bidder_key: str, db: Annotated[Session, Depends(get_db)], who: Annotated[Principal, Depends(get_principal)]) -> dict[str, object]:
    """Where a website bid is on Midnight: recorded? revealed? (no secrets in the answer)."""
    tender = lifecycle.get_tender(db, tender_id)
    ensure_can_view(who, tender)
    key = bidder_key.strip().lower()
    if not _HEX64.match(key):
        raise AppError(400, "invalid_key", "Bidder key must be 64 hex characters.")
    bid = db.scalars(select(BidIndex).where(BidIndex.tender_id == tender_id, BidIndex.bidder_key == key)).first()
    def safe_job(kind):
        job = midnight_jobs.job_state(db, tender_id, key, kind)
        return {"state":job["state"], "error":"Transaction failed. Check the deadline and retry or contact the operator." if job["state"] == "failed" else None}
    return {
        "exists": bid is not None,
        "revealed": bool(bid and _public_bid(bid, tender, _now()).revealed_at),
        "bid": safe_job("bid"),
        "reveal": safe_job("reveal"),
    }
