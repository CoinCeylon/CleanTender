"""Account management. Never expose pre-award account-to-bid associations."""
from typing import Annotated, Literal
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select, func, or_, text
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.core.security import Principal, require_admin, get_current_user, hash_password, verify_password
from app.core.errors import AppError, ConflictError, NotFoundError
from app.core.config import settings
from app.db.session import get_db
from app.models.user import User
from app.models.tender import Tender
from app.models.account_audit import AccountAudit
from app.schemas.user import UserOut, UserCreate, RoleType
from app.routers.auth import DEMO_EMAILS

router = APIRouter(tags=['accounts'])
DB = Annotated[Session, Depends(get_db)]
Admin = Annotated[Principal, Depends(require_admin)]
Self = Annotated[User, Depends(get_current_user)]

class ProfileEdit(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    full_name: str = Field(min_length=2, max_length=255)
    organization: str | None = Field(default=None, max_length=255)

class AccountEdit(ProfileEdit):
    email: str = Field(max_length=255)
    role: RoleType
    is_active: bool
    reason: str = Field(min_length=3, max_length=300)
    @field_validator('email')
    @classmethod
    def email_format(cls, v):
        return UserCreate.validate_email(v)

class PasswordReset(BaseModel):
    model_config = ConfigDict(extra='forbid')
    new_password: str = Field(min_length=12, max_length=128)
    reason: str = Field(min_length=3, max_length=300)

class PasswordChange(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


def audit(db, target, actor, action, detail):
    db.add(AccountAudit(target_id=target, actor_id=actor, action=action, detail=detail))


def get_user(db, uid, lock=False):
    q = select(User).where(User.id == uid)
    u = db.scalar(q.with_for_update() if lock else q)
    if not u: raise NotFoundError('Account')
    return u


def account_lock(db):
    if db.get_bind().dialect.name == 'postgresql':
        db.execute(text('SELECT pg_advisory_xact_lock(634780114)'))


def linked_tenders(uid):
    assigned = Tender.assigned_auditor_id == uid
    if settings.auditor_user_id == uid:
        assigned = or_(assigned, (Tender.assigned_auditor_id.is_(None) & (Tender.escrow_version == 2)))
    return or_(Tender.creator_id == uid, assigned, Tender.winning_vendor_id == uid)

@router.get('/admin/account-directory')
def directory(db: DB, who: Admin, q: str = Query('', max_length=255), role: RoleType | None = None, state: Literal['active','suspended'] | None = None, offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100)):
    filters = []
    if q.strip():
        term = q.strip().replace('\\','\\\\').replace('%','\\%').replace('_','\\_')
        filters.append(or_(*(c.ilike(f'%{term}%', escape='\\') for c in (User.full_name, User.email, User.organization))))
    if role: filters.append(User.role == role)
    if state: filters.append(User.is_active == (state == 'active'))
    total = db.scalar(select(func.count(User.id)).where(*filters)) or 0
    active = db.scalar(select(func.count(User.id)).where(User.is_active.is_(True))) or 0
    all_count = db.scalar(select(func.count(User.id))) or 0
    users = db.scalars(select(User).where(*filters).order_by(User.id.desc()).offset(offset).limit(limit)).all()
    return {'items':[UserOut.model_validate(u) for u in users], 'total':total, 'active':active, 'suspended':all_count-active, 'all_count':all_count}

@router.get('/admin/users/{uid}')
def detail(uid: int, db: DB, who: Admin):
    u = get_user(db, uid)
    tenders = db.scalars(select(Tender).where(linked_tenders(uid)).order_by(Tender.id.desc()).limit(100)).all()
    history = db.scalars(select(AccountAudit).where(AccountAudit.target_id == uid).order_by(AccountAudit.id.desc()).limit(100)).all()
    return {'user':UserOut.model_validate(u), 'tenders':[{'id':t.id,'title':t.title,'status':t.status} for t in tenders], 'history':[{'id':h.id,'actor_id':h.actor_id,'action':h.action,'detail':h.detail,'created_at':h.created_at} for h in history]}

@router.patch('/admin/users/{uid}', response_model=UserOut)
def edit(uid: int, body: AccountEdit, db: DB, who: Admin):
    account_lock(db)
    u = get_user(db, uid, True)
    role_change = u.role != body.role
    suspension = u.is_active and not body.is_active
    if (role_change or suspension) and who.user_id == uid:
        raise ConflictError('self_lockout','You cannot suspend yourself or change your own role.')
    if role_change or suspension:
        if u.role == 'admin' and u.is_active and not db.scalar(select(func.count(User.id)).where(User.role=='admin',User.is_active.is_(True),User.id!=uid)):
            raise ConflictError('last_admin','Keep at least one active administrator.')
        if db.scalar(select(Tender.id).where(linked_tenders(uid),Tender.status.in_(['draft','open','reveal','awarded'])).limit(1)) is not None:
            raise ConflictError('active_responsibilities','This account has active procurement responsibilities. Complete or safely resolve them first.')
    if body.email != u.email and (body.email in DEMO_EMAILS or u.email in DEMO_EMAILS):
        raise ConflictError('reserved_email','Demo account email addresses cannot be changed or reused.')
    if role_change and u.role == 'vendor':
        # No identity-to-bid mapping exists; cannot prove an individual vendor has no active receipt.
        if db.scalar(select(Tender.id).where(Tender.status.in_(['open','reveal'])).limit(1)) is not None:
            raise ConflictError('active_bidding','Vendor role changes are blocked while bidding or reveals are active.')
    if suspension and u.role == 'vendor' and db.scalar(select(Tender.id).where(Tender.status.in_(['open','reveal'])).limit(1)) is not None:
        raise ConflictError('active_bidding','Vendor suspension is blocked during active bidding or reveals to avoid stranding anonymous bids.')
    fields = [k for k in ('full_name','organization','email','role','is_active') if getattr(u,k)!=getattr(body,k)]
    if not fields: return u
    if any(k in fields for k in ('email','role','is_active')): u.session_version += 1
    for k in fields: setattr(u,k,getattr(body,k))
    audit(db,uid,who.user_id,'account_updated',f"Changed: {', '.join(fields)}. Reason: {body.reason}")
    try: db.commit()
    except IntegrityError:
        db.rollback(); raise ConflictError('email_exists','Email is already in use.') from None
    db.refresh(u); return u

@router.post('/admin/users/{uid}/reset-password')
def reset_password(uid: int, body: PasswordReset, db: DB, who: Admin):
    u = get_user(db,uid,True)
    u.password_hash=hash_password(body.new_password); u.session_version+=1
    audit(db,uid,who.user_id,'password_reset','Administrator reset password. Reason: '+body.reason)
    db.commit(); return {'status':'ok'}

@router.patch('/auth/me', response_model=UserOut)
def edit_self(body: ProfileEdit, db: DB, current: Self):
    u=get_user(db,current.id,True)
    u.full_name=body.full_name;u.organization=body.organization
    audit(db,u.id,u.id,'profile_updated','Updated own profile.')
    db.commit();db.refresh(u);return u

@router.post('/auth/change-password')
def change_password(body: PasswordChange, db: DB, current: Self):
    u=get_user(db,current.id,True)
    if not verify_password(body.current_password,u.password_hash):
        raise AppError(400,'invalid_password','Current password is incorrect.')
    u.password_hash=hash_password(body.new_password);u.session_version+=1
    audit(db,u.id,u.id,'password_changed','Changed own password.')
    db.commit();return {'status':'ok'}

@router.post('/auth/logout-all')
def logout_all(db: DB, current: Self):
    u=get_user(db,current.id,True);u.session_version+=1;db.commit();return {'status':'ok'}
