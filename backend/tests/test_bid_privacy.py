"""Offline regression tests for sealed-bid API confidentiality and role separation."""
from datetime import UTC, datetime, timedelta
import os
os.environ.setdefault('DATABASE_URL', 'sqlite://')
os.environ.setdefault('JWT_SECRET', 'test-only-secret')
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, JSON
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.main import app
from app.db.session import Base, get_db
from app.core.security import create_access_token
from app.models.tender import Tender
from app.models.user import User
from app.models.bid_index import BidIndex
from app.models.chain_event import ChainEvent

@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(ChainEvent.__table__.c.payload, "type", JSON())
    engine=create_engine('sqlite://', connect_args={'check_same_thread':False},poolclass=StaticPool)
    Base.metadata.create_all(engine,tables=[Base.metadata.tables[n] for n in ('users','tenders','milestones','bids_index','chain_events')])
    now=datetime.now(UTC)
    with Session(engine) as db:
        for i, role in enumerate(('buyer','vendor','auditor','admin'),1):
            db.add(User(id=i,email=f'{i}@example.test',full_name=role,role=role,password_hash='unused'))
        for i, close in enumerate((now+timedelta(hours=1),now-timedelta(hours=1)),1):
            db.add(Tender(id=i,title='Test tender',status='open' if i==1 else 'reveal',creator_id=1,budget_lovelace=9000000,bidding_end=close,reveal_end=now+timedelta(hours=2)))
            for j, revealed in enumerate((None,now,now-timedelta(hours=2)),1):
                db.add(BidIndex(tender_id=i,bidder_key=str(j)*64,commitment='a'*64,placed_at=now-timedelta(hours=3),revealed_at=revealed,revealed_amount=7000000,payout_key='b'*56))
            db.add(ChainEvent(chain='midnight',event_type='bid_revealed',tender_id=i,payload={'amount_lovelace':7000000},observed_at=now))
        db.commit()
    def override():
        with Session(engine) as db: yield db
    app.dependency_overrides[get_db]=override
    try:
        with TestClient(app) as c: yield c
    finally:
        app.dependency_overrides.pop(get_db,None)
        engine.dispose()

def auth(i, role):
    return {'Authorization':'Bearer '+create_access_token(i,role,f'{i}@example.test')}

@pytest.mark.parametrize('i,role',[(1,'buyer'),(2,'vendor'),(3,'auditor'),(4,'admin'),(0,'anonymous')])
def test_bid_amounts_hidden_until_valid_reveal(api,i,role):
    headers=auth(i,role) if i else {}
    r=api.get('/tenders/1/bids',headers=headers)
    assert r.status_code==200
    assert len(r.json())==3
    assert all(b['revealed_amount'] is None and b['revealed_at'] is None and b['payout_key'] is None for b in r.json())
    assert api.get('/tenders/1/events',headers=headers).json()==[]
    r=api.get('/tenders/2/bids',headers=headers)
    assert r.status_code==200
    rows={b['bidder_key'][0]:b for b in r.json()}
    assert rows['2']['revealed_amount']==7000000
    assert rows['1']['revealed_amount'] is None
    assert rows['3']['revealed_amount'] is None

@pytest.mark.parametrize('i,role,expected',[(1,'buyer',403),(3,'auditor',403),(4,'admin',403),(0,'anonymous',401)])
def test_only_vendor_may_submit_or_reveal(api,i,role,expected):
    headers=auth(i,role) if i else {}
    assert api.post('/tenders/1/bids',headers=headers,json={'bidder_key':'a'*64,'commitment':'b'*64}).status_code==expected
    assert api.post('/tenders/2/bids/reveal',headers=headers,json={'secret':'a'*64,'amount_lovelace':7000000,'payout_key':'b'*56}).status_code==expected
