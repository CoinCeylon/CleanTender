"""Persistent account assignment for managed-wallet escrows (not wallet custody)."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.errors import AppError
from app.models.tender import Tender
from app.models.user import User


def _eligible(user, tender):
    return user is not None and user.role == "auditor" and getattr(user, "is_active", True) is not False and user.id != tender.creator_id


def legacy_id(tender):
    # Only previously opened/queued escrows may use the old operator-configured mapping.
    return (settings.auditor_user_id or None) if tender.escrow_version == 2 else None


def effective_id(tender):
    return tender.assigned_auditor_id or legacy_id(tender)


def assign(db: Session, tender: Tender, *, legacy: bool = False) -> int:
    if tender.assigned_auditor_id is not None:
        user = db.get(User, tender.assigned_auditor_id)
        if not _eligible(user, tender):
            raise AppError(409, "auditor_unavailable", "Assigned auditor is no longer eligible. Contact an administrator; do not change an existing escrow's signer.")
        return user.id
    if legacy:
        user = db.get(User, settings.auditor_user_id) if settings.auditor_user_id else None
        if not _eligible(user, tender):
            raise AppError(409, "legacy_auditor_unresolved", "This opening predates automatic assignment. An administrator must recover the original auditor account before continuing.")
    else:
        # Lock eligible account rows in stable order to serialize simultaneous assignments.
        candidates = db.scalars(select(User).where(User.role == "auditor", User.is_active.is_(True), User.id != tender.creator_id if tender.creator_id is not None else True).order_by(User.id).with_for_update()).all()
        if not candidates:
            raise AppError(409, "no_auditor_available", "No independent auditor account is available. An administrator must provision one in the admin dashboard.")
        loads = dict(db.execute(select(Tender.assigned_auditor_id, func.count(Tender.id)).where(Tender.assigned_auditor_id.in_([u.id for u in candidates]), Tender.status.in_(["draft", "open", "reveal", "awarded"])).group_by(Tender.assigned_auditor_id)).all())
        user = min(candidates, key=lambda u: (loads.get(u.id, 0), u.id))
    tender.assigned_auditor_id = user.id
    db.flush()
    return user.id


def can_audit(tender, user_id: int | None) -> bool:
    return tender.escrow_version == 2 and user_id is not None and user_id == effective_id(tender) and user_id != tender.creator_id
