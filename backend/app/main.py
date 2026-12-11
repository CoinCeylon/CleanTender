import logging
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from starlette.responses import Response

from app.core.config import settings
from app.core.profiles import bind_database
from app.core.errors import AppError, register_exception_handlers
from app.db.session import engine
from app.services.readiness import missing_schema
from app.routers import admin, auth, bids, documents, events, milestones, tenders, accounts, contracts, nexus, apex, trust_report, workspace, integrity

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("app.access")

from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app):
    bind_database(engine)
    yield

app = FastAPI(title="CleanTender API", version="1.0.3", lifespan=lifespan)
register_exception_handlers(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def access_log(request: Request, call_next):  # noqa: ANN001, ANN201
    start = time.perf_counter()
    response: Response = await call_next(request)
    if request.headers.get("authorization") or request.url.path.endswith("/trust-report") or request.url.path.startswith(("/auth", "/admin", "/my", "/contracts", "/internal", "/config")):
        response.headers["Cache-Control"] = "no-store"
    # Method, path and status only: never headers, query strings or bodies.
    logger.info(
        "%s %s -> %s (%.0f ms)",
        request.method,
        request.url.path,
        response.status_code,
        (time.perf_counter() - start) * 1000,
    )
    return response


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "cleantender-api"}


@app.get("/config/chain")
def chain_config() -> dict[str, object]:
    """Tells the frontend where sealed bids live, so it shows the right forms."""
    return {
        "profile": settings.profile,
        "winner_source": "midnight" if settings.midnight_mode else "database",
        "escrow_wallet_mode": "platform_managed_testnet",
        "placeholders_allowed": settings.placeholders_allowed,
        "auto_open": bool(settings.open_tender_command.strip()),
        "refund": bool(settings.refund_command.strip()),
        "release": bool(settings.release_command.strip()),
        "midnight_web_bidding": bool(
            settings.midnight_mode and settings.midnight_bid_command.strip() and settings.midnight_reveal_command.strip()
        ),
        "midnight_cutoff_minutes": settings.midnight_cutoff_minutes,
        "demo_accounts_enabled": settings.demo_accounts_enabled,
    }


@app.get("/ready")
def ready() -> dict[str, str]:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            missing = missing_schema(conn)
    except Exception as exc:
        raise AppError(503, "database_unavailable", "Database is not reachable") from exc
    if missing:
        raise AppError(503, "migration_required", "Database schema is outdated. Run python apply_migrations.py from backend.")
    return {"status": "ready"}


for module in (auth, tenders, milestones, documents, bids, events, admin, accounts, contracts, nexus, apex, trust_report, workspace, integrity):
    app.include_router(module.router)
