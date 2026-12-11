"""Turns what the Cardano chain shows into milestone updates in the database."""
import logging
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.milestone import Milestone
from app.models.tender import Tender
from app.services import cardano

log = logging.getLogger("chain_sync")


def apply_state(tender: Tender, milestones: list[Milestone], state: cardano.EscrowState, now: datetime | None = None) -> list[int]:
    """Marks milestones released from a chain state. Safe to run again. Returns the positions it changed."""
    now = now or datetime.now(UTC)
    by_position = {m.position: m for m in milestones}
    changed: list[int] = []

    for position, tx_hash in state.releases:
        milestone = by_position.get(position)
        if milestone is None:
            log.warning(
                "tender %s: the chain shows milestone %s paid, but it is not in the database",
                tender.id, position,
            )
            continue
        if milestone.status != "released":
            milestone.status = "released"
            milestone.release_tx = tx_hash
            milestone.released_at = now
            changed.append(position)
            log.info("tender %s: milestone %s released (tx %s)", tender.id, position, tx_hash)

    if milestones:
        all_released = all(m.status == "released" for m in milestones)
        if not all_released and state.finished:
            log.warning(
                "tender %s: the escrow is empty but some milestones are not released", tender.id
            )
        if all_released and tender.status == "awarded":
            tender.status = "completed"
            log.info("tender %s: completed", tender.id)
    elif state.finished and tender.status == "awarded":
        tender.status = "completed"
        log.info("tender %s: completed (no milestones stored)", tender.id)
    return changed


def sync_tender(db: Session, tender: Tender) -> list[int]:
    """Reads the escrow history for one awarded tender and updates its milestones."""
    state = cardano.escrow_state(tender.escrow_tx, tender.awarded_tx)
    if state is None:
        return []  # transaction not indexed yet: try again next loop
    milestones = list(
        db.scalars(
            select(Milestone)
            .where(Milestone.tender_id == tender.id)
            .order_by(Milestone.position)
        ).all()
    )
    changed = apply_state(tender, milestones, state)
    # Recovered chain-confirmed payments must also appear in the public timeline.
    from app.services.chain_events import record_event
    for m in milestones:
        if m.position in changed:
            record_event(db, chain="cardano", event_type="milestone_released", tender_id=tender.id,
                         tx_hash=m.release_tx, payload={"position": m.position, "amount_lovelace": m.amount_lovelace})
    db.commit()
    return changed


def sync_one(db: Session, tender_id: int) -> list[str]:
    """Force-sync one tender by ID. Returns a list of action strings for the admin endpoint."""
    from app.services.tender_lifecycle import get_tender  # avoid circular at module level

    tender = get_tender(db, tender_id)
    if tender.status != "awarded":
        return [f"skipped: status is {tender.status}"]
    if not tender.escrow_tx or not tender.awarded_tx:
        return ["skipped: missing escrow_tx or awarded_tx"]
    try:
        changed = sync_tender(db, tender)
        return [f"released milestone {p}" for p in changed] or ["no_changes"]
    except cardano.CardanoError as exc:
        db.rollback()
        return [f"cardano_error: {exc}"]
