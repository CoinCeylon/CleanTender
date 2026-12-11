"""Carry the winner from Midnight to Cardano by wrapping the existing scripts.

Safety rules:
 1. Run only when now >= reveal_end AND the reader says revealClosed and hasWinner.
 2. winnerPayout must be exactly 56 hex characters.
 3. Idempotent: one live job per tender (partial unique index) and a re-check before sending.
 4. Jobs are claimed with SELECT ... FOR UPDATE SKIP LOCKED.
 5. Failures retry with exponential backoff, then stop after RELAYER_MAX_ATTEMPTS.
 6. Success stores the winner, sets status awarded and writes a chain_events row.

The claim is committed (status running) BEFORE the external command runs, so no database
lock is held during the transaction on Cardano. A crash after sending but before the commit
leaves the job `running`; fail_stale_running_jobs then marks it failed for a human to check
the chain, instead of ever sending a second transaction.
"""

import logging
import os
import re
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import exists, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import AppError
from app.core.process import CommandFailedToStart, CommandTimeout, build_argv, run_command, safe_diagnostic
from app.models.bid_index import BidIndex
from app.models.midnight_job import MidnightJob
from app.models.relay_job import RelayJob
from app.models.tender import Tender
from app.services import midnight, midnight_sync, chain_actions, settlement, cardano
from app.services.chain_events import record_event
from app.services.tender_lifecycle import get_tender, transition

logger = logging.getLogger(__name__)

_HEX56 = re.compile(r"^[0-9a-fA-F]{56}$")
_TX_LINE = re.compile(r"Transaction hash:\s*([0-9a-fA-F]{64})\s*$", re.MULTILINE)
MAX_BACKOFF_SECONDS = 3600
RELAYER_BATCH_SIZE = 1
RELAYER_BACKOFF_SECONDS = 30


class PermanentRelayError(Exception):
    """Retrying cannot help (bad data, no winner)."""


class NoWinner(PermanentRelayError):
    """Verified closed reveal without a winner."""


class AmbiguousRelayError(Exception):
    """We cannot tell whether the transaction was sent. Never retry automatically."""


class TransientRelayError(Exception):
    """Retry with backoff."""


class RevealStillOpen(Exception):
    pass


@dataclass(frozen=True)
class Outcome:
    job_id: int
    tender_id: int
    result: str  # done | deferred | retry | failed
    detail: str = ""


def _now() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------- queue helpers


def create_job(db: Session, tender_id: int, now: datetime | None = None) -> RelayJob:
    """Return the live job for this tender, or create one. Never creates a second live job."""
    live = db.scalars(
        select(RelayJob).where(RelayJob.tender_id == tender_id, RelayJob.status != "failed")
    ).first()
    if live is not None:
        return live
    job = RelayJob(tender_id=tender_id, next_attempt_at=now or _now())
    try:
        with db.begin_nested():
            db.add(job)
    except IntegrityError:  # another worker created it first
        live = db.scalars(
            select(RelayJob).where(RelayJob.tender_id == tender_id, RelayJob.status != "failed")
        ).first()
        if live is None:
            raise
        return live
    return job


def enqueue_due_jobs(db: Session, now: datetime | None = None) -> list[int]:
    """Create a job for reveal tenders whose reveal_end has passed and that have no job."""
    now = now or _now()
    cutoff = now - timedelta(seconds=settings.reveal_finality_grace_seconds if settings.midnight_mode else 0)
    ids = db.scalars(
        select(Tender.id).where(
            Tender.status == "reveal",
            Tender.reveal_end <= cutoff,
            ~exists().where(RelayJob.tender_id == Tender.id),
        )
    ).all()
    created: list[int] = []
    for tender_id in ids:
        try:
            create_job(db, tender_id, now)
            db.commit()
            created.append(tender_id)
            logger.info("relay job queued for tender %s", tender_id)
        except Exception:
            db.rollback()
            logger.exception("could not queue relay job for tender %s", tender_id)
    return created


