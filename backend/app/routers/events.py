from datetime import UTC, datetime
from app.schemas.common import to_utc

from app.core.security import Principal, ensure_can_view, get_principal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.chain_event import ChainEvent
from app.schemas.chain import ChainEventOut
from app.services import tender_lifecycle as lifecycle

router = APIRouter(tags=["events"])


@router.get("/tenders/{tender_id}/events", response_model=list[ChainEventOut])
def list_events(
    tender_id: int,
    db: Annotated[Session, Depends(get_db)],
    who: Annotated[Principal, Depends(get_principal)],
    chain: Literal["cardano", "midnight"] | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[ChainEventOut]:
    tender = lifecycle.get_tender(db, tender_id)
    ensure_can_view(who, tender)
    stmt = select(ChainEvent).where(ChainEvent.tender_id == tender_id)
    if chain:
        stmt = stmt.where(ChainEvent.chain == chain)
    stmt = stmt.order_by(ChainEvent.observed_at.desc(), ChainEvent.id.desc())
    events = db.scalars(stmt.limit(limit).offset(offset)).all()
    # Public timeline metadata only. Internal job output can include filesystem paths.
    result = []
    for event in events:
        # Do not expose inconsistent early reveal events, even to an administrator.
        if event.event_type == "bid_revealed" and (
            datetime.now(UTC) < to_utc(tender.bidding_end)
            or to_utc(event.observed_at) < to_utc(tender.bidding_end)
        ):
            continue
        item = ChainEventOut.model_validate(event)
        item.payload = {key: value for key, value in item.payload.items()
                            if key in {"budget_lovelace", "winning_bid", "effective_plan", "original_plan",
                                       "budget_surplus", "position", "amount_lovelace", "placeholder_escrow",
                                       "placeholder_contract", "verified_by", "simulated"}}
        if event.event_type in {"tender_cancelled", "no_winner_verified", "refund_requested", "refund_started"}:
            from app.services.outcomes import REASONS
            reason = event.payload.get("reason")
            if isinstance(reason,str) and reason in REASONS:
                item.payload["reason"] = reason
            source = event.payload.get("source")
            if source in ("midnight","database","simulation"):
                item.payload["source"] = source
        result.append(item)
    return result
