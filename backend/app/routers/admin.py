from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select, or_, and_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import Principal, require_roles, require_admin, hash_password
from app.db.session import get_db
from app.models.bid_index import BidIndex
from app.models.chain_event import ChainEvent
from app.models.relay_job import RelayJob
from app.models.tender import Tender
from app.models.user import User
from app.models.milestone import Milestone
from app.schemas.user import UserCreate, UserOut
from app.core.security import public_tender_clause, is_private_tender
from app.core.errors import ConflictError
from sqlalchemy.exc import IntegrityError
from app.schemas.chain import RelayJobOut, SyncResult
from app.services import chain_sync, midnight, midnight_sync, relayer, readiness
from app.services import tender_lifecycle as lifecycle

router = APIRouter(prefix="/admin", tags=["admin"])
DbSession = Annotated[Session, Depends(get_db)]


@router.get("/overview")
def get_admin_overview(
    db: DbSession, principal: Annotated[Principal, Depends(require_admin)]
) -> dict[str, Any]:
    # Tenders, jobs and chain events are public audit data. Accounts are not.
    can_see_users = principal.role == "admin"
    # Counts
    total_tenders = db.scalar(select(func.count(Tender.id)).where(public_tender_clause() if principal.role == "auditor" else True)) or 0
    open_tenders = db.scalar(select(func.count(Tender.id)).where(Tender.status == "open")) or 0
    awarded_tenders = db.scalar(select(func.count(Tender.id)).where(Tender.status == "awarded")) or 0
    completed_tenders = db.scalar(select(func.count(Tender.id)).where(Tender.status == "completed")) or 0
    total_bids = db.scalar(select(func.count(BidIndex.id))) or 0
    total_escrow_lovelace = (
        db.scalar(
            select(func.sum(Tender.budget_lovelace)).where(
                Tender.status.in_(["open", "reveal", "awarded", "completed"])
            )
        )
        or 0
    )

    # Relay Jobs
    jobs = list(
        db.scalars(
            select(RelayJob).join(Tender, Tender.id == RelayJob.tender_id).where(public_tender_clause() if principal.role == "auditor" else True).order_by(RelayJob.id.desc()).limit(15)
        ).all()
    )

    # On-chain events
    events = list(
        db.scalars(
            select(ChainEvent).outerjoin(Tender, Tender.id == ChainEvent.tender_id).where(public_tender_clause() if principal.role == "auditor" else True).order_by(ChainEvent.observed_at.desc(), ChainEvent.id.desc()).limit(20)
        ).all()
    )

    # Users
    users = (
        list(db.scalars(select(User).order_by(User.id.desc()).limit(10)).all())
        if can_see_users
        else []
    )

    return {
        "health": {
            "database": "online",
            "worker": readiness.worker_status(),
            "cardano_preprod": "configured" if settings.blockfrost_project_id else "offline",
            "midnight_indexer": "configured" if settings.midnight_mode else "not used",
            "winner_source": "midnight" if settings.midnight_mode else "database",
            "worker_interval_sec": settings.worker_interval_seconds,
        },
        "stats": {
            "total_tenders": total_tenders,
            "open_tenders": open_tenders,
            "awarded_tenders": awarded_tenders,
            "completed_tenders": completed_tenders,
            "total_bids": total_bids,
            "total_escrow_ada": round(total_escrow_lovelace / 1_000_000, 2),
        },
        "relay_jobs": [
            {
                "id": j.id,
                "tender_id": j.tender_id,
                "status": j.status,
                "attempts": j.attempts,
                "last_error": j.last_error if principal.role == "admin" else None,
                "tx_hash": j.tx_hash,
                "updated_at": j.updated_at.isoformat() if j.updated_at else None,
            }
            for j in jobs
        ],
        "events": [
            {
                "id": e.id,
                "chain": e.chain,
                "event_type": e.event_type,
                "tender_id": e.tender_id,
                "tx_hash": e.tx_hash,
                "payload": {},
                "observed_at": e.observed_at.isoformat() if e.observed_at else None,
            }
            for e in events
        ],
        "users": [
            {
                "id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "role": u.role,
                "organization": u.organization,
                "created_at": u.created_at.isoformat() if u.created_at else None,
            }
            for u in users
        ],
    }