def queue_job_for_admin(db: Session, tender_id: int, now: datetime | None = None, *, reconciled: bool = False) -> RelayJob:
    now = now or _now()
    tender = get_tender(db, tender_id, lock=True)
    if tender.status != "reveal":
        raise AppError(409, "illegal_transition", f"Cannot relay a tender that is {tender.status}")
    from app.schemas.common import to_utc
    if now < to_utc(tender.reveal_end):
        raise AppError(409, "reveal_open", "The reveal window has not closed yet")
    if not tender.midnight_contract or not tender.escrow_tx:
        raise AppError(409, "not_published", "Tender has no escrow_tx / midnight_contract")
    previous = db.scalars(select(RelayJob).where(RelayJob.tender_id == tender_id).order_by(RelayJob.id.desc())).all()
    live = next((job for job in previous if job.status != "failed"), None)
    if live is not None:
        db.commit()
        return live
    if previous:
        # Never infer safety from a generic failure or an interrupted legacy job.
        # The operator must also rule out an unindexed/pending submission.
        if not reconciled:
            raise AppError(409, "reconciliation_required", "Check Cardano for any prior award, including pending submissions, and explicitly confirm reconciliation before queueing again.")
        try:
            unspent = cardano.original_escrow_unspent(tender.escrow_tx)
        except (cardano.CardanoError, ValueError, TypeError, AttributeError) as exc:
            raise AppError(409, "escrow_unverified", "Cannot verify that the original escrow is unspent. Do not retry until the chain is reconciled.") from exc
        if not unspent:
            raise AppError(409, "escrow_spent", "The original escrow has already been consumed. Reconcile the existing transaction; do not submit another award.")
    job = create_job(db, tender_id, now)
    db.commit()
    return job


def _claim_next(db: Session, now: datetime) -> RelayJob | None:
    stmt = (
        select(RelayJob)
        .join(Tender, Tender.id == RelayJob.tender_id)
        .where(
            RelayJob.status == "pending",
            RelayJob.next_attempt_at <= now,
            Tender.status == "reveal",
            Tender.reveal_end <= now,  # rule 1: never before the reveal window closed
        )
        .order_by(RelayJob.id)
        .limit(1)
        .with_for_update(of=RelayJob, skip_locked=True)  # rule 4
    )
    job = db.scalars(stmt).first()
    if job is None:
        return None
    job.status = "running"
    job.attempts += 1
    db.flush()
    return job


def fail_stale_running_jobs(db: Session, now: datetime | None = None) -> int:
    now = now or _now()
    limit = now - timedelta(seconds=settings.relayer_command_timeout_seconds * 2 + 60)
    result = db.execute(
        update(RelayJob)
        .where(RelayJob.status == "running", RelayJob.updated_at < limit)
        .values(
            status="failed",
            last_error="interrupted while running; check the chain before queueing again",
        )
    )
    db.commit()
    count = result.rowcount or 0  # type: ignore[attr-defined]
    if count:
        logger.warning("marked %s stale running relay job(s) as failed", count)
    return count


# ---------------------------------------------------------------- the external work


def validate_winner(info: midnight.WinnerInfo, tender_contract: str) -> tuple[str, int]:
    if info.contract_address.lower() != tender_contract.lower():
        raise PermanentRelayError("reader answered for a different contract")
    if not info.reveal_closed:
        raise RevealStillOpen()
    if not info.has_winner:
        raise PermanentRelayError("no winner reported")
    payout = info.winner_payout or ""
    if not _HEX56.match(payout):
        raise PermanentRelayError("winnerPayout is not exactly 56 hex characters")
    bid_text = info.lowest_bid or ""
    if not bid_text.isascii() or not bid_text.isdigit() or int(bid_text) <= 0:
        raise PermanentRelayError("lowestBid is not a positive integer")
    return payout.lower(), int(bid_text)


