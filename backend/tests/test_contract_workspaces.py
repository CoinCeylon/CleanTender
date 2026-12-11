"""HTTP-level isolation, award identity and delivery review tests. No network calls."""
import os
from datetime import UTC,datetime,timedelta
os.environ.setdefault('DATABASE_URL','sqlite://')
os.environ.setdefault('JWT_SECRET','test-only-secret')
import pytest
from sqlalchemy import create_engine, JSON
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient
from app.main import app
from app.db.session import Base,get_db
from app.core.security import create_access_token
from app.models.user import User
from app.models.tender import Tender
from app.models.bid_index import BidIndex
from app.models.milestone import Milestone
from app.models.chain_event import ChainEvent
from app.services.contracts import resolve_winner

@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(ChainEvent.__table__.c.payload,'type',JSON())
    from app.models.midnight_job import MidnightJob
    monkeypatch.setattr(MidnightJob.__table__.c.payload,'type',JSON())
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    Base.metadata.create_all(engine,tables=[Base.metadata.tables[n] for n in ('users','tenders','milestones','bids_index','chain_events','deliveries','contract_issues','business_profiles','notifications','contract_messages','login_limits','relay_jobs','midnight_jobs','account_audit','delivery_attachments','milestone_schedules','tender_bookmarks','tender_questions','tender_visits','supplier_qualifications')])
    now=datetime.now(UTC)
    with Session(engine) as db:
        for i,role in enumerate(('buyer','vendor','auditor','admin','vendor','buyer','auditor'),1):
            db.add(User(id=i,email=f'{i}@example.test',full_name=f'Test {role} {i}',role=role,password_hash='unused'))
        for i,phase in [(1,'awarded'),(2,'open')]:
            db.add(Tender(id=i,title=f'Tender {i}',status=phase,creator_id=1,assigned_auditor_id=3,escrow_version=2,budget_lovelace=9000000,winning_bid=7000000 if i==1 else None,winning_vendor_id=2 if i==1 else None,winner_bidder_key='a'*64 if i==1 else None,bidding_end=now+timedelta(hours=-2 if i==1 else 1),reveal_end=now+timedelta(hours=-1 if i==1 else 2)))
            db.add(Milestone(tender_id=i,position=0,amount_lovelace=7000000,status='pending'))
            db.add(BidIndex(tender_id=i,bidder_key='a'*64,commitment='b'*64,vendor_id=2,identity_reveal_verified=i==1,placed_at=now-timedelta(hours=3),revealed_at=now-timedelta(hours=1,minutes=30) if i==1 else None,revealed_amount=7000000 if i==1 else None))
            db.add(BidIndex(tender_id=i,bidder_key='c'*64,commitment='d'*64,vendor_id=5,identity_reveal_verified=i==1,placed_at=now-timedelta(hours=3),revealed_at=now-timedelta(hours=1,minutes=30) if i==1 else None,revealed_amount=8000000 if i==1 else None))
        db.commit()
    def override():
        with Session(engine) as db:yield db
    app.dependency_overrides[get_db]=override
    try:
        with TestClient(app) as c:yield c,engine
    finally:
        app.dependency_overrides.pop(get_db,None);engine.dispose()

def auth(i):
    role={1:'buyer',2:'vendor',3:'auditor',4:'admin',5:'vendor',6:'buyer',7:'auditor'}[i]
    return {'Authorization':'Bearer '+create_access_token(i,role,f'{i}@example.test')}

@pytest.mark.parametrize('uid,expected',[(1,200),(2,200),(3,200),(4,200),(5,403),(6,403),(7,403)])
def test_contract_identity_is_private(api,uid,expected):
    c,_=api;r=c.get('/contracts/1',headers=auth(uid));assert r.status_code==expected
    if expected==200:assert r.json()['supplier']['email']=='2@example.test'
    assert c.get('/contracts/2',headers=auth(uid)).status_code==403
    bids=c.get('/tenders/2/bids',headers=auth(uid)).json();assert all('vendor_id' not in b and b['revealed_amount'] is None for b in bids)
    assert 'winning_vendor_id' not in c.get('/tenders/1',headers=auth(uid)).json()

