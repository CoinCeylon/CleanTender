"""Status rules and transitions. Routes and workers both go through here."""

import logging
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

import re
import secrets

from app.core.config import settings
from app.core.errors import AppError, ConflictError, NotFoundError
from app.models.milestone import Milestone
from app.models.chain_event import ChainEvent
from app.models.tender import Tender
from app.schemas.common import to_utc
from app.schemas.tender import MilestoneIn, TenderCreate, TenderPatch
from app.services.chain_events import record_event

logger = logging.getLogger(__name__)

TRANSITIONS: dict[str, set[str]] = {
    "draft": {"open", "cancelled"},
    "open": {"reveal", "cancelled"},
    "reveal": {"awarded", "cancelled"},  # cancelled only when nobody revealed a valid bid
    "awarded": {"completed"},
    "completed": set(),
    "cancelled": set(),
}


def utcnow() -> datetime:
    return datetime.now(UTC)


def ensure_transition(tender: Tender, new_status: str) -> None:
    if new_status not in TRANSITIONS.get(tender.status, set()):
        raise ConflictError(
            "illegal_transition", f"Cannot move a tender from {tender.status} to {new_status}"
        )


def transition(tender: Tender, new_status: str) -> None:
    ensure_transition(tender, new_status)
    tender.status = new_status


def get_tender(db: Session, tender_id: int, *, lock: bool = False) -> Tender:
    stmt = select(Tender).where(Tender.id == tender_id)
    if lock:
        stmt = stmt.with_for_update()
    tender = db.scalars(stmt.execution_options(populate_existing=True)).first()
    if tender is None:
        raise NotFoundError("Tender")
    return tender


def _bad(message: str) -> AppError:
    return AppError(422, "validation_error", message)


def _set_plan(db: Session, tender: Tender, plan: list[MilestoneIn]) -> None:
    db.execute(delete(Milestone).where(Milestone.tender_id == tender.id))
    db.flush()
    db.expire(tender, ["milestones"])
    for position, item in enumerate(plan):
        db.add(
            Milestone(tender_id=tender.id, position=position, amount_lovelace=item.amount_lovelace)
        )
    db.flush()
    db.expire(tender, ["milestones"])


_HEX64 = re.compile(r"^[0-9a-fA-F]{64}$")


def _chain_ref(value: str | None, name: str) -> tuple[str, bool]:
    """A given id must be valid; a missing one becomes a placeholder only when that is allowed."""
    value = (value or "").strip().lower()
    if value:
        if not _HEX64.match(value):
            raise _bad(f"{name} must be 64 hex characters")
        return value, False
    if not settings.placeholders_allowed:
        raise _bad(
            f"{name} is required: deploy the tender contract on Midnight and lock the escrow on "
            "Cardano first, then publish with both ids"
        )
    return secrets.token_hex(32), True


def _open(db: Session, tender: Tender, escrow_tx: str | None, midnight_contract: str | None) -> None:
    from app.services.integrity import qualification_required
    if qualification_required(tender) and tender.assigned_auditor_id is None:
        from app.services import auditor_assignment
        auditor_assignment.assign(db,tender)
    tender.escrow_tx, fake_escrow = _chain_ref(escrow_tx, "escrow_tx")
    tender.midnight_contract, fake_contract = _chain_ref(midnight_contract, "midnight_contract")
    transition(tender, "open")
    record_event(
        db,
        chain="cardano",
        event_type="tender_published",
        tender_id=tender.id,
        tx_hash=tender.escrow_tx,
        payload={
            "budget_lovelace": tender.budget_lovelace,
            "midnight_contract": tender.midnight_contract,
            "placeholder_escrow": fake_escrow,
            "placeholder_contract": fake_contract,
        },
    )


def create_tender(db: Session, data: TenderCreate, creator_id: int | None = None) -> Tender:
    if data.bidding_end <= utcnow():
        raise _bad("bidding_end must be in the future")
    tender_data = data.model_dump(exclude={"milestones", "auto_publish"})
    tender = Tender(**tender_data, creator_id=creator_id, integrity_policy=True)
    db.add(tender)
    db.flush()
    _set_plan(db, tender, data.milestones)

    # With real chains the buyer must deploy first, so the tender starts as a draft.
    if data.auto_publish and settings.placeholders_allowed:
        if settings.profile == "test":
            from app.services.simulation import prepare
            prepare(db, tender)
        _open(db, tender, None, None)

    if data.auto_publish and not settings.placeholders_allowed:
        from app.services import auto_open
        if not auto_open.enabled():
            raise ConflictError("auto_open_disabled", "Automatic opening is not configured. Save as a draft or ask the operator to configure the chain.")
        auto_open.request(db, tender)
    db.commit()
    db.refresh(tender)
    return tender


