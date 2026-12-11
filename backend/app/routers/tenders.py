from typing import Annotated
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, or_, and_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import public_tender_clause, is_private_tender
from app.core.errors import AppError
from app.core.security import Principal, ensure_can_manage, ensure_can_view, get_principal, require_buyer
from app.db.session import get_db
from app.models.tender import Tender
from app.models.relay_job import RelayJob
from app.schemas.tender import (
    PublishRequest,
    TenderCreate,
    TenderDetail,
    TenderOut,
    TenderPatch,
)
from app.services import auto_open, chain_actions, settlement, auditor_assignment
from app.services import tender_lifecycle as lifecycle

router = APIRouter(prefix="/tenders", tags=["tenders"])
DbSession = Annotated[Session, Depends(get_db)]
Buyer = Annotated[Principal, Depends(require_buyer)]
Viewer = Annotated[Principal, Depends(get_principal)]


def _owned(db: Session, tender_id: int, who: Principal) -> None:
    ensure_can_manage(who, lifecycle.get_tender(db, tender_id).creator_id)


@router.post("", response_model=TenderDetail, status_code=201)
def create_tender(data: TenderCreate, db: DbSession, who: Buyer) -> Tender:
    if who.role != "buyer" or who.user_id is None:
        raise AppError(403,"buyer_required","Only a signed-in buyer can create a tender.")
    return lifecycle.create_tender(db, data, creator_id=who.user_id)


@router.get("", response_model=list[TenderOut])
def list_tenders(
    db: DbSession,
    who: Viewer,
    status: str | None = Query(
        default=None, pattern="^(draft|open|reveal|awarded|completed|cancelled)$"
    ),
    category: str | None = Query(default=None, max_length=80),
    creator_id: int | None = Query(default=None, ge=1, description="Only tenders made by this buyer"),
    assigned_auditor_id: int | None = Query(default=None, ge=1),
    include_drafts: bool = False,
    include_outcomes: bool = False,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    q: str | None = Query(default=None, max_length=160),
    phase: str | None = Query(default=None, pattern="^(draft|open|reveal|waiting|awarded|completed|cancelled)$"),
    sort: str = Query(default="recent", pattern="^(recent|deadline|budget)$"),
) -> list[TenderOut]:
    stmt = select(Tender)
    if creator_id is not None:
        stmt = stmt.where(Tender.creator_id == creator_id)
    elif not (include_drafts and who.role == "admin"):
        # The public list shows published tenders only; drafts appear under the buyer's own list.
        stmt = stmt.where(public_tender_clause())
    if creator_id is not None and not (who.role == "admin" or (who.role == "buyer" and who.user_id == creator_id)):
        stmt = stmt.where(public_tender_clause())
    if assigned_auditor_id is not None:
        if who.role != "admin" and not (who.role == "auditor" and who.user_id == assigned_auditor_id):
            raise AppError(403,"forbidden","Only your own audit assignments are available.")
        assigned = Tender.assigned_auditor_id == assigned_auditor_id
        if settings.auditor_user_id == assigned_auditor_id:
            assigned = or_(assigned,and_(Tender.assigned_auditor_id.is_(None),Tender.escrow_version == 2))
        stmt = stmt.where(assigned)
    if status:
        stmt = stmt.where(Tender.status == status)
    if category:
        stmt = stmt.where(Tender.category == category)
    if q and q.strip():
        term = q.strip().lower()
        from sqlalchemy import func
        stmt = stmt.where(or_(func.lower(Tender.title).contains(term, autoescape=True),
                              func.lower(Tender.description).contains(term, autoescape=True),
                              func.lower(Tender.category).contains(term, autoescape=True)))
    if phase:
        now = datetime.now(UTC)
        live = Tender.status.in_(("open", "reveal"))
        if phase == "open":
            stmt = stmt.where(Tender.status == "open", Tender.bidding_end > now, Tender.reveal_end > now)
        elif phase == "reveal":
            stmt = stmt.where(live, Tender.reveal_end > now, or_(Tender.status == "reveal", Tender.bidding_end <= now))
        elif phase == "waiting":
            stmt = stmt.where(live, Tender.reveal_end <= now)
        else:
            stmt = stmt.where(Tender.status == phase)
    if sort == "deadline":
        stmt = stmt.order_by(Tender.bidding_end.asc(), Tender.id.desc())
    elif sort == "budget":
        stmt = stmt.order_by(Tender.budget_lovelace.desc(), Tender.id.desc())
    else:
        stmt = stmt.order_by(Tender.created_at.desc(), Tender.id.desc())
    stmt = stmt.limit(limit).offset(offset)
    rows = list(db.scalars(stmt).all())
    from app.services.outcomes import snapshot
    return [TenderOut.model_validate(t).model_copy(update={"outcome":snapshot(db,t)}) if include_outcomes and t.status == "cancelled" else TenderOut.model_validate(t) for t in rows]


@router.get("/{tender_id}", response_model=TenderDetail)
def get_tender(tender_id: int, db: DbSession, who: Viewer) -> Tender:
    tender = lifecycle.get_tender(db, tender_id)
    ensure_can_view(who, tender)
    return tender


@router.patch("/{tender_id}", response_model=TenderDetail)
def patch_tender(tender_id: int, patch: TenderPatch, db: DbSession, who: Buyer) -> Tender:
    _owned(db, tender_id, who)
    return lifecycle.update_draft(db, tender_id, patch)