def _relay(escrow_tx: str, info: midnight.WinnerInfo) -> str:
    with tempfile.TemporaryDirectory(prefix="ct-relay-") as tmp:
        winner_file = os.path.join(tmp, "winner.json")
        with open(winner_file, "w", encoding="utf-8") as fh:
            fh.write(info.to_reader_json())
        try:
            argv = build_argv(
                settings.relayer_relay_command,
                {"escrow_tx": escrow_tx, "winner_file": winner_file},
            )
        except CommandFailedToStart as exc:
            raise TransientRelayError(str(exc)) from exc
        try:
            result = run_command(
                argv, settings.relayer_command_timeout_seconds, settings.relayer_workdir or None
            )
        except CommandFailedToStart as exc:
            raise TransientRelayError(str(exc)) from exc  # never started: safe to retry
        except CommandTimeout as exc:
            raise AmbiguousRelayError(
                "relay command timed out; the transaction may have been sent"
            ) from exc
    if result.returncode != 0:
        tail = (result.stderr or result.stdout).strip()[-300:]
        raise AmbiguousRelayError(f"relay command exited with code {result.returncode}; check the chain before retrying: {tail}")
    matches = _TX_LINE.findall(result.stdout)
    if not matches:
        raise AmbiguousRelayError(
            "relay command succeeded but printed no 'Transaction hash:' line; check the chain"
        )
    return matches[-1].lower()


def read_winner_from_db(db: Session, tender_id: int, contract: str) -> midnight.WinnerInfo:
    """The lowest valid revealed bid, in the same shape the Midnight reader returns.

    Only bids whose commitment was verified at reveal (revealed_at set), with an amount within the
    budget and a 56-hex payout key, count. Ties go to the bid placed first.
    """
    tender = db.get(Tender, tender_id, populate_existing=True)
    if tender is None:
        raise PermanentRelayError("tender not found")
    now = _now()
    if now < tender.reveal_end:
        raise RevealStillOpen()
    best = db.scalars(
        select(BidIndex)
        .where(
            BidIndex.tender_id == tender_id,
            BidIndex.revealed_at.is_not(None),
            BidIndex.revealed_amount.is_not(None),
            BidIndex.revealed_amount > 0,
            BidIndex.revealed_amount <= tender.budget_lovelace,
            BidIndex.payout_key.is_not(None),
        )
        .order_by(BidIndex.revealed_amount, BidIndex.placed_at, BidIndex.id)
        .limit(1)
    ).first()
    db.rollback()  # read only; do not hold anything open during the slow relay command
    if best is None:
        raise NoWinner("no bids were revealed, so there is no winner")
    return midnight.WinnerInfo.model_validate(
        {
            "contractAddress": contract,
            "revealEnd": str(int(tender.reveal_end.timestamp())),
            "checkedAt": str(int(now.timestamp())),
            "revealClosed": True,
            "hasWinner": True,
            "lowestBid": str(best.revealed_amount),
            "winnerPayout": best.payout_key,
            "winnerKey": best.bidder_key if re.fullmatch(r"[0-9a-fA-F]{64}", best.bidder_key) else None,
        }
    )


