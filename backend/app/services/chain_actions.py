"""Website buttons that run Cardano scripts in the background: refunds and milestone payments.

    refund   "Cancel & refund"   runs REFUND_COMMAND  (refund.mjs {escrow_tx})
    release  "Pay on Cardano"    runs RELEASE_COMMAND (release.mjs {prev_tx})

Same pattern as auto_open: the API records a request, the worker starts the script without
blocking, and the outcome is stored as chain_events rows, so the page can show progress:
    <kind>_requested -> <kind>_started -> <kind>_failed {error}   (success = the real result:
    the tender is cancelled / the milestone is released, each with its transaction hash)
"""

import logging
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import AppError, ConflictError
from app.core.process import CommandFailedToStart, build_argv, read_diagnostic_log, safe_diagnostic
from app.models.bid_index import BidIndex
from app.models.chain_event import ChainEvent
from app.models.tender import Tender
from app.models.relay_job import RelayJob
from app.models.midnight_job import MidnightJob
from app.schemas.common import to_utc
from app.services import midnight, settlement
from app.services import tender_lifecycle as lifecycle
from app.services.chain_events import record_event

logger = logging.getLogger(__name__)

KINDS = ("refund", "release")
_TX = re.compile(r"Transaction hash:\s*([0-9a-fA-F]{64})")


def _command(kind: str) -> str:
    return (settings.refund_command if kind == "refund" else settings.release_command).strip()


def enabled(kind: str) -> bool:
    return bool(_command(kind))


def escrow_is_real(db: Session, tender: Tender) -> bool:
    """False for demo tenders whose escrow id is a placeholder (nothing is locked on Cardano)."""
    if not tender.escrow_tx:
        return False
    ev = db.scalars(
        select(ChainEvent)
        .where(ChainEvent.tender_id == tender.id, ChainEvent.event_type == "tender_published")
        .order_by(ChainEvent.id.desc())
        .limit(1)
    ).first()
    return ev is None or ev.payload.get("placeholder_escrow") is not True


def revealed_count(db: Session, tender_id: int) -> int:
    return db.scalar(
        select(func.count(BidIndex.id)).where(
            BidIndex.tender_id == tender_id, BidIndex.revealed_at.is_not(None)
        )
    ) or 0


def no_winner(db: Session, tender: Tender) -> bool:
    """Reveal window is over and nobody revealed a valid bid."""
    return (
        tender.status == "reveal"
        and datetime.now(UTC) >= to_utc(tender.reveal_end)
        and revealed_count(db, tender.id) == 0
    )


@dataclass(frozen=True)
class ActionState:
    state: str  # idle | queued | running | failed
    error: str | None = None
    position: int | None = None


def _latest(db: Session, tender_id: int, kind: str) -> ChainEvent | None:
    return db.scalars(
        select(ChainEvent)
        .where(
            ChainEvent.tender_id == tender_id,
            ChainEvent.event_type.in_([f"{kind}_requested", f"{kind}_started", f"{kind}_failed"]),
        )
        .order_by(ChainEvent.observed_at.desc(), ChainEvent.id.desc())
        .limit(1)
    ).first()


def state_of(db: Session, tender: Tender, kind: str) -> ActionState:
    ev = _latest(db, tender.id, kind)
    if ev is None:
        return ActionState("idle")
    pos = ev.payload.get("position")
    # Finished successfully? Then the real state has moved on and the request is history.
    if kind == "refund" and tender.status == "cancelled":
        return ActionState("idle")
    if kind == "release" and pos is not None:
        m = next((m for m in tender.milestones if m.position == pos), None)
        if m is not None and m.status == "released":
            return ActionState("idle")
    if ev.event_type.endswith("_failed"):
        return ActionState("failed", str(ev.payload.get("error") or "unknown error"), pos)
    return ActionState("queued" if ev.event_type.endswith("_requested") else "running", None, pos)


def _busy(db: Session, tender: Tender) -> bool:
    return any(state_of(db, tender, k).state in ("queued", "running") for k in KINDS)


def _request(db: Session, tender: Tender, kind: str, payload: dict) -> ActionState:
    if not enabled(kind):
        raise AppError(409, f"{kind}_disabled", f"{kind.capitalize()} from the website is not set up.")
    if state_of(db, tender, kind).state == "failed":
        raise ConflictError("reconciliation_required", "A prior transaction failed or is uncertain. Operator must reconcile on-chain before retrying.")
    if _busy(db, tender):
        raise ConflictError("busy", "Another Cardano action for this tender is still running.")
    record_event(db, chain="cardano", event_type=f"{kind}_requested", tender_id=tender.id,
                 tx_hash=None, payload=payload)
    db.commit()
    return state_of(db, tender, kind)


def finality_pending(db: Session, tender: Tender) -> bool:
    """Do not refund a closed tender while a late reveal may still be indexing."""
    return settings.midnight_mode and (
        datetime.now(UTC) < to_utc(tender.reveal_end) + timedelta(seconds=settings.reveal_finality_grace_seconds)
        or db.scalar(select(MidnightJob.id).where(MidnightJob.tender_id == tender.id,
            MidnightJob.status.in_(("pending", "running"))).limit(1)) is not None
    )


