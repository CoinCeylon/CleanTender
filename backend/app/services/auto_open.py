"""One-click "Open bidding": the worker runs blockchain/scripts/open-tender.mjs for the buyer.

That script deploys the tender's Midnight contract (Midnight mode), locks the budget in the
Cardano escrow and publishes the tender through the API, so nobody types contract addresses or
transaction hashes.

Progress is kept as chain_events rows on the tender (no extra table):
    open_requested -> open_started -> (tender becomes 'open')  or  open_failed {error}
The script runs for minutes, so the worker starts it in the background and checks it each loop.

Enable with OPEN_TENDER_COMMAND, e.g.  node open-tender.mjs {tender}
(run in RELAYER_WORKDIR = blockchain/scripts).
"""

import logging
import os
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import AppError, ConflictError
from app.core.process import CommandFailedToStart, build_argv, read_diagnostic_log, safe_diagnostic
from app.models.chain_event import ChainEvent
from app.models.tender import Tender
from app.services.chain_events import record_event

logger = logging.getLogger(__name__)

REQUESTED, STARTED, FAILED = "open_requested", "open_started", "open_failed"
RESET = "open_reset"
EVENTS = (REQUESTED, STARTED, FAILED, RESET)
MIN_LEAD = timedelta(minutes=10)  # open-tender.mjs refuses tighter deadlines


def enabled() -> bool:
    return bool(settings.open_tender_command.strip())


@dataclass(frozen=True)
class OpenState:
    state: str  # idle | queued | running | failed | done
    error: str | None = None
    since: datetime | None = None
    preflight_blocked: bool = False


def _latest(db: Session, tender_id: int) -> ChainEvent | None:
    return db.scalars(
        select(ChainEvent)
        .where(ChainEvent.tender_id == tender_id, ChainEvent.event_type.in_(EVENTS))
        .order_by(ChainEvent.observed_at.desc(), ChainEvent.id.desc())
        .limit(1)
    ).first()


def state_of(db: Session, tender: Tender) -> OpenState:
    if tender.status != "draft":
        return OpenState("done")
    ev = _latest(db, tender.id)
    if ev is None or ev.event_type == RESET:
        return OpenState("idle")
    if ev.event_type == FAILED:
        return OpenState("failed", str(ev.payload.get("error") or "unknown error"), ev.observed_at, ev.payload.get("preflight_blocked") is True)
    return OpenState("queued" if ev.event_type == REQUESTED else "running", None, ev.observed_at)


def request(db: Session, tender: Tender) -> OpenState:
    """Buyer clicked "Open bidding automatically". Caller has checked ownership."""
    if not enabled():
        raise AppError(409, "auto_open_disabled", "Automatic opening is not set up (OPEN_TENDER_COMMAND).")
    if not settings.midnight_mode:
        raise AppError(409, "midnight_required", "Real automatic opening requires WINNER_SOURCE=midnight.")
    if tender.status != "draft":
        raise ConflictError("illegal_transition", f"The tender is already {tender.status}.")
    from app.services.settlement import minimum_bid
    try:
        minimum_bid([m.amount_lovelace for m in tender.milestones])
    except ValueError as exc:
        raise AppError(422, "invalid_plan", str(exc)) from exc
    from app.services import auditor_assignment
    current = state_of(db, tender)
    if current.state in ("queued", "running"):
        return current
    from app.services.tender_lifecycle import to_utc
    lead = MIN_LEAD + timedelta(minutes=settings.midnight_cutoff_minutes if settings.midnight_mode else 0)
    if settings.midnight_mode and to_utc(tender.reveal_end) - to_utc(tender.bidding_end) <= timedelta(minutes=settings.midnight_cutoff_minutes):
        raise AppError(422, "reveal_too_short", "Reveal period must be longer than the online cutoff.")
    if to_utc(tender.bidding_end) - datetime.now(UTC) < lead:
        raise AppError(
            422,
            "deadline_too_close",
            f"Bidding must remain open for at least {int(lead.total_seconds() / 60)} minutes before deployment. "
            "edit the deadlines first.",
        )
    auditor_id = auditor_assignment.assign(db, tender, legacy=current.state == "failed")
    record_event(db, chain="cardano", event_type=REQUESTED, tender_id=tender.id, tx_hash=None, payload={"assigned_auditor_id": auditor_id})
    db.commit()
    return state_of(db, tender)


# ---------------------------------------------------------------- worker side

@dataclass
class _Run:
    proc: subprocess.Popen
    log_path: str
    started: datetime


_running: dict[int, _Run] = {}