def _read_winner(db: Session, tender_id: int, contract: str) -> midnight.WinnerInfo:
    source = (settings.winner_source or "database").strip().lower()
    if source == "database":
        return read_winner_from_db(db, tender_id, contract)
    if source != "midnight":
        raise PermanentRelayError(f"unknown WINNER_SOURCE {source!r}; use database or midnight")
    try:
        info = midnight.read_state(contract)
        tender = get_tender(db, tender_id)
        if not info.reveal_closed:
            raise RevealStillOpen()
        if info.reveal_end != str(int(tender.reveal_end.timestamp())):
            raise PermanentRelayError("Midnight reveal deadline does not match the tender")
        if getattr(tender, "escrow_version", 1) == 2 and (info.tender_id != str(tender.id) or info.max_budget != str(tender.budget_lovelace) or info.min_bid != str(settlement.minimum_bid([m.amount_lovelace for m in tender.milestones]))):
            raise PermanentRelayError("Midnight tender terms do not match the tender")
        if not info.has_winner:
            # Update from the actual ledger, not a stale DB index.
            midnight_sync.apply_bids(db, tender_id, info.bids)
            from app.services.outcomes import record_no_winner, reason_from_counts
            reason = reason_from_counts(len(info.bids),sum(b.revealed_amount is not None for b in info.bids)) if "bids" in info.model_fields_set else "no_winner"
            record_no_winner(db,tender_id,source="midnight",reason=reason)
            db.commit()
            raise NoWinner("no bids were revealed, so there is no winner")
        return info
    except midnight.MidnightReadError as exc:
        raise TransientRelayError(str(exc)) from exc


def _execute(
    db: Session, tender_id: int, contract: str, escrow_tx: str
) -> tuple[str, str, int, midnight.WinnerInfo]:
    """Read, validate, relay. Returns (tx_hash, payout_key, lowest_bid, reader result)."""
    if settings.midnight_mode and _now() < get_tender(db, tender_id).reveal_end + timedelta(seconds=settings.reveal_finality_grace_seconds):
        raise RevealStillOpen()
    if settings.midnight_mode and db.scalar(select(MidnightJob.id).where(MidnightJob.tender_id == tender_id, MidnightJob.status.in_(("pending", "running")))) is not None:
        raise RevealStillOpen()
    info = _read_winner(db, tender_id, contract)
    payout, bid = validate_winner(info, contract)
    tender = get_tender(db, tender_id)
    if bid > tender.budget_lovelace or info.reveal_end != str(int(tender.reveal_end.timestamp())):
        raise PermanentRelayError("winner amount or reveal deadline does not match the tender")
    if getattr(tender, "escrow_version", 1) == 1 and bid != tender.budget_lovelace:
        raise PermanentRelayError(
            "Legacy escrow cannot settle a winning bid below the budget. Do not relay; reconcile the escrow with an administrator."
        )
    if getattr(tender, "escrow_version", 1) == 2:
        try:
            settlement.settlement_plan([m.amount_lovelace for m in tender.milestones], bid)
        except ValueError as exc:
            raise PermanentRelayError(str(exc)) from exc
    if not chain_actions.escrow_is_real(db, tender):
        raise PermanentRelayError("Demo escrow cannot be relayed to Cardano; publish with a real escrow")
    if chain_actions.state_of(db, tender, "refund").state in ("queued", "running"):
        raise RevealStillOpen()
    if settings.midnight_mode and getattr(tender,"integrity_policy",False) is True:
        from app.services.integrity import qualification_required,qualification_for
        from hashlib import sha256
        # Do not silently select a different winner if the ledger and local policy disagree.
        matches=[r for r in info.bids if r.bidder_key.lower()==(info.winner_key or "").lower()]
        if len(matches)!=1 or matches[0].revealed_amount!=str(bid):
            raise PermanentRelayError("Final ledger winner row does not match the reported winner")
        try:
            revealed=[int(r.revealed_amount) for r in info.bids if r.revealed_amount is not None]
        except (ValueError,TypeError) as exc:
            raise PermanentRelayError("Invalid amount in final ledger snapshot") from exc
        if not revealed or any(n<=0 or n>tender.budget_lovelace for n in revealed) or min(revealed)!=bid:
            raise PermanentRelayError("Reported winner is inconsistent with final revealed prices")
        row=db.scalar(select(BidIndex).where(BidIndex.tender_id==tender_id,BidIndex.bidder_key==(info.winner_key or "").lower()))
        if not row or not row.vendor_id or not row.identity_reveal_verified or row.commitment!=matches[0].commitment.lower() or row.payout_key!=payout:
            raise PermanentRelayError("Winner account or verified payout binding is unresolved; operator review required")
        if qualification_required(tender):
            q=qualification_for(db,tender_id,row.vendor_id)
            if not q or q.status!="approved": raise PermanentRelayError("Winning account lacks recorded qualification approval")
        try:
            unspent=cardano.original_escrow_unspent(escrow_tx)
        except (cardano.CardanoError,ValueError,TypeError,AttributeError) as exc:
            raise TransientRelayError("Original escrow consumption could not be verified") from exc
        if not unspent: raise PermanentRelayError("Original escrow already consumed; reconcile the chain")
        running_job=db.scalar(select(RelayJob.id).where(RelayJob.tender_id==tender_id,RelayJob.status=="running"))
        record_event(db,chain="cardano",event_type="relay_preflight_verified",tender_id=tender_id,tx_hash=None,payload={"job_id":running_job,"verified_by":"midnight","winning_bid":bid,"reader_digest":sha256(info.model_dump_json(by_alias=True).encode()).hexdigest(),"escrow_unspent_observed":True,"qualification_checked":qualification_required(tender)})
        db.commit()
    db.rollback()
    tx_hash = _relay(escrow_tx, info)
    return tx_hash, payout, bid, info