def request_refund(db: Session, tender: Tender, *, operator: bool = False) -> ActionState:
    if tender.status == "open" and datetime.now(UTC) >= to_utc(tender.bidding_end):
        raise ConflictError("bidding_closed", "Bidding has ended; wait for the reveal phase.")
    if tender.status not in ("open", "reveal"):
        raise ConflictError("illegal_transition", f"A {tender.status} tender cannot be refunded.")
    if tender.status == "reveal" and not no_winner(db, tender):
        raise ConflictError(
            "illegal_transition",
            "Bids were revealed (or the reveal is still running), so the tender will be awarded.",
        )
    if tender.status == "reveal" and finality_pending(db, tender):
        raise ConflictError("finality_pending", "Wait for Midnight reveal finality and pending submissions before requesting a refund.")
    if db.scalar(select(RelayJob.id).where(RelayJob.tender_id == tender.id, RelayJob.status.in_(("pending", "running", "done")))) is not None:
        raise ConflictError("relay_in_progress", "Wait until winner selection has finished before requesting a refund.")
    if not escrow_is_real(db, tender):
        raise ConflictError("no_escrow", "Nothing is locked on Cardano for this tender: cancel it directly.")
    return _request(db, tender, "refund", {"reason": "no_winner" if tender.status == "reveal" else "operator_cancelled" if operator else "buyer_cancelled"})


def prev_tx_for(tender: Tender, position: int) -> str | None:
    """The transaction holding the escrow before milestone `position` is paid."""
    if position == 0:
        return tender.awarded_tx
    prev = next((m for m in tender.milestones if m.position == position - 1), None)
    return prev.release_tx if prev else None


def request_release(db: Session, tender: Tender, position: int) -> ActionState:
    if tender.status != "awarded":
        raise ConflictError("illegal_transition", "Milestones are paid once the tender is awarded.")
    if settlement.payment_mismatch(tender):
        raise ConflictError("payment_plan_mismatch", "Winning bid differs from locked budget. Payment is disabled until the escrow plan is reconciled.")
    from app.services.integrity import require_payment_clear
    require_payment_clear(db,tender.id)
    m = next((m for m in tender.milestones if m.position == position), None)
    if m is None:
        raise AppError(404, "not_found", "Milestone not found")
    if getattr(tender, "escrow_version", 1) == 2 and not m.auditor_approved_at:
        raise ConflictError("auditor_required", "The assigned auditor must approve this milestone before payment.")
    if m.status != "approved":
        raise ConflictError("illegal_transition", "Approve the milestone before paying it.")
    if not prev_tx_for(tender, position):
        raise ConflictError("illegal_transition", "Pay the previous milestone first.")
    if not escrow_is_real(db, tender):
        raise ConflictError("no_escrow", "This is a demo tender with no real escrow: record the payment by hand.")
    return _request(db, tender, "release", {"position": position})


# ---------------------------------------------------------------- worker side

@dataclass
class _Run:
    kind: str
    position: int | None
    proc: subprocess.Popen
    log_path: str
    started: datetime


_running: dict[int, _Run] = {}


def _fail(db: Session, tender_id: int, kind: str, error: str, position: int | None = None) -> None:
    record_event(db, chain="cardano", event_type=f"{kind}_failed", tender_id=tender_id,
                 tx_hash=None, payload={"error": safe_diagnostic(error)[-600:], "position": position})
    db.commit()
    logger.warning("tender %s: %s failed: %s", tender_id, kind, error[-200:])


def _output(path: str) -> str:
    try:
        return "\n".join(
            ln.rstrip() for ln in read_diagnostic_log(path).splitlines()
            if ln.strip() and "ExperimentalWarning" not in ln and "--trace-warnings" not in ln
        )
    except OSError:
        return ""


def _finish(db: Session, tender_id: int, run: _Run, code: int | None, timed_out: bool) -> None:
    out = _output(run.log_path)
    try:
        os.unlink(run.log_path)
    except OSError:
        pass
    found = _TX.findall(out)
    if timed_out or code != 0 or not found:
        reason = "timed out" if timed_out else f"exited with code {code}"
        tail = "\n".join(out.splitlines()[-8:])
        _fail(db, tender_id, run.kind, f"{run.kind} {reason}.\n{tail}", run.position)
        return
    tx = found[-1].lower()
    try:
        if run.kind == "release":
            lifecycle.mark_milestone_released(db, tender_id, run.position, tx)
        else:
            lifecycle.mark_refunded(db, tender_id, tx)
        logger.info("tender %s: %s done, tx %s", tender_id, run.kind, tx)
    except Exception as exc:  # the transaction WAS sent; say so loudly
        db.rollback()
        _fail(db, tender_id, run.kind,
              f"The Cardano transaction {tx} was sent, but recording it failed: {exc}", run.position)