def update_draft(db: Session, tender_id: int, patch: TenderPatch) -> Tender:
    tender = get_tender(db, tender_id, lock=True)
    if tender.status != "draft":
        raise ConflictError("not_editable", "A tender can only be edited while it is a draft")
    from app.services import auto_open
    opening = auto_open.state_of(db, tender).state
    if opening == "failed":
        raise ConflictError("opening_reconciliation_required", "Failed opening: ask the operator to reconcile and reset the failed draft with recover_opening.py before editing.")
    if opening in ("queued", "running"):
        raise ConflictError("opening_in_progress", "Wait for automatic opening to finish before editing.")
    values = patch.model_dump(exclude_unset=True, exclude={"milestones"})
    for key, value in values.items():
        setattr(tender, key, value)
    if to_utc(tender.bidding_end) <= utcnow():
        raise _bad("bidding_end must be in the future")
    if to_utc(tender.reveal_end) <= to_utc(tender.bidding_end):
        raise _bad("reveal_end must be after bidding_end")
    if patch.milestones is not None:
        plan_amounts = [m.amount_lovelace for m in patch.milestones]
    else:
        plan_amounts = [m.amount_lovelace for m in tender.milestones]
    if sum(plan_amounts) != tender.budget_lovelace:
        raise _bad("milestone amounts must add up to budget_lovelace; send a new milestones plan")
    if patch.milestones is not None:
        _set_plan(db, tender, patch.milestones)
    db.commit()
    db.refresh(tender)
    return tender


def publish(
    db: Session,
    tender_id: int,
    escrow_tx: str | None = None,
    midnight_contract: str | None = None,
    escrow_version: int = 1,
) -> Tender:
    tender = get_tender(db, tender_id, lock=True)
    ensure_transition(tender, "open")  # draft -> open only
    if to_utc(tender.bidding_end) <= utcnow():
        raise _bad("Bidding deadline has passed; do not publish this tender")
    amounts = [m.amount_lovelace for m in tender.milestones]
    if not amounts or sum(amounts) != tender.budget_lovelace:
        raise _bad("milestone amounts must add up to the tender budget before publishing")
    if settings.profile == "test":
        from app.services.simulation import prepare
        if escrow_tx or midnight_contract:
            raise _bad("Test profile only accepts simulated references.")
        prepare(db,tender)
        escrow_version = 2
    elif escrow_version == 2:
        from app.services import auditor_assignment
        # An external/manual publication must not silently choose a new auditor for an existing lock.
        auditor_assignment.assign(db, tender, legacy=tender.assigned_auditor_id is None)
    tender.escrow_version = escrow_version
    _open(db, tender, escrow_tx, midnight_contract)
    db.commit()
    db.refresh(tender)
    return tender


def cancel(db: Session, tender_id: int, *, escrow_locked: bool = False, operator: bool = False) -> Tender:
    """Cancel a tender that has nothing locked on Cardano (drafts and demo tenders).

    A tender with a real escrow must go through the refund instead, or the ADA would stay locked.
    """
    tender = get_tender(db, tender_id, lock=True)
    if tender.status == "draft":
        from app.services import auto_open
        if auto_open.state_of(db, tender).state in ("queued", "running", "failed"):
            raise ConflictError("opening_unresolved", "Resolve the automatic opening and check for locked funds before cancelling.")
    if escrow_locked:
        raise ConflictError(
            "refund_required",
            "This tender has ADA locked in its Cardano escrow. Use Cancel & refund so the money comes back.",
        )
    if tender.status == "reveal":
        raise ConflictError("illegal_transition", "A tender in its reveal phase can only be cancelled with a refund.")
    from app.services.outcomes import record_cancelled
    reason = "draft_cancelled" if tender.status == "draft" else "operator_cancelled" if operator else "buyer_cancelled"
    transition(tender, "cancelled")
    record_cancelled(db, tender.id, reason)
    db.commit()
    db.refresh(tender)
    return tender