def test_winner_outcomes_and_exact_identity(api):
    c,engine=api
    assert c.get('/contracts',headers=auth(5)).json()==[]
    assert c.get('/my/bid-outcomes',headers=auth(2)).json()[1]['state']=='won'
    assert c.get('/my/bid-outcomes',headers=auth(5)).json()[1]['state']=='not selected'
    with Session(engine) as db:
        t=db.get(Tender,1);assert resolve_winner(db,t,7000000)==2
        assert resolve_winner(db,t,8000000) is None
        row=db.query(BidIndex).filter_by(tender_id=1,bidder_key='a'*64).one();row.identity_reveal_verified=False
        assert resolve_winner(db,t,7000000) is None

def test_delivery_and_return_workflow(api):
    c,_=api;url='/contracts/1/milestones/0/deliveries';approve='/tenders/1/milestones/0/approve'
    assert c.post(approve,headers=auth(1)).status_code==409
    assert c.post(url,headers=auth(5),data={'summary':'Completed work'}).status_code==403
    r=c.post(url,headers=auth(2),data={'summary':'Completed work'},files={'file':('proof.txt',b'evidence','text/plain')});assert r.status_code==201,r.text
    did=r.json()['id'];download=f'/contracts/1/deliveries/{did}/download'
    assert c.get(download,headers=auth(5)).status_code==403
    assert c.get(download,headers=auth(3)).content==b'evidence'
    assert c.post(url,headers=auth(2),data={'summary':'Duplicate delivery'}).status_code==409
    assert c.post('/contracts/1/milestones/0/return',headers=auth(1),json={'reason':'Add a missing specification'}).status_code==200
    assert c.post(url,headers=auth(2),data={'summary':'Corrected evidence'}).status_code==201
    assert c.post(approve,headers=auth(1)).status_code==200
    assert c.post(approve,headers=auth(1)).status_code==200
    assert c.post('/tenders/1/milestones/0/request-changes',headers=auth(3),json={'reason':'Independent review requests more evidence'}).status_code==200
    detail=c.get('/contracts/1',headers=auth(2)).json();assert detail['milestones'][0]['deliveries'][0]['status']=='returned'
    assert c.post(url,headers=auth(2),data={'summary':'Final corrected evidence'}).status_code==201
    assert c.post(approve,headers=auth(1)).status_code==200
    assert c.post('/tenders/1/milestones/0/audit',headers=auth(3)).status_code==200

def test_private_guide_and_issue_permissions(api):
    c,_=api
    for uid in [1,2,3,5,6,7]:assert c.get('/internal/guide/admin',headers=auth(uid)).status_code==403
    assert c.get('/internal/guide/admin').status_code==403
    assert c.get('/internal/guide/admin',headers=auth(4)).status_code==200
    assert c.get('/internal/guide/auditor',headers=auth(3)).status_code==200
    assert c.get('/internal/guide/auditor',headers=auth(4)).status_code==403
    r=c.post('/contracts/1/issues',headers=auth(2),json={'reason':'Clarify specification'});assert r.status_code==201
    url=f"/contracts/1/issues/{r.json()['id']}/resolve"
    assert c.post(url,headers=auth(1),json={'reason':'Resolved concern'}).status_code==403
    assert c.post(url,headers=auth(4),json={'reason':'Resolved concern'}).status_code==200
    assert c.get('/my/workspace-alerts',headers=auth(2)).status_code==200

