"""Local MVP readiness: distinguish configuration, schema and worker evidence.

No credentials or subprocess output are returned to the browser. A healthy API
is not evidence that either blockchain can accept a transaction.
"""
from datetime import UTC, datetime
from pathlib import Path
import json
import os
import logging
import time
from sqlalchemy import inspect
from app.core.config import settings
from app.db.session import Base
import app.models  # register every expected table

STATE = Path(__file__).resolve().parents[2] / '.runtime' / (f'worker-{settings.profile}.json' if settings.profile != 'legacy' else 'worker.json')


def missing_schema(connection):
    inspector = inspect(connection)
    names = set(inspector.get_table_names())
    missing = []
    for table in Base.metadata.sorted_tables:
        if table.name not in names:
            missing.append(table.name)
            continue
        columns = {c['name'] for c in inspector.get_columns(table.name)}
        missing.extend(f'{table.name}.{c.name}' for c in table.columns if c.name not in columns)
    return missing


def heartbeat(state, failed_steps=0, *, current_step=None):
    """Atomic replacement prevents the API from reading a partial JSON file."""
    from app.services.midnight import last_read_observation
    temp = STATE.with_suffix(f'.{os.getpid()}.tmp')
    try:
        STATE.parent.mkdir(exist_ok=True)
        temp.write_text(json.dumps({'state': state, 'at': datetime.now(UTC).isoformat(), 'failed_steps': failed_steps,
                                    'current_step': current_step, 'midnight_read': last_read_observation()}), encoding='utf-8')
        for attempt in range(3):
            try:
                temp.replace(STATE)
                return
            except PermissionError:
                if attempt == 2:
                    raise
                time.sleep(0.05 * (attempt + 1))
    except OSError as exc:
        logging.getLogger(__name__).warning("Could not publish worker heartbeat: %s", exc)
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass


def worker_status(now=None):
    try:
        item = json.loads(STATE.read_text(encoding='utf-8'))
        age = ((now or datetime.now(UTC)) - datetime.fromisoformat(item['at'])).total_seconds()
        if age < -5 or age > max(120, settings.worker_interval_seconds * 3):
            return 'stale — worker may be busy or stopped'
        if item['state'] == 'stopped':
            return 'stopped'
        if item['state'] == 'running':
            return 'processing'
        return 'degraded' if item['failed_steps'] else 'recent successful cycle'
    except (OSError, ValueError, KeyError, TypeError):
        return 'not observed'


def midnight_status(now=None):
    """Recent read evidence, not proof that the node/proof server can submit transactions."""
    if not settings.midnight_mode:
        return 'not used', 'Midnight is disabled in this profile.'
    try:
        item = json.loads(STATE.read_text(encoding='utf-8'))
        obs = item['midnight_read']
        moment = now or datetime.now(UTC)
        age = (moment - datetime.fromisoformat(obs['at'])).total_seconds()
        stale = max(300, settings.midnight_sync_interval_seconds * 2 + settings.relayer_command_timeout_seconds)
        if age < -5 or age > stale or item['state'] == 'stopped':
            return 'read evidence stale', 'Start/check the worker and verify the Midnight services.'
        status = obs['status']
        if status == 'failed':
            return 'last read failed', 'Check WSL, Docker and the indexer. No automatic fund recovery is attempted.'
        if status == 'read succeeded':
            return 'recent read succeeded', 'The reader returned a contract. This does not verify proof or transaction submission.'
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return 'configured — not observed', 'No recent contract read has been recorded.'
