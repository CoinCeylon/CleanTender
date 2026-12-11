"""MVP checks use isolated SQLite and a temporary heartbeat; no network or funds."""
import os
os.environ.setdefault('DATABASE_URL', 'sqlite://')
os.environ.setdefault('JWT_SECRET', 'test-only-secret')
from datetime import UTC, datetime, timedelta
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session
from app.core.config import settings
from app.db.session import Base, get_db
from app.main import app
from app.models.user import User
from app.models.tender import Tender
from app.routers.auth import DEMO_USERS, seed_demo_users_if_empty, DEMO_PASSWORD
from app.services import readiness
from app.core.security import create_access_token
import pytest


def test_missing_columns_are_detected():
    engine = create_engine('sqlite://')
    with engine.begin() as conn:
        conn.execute(text('CREATE TABLE tenders (id INTEGER PRIMARY KEY)'))
        missing = readiness.missing_schema(conn)
    assert 'tenders.escrow_version' in missing
    assert 'tenders.assigned_auditor_id' in missing
    assert 'milestones' in missing


def test_heartbeat_reports_failure_and_staleness(tmp_path, monkeypatch):
    monkeypatch.setattr(readiness, 'STATE', tmp_path/'worker.json')
    assert readiness.worker_status() == 'not observed'
    readiness.heartbeat('running')
    assert readiness.worker_status() == 'processing'
    readiness.heartbeat('idle', 1)
    assert readiness.worker_status() == 'degraded'
    assert readiness.worker_status(datetime.now(UTC)+timedelta(hours=1)).startswith('stale')
    readiness.heartbeat('stopped')
    assert readiness.worker_status() == 'stopped'


@pytest.fixture
def demo_db(monkeypatch):
    from sqlalchemy.pool import StaticPool
    engine = create_engine('sqlite://', connect_args={'check_same_thread':False}, poolclass=StaticPool)
    Base.metadata.create_all(engine,tables=[User.__table__])
    def override():
        with Session(engine) as db: yield db
    app.dependency_overrides[get_db] = override
    monkeypatch.setattr(settings, 'app_env', 'development')
    monkeypatch.setattr(settings, 'enable_demo_accounts', True)
    try:
        with TestClient(app) as client: yield client, engine
    finally:
        app.dependency_overrides.pop(get_db,None)
        engine.dispose()


def test_demo_accounts_seed_idempotently(demo_db):
    client, engine = demo_db
    assert client.post('/auth/seed').status_code == 200
    assert client.post('/auth/seed').status_code == 200
    with Session(engine) as db:
        users = db.scalars(select(User)).all()
        assert len(users) == 5
        assert sorted(u.role for u in users) == ['admin','auditor','buyer','vendor','vendor']
        assert all(u.wallet_address is None for u in users)
    for email, _, role, _ in DEMO_USERS:
        response = client.post('/auth/login',json={'email':email,'password':DEMO_PASSWORD})
        assert response.status_code == 200
        assert response.json()['user']['role'] == role


def test_demo_disabled_blocks_known_password_and_session(demo_db, monkeypatch):
    client, _ = demo_db
    token = client.post('/auth/login',json={'email':'admin@example.test','password':DEMO_PASSWORD}).json()['access_token']
    monkeypatch.setattr(settings,'app_env','production')
    assert client.post('/auth/seed').status_code == 403
    assert client.post('/auth/login',json={'email':'admin@example.test','password':DEMO_PASSWORD}).status_code == 403
    assert client.get('/auth/me',headers={'Authorization':'Bearer '+token}).status_code == 401
    assert not client.get('/config/chain').json()['demo_accounts_enabled']


def test_demo_requires_explicit_opt_in(demo_db, monkeypatch):
    client, _ = demo_db
    monkeypatch.setattr(settings,'enable_demo_accounts',False)
    assert client.post('/auth/seed').status_code == 403
    assert not client.get('/config/chain').json()['demo_accounts_enabled']