def advance_open_tenders(db: Session, now: datetime | None = None) -> list[int]:
    """open -> reveal once bidding_end has passed. Safe to run twice."""
    now = now or utcnow()
    ids = db.scalars(
        select(Tender.id).where(Tender.status == "open", Tender.bidding_end <= now)
    ).all()
    moved: list[int] = []
    for tender_id in ids:
        try:
            tender = get_tender(db, tender_id, lock=True)
            if tender.status == "open" and to_utc(tender.bidding_end) <= now:
                transition(tender, "reveal")
                db.commit()
                moved.append(tender_id)
                logger.info("tender %s moved to reveal", tender_id)
            else:
                db.rollback()
        except Exception:
            db.rollback()
            logger.exception("could not advance tender %s", tender_id)
    return moved


def complete_if_all_released(db: Session, tender: Tender) -> bool:
    """awarded -> completed when every milestone is released."""
    if tender.status != "awarded":
        return False
    milestones = tender.milestones
    if milestones and all(m.status == "released" for m in milestones):
        transition(tender, "completed")
        logger.info("tender %s completed", tender.id)
        return True
    return False


def _get_milestone(tender: Tender, position: int) -> Milestone:
    for m in tender.milestones:
        if m.position == position:
            return m
    raise NotFoundError("Milestone")


def approve_milestone(db: Session, tender_id: int, position: int) -> Milestone:
    tender = get_tender(db, tender_id, lock=True)
    milestone = _get_milestone(tender, position)
    if tender.status != "awarded":
        raise ConflictError("illegal_transition", "Milestones can be approved once awarded")
    if milestone.status == "approved":
        return milestone  # idempotent
    if milestone.status != "pending":
        raise ConflictError("illegal_transition", f"Milestone is already {milestone.status}")
    if position > 0 and tender.milestones[position - 1].status != "released":
        raise ConflictError("illegal_transition", "Approve the previous milestone first")
    milestone.status = "approved"
    milestone.approved_at = utcnow()
    db.commit()
    return milestone


def mark_milestone_released(
    db: Session, tender_id: int, position: int, release_tx: str | None, *, simulated: bool = False
) -> Milestone:
    tender = get_tender(db, tender_id, lock=True)
    milestone = _get_milestone(tender, position)
    if milestone.status == "released":
        if milestone.release_tx in (None, release_tx):
            return milestone  # idempotent
        raise ConflictError("illegal_transition", "Milestone was already released by another tx")
    if tender.status != "awarded":
        raise ConflictError("illegal_transition", "Milestones can be released once awarded")
    if milestone.status != "approved":
        raise ConflictError("illegal_transition", "Milestone must be approved before release")
    if position > 0 and tender.milestones[position - 1].status != "released":
        raise ConflictError("illegal_transition", "Release the previous milestone first")
    now = utcnow()
    milestone.status = "released"
    milestone.release_tx = release_tx
    milestone.released_at = now
    record_event(
        db,
        chain="cardano",
        event_type="simulated_milestone_released" if simulated else "milestone_released",
        tender_id=tender.id,
        tx_hash=release_tx,
        payload={"position": position, "amount_lovelace": milestone.amount_lovelace, "simulated": simulated},
    )
    complete_if_all_released(db, tender)
    db.commit()
    return milestone


def mark_refunded(db: Session, tender_id: int, refund_tx: str) -> Tender:
    """The escrow was returned to the buyer on Cardano: the tender is cancelled."""
    tender = get_tender(db, tender_id, lock=True)
    if tender.status == "cancelled":
        return tender
    from app.services.outcomes import record_cancelled, REASONS
    started = db.scalar(select(ChainEvent).where(ChainEvent.tender_id == tender.id, ChainEvent.event_type == "refund_started").order_by(ChainEvent.id.desc()).limit(1))
    reason = started.payload.get("reason") if started else None
    transition(tender, "cancelled")
    record_cancelled(db, tender.id, reason if reason in REASONS else "unknown")
    record_event(
        db,
        chain="cardano",
        event_type="escrow_refunded",
        tender_id=tender.id,
        tx_hash=refund_tx,
        payload={"budget_lovelace": tender.budget_lovelace},
    )
    db.commit()
    return tender