@router.post("/tenders/{tender_id}/sync", response_model=SyncResult, dependencies=[Depends(require_admin)])
def force_sync(tender_id: int, db: DbSession) -> SyncResult:
    if not settings.blockfrost_project_id:
        return SyncResult(tender_id=tender_id, status="unknown", actions=["blockfrost_not_configured"])
    actions = chain_sync.sync_one(db, tender_id)
    tender = lifecycle.get_tender(db, tender_id)
    return SyncResult(tender_id=tender_id, status=tender.status, actions=actions)


@router.post("/tenders/{tender_id}/relay", response_model=RelayJobOut, status_code=202, dependencies=[Depends(require_admin)])
def queue_relay(tender_id: int, db: DbSession, reconciled: bool = False) -> RelayJob:
    if settings.profile == "test":
        from app.core.errors import AppError
        raise AppError(409,"test_only","External relay is disabled in test mode.")
    return relayer.queue_job_for_admin(db, tender_id, reconciled=reconciled)


@router.post("/tenders/{tender_id}/midnight-sync", response_model=SyncResult, dependencies=[Depends(require_admin)])
def force_midnight_sync(tender_id: int, db: DbSession) -> SyncResult:
    """Read the tender's Midnight contract now and refresh its bid list."""
    tender = lifecycle.get_tender(db, tender_id)
    try:
        actions = midnight_sync.sync_tender(db, tender)
    except midnight.MidnightReadError as exc:
        return SyncResult(tender_id=tender_id, status=tender.status, actions=[f"error: {exc}"])
    return SyncResult(tender_id=tender_id, status=tender.status, actions=actions or ["no_changes"])


@router.get("/users", response_model=list[UserOut], dependencies=[Depends(require_admin)])
def list_users(db: DbSession, offset: int = 0) -> list[User]:
    return list(db.scalars(select(User).order_by(User.id.desc()).offset(max(offset, 0)).limit(100)).all())


@router.post("/users", response_model=UserOut, status_code=201, dependencies=[Depends(require_admin)])
def provision_user(body: UserCreate, db: DbSession, who: Annotated[Principal, Depends(require_admin)]) -> User:
    user = User(email=body.email, password_hash=hash_password(body.password), full_name=body.full_name.strip(), role=body.role, organization=body.organization, wallet_address=body.wallet_address)
    db.add(user)
    try:
        db.flush()
        from app.routers.accounts import audit
        audit(db,user.id,who.user_id,"account_created","Administrator provisioned account.")
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("email_exists", "An account already uses this email") from exc
    db.refresh(user)
    return user


@router.get("/audit-queue")
def audit_queue(db: DbSession, who: Annotated[Principal, Depends(require_roles("auditor"))], offset: int = Query(0,ge=0), limit: int = Query(200,ge=1,le=200)) -> dict[str, Any]:
    assigned = Tender.assigned_auditor_id == who.user_id
    if settings.auditor_user_id and who.user_id == settings.auditor_user_id:
        assigned = or_(assigned, and_(Tender.assigned_auditor_id.is_(None), Tender.escrow_version == 2))
    rows = db.execute(select(Tender.id, Tender.title, Milestone.position, Milestone.amount_lovelace, (Tender.assigned_auditor_id == who.user_id).label("contract_access")).join(Milestone, Milestone.tender_id == Tender.id).where(assigned, Tender.creator_id != who.user_id, Tender.status == "awarded", Tender.escrow_version == 2, Milestone.status == "approved", Milestone.auditor_approved_at.is_(None)).order_by(Tender.id, Milestone.position).offset(offset).limit(limit)).all()
    return {"authorized": True, "items": [dict(row._mapping) for row in rows]}