def _fail(db: Session, tender_id: int, error: str, *, preflight_blocked: bool = False) -> None:
    record_event(
        db, chain="cardano", event_type=FAILED, tender_id=tender_id, tx_hash=None,
        payload={"error": safe_diagnostic(error)[:600], "preflight_blocked": preflight_blocked},
    )
    db.commit()
    logger.warning("tender %s: automatic opening failed: %s", tender_id, safe_diagnostic(error)[:600])


def _tail(path: str) -> str:
    try:
        lines = [ln.rstrip() for ln in safe_diagnostic(read_diagnostic_log(path)).splitlines() if ln.strip() and "ExperimentalWarning" not in ln
                     and "--trace-warnings" not in ln]
        return "\n".join(lines[:4] + (["…"] if len(lines)>12 else []) + lines[max(4,len(lines)-8):]) if len(lines)>8 else "\n".join(lines)
    except OSError:
        return ""


def recover_interrupted(db: Session) -> None:
    """At worker start: a run that was 'started' is gone. It may have locked funds, so say so."""
    for tender in db.scalars(select(Tender).where(Tender.status == "draft")).all():
        if state_of(db, tender).state == "running":
            _fail(db, tender.id, "The worker restarted while opening this tender. Check the run output: "
                  "inspect the .cleantender-open journal in the Cardano scripts folder and reconcile the chain before retrying.")


def active() -> bool:
    return bool(_running)


def step(db: Session) -> None:
    """Collect finished runs and start at most one. Preflight read is bounded to 6 seconds."""
    if not enabled():
        return
    # 1. finished runs
    for tender_id, run in list(_running.items()):
        code = run.proc.poll()
        timed_out = code is None and datetime.now(UTC) - run.started > timedelta(
            seconds=settings.open_tender_timeout_seconds
        )
        if code is None and not timed_out:
            continue
        if timed_out:
            run.proc.kill()
        del _running[tender_id]
        tender = db.get(Tender, tender_id, populate_existing=True)
        output = _tail(run.log_path)
        if tender is not None and tender.status == "open":
            try:
                os.unlink(run.log_path)
            except OSError:
                pass
            logger.info("tender %s opened automatically", tender_id)
            continue
        logger.warning("tender %s: failed opening diagnostic retained at %s", tender_id, run.log_path)
        reason = "timed out" if timed_out else f"exited with code {code}"
        _fail(db, tender_id, f"open-tender {reason}.\n{output}")

    # Only one platform wallet operation at a time (single worker).
    from app.services import chain_actions, midnight_jobs
    if _running or chain_actions.active() or midnight_jobs.active():
        return
    # 2. new requests
    for tender in db.scalars(select(Tender).where(Tender.status == "draft")).all():
        if tender.id in _running or state_of(db, tender).state != "queued":
            continue
        from app.services.tender_lifecycle import to_utc
        lead = MIN_LEAD + timedelta(minutes=settings.midnight_cutoff_minutes)
        if to_utc(tender.bidding_end) - datetime.now(UTC) < lead:
            _fail(db, tender.id, "Opening blocked before command launch: bidding deadline too close.", preflight_blocked=True)
            continue
        try:
            from app.services import auditor_assignment
            auditor_assignment.assign(db, tender, legacy=tender.assigned_auditor_id is None)
        except AppError as exc:
            _fail(db, tender.id, exc.message)
            continue
        try:
            argv = build_argv(settings.open_tender_command, {"tender": str(tender.id)})
        except CommandFailedToStart as exc:
            _fail(db, tender.id, str(exc))
            continue
        # Fail before invoking the wallet/deployment script if the configured
        # Preprod API cannot perform an authenticated read. Never infer that an
        # earlier attempt was safe to repeat from this probe alone.
        if settings.midnight_mode:
            from app.services.cardano import probe_auth
            health = probe_auth()
            if health["status"] != "authenticated":
                _fail(db, tender.id, "Opening preflight blocked before command launch: " + health["detail"], preflight_blocked=True)
                break
        fd, log_path = tempfile.mkstemp(prefix=f"ct-open-{tender.id}-", suffix=".log")
        try:
            proc = subprocess.Popen(  # noqa: S603  (argument list, no shell)
                argv, stdout=fd, stderr=subprocess.STDOUT,
                cwd=settings.relayer_workdir or None, shell=False,
            )
        except OSError as exc:
            os.close(fd)
            _fail(db, tender.id, f"could not start the command: {type(exc).__name__}")
            continue
        os.close(fd)
        _running[tender.id] = _Run(proc, log_path, datetime.now(UTC))
        record_event(db, chain="cardano", event_type=STARTED, tender_id=tender.id, tx_hash=None)
        db.commit()
        logger.info("tender %s: automatic opening started", tender.id)
        break
