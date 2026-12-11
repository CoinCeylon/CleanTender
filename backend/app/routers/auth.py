from typing import Annotated
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import AppError, ConflictError
from app.core.security import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.db.session import get_db
from app.models.user import User
from app.schemas.user import Token, UserCreate, UserLogin, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])
DbSession = Annotated[Session, Depends(get_db)]


# Fixed credentials are intentionally restricted to a disposable local demo database.
DEMO_USERS = (
    ("buyer@health.gov", "Demo Buyer", "buyer", "Hospital procurement (demo)"),
    ("vendor@apex.io", "Demo Vendor A", "vendor", "Apex Engineering (demo)"),
    ("vendor2@example.test", "Demo Vendor B", "vendor", "Second supplier (demo)"),
    ("auditor@transparency.org", "Demo Auditor", "auditor", "Independent audit (demo)"),
    ("admin@example.test", "Demo Administrator", "admin", "Horosyx (demo)"),
)
DEMO_EMAILS = {row[0] for row in DEMO_USERS}
DEMO_PASSWORD = "CleanTender2026!"


def seed_demo_users_if_empty(db: Session) -> None:
    """Idempotent seeding; never overwrite existing roles, passwords or wallet data."""
    if not settings.demo_accounts_enabled:
        return
    # Serialize startup/login requests so unique email inserts cannot race.
    if db.get_bind().dialect.name == "postgresql":
        from sqlalchemy import text
        db.execute(text("SELECT pg_advisory_xact_lock(634780113)"))
    for email, name, role, organization in DEMO_USERS:
        if db.scalar(select(User.id).where(User.email == email)) is None:
            db.add(User(email=email, full_name=name, role=role, organization=organization,
                        password_hash=hash_password(DEMO_PASSWORD), wallet_address=None))
    db.commit()


@router.post("/register", response_model=Token, status_code=status.HTTP_201_CREATED)
def register(user_in: UserCreate, db: DbSession, request: Request) -> Token:
    from app.core.profiles import selected_profile
    if selected_profile():
        from app.services.login_limits import enforce
        enforce(db,request.client.host if request.client else 'unknown', 'register:'+user_in.email)
    if user_in.role != "vendor":
        raise AppError(403, "forbidden", "Buyer and auditor accounts must be provisioned by an administrator")
    if user_in.email in DEMO_EMAILS:
        raise ConflictError("reserved_email", "This email is reserved for the local demonstration.")
    existing = db.scalar(select(User).where(User.email == user_in.email.lower()))
    if existing:
        raise ConflictError("email_exists", "A user with this email already exists")

    user = User(
        email=user_in.email.lower(),
        password_hash=hash_password(user_in.password),
        full_name=user_in.full_name.strip(),
        role=user_in.role,
        organization=user_in.organization.strip() if user_in.organization else None,
        wallet_address=user_in.wallet_address.strip() if user_in.wallet_address else None,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ConflictError("email_exists", "A user with this email already exists") from None
    db.refresh(user)

    user.last_login_at = datetime.now(UTC)
    token = create_access_token(user_id=user.id, role=user.role, email=user.email, session_version=user.session_version)
    db.flush()
    result = Token(access_token=token, user=UserOut.model_validate(user))
    db.commit()
    return result


@router.post("/login", response_model=Token)
def login(login_in: UserLogin, db: DbSession, request: Request) -> Token:
    from app.core.profiles import selected_profile
    if selected_profile():
        from app.services.login_limits import enforce
        enforce(db, request.client.host if request.client else 'unknown', login_in.email)
    if settings.demo_accounts_enabled:
        seed_demo_users_if_empty(db)
    elif login_in.email.strip().lower() in DEMO_EMAILS:
        raise AppError(403, "demo_disabled", "Demo accounts are disabled. Use an individually provisioned account.")
    user = db.scalar(select(User).where(User.email == login_in.email.strip().lower()).with_for_update())
    if not user or not user.is_active or not verify_password(login_in.password, user.password_hash):
        raise AppError(401, "invalid_credentials", "Invalid email or password")

    user.last_login_at = datetime.now(UTC)
    token = create_access_token(user_id=user.id, role=user.role, email=user.email, session_version=user.session_version)
    db.flush()
    result = Token(access_token=token, user=UserOut.model_validate(user))
    db.commit()
    return result


@router.get("/demo-profiles", include_in_schema=False)
def demo_profiles():
    if not settings.demo_accounts_enabled:
        raise AppError(404,"not_found","Demo profiles are unavailable.")
    return [{"role":role,"label":name,"email":email,"sub":org} for email,name,role,org in DEMO_USERS]

class DemoLogin(BaseModel):
    email: str = Field(max_length=255)

@router.post("/demo-login", response_model=Token, include_in_schema=False)
def demo_login(login_in: DemoLogin, db: DbSession, request: Request) -> Token:
    if not settings.demo_accounts_enabled or login_in.email.strip().lower() not in DEMO_EMAILS:
        raise AppError(404,"not_found","Demo sign-in is unavailable.")
    return login(UserLogin(email=login_in.email,password=DEMO_PASSWORD),db,request)

@router.get("/me", response_model=UserOut)
def me(current_user: Annotated[User, Depends(get_current_user)]) -> User:
    return current_user


@router.post("/seed", status_code=status.HTTP_200_OK)
def seed(db: DbSession) -> dict[str, str]:
    if not settings.demo_accounts_enabled:
        raise AppError(403, "forbidden", "Demo accounts are only available in development")
    seed_demo_users_if_empty(db)
    return {"status": "ok", "message": "Demo users seeded successfully"}