@router.post("/{tender_id}/publish", response_model=TenderDetail)
def publish_tender(tender_id: int, body: PublishRequest, db: DbSession, who: Buyer) -> Tender:
    _owned(db, tender_id, who)
    if who.role != "admin" and (settings.midnight_mode or body.escrow_tx or body.midnight_contract):
        raise AppError(403, "chain_verification_required", "Use automatic opening; only an administrator may recover real chain references.")
    return lifecycle.publish(db, tender_id, body.escrow_tx, body.midnight_contract, body.escrow_version)


@router.post("/{tender_id}/cancel", response_model=TenderDetail)
def cancel_tender(tender_id: int, db: DbSession, who: Buyer) -> Tender:
    _owned(db, tender_id, who)
    tender = lifecycle.get_tender(db, tender_id, lock=True)
    locked = tender.status in ("open", "reveal") and chain_actions.escrow_is_real(db, tender)
    return lifecycle.cancel(db, tender_id, escrow_locked=locked, operator=who.role == "admin")


def _open_state(state: auto_open.OpenState) -> dict[str, object]:
    message = None
    if state.error:
        message = ("Opening preflight blocked this attempt before command launch. Ask the operator to check deadlines, Blockfrost and any earlier attempts." if state.preflight_blocked else "Opening requires operator reconciliation. If deadlines must change, the operator must reconcile and reset the failed draft before editing.")
    return {"state": state.state, "error": message, "since": state.since, "preflight_blocked": state.preflight_blocked}


@router.get("/{tender_id}/auto-open")
def auto_open_status(tender_id: int, db: DbSession, who: Viewer) -> dict[str, object]:
    """Progress of the one-click opening: idle | queued | running | failed | done."""
    tender = lifecycle.get_tender(db, tender_id)
    ensure_can_view(who, tender)
    return _open_state(auto_open.state_of(db, tender))


@router.post("/{tender_id}/auto-open", status_code=202)
def auto_open_start(tender_id: int, db: DbSession, who: Buyer) -> dict[str, object]:
    """Deploy on Midnight, lock the Cardano escrow and open bidding, in the background."""
    _owned(db, tender_id, who)
    return _open_state(auto_open.request(db, lifecycle.get_tender(db, tender_id, lock=True)))


def _action(state: chain_actions.ActionState) -> dict[str, object]:
    # Command output may contain paths, service configuration and private diagnostics.
    message = "Transaction outcome requires operator reconciliation. Do not retry blindly." if state.error else None
    return {"state": state.state, "error": message, "position": state.position}


@router.get("/{tender_id}/outcome")
def tender_outcome(tender_id: int, db: DbSession, who: Viewer):
    from app.services.outcomes import snapshot
    tender = lifecycle.get_tender(db,tender_id)
    ensure_can_view(who,tender)
    return snapshot(db,tender)


@router.get("/{tender_id}/actions")
def tender_actions(tender_id: int, db: DbSession, who: Viewer) -> dict[str, object]:
    """What the tender page needs for its Cardano buttons, and their progress."""
    tender = lifecycle.get_tender(db, tender_id)
    ensure_can_view(who, tender)
    from app.services.simulation import is_simulated
    from app.services.integrity import payment_held
    return {
        "can_audit": who.role == "auditor" and auditor_assignment.can_audit(tender, who.user_id),
        "escrow_locked": chain_actions.escrow_is_real(db, tender),
        "no_winner": chain_actions.no_winner(db, tender),
        "finality_pending": tender.status == "reveal" and chain_actions.finality_pending(db,tender),
        "refund_request_blocked": db.scalar(select(RelayJob.id).where(RelayJob.tender_id == tender_id, RelayJob.status.in_(("pending","running","done"))).limit(1)) is not None,
        "revealed_bids": chain_actions.revealed_count(db, tender_id) if datetime.now(UTC) >= lifecycle.to_utc(tender.bidding_end) else 0,
        "refund_enabled": chain_actions.enabled("refund"),
        "release_enabled": chain_actions.enabled("release"),
        "simulated_payment": settings.profile == "test" and is_simulated(db,tender),
        "payment_held": tender.status == "awarded" and payment_held(db,tender.id),
        "payment_plan_mismatch": tender.status == "awarded" and settlement.payment_mismatch(tender),
        "refund": _action(chain_actions.state_of(db, tender, "refund")),
        "release": _action(chain_actions.state_of(db, tender, "release")),
    }


@router.post("/{tender_id}/refund", status_code=202)
def refund_tender(tender_id: int, db: DbSession, who: Buyer) -> dict[str, object]:
    """Cancel the tender and return the escrow to the buyer on Cardano (no winner set yet)."""
    _owned(db, tender_id, who)
    return _action(chain_actions.request_refund(db, lifecycle.get_tender(db, tender_id, lock=True), operator=who.role == "admin"))


@router.post("/{tender_id}/milestones/{position}/pay", status_code=202)
def pay_milestone(tender_id: int, position: int, db: DbSession, who: Buyer) -> dict[str, object]:
    """Pay an approved milestone from the escrow to the winner on Cardano."""
    _owned(db, tender_id, who)
    tender = lifecycle.get_tender(db, tender_id, lock=True)
    if tender.escrow_version == 2 and (who.role != "buyer" or who.user_id != tender.creator_id):
        raise AppError(403,"buyer_required","Only the tender buyer can initiate a V2 payment.")
    return _action(chain_actions.request_release(db, tender, position))