def test_new_bid_bound_to_submitter_and_reveal_proof(api,monkeypatch):
    from app.core.config import settings
    from app.services.bid_commitments import midnight_bidder_key,midnight_commitment
    monkeypatch.setattr(settings,'winner_source','database')
    c,engine=api;secret='e'*64;key=midnight_bidder_key(secret);payout='a'*56
    payload={'bidder_key':key,'commitment':midnight_commitment(2,secret,6000000,payout)}
    with Session(engine) as db:
        db.query(BidIndex).filter_by(tender_id=2,vendor_id=2).delete();db.commit()
    assert c.post('/tenders/2/bids',headers=auth(2),json=payload).status_code==201
    assert c.post('/tenders/2/bids',headers=auth(5),json=payload).status_code==409
    with Session(engine) as db:
        t=db.get(Tender,2);t.bidding_end=datetime.now(UTC)-timedelta(minutes=1);t.status='reveal';db.commit()
    reveal={'secret':secret,'amount_lovelace':6000000,'payout_key':payout}
    assert c.post('/tenders/2/bids/reveal',headers=auth(5),json=reveal).status_code==403
    r=c.post('/tenders/2/bids/reveal',headers=auth(2),json=reveal);assert r.status_code==200,r.text
    with Session(engine) as db:
        b=db.query(BidIndex).filter_by(tender_id=2,bidder_key=key).one();assert b.vendor_id==2 and b.identity_reveal_verified


def test_marketplace_search_phase_pagination_and_draft_privacy(api):
    c,engine=api
    now=datetime.now(UTC)
    with Session(engine) as db:
        for i,status,start,end,title in [(3,'open',-2,-1,'Awaiting award'),(4,'open',-1,1,'Reveal window'),(5,'draft',1,2,'Private draft'),(6,'open',1,3,'Supply 100% literal')]:
            db.add(Tender(id=i,title=title,status=status,creator_id=1,assigned_auditor_id=3,escrow_version=2,budget_lovelace=9000000,bidding_end=now+timedelta(hours=start),reveal_end=now+timedelta(hours=end)))
        db.commit()
    assert {t['id'] for t in c.get('/tenders?phase=waiting').json()}=={3}
    assert {t['id'] for t in c.get('/tenders?phase=reveal').json()}=={4}
    assert {t['id'] for t in c.get('/tenders?phase=open').json()}=={2,6}
    assert [t['id'] for t in c.get('/tenders',params={'q':'100%'}).json()]==[6]
    assert c.get('/tenders?phase=draft').json()==[]
    assert c.get('/tenders?phase=draft&creator_id=1',headers=auth(6)).json()==[]
    assert [t['id'] for t in c.get('/tenders?phase=draft&creator_id=1',headers=auth(1)).json()]==[5]
    assert c.get('/tenders?phase=open&sort=deadline&limit=1&offset=0').json()[0]['id'] in (2,6)
    first=c.get('/tenders?phase=open&sort=budget&limit=1').json()[0]['id']
    second=c.get('/tenders?phase=open&sort=budget&limit=1&offset=1').json()[0]['id']
    assert first!=second


def test_contract_journey_permissions_and_legacy_escrow(api):
    c,engine=api
    for uid in (1,2,3,4):
        record=c.get('/contracts/1',headers=auth(uid)).json()
        assert record['can_audit'] is (uid==3)
        assert record['escrow_version']==2
    assert c.get('/contracts/1',headers=auth(7)).status_code==403
    with Session(engine) as db:
        db.get(Tender,1).escrow_version=1;db.commit()
    assert c.get('/contracts/1',headers=auth(3)).json()['can_audit'] is False


def test_action_centre_links_to_exact_milestone(api):
    c,_=api
    assert any(a['href']=='/contracts/1#milestone-0' for a in c.get('/my/action-centre',headers=auth(2)).json()['items'] if a['title']=='Submit milestone deliverable')
    assert c.post('/contracts/1/milestones/0/deliveries',headers=auth(2),data={'summary':'Delivery ready for review'}).status_code==201
    assert any(a['href']=='/contracts/1#milestone-0' for a in c.get('/my/action-centre',headers=auth(1)).json()['items'] if a['title']=='Delivery ready for review')
    assert c.post('/tenders/1/milestones/0/approve',headers=auth(1)).status_code==200
    assert any(a['href']=='/contracts/1#milestone-0' for a in c.get('/my/action-centre',headers=auth(3)).json()['items'] if a['title']=='Independent review required')