# ---------------------------------------------------------------- finishing a job


def _backoff(attempts: int) -> timedelta:
    seconds = settings.relayer_backoff_seconds * (2 ** max(attempts - 1, 0))
    return timedelta(seconds=min(seconds, MAX_BACKOFF_SECONDS))


def _short(message: str) -> str:
    return safe_diagnostic(message)[:500]


def process_next_job(db: Session, now: datetime | None = None) -> Outcome | None:
    """Claim and run one pending job. Returns None when nothing is claimable."""
    now = now or _now()
    job = _claim_next(db, now)
    if job is None:
        db.rollback()
        return None
    job_id, tender_id = job.id, job.tender_id
    tender = db.get(Tender, tender_id, populate_existing=True)
    assert tender is not None
    contract, escrow_tx = tender.midnight_contract, tender.escrow_tx
    db.commit()  # job is now `running`; the row lock is released

    def finish(
        status: str,
        error: str | None,
        *,
        refund_attempt: bool = False,
        retry_in: timedelta | None = None,
    ) -> None:
        # Discard failed/uncommitted read-side work before persisting a recovery state.
        db.rollback()
        j = db.get(RelayJob, job_id, populate_existing=True)
        assert j is not None
        j.status = status
        j.last_error = _short(error) if error else None
        if refund_attempt:
            j.attempts = max(j.attempts - 1, 0)
        if retry_in is not None:
            j.next_attempt_at = max(now, _now()) + retry_in
        db.commit()

    if not contract or not escrow_tx:
        finish("failed", "tender has no midnight_contract / escrow_tx")
        return Outcome(job_id, tender_id, "failed", "not published")

    try:
        tx_hash, payout, bid, info = _execute(db, tender_id, contract, escrow_tx)
    except RevealStillOpen:
        finish(
            "pending",
            "reveal window still open",
            refund_attempt=True,
            retry_in=timedelta(seconds=max(settings.worker_interval_seconds, 30)),
        )
        return Outcome(job_id, tender_id, "deferred", "reveal window still open")
    except NoWinner as exc:
        finish("failed", str(exc))
        if settings.auto_settle:
            try:
                tender = get_tender(db, tender_id, lock=True)
                if chain_actions.escrow_is_real(db, tender):
                    chain_actions.request_refund(db, tender)
                else:
                    from app.services.outcomes import record_cancelled, latest_no_winner
                    decision = latest_no_winner(db,tender.id)
                    transition(tender, "cancelled")
                    record_cancelled(db,tender.id,decision.payload.get("reason","no_winner") if decision else "no_winner")
                    db.commit()
            except Exception:
                db.rollback()
                logger.exception("Could not queue automatic no-winner refund for %s", tender_id)
        return Outcome(job_id, tender_id, "no_winner", str(exc))
    except PermanentRelayError as exc:
        finish("failed", str(exc))
        logger.warning("relay job %s failed permanently: %s", job_id, exc)
        return Outcome(job_id, tender_id, "failed", str(exc))
    except AmbiguousRelayError as exc:
        finish("failed", str(exc))
        logger.error("relay job %s ambiguous, needs a human: %s", job_id, exc)
        return Outcome(job_id, tender_id, "failed", str(exc))
    except TransientRelayError as exc:
        db.rollback()
        j = db.get(RelayJob, job_id, populate_existing=True)
        assert j is not None
        attempts = j.attempts
        if attempts >= settings.relayer_max_attempts:
            finish("failed", f"Pre-submit failure; no relay transaction sent on this attempt. Gave up after {attempts} attempts: {exc}")
            logger.error("relay job %s gave up after %s attempts", job_id, attempts)
            return Outcome(job_id, tender_id, "failed", str(exc))
        finish("pending", f"Pre-submit failure: {exc}", retry_in=_backoff(attempts))
        logger.warning("relay job %s attempt %s failed, will retry", job_id, attempts)
        return Outcome(job_id, tender_id, "retry", str(exc))
    except Exception as exc:  # never leave a job stuck in `running`
        db.rollback()
        logger.exception("relay job %s crashed", job_id)
        finish("failed", f"unexpected {type(exc).__name__}: {exc}; check the chain before queueing again")
        return Outcome(job_id, tender_id, "failed", str(exc))

    # The transaction was sent. Record it in one commit (rule 6).
    tender = get_tender(db, tender_id, lock=True)
    if info.bids:  # Midnight mode: keep the public bid list in step with the final ledger
        midnight_sync.apply_bids(db, tender_id, info.bids)
    original_plan = [m.amount_lovelace for m in tender.milestones]
    effective_plan = original_plan
    if tender.status == "reveal":
        if tender.escrow_version == 2:
            effective_plan = settlement.settlement_plan(original_plan, bid)
            for m, amount in zip(tender.milestones, effective_plan):
                m.amount_lovelace = amount
        tender.winner_bidder_key = info.winner_key.lower() if info.winner_key else None
        from app.services.contracts import resolve_winner
        # For Midnight mode require the actual final ledger row to match the reported winner.
        matching = any(r.bidder_key.lower() == tender.winner_bidder_key and r.revealed_amount == str(bid) for r in info.bids)
        tender.winning_vendor_id = resolve_winner(db, tender, bid) if (not settings.midnight_mode or matching) else None
        tender.winner_payout_key = payout
        tender.winning_bid = bid
        tender.awarded_tx = tx_hash
        transition(tender, "awarded")
    job = db.get(RelayJob, job_id, populate_existing=True)
    assert job is not None
    job.status = "done"
    job.tx_hash = tx_hash
    job.last_error = None
    record_event(
        db,
        chain="cardano",
        event_type="winner_relayed",
        tender_id=tender_id,
        tx_hash=tx_hash,
        payload={"job_id": job_id, "verified_by": "midnight" if settings.midnight_mode else "database", "winning_bid": bid, "winner_payout_key": payout, "original_plan": original_plan, "effective_plan": effective_plan, "budget_surplus": tender.budget_lovelace - bid},
    )
    db.commit()
    logger.info("tender %s awarded via relay job %s", tender_id, job_id)
    return Outcome(job_id, tender_id, "done", tx_hash)


def process_pending_jobs(db: Session, now: datetime | None = None) -> list[Outcome]:
    outcomes: list[Outcome] = []
    for _ in range(RELAYER_BATCH_SIZE):
        try:
            outcome = process_next_job(db, now)
        except Exception:
            db.rollback()
            logger.exception("relay job crashed")
            break
        if outcome is None:
            break
        outcomes.append(outcome)
    return outcomes