def recover_interrupted(db: Session) -> None:
    for tender in db.scalars(select(Tender).where(Tender.status.in_(("open", "reveal", "awarded")))).all():
        for kind in KINDS:
            st = state_of(db, tender, kind)
            if st.state == "running":
                _fail(db, tender.id, kind,
                      "The worker restarted during this step. Check the escrow on Cardano before trying again.",
                      st.position)


def active() -> bool:
    return bool(_running)


def step(db: Session) -> None:
    for tender_id, run in list(_running.items()):
        code = run.proc.poll()
        timed_out = code is None and datetime.now(UTC) - run.started > timedelta(
            seconds=settings.relayer_command_timeout_seconds * 2
        )
        if code is None and not timed_out:
            continue
        if timed_out:
            run.proc.kill()
        del _running[tender_id]
        _finish(db, tender_id, run, code, timed_out)

    from app.services import auto_open, midnight_jobs
    if _running or auto_open.active() or midnight_jobs.active():
        return
    if not (enabled("refund") or enabled("release")):
        return
    for tender in db.scalars(select(Tender).where(Tender.status.in_(("open", "reveal", "awarded")))).all():
        if tender.id in _running:
            continue
        # Serialize the final dispatch check with dispute creation on the same tender.
        tender = lifecycle.get_tender(db,tender.id,lock=True)
        for kind in KINDS:
            st = state_of(db, tender, kind)
            if st.state != "queued":
                continue
            reason = None
            if kind == "refund":
                request = _latest(db,tender.id,"refund")
                reason = "operator_cancelled" if request and request.payload.get("reason") == "operator_cancelled" else "buyer_cancelled"
                if tender.status == "reveal" or datetime.now(UTC) >= to_utc(tender.bidding_end):
                    if tender.status != "reveal" or not no_winner(db, tender):
                        _fail(db, tender.id, kind, "Bidding/reveal state changed; refund not sent.")
                        continue
                    reason = "no_winner"
                    if settings.midnight_mode:
                        if finality_pending(db, tender):
                            # Leave the request queued, not failed: no transaction has been sent.
                            continue
                        try:
                            info = midnight.read_state(tender.midnight_contract or "")
                        except midnight.MidnightReadError as exc:
                            _fail(db, tender.id, kind, f"Cannot verify Midnight result: {exc}")
                            continue
                        if (not info.reveal_closed or info.has_winner or info.reveal_end != str(int(to_utc(tender.reveal_end).timestamp()))
                            or (tender.escrow_version == 2 and (info.tender_id != str(tender.id) or info.max_budget != str(tender.budget_lovelace)
                                or info.min_bid != str(settlement.minimum_bid([m.amount_lovelace for m in tender.milestones]))))):
                            _fail(db, tender.id, kind, "Midnight does not confirm a closed reveal with no winner.")
                            continue
                        from app.services.outcomes import record_no_winner, reason_from_counts
                        # Reader must explicitly supply the bid list before differentiating no bids/reveals.
                        if "bids" in info.model_fields_set:
                            reason = reason_from_counts(len(info.bids),sum(b.revealed_amount is not None for b in info.bids))
                        record_no_winner(db,tender.id,source="midnight",reason=reason)
                values = {"escrow_tx": tender.escrow_tx or ""}
            else:
                from app.services.integrity import payment_held
                if payment_held(db,tender.id):
                    # A queued payment stays queued; no command is launched until resolution.
                    continue
                if settlement.payment_mismatch(tender):
                    _fail(db, tender.id, kind, "Winning bid differs from locked budget; payment plan must be reconciled.", st.position)
                    continue
                milestone = next((m for m in tender.milestones if m.position == st.position), None)
                if not milestone or milestone.status != "approved" or (tender.escrow_version == 2 and not milestone.auditor_approved_at):
                    _fail(db, tender.id, kind, "Milestone authorization no longer valid.", st.position)
                    continue
                previous = prev_tx_for(tender, st.position)
                if not previous:
                    _fail(db, tender.id, kind, "Previous escrow transaction missing.", st.position)
                    continue
                values = {"prev_tx": previous}
            try:
                argv = build_argv(_command(kind), values)
            except CommandFailedToStart as exc:
                _fail(db, tender.id, kind, str(exc), st.position)
                continue
            fd, log_path = tempfile.mkstemp(prefix=f"ct-{kind}-{tender.id}-", suffix=".log")
            try:
                proc = subprocess.Popen(  # noqa: S603
                    argv, stdout=fd, stderr=subprocess.STDOUT,
                    cwd=settings.relayer_workdir or None, shell=False,
                )
            except OSError as exc:
                os.close(fd)
                _fail(db, tender.id, kind, f"could not start: {type(exc).__name__}", st.position)
                continue
            os.close(fd)
            _running[tender.id] = _Run(kind, st.position, proc, log_path, datetime.now(UTC))
            record_event(db, chain="cardano", event_type=f"{kind}_started", tender_id=tender.id,
                         tx_hash=None, payload={"position": st.position, **({"reason": reason} if kind == "refund" else {})})
            db.commit()
            return
        db.rollback()
