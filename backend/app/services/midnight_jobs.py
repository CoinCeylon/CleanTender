"""Midnight mode with website bidding: send browser-sealed bids and reveals to Midnight.

The API queues a MidnightJob; the worker runs ONE at a time (all transactions come from the
platform's Midnight wallet, so they must not overlap), oldest first, without blocking its loop:

    bid     MIDNIGHT_BID_COMMAND     ... submit-bid.ts {contract} {bidder} {commitment}
    reveal  MIDNIGHT_REVEAL_COMMAND  ... submit-reveal.ts {contract} {secret} {amount} {payout}

A failed attempt is retried while the deadline allows. A reveal's secret is wiped from the
database as soon as its job ends, whether it succeeded or not.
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
from app.core.process import CommandFailedToStart, build_argv, read_diagnostic_log, safe_diagnostic
from app.models.bid_index import BidIndex
from app.models.midnight_job import MidnightJob
from app.models.tender import Tender
from app.services.chain_events import record_event

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 3
RETRY_AFTER = timedelta(seconds=30)


def enabled() -> bool:
    return bool(settings.midnight_bid_command.strip() and settings.midnight_reveal_command.strip())


def cutoff() -> timedelta:
    return timedelta(minutes=settings.midnight_cutoff_minutes)


def job_state(db: Session, tender_id: int, bidder_key: str, kind: str) -> dict[str, object]:
    job = db.scalars(
        select(MidnightJob)
        .where(MidnightJob.tender_id == tender_id, MidnightJob.bidder_key == bidder_key, MidnightJob.kind == kind)
        .order_by(MidnightJob.id.desc())
        .limit(1)
    ).first()
    if job is None:
        return {"state": "none", "error": None}
    return {"state": job.status, "error": job.last_error if job.status == "failed" else None}


@dataclass
class _Run:
    job_id: int
    proc: subprocess.Popen
    log_path: str
    started: datetime


_current: _Run | None = None


def _output(path: str) -> str:
    try:
        lines = [ln.rstrip() for ln in safe_diagnostic(read_diagnostic_log(path)).splitlines() if ln.strip() and "ExperimentalWarning" not in ln
                     and "trace-warnings" not in ln and "job control" not in ln
                     and "terminal process group" not in ln]
        return "\n".join(lines[-6:])
    except OSError:
        return ""


def _deadline(tender: Tender, job: MidnightJob) -> datetime:
    return tender.bidding_end if job.kind == "bid" else tender.reveal_end


def _finish(db: Session, run: _Run, code: int | None, timed_out: bool) -> None:
    job = db.get(MidnightJob, run.job_id, populate_existing=True)
    out = _output(run.log_path)
    try:
        os.unlink(run.log_path)
    except OSError:
        pass
    if job is None:
        return
    tender = db.get(Tender, job.tender_id)
    if code == 0 and not timed_out:
        if job.kind == "reveal":
            bid = db.scalars(
                select(BidIndex).where(BidIndex.tender_id == job.tender_id, BidIndex.bidder_key == job.bidder_key)
            ).first()
            if bid is not None and bid.revealed_at is None:
                bid.revealed_amount = int(job.payload["amount"])
                bid.revealed_at = datetime.now(UTC)
                bid.payout_key = job.payload["payout"]
            record_event(db, chain="midnight", event_type="bid_revealed", tender_id=job.tender_id, tx_hash=None,
                         payload={"bidder_key": job.bidder_key, "amount_lovelace": int(job.payload["amount"]),
                                  "verified_by": "midnight"})
        else:
            record_event(db, chain="midnight", event_type="bid_placed", tender_id=job.tender_id, tx_hash=None,
                         payload={"bidder_key": job.bidder_key})
        job.status = "done"
        job.last_error = None
        job.payload = {}  # nothing secret stays behind
        db.commit()
        logger.info("midnight %s for tender %s done", job.kind, job.tender_id)
        return

    reason = "timed out" if timed_out else f"exited with code {code}"
    # External libraries may echo circuit args; never expose reveal secrets in error responses.
    if job.kind == "reveal":
        secret = str(job.payload.get("secret", ""))
        if secret:
            import re
            out = re.sub(re.escape(secret), "[redacted]", out, flags=re.IGNORECASE)
        out = "Check the worker and Midnight network configuration."
    job.last_error = safe_diagnostic(f"Midnight {job.kind} {reason}.\n{out}")[-600:]
    retry_at = datetime.now(UTC) + RETRY_AFTER
    if job.attempts < MAX_ATTEMPTS and tender is not None and retry_at < _deadline(tender, job):
        job.status = "pending"
        job.next_attempt_at = retry_at
    else:
        job.status = "failed"
        if job.kind == "reveal":
            job.payload = {}
    db.commit()
    logger.warning("midnight %s for tender %s: %s", job.kind, job.tender_id, reason)


def recover_interrupted(db: Session) -> None:
    for job in db.scalars(select(MidnightJob).where(MidnightJob.status == "running")).all():
        job.status = "pending" if job.attempts < MAX_ATTEMPTS else "failed"
        job.last_error = "The worker restarted during this step."
        if job.status == "failed":
            job.payload = {}
    db.commit()


def active() -> bool:
    return bool(_current)


def step(db: Session) -> None:
    global _current
    if _current is not None:
        code = _current.proc.poll()
        timed_out = code is None and datetime.now(UTC) - _current.started > timedelta(
            seconds=settings.relayer_command_timeout_seconds * 3
        )
        if code is None and not timed_out:
            return
        if timed_out:
            _current.proc.kill()
        run, _current = _current, None
        _finish(db, run, code, timed_out)

    from app.services import auto_open
    if not enabled() or auto_open.active():
        return
    now = datetime.now(UTC)
    job = db.scalars(
        select(MidnightJob)
        .where(MidnightJob.status == "pending", MidnightJob.next_attempt_at <= now)
        .order_by(MidnightJob.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    ).first()
    if job is None:
        return
    tender = db.get(Tender, job.tender_id)
    if tender is None or tender.status not in ("open", "reveal") or not tender.midnight_contract or now >= _deadline(tender, job):
        job.status = "failed"
        job.last_error = "The deadline passed before this could be sent to Midnight."
        job.payload = {}
        db.commit()
        return
    p = job.payload
    if job.kind == "bid":
        template, values = settings.midnight_bid_command, {
            "contract": tender.midnight_contract, "bidder": job.bidder_key, "commitment": p["commitment"]}
    else:
        template, values = settings.midnight_reveal_command, {
            "contract": tender.midnight_contract, "secret": p["secret"],
            "amount": str(int(p["amount"])), "payout": p["payout"]}
    try:
        argv = build_argv(template, values)
    except CommandFailedToStart as exc:
        job.status, job.last_error = "failed", safe_diagnostic(str(exc))
        job.payload = {}
        db.commit()
        return
    fd, log_path = tempfile.mkstemp(prefix=f"ct-mn-{job.kind}-", suffix=".log")
    try:
        proc = subprocess.Popen(  # noqa: S603
            argv, stdout=fd, stderr=subprocess.STDOUT, cwd=settings.relayer_read_workdir or None, shell=False)
    except OSError as exc:
        os.close(fd)
        job.status, job.last_error = "failed", f"could not start: {type(exc).__name__}"
        job.payload = {}
        db.commit()
        return
    os.close(fd)
    job.status = "running"
    job.attempts += 1
    db.commit()
    _current = _Run(job.id, proc, log_path, datetime.now(UTC))
