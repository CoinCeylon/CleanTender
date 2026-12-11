"""Write chain_events rows exactly once (unique on chain, tx_hash, event_type)."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.chain_event import ChainEvent


def record_event(
    db: Session,
    *,
    chain: str,
    event_type: str,
    tender_id: int | None,
    tx_hash: str | None,
    payload: dict[str, Any] | None = None,
) -> bool:
    """Insert the event unless it was already recorded. Returns True when newly written."""
    if tx_hash is not None:
        exists = db.scalar(
            select(ChainEvent.id).where(
                ChainEvent.chain == chain,
                ChainEvent.tx_hash == tx_hash,
                ChainEvent.event_type == event_type,
            )
        )
        if exists is not None:
            return False
    try:
        with db.begin_nested():
            db.add(
                ChainEvent(
                    chain=chain,
                    event_type=event_type,
                    tender_id=tender_id,
                    tx_hash=tx_hash,
                    payload=payload or {},
                )
            )
    except IntegrityError:
        return False
    return True
