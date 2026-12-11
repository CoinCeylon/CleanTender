from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.models.delivery import Delivery

from app.core.security import ensure_can_view, get_principal, Principal, ensure_can_manage, require_buyer, require_auditor
from app.db.session import get_db
from app.models.milestone import Milestone
from app.schemas.milestone import ReleasedRequest
from app.schemas.tender import MilestoneOut
from app.services import tender_lifecycle as lifecycle, chain_actions
from app.core.errors import AppError
from app.services import auditor_assignment
from datetime import UTC, datetime

router = APIRouter(prefix="/tenders/{tender_id}/milestones", tags=["milestones"])
DbSession = Annotated[Session, Depends(get_db)]
Buyer = Annotated[Principal, Depends(require_buyer)]


@router.get("", response_model=list[MilestoneOut])
def list_milestones(tender_id: int, db: DbSession, who: Annotated[Principal, Depends(get_principal)]) -> list[Milestone]:
    tender = lifecycle.get_tender(db, tender_id)
    ensure_can_view(who, tender)
    return list(tender.milestones)


@router.post("/{position}/approve", response_model=MilestoneOut)
def approve(tender_id: int, position: int, db: DbSession, who: Buyer) -> Milestone:
    tender = lifecycle.get_tender(db, tender_id)
    ensure_can_manage(who, tender.creator_id)
    if tender.escrow_version == 2 and (who.role != "buyer" or who.user_id != tender.creator_id):
        raise AppError(403, "buyer_required", "Only the tender's buyer may approve V2 milestones.")
    if tender.winning_vendor_id is not None:
        tender = lifecycle.get_tender(db, tender_id, lock=True)
        m = lifecycle._get_milestone(tender, position)
        latest = db.scalar(select(Delivery).where(Delivery.milestone_id==m.id).order_by(Delivery.id.desc()).limit(1))
        if m.status == 'approved':
            return m
        if not latest or latest.status != 'submitted':
            raise AppError(409, 'delivery_required', 'Review a submitted supplier delivery before approving.')
        latest.status='accepted'
    return lifecycle.approve_milestone(db, tender_id, position)


@router.post("/{position}/released", response_model=MilestoneOut)
def released(
    tender_id: int, position: int, body: ReleasedRequest, db: DbSession, who: Buyer
) -> Milestone:
    ensure_can_manage(who, lifecycle.get_tender(db, tender_id).creator_id)
    tender = lifecycle.get_tender(db, tender_id, lock=True)
    if tender.escrow_version == 2:
        if who.role != "buyer" or who.user_id != tender.creator_id:
            raise AppError(403,"buyer_required","Only the buyer may record a V2 demo payment.")
        if not lifecycle._get_milestone(tender,position).auditor_approved_at:
            raise AppError(409,"auditor_required","The assigned auditor must authorize the milestone first.")
    from app.services.integrity import require_payment_clear
    require_payment_clear(db,tender.id)
    from app.core.config import settings
    if settings.profile == "test":
        raise AppError(409,"use_simulation","Use the simulated payment action instead of recording a transaction hash.")
    if chain_actions.escrow_is_real(db, tender):
        raise AppError(409, "chain_verification_required", "Real payments must use Pay on Cardano or verified chain synchronization.")
    return lifecycle.mark_milestone_released(db, tender_id, position, body.release_tx)


@router.post("/{position}/audit", response_model=MilestoneOut)
def audit(tender_id: int, position: int, db: DbSession, who: Annotated[Principal, Depends(require_auditor)]) -> Milestone:
    tender = lifecycle.get_tender(db, tender_id, lock=True)
    if who.role != "auditor" or not auditor_assignment.can_audit(tender, who.user_id):
        raise AppError(403, "auditor_required", "Only the independent auditor assigned to this tender can authorize payment.")
    if tender.creator_id == who.user_id or tender.status != "awarded":
        raise AppError(409, "invalid_audit", "Only an awarded tender can be audited by a separate auditor.")
    milestone = lifecycle._get_milestone(tender, position)
    if milestone.status != "approved":
        raise AppError(409, "buyer_required", "Buyer must approve the milestone first.")
    if tender.assigned_auditor_id is None:
        auditor_assignment.assign(db, tender, legacy=True)
    if milestone.auditor_approved_at is None:
        milestone.auditor_approved_at = datetime.now(UTC)
        from app.services.chain_events import record_event
        record_event(db, chain="cardano", event_type="milestone_auditor_authorized", tender_id=tender_id, tx_hash=None, payload={"position": position, "auditor_user_id": who.user_id})
        db.commit()
    return milestone


from pydantic import BaseModel, ConfigDict, Field
class ReviewRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    reason: str = Field(min_length=5, max_length=1000)

@router.post("/{position}/request-changes", response_model=MilestoneOut)
def request_changes(tender_id: int, position: int, body: ReviewRequest, db: DbSession, who: Annotated[Principal, Depends(require_auditor)]) -> Milestone:
    tender = lifecycle.get_tender(db,tender_id,lock=True)
    if who.role != "auditor" or not auditor_assignment.can_audit(tender,who.user_id):
        raise AppError(403,"auditor_required","Only the assigned independent auditor can request changes.")
    m = lifecycle._get_milestone(tender,position)
    if tender.status != "awarded" or m.status != "approved" or m.auditor_approved_at is not None:
        raise AppError(409,"invalid_review","Changes may only be requested before audit authorization.")
    if tender.winning_vendor_id is not None:
        d = db.scalar(select(Delivery).where(Delivery.milestone_id==m.id).order_by(Delivery.id.desc()).limit(1))
        if d:
            d.status='returned';d.feedback=body.reason
    m.status="pending";m.approved_at=None;m.review_note=body.reason;m.review_requested_at=datetime.now(UTC)
    db.commit();db.refresh(m);return m


@router.post("/{position}/simulate-payment", response_model=MilestoneOut)
def simulate_payment(tender_id:int,position:int,db:DbSession,who:Buyer):
    from app.services.simulation import pay
    return pay(db,lifecycle.get_tender(db,tender_id,lock=True),position,who)
