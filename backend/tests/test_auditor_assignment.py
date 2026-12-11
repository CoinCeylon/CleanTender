"""Offline persistence and authorization tests for per-tender managed-wallet assignment."""
import os
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
os.environ.setdefault('DATABASE_URL','sqlite://')
os.environ.setdefault('JWT_SECRET','test-only-secret')
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.errors import AppError
from app.db.session import Base
from app.models.user import User
from app.models.tender import Tender
from app.models.milestone import Milestone
from app.services import auditor_assignment as assignment, auto_open

@pytest.fixture
def db():
    engine=create_engine('sqlite://')
    Base.metadata.create_all(engine,tables=[User.__table__,Tender.__table__,Milestone.__table__])
    with Session(engine) as session:
        for i,role in [(1,'buyer'),(2,'auditor'),(3,'auditor'),(4,'admin'),(5,'vendor')]:
            session.add(User(id=i,email=f'{i}@test.invalid',role=role,full_name=role,password_hash='unused'))
        session.commit()
        yield session
    engine.dispose()

def add_tender(db, owner=1):
    now=datetime.now(UTC)
    t=Tender(title='Tender',creator_id=owner,budget_lovelace=2000000,bidding_end=now+timedelta(days=1),reveal_end=now+timedelta(days=2))
    db.add(t);db.flush()
    db.add(Milestone(tender_id=t.id,position=0,amount_lovelace=2000000));db.commit()
    return t

def test_assignment_without_env_and_balanced(db,monkeypatch):
    monkeypatch.setattr(settings,'auditor_user_id',0)
    first,second,third=[add_tender(db) for _ in range(3)]
    assert assignment.assign(db,first)==2
    assert assignment.assign(db,second)==3
    assert assignment.assign(db,third)==2
    db.commit();db.expire_all()
    assert first.assigned_auditor_id==2 and second.assigned_auditor_id==3
    assert assignment.assign(db,first)==2

def test_never_assign_creator(db):
    t=add_tender(db,owner=2)
    assert assignment.assign(db,t)==3

def test_no_auditor_does_not_assign_admin(db):
    for i in (2,3): db.get(User,i).role='vendor'
    db.commit();t=add_tender(db)
    with pytest.raises(AppError,match='No independent auditor'): assignment.assign(db,t)
    assert t.assigned_auditor_id is None

def test_legacy_requires_original_mapping(db,monkeypatch):
    t=add_tender(db);t.escrow_version=2
    monkeypatch.setattr(settings,'auditor_user_id',0)
    with pytest.raises(AppError,match='predates automatic assignment'): assignment.assign(db,t,legacy=True)
    monkeypatch.setattr(settings,'auditor_user_id',3)
    assert assignment.assign(db,t,legacy=True)==3
    monkeypatch.setattr(settings,'auditor_user_id',2)
    assert assignment.can_audit(t,3) and not assignment.can_audit(t,2)

def test_assigned_auditor_is_not_replaced(db):
    t=add_tender(db);assert assignment.assign(db,t)==2
    db.get(User,2).role='vendor';db.commit()
    with pytest.raises(AppError,match='no longer eligible'): assignment.assign(db,t)
    assert t.assigned_auditor_id==2

def test_open_request_assigns_automatically(db,monkeypatch):
    monkeypatch.setattr(settings,'auditor_user_id',0)
    monkeypatch.setattr(settings,'winner_source','midnight')
    monkeypatch.setattr(settings,'open_tender_command','node open-tender.mjs {tender}')
    t=add_tender(db)
    # SQLite strips timezone from dates; restore as returned by production PostgreSQL.
    t.bidding_end=t.bidding_end.replace(tzinfo=UTC);t.reveal_end=t.reveal_end.replace(tzinfo=UTC)
    with patch.object(auto_open,'state_of',side_effect=[auto_open.OpenState('idle'),auto_open.OpenState('queued')]),patch.object(auto_open,'record_event') as event:
        assert auto_open.request(db,t).state=='queued'
        assert event.call_args.kwargs['payload']['assigned_auditor_id']==2
    assert t.assigned_auditor_id==2
