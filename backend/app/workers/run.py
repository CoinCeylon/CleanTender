"""Background worker. Start it with:  python -m app.workers.run

Every few seconds it:
  1. moves open tenders whose bidding deadline has passed to 'reveal',
  2. creates one relay job for each reveal tender whose reveal deadline has passed,
  3. runs pending jobs: pick the lowest valid revealed bid (WINNER_SOURCE=database, the default)
     or read it from Midnight (WINNER_SOURCE=midnight), then set it on the Cardano escrow,
  4. watches awarded tenders on Cardano and marks milestones released as they are paid,
  5. Midnight mode only: copies the public bid list from each open/reveal contract into bids_index.

All the real work lives in app.services (tender_lifecycle and relayer), so the API and the
worker follow exactly the same rules.

Uncertain transactions require reconciliation. Never delete a failed job or journal to bypass
recovery safeguards. Safe transient retries are handled by the relayer.
"""

import logging
import time

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import SessionLocal, engine
from app.models.relay_job import RelayJob
from app.models.midnight_job import MidnightJob
from app.models.tender import Tender
from app.services import auto_open, cardano, chain_actions, midnight_jobs, chain_sync, midnight, midnight_sync, relayer
from app.services import tender_lifecycle as lifecycle
from app.services import readiness
from app.services.bid_poll import BidPoller

log = logging.getLogger("worker")


def recover_interrupted(db: Session) -> None:
    """A job still 'running' at startup was cut off. It may have sent a transaction, so a person must check."""
    for job in db.scalars(select(RelayJob).where(RelayJob.status == "running")).all():
        job.status = "failed"
        job.last_error = "Interrupted while running. Check the chain before retrying."
        log.warning("job %s was interrupted and is marked failed", job.id)
    db.commit()


def step_open_to_reveal(db: Session) -> None:
    for tender_id in lifecycle.advance_open_tenders(db):
        log.info("tender %s: open -> reveal", tender_id)


def step_create_jobs(db: Session) -> None:
    for tender_id in relayer.enqueue_due_jobs(db):
        log.info("tender %s: relay job created", tender_id)


def step_run_jobs(db: Session) -> None:
    relayer.fail_stale_running_jobs(db)
    if auto_open.active() or chain_actions.active() or midnight_jobs.active():
        return
    # process_pending_jobs runs at most a small batch per loop, so one slow chain cannot block
    # the milestone sync for long.
    for outcome in relayer.process_pending_jobs(db):
        log.info(
            "job %s (tender %s): %s %s",
            outcome.job_id,
            outcome.tender_id,
            outcome.result,
            outcome.detail,
        )


def step_sync_milestones(db: Session) -> None:
    """Reads the Cardano escrow of each awarded tender and records milestone payments."""
    if not settings.blockfrost_project_id:
        return
    tenders = db.scalars(
        select(Tender).where(
            Tender.status == "awarded",
            Tender.awarded_tx.is_not(None),
            Tender.escrow_tx.is_not(None),
        )
    ).all()
    for tender in tenders:
        try:
            chain_sync.sync_tender(db, tender)
        except cardano.CardanoError as exc:
            db.rollback()
            log.warning("tender %s: could not read the escrow: %s", tender.id, exc)
        except Exception:
            db.rollback()
            log.exception("tender %s: milestone sync failed", tender.id)


_bid_poller = BidPoller()


def step_sync_midnight_bids(db: Session) -> None:
    """Collect completed reads and schedule at most one optional read without blocking WSL stdout mode."""
    _bid_poller.tick(db, allow_start=not (auto_open.active() or chain_actions.active() or midnight_jobs.active()))


def step_auto_open(db: Session) -> None:
    """Start / collect one-click "Open bidding" runs (open-tender.mjs). Never blocks the loop."""
    auto_open.step(db)


