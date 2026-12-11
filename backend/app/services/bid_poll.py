"""Bounded, read-only Midnight polling. Never pass a database session to a thread.

Only the bundled stdout-only reader is run asynchronously. Legacy shared-output
file configurations retain serialized reads. All ledger writes remain in the
main worker and a late result is discarded when the tender/contract changed.
"""
import logging
import time
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.tender import Tender
from app.schemas.common import to_utc
from app.services import midnight, midnight_sync

log = logging.getLogger(__name__)


class BidPoller:
    def __init__(self):
        self.executor: ThreadPoolExecutor | None = None
        self.inflight: tuple[int, str, Future] | None = None
        self.last: dict[int, float] = {}
        self.failures = 0
        self.retry_after = 0.0

    def _apply(self, db: Session, tender_id: int, contract: str, info: midnight.WinnerInfo) -> None:
        # Lock and reload the current record, not the stale object captured at submission.
        tender = db.scalars(select(Tender).where(Tender.id == tender_id).with_for_update()
                            .execution_options(populate_existing=True)).first()
        if (not tender or tender.status not in ('open', 'reveal') or tender.midnight_contract != contract
                or info.contract_address.lower() != contract.lower()):
            db.rollback()
            return
        actions = midnight_sync.apply_bids(db, tender_id, info.bids)
        db.commit()
        if actions:
            log.info('tender %s: midnight bids %s', tender_id, ', '.join(actions))

    def _collect(self, db: Session, tender_id: int, contract: str, future: Future) -> None:
        try:
            info = future.result()
        except midnight.MidnightReadError as exc:
            db.rollback()
            self.failures += 1
            # Back off only optional bid polling, never the authoritative relay or user commands.
            delay = min(300, 30 * 2 ** min(self.failures - 1, 4))
            self.retry_after = time.monotonic() + delay
            log.warning('tender %s: Midnight bid read failed; polling backs off %ss: %s', tender_id, delay, exc)
            return
        self.failures = 0
        self.retry_after = 0.0
        self._apply(db, tender_id, contract, info)

    def tick(self, db: Session, *, allow_start: bool = True) -> None:
        if self.inflight:
            tender_id, contract, future = self.inflight
            if not future.done():
                return
            self.inflight = None
            self._collect(db, tender_id, contract, future)
        if not settings.midnight_mode or not allow_start or time.monotonic() < self.retry_after:
            return
        now = time.monotonic()
        interval = max(settings.midnight_sync_interval_seconds, settings.worker_interval_seconds)
        # The final authoritative reader belongs to the relay, not this optional poller.
        tenders = db.execute(select(Tender.id, Tender.midnight_contract, Tender.reveal_end).where(
            Tender.status.in_(['open', 'reveal']), Tender.midnight_contract.is_not(None))).all()
        active = {tid for tid, _, _ in tenders}
        self.last = {tid: ts for tid, ts in self.last.items() if tid in active}
        due = [(tid, contract) for tid, contract, deadline in tenders
               if to_utc(deadline) > datetime.now(UTC) and now - self.last.get(tid, -1e9) >= interval]
        if not due:
            return
        tid, contract = min(due, key=lambda row: (self.last.get(row[0], -1e9), row[0]))
        self.last[tid] = now
        db.rollback()  # no DB transaction is held while waiting for the external read
        if midnight.stdout_reader_configured():
            if self.executor is None:
                self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='midnight-read')
            self.inflight = (tid, contract, self.executor.submit(midnight.read_state, contract))
        else:
            # Preserve compatibility with legacy shared-file readers; only one per cycle.
            future = Future()
            try:
                future.set_result(midnight.read_state(contract))
            except Exception as exc:
                future.set_exception(exc)
            self._collect(db, tid, contract, future)

    def close(self) -> None:
        if self.executor is not None:
            # A started read has the existing subprocess timeout and cannot sign or send funds.
            self.executor.shutdown(wait=False, cancel_futures=True)
            self.executor = None
        self.inflight = None
