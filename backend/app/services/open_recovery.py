"""Offline, operator-attested recovery of a failed, unfunded demo draft.

A missing transaction reference is NOT proof of no submission. This utility is
intentionally not exposed over HTTP. Stop all application/chain command processes
before using it; a row lock cannot protect against an independently running CLI.
"""
import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from app.core.errors import ConflictError
from app.models.chain_event import ChainEvent
from app.models.bid_index import BidIndex
from app.services import auto_open, tender_lifecycle
from app.services.chain_events import record_event
from sqlalchemy import select


def inspect_failed(db, tender_id: int, journal: Path):
    tender = tender_lifecycle.get_tender(db, tender_id, lock=True)
    if tender.status != 'draft' or auto_open.state_of(db, tender).state != 'failed':
        raise ConflictError('recovery_not_failed', 'Only a failed draft can be reset.')
    if tender.midnight_contract or tender.escrow_tx:
        raise ConflictError('chain_reference_exists', 'Database contains chain references; recover the existing deployment instead.')
    if db.scalar(select(ChainEvent.id).where(ChainEvent.tender_id == tender_id, ChainEvent.event_type == 'tender_published').limit(1)) is not None:
        raise ConflictError('published_history', 'Publication history exists; reset refused.')
    if db.scalar(select(BidIndex.id).where(BidIndex.tender_id == tender_id).limit(1)) is not None:
        raise ConflictError('bid_history', 'Bid history exists; reset refused.')
    if journal.with_name(journal.name + '.tmp').exists():
        raise ConflictError('journal_incomplete', 'A temporary journal exists; reconcile it before recovery.')
    if journal.is_symlink():
        raise ConflictError('journal_symlink', 'Journal symlink refused.')
    if journal.exists():
        try:
            state = json.loads(journal.read_text(encoding='utf-8'))
            if not isinstance(state, dict) or not isinstance(state.get('terms'), str):
                raise ValueError('invalid journal')
            terms = json.loads(state['terms'])
            if not isinstance(terms, list) or len(terms) != 9 or terms[0] != 2:
                raise ValueError('unknown journal format')
        except (ValueError, OSError) as exc:
            raise ConflictError('journal_invalid', 'Journal unreadable or unsupported; reset refused.') from exc
        if any(state.get(key) not in (None, False, '') for key in ('contract', 'escrowTx', 'lockSubmitting', 'published')):
            raise ConflictError('journal_chain_reference', 'Journal contains a contract, escrow, uncertain lock or publication; reset refused.')
    else:
        state = None
    return tender, state


def reset_failed(db, tender_id: int, journal: Path, *, confirmed: bool, evidence: str):
    if not confirmed or not evidence.strip() or len(evidence) > 500:
        raise ConflictError('confirmation_required', 'Explicit reconciliation confirmation and evidence (1–500 characters) required.')
    tender, state = inspect_failed(db, tender_id, journal)
    previous = auto_open._latest(db, tender.id)
    archive = None
    if state is not None:
        folder = journal.parent / 'recovery-archive'
        folder.mkdir(exist_ok=True)
        archive = folder / f'{journal.stem}-{datetime.now(UTC):%Y%m%dT%H%M%S}-{uuid4().hex}.json'
        # Preserve the entire original journal. All services must be stopped.
        journal.rename(archive)
    try:
        recorded = record_event(db, chain='cardano', event_type=auto_open.RESET, tender_id=tender.id, tx_hash=None,
                     payload={'previous_failure_event': previous.id, 'operator_attested_no_chain_writes': True,
                              'evidence': evidence.strip(), 'archived_journal': archive.name if archive else None})
        if not recorded:
            raise RuntimeError('Recovery event was not recorded.')
        db.commit()
    except Exception:
        db.rollback()
        # Commit outcome could be uncertain. Never silently overwrite or discard the archive.
        raise RuntimeError('Recovery commit failed or is uncertain. Keep services stopped; inspect database event and archive before proceeding.')
    return archive