def step_auto_payments(db: Session) -> None:
    if not settings.auto_settle:
        return
    ids = db.scalars(select(Tender.id).where(Tender.status == "awarded", Tender.escrow_version == 2)).all()
    for tender_id in ids:
        try:
            tender = lifecycle.get_tender(db, tender_id, lock=True)
            if tender.status != "awarded" or chain_actions.state_of(db, tender, "release").state != "idle":
                db.rollback()
                continue
            from app.services.integrity import payment_held
            if payment_held(db,tender.id):
                db.rollback()
                continue
            next_milestone = next((m for m in tender.milestones if m.status != "released"), None)
            if next_milestone and next_milestone.status == "approved" and next_milestone.auditor_approved_at and chain_actions.enabled("release"):
                chain_actions.request_release(db, tender, next_milestone.position)
            else:
                db.rollback()
        except Exception:
            db.rollback()
            log.exception("Cannot queue payment for tender %s", tender_id)


def step_chain_actions(db: Session) -> None:
    """Start / collect "Cancel & refund" and "Pay on Cardano" runs. Never blocks the loop."""
    chain_actions.step(db)


def step_midnight_jobs(db: Session) -> None:
    """Send browser-sealed bids and reveals to Midnight, one at a time. Never blocks the loop."""
    midnight_jobs.step(db)


def step_notifications(db: Session) -> None:
    from app.routers.nexus import collect
    from app.models.user import User
    from app.core.security import Principal
    for user in db.scalars(select(User).where(User.is_active.is_(True))).all():
        collect(db, Principal(role=user.role,user_id=user.id))


STEPS = (
    step_midnight_jobs,
    step_auto_open,
    step_auto_payments,
    step_chain_actions,
    step_open_to_reveal,
    step_create_jobs,
    step_run_jobs,
    step_sync_midnight_bids,
    step_sync_milestones,
    step_notifications,
)


def step_simulate_awards(db):
    from app.services.simulation import award_due
    award_due(db)


def run_once(*, report_progress: bool = False) -> int:
    """One pass of every step. Each step has its own session, so one failure cannot block the rest."""
    failed = 0
    for step in ((step_open_to_reveal, step_simulate_awards, step_notifications) if settings.profile == "test" else STEPS):
        started = time.monotonic()
        if report_progress:
            readiness.heartbeat("running", failed, current_step=step.__name__)
        with SessionLocal() as db:
            try:
                step(db)
            except Exception:
                db.rollback()
                failed += 1
                log.exception("worker step %s failed", step.__name__)
            finally:
                elapsed = time.monotonic() - started
                if elapsed >= 5:
                    log.info("worker step %s took %.1fs", step.__name__, elapsed)
    return failed


def main() -> None:
    from app.core.profiles import bind_database
    bind_database(engine)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    log.info(
        "worker started (every %s seconds, winner source: %s)",
        settings.worker_interval_seconds,
        settings.winner_source,
    )
    with engine.connect() as guard:
        if engine.dialect.name == "postgresql" and not guard.execute(text("SELECT pg_try_advisory_lock(634780112)")).scalar():
            raise SystemExit("Another CleanTender worker is running.")
        try:
            missing = readiness.missing_schema(guard)
            if missing:
                raise SystemExit("Database schema outdated. Run python apply_migrations.py. Missing: " + ", ".join(missing))
            _run_forever()
        finally:
            if engine.dialect.name == "postgresql":
                guard.execute(text("SELECT pg_advisory_unlock(634780112)"))

def _run_forever() -> None:
    with SessionLocal() as db:
        recover_interrupted(db)
        auto_open.recover_interrupted(db)
        chain_actions.recover_interrupted(db)
        midnight_jobs.recover_interrupted(db)
    try:
        while True:
            readiness.heartbeat("running")
            failed = run_once(report_progress=True)
            readiness.heartbeat("idle", failed)
            time.sleep(settings.worker_interval_seconds)
    except KeyboardInterrupt:
        log.info("worker stopped")
    finally:
        _bid_poller.close()
        readiness.heartbeat("stopped")


if __name__ == "__main__":
    main()
