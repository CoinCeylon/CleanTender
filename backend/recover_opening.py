"""Inspect or reset a failed demo opening, after OFFLINE operator reconciliation."""
import argparse
import os
from pathlib import Path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('tender_id', type=int)
    p.add_argument('--apply', action='store_true', help='Archive journal and reset after explicit attestation')
    p.add_argument('--evidence', default='', help='Brief reconciliation note, no credentials')
    args = p.parse_args()
    if os.environ.get('CT_PROFILE') != 'demo':
        p.error('Explicit CT_PROFILE=demo required; this utility refuses other profiles.')
    from app.core.config import settings
    from app.core.errors import AppError
    from app.core.process import build_argv
    from app.core.profiles import bind_database
    from app.db.session import SessionLocal, engine
    from app.services.open_recovery import inspect_failed, reset_failed
    import app.models  # register ORM models
    if not settings.midnight_mode or not settings.relayer_workdir:
        p.error('Configured Midnight demo and RELAYER_WORKDIR required.')
    workdir = Path(settings.relayer_workdir)
    argv = build_argv(settings.open_tender_command, {'tender': str(args.tender_id)})
    if not workdir.is_absolute() or not (workdir / 'open-tender.mjs').is_file() or not any(a == 'open-tender.mjs' for a in argv):
        p.error('Only the standard open-tender.mjs command and absolute scripts directory are supported.')
    bind_database(engine)
    journal = workdir / '.cleantender-open' / f'{args.tender_id}.json'
    try:
        with SessionLocal() as db:
            tender, state = inspect_failed(db, args.tender_id, journal)
            print(f'Tender {tender.id}: failed draft; journal: {journal}')
            print('Journal present:', state is not None)
            print('Midnight submission uncertain:', bool(state and (state.get('deploySubmitting') or 'deploySubmitting' not in state)))
            print('No recorded contract/escrow/uncertain lock found. THIS IS NOT proof of no chain writes.')
            if not args.apply:
                print('Inspection only; no changes made. See docs/hackathon/OPENING-RECOVERY.md.')
                return 0
            if not args.evidence.strip() or len(args.evidence) > 500:
                p.error('--apply requires --evidence with a genuine reconciliation note (1–500 characters).')
            print('Stop API, worker, and all opening/chain CLI processes. Confirm no Midnight deployment or Cardano funding occurred in ANY previous attempt.')
            expected = f'RESET {tender.id} NO CHAIN WRITES'
            if input(f'Type {expected!r} to attest: ') != expected:
                print('Cancelled; no changes made.')
                return 1
            archive = reset_failed(db, tender.id, journal, confirmed=True, evidence=args.evidence)
            print('Recovery recorded. Archived journal:', archive or '(none existed)')
            print('Restart services, edit and save deadlines, then open bidding.')
            return 0
    except AppError as exc:
        print('Recovery refused:', exc.message)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
