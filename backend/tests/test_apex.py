"""Apex HTTP acceptance and privacy checks using an isolated database."""
from datetime import UTC, datetime, timedelta
from sqlalchemy.orm import Session
from test_contract_workspaces import api, auth
from app.models.tender import Tender
from app.services import simulation, bid_commitments, tender_lifecycle
from app.core.config import settings
from app.models.chain_event import ChainEvent


def test_questions_equal_access_and_no_author_identity(api):
    c,engine=api
    base='/tenders/2/clarifications'
    assert c.post(base,json={'text':'Can alternate equipment be used?'},headers=auth(1)).status_code==403
    r=c.post(base,json={'text':'Can alternate equipment be used?'},headers=auth(2));assert r.status_code==201,r.text
    q=r.json();assert 'author_id' not in q
    path=f'{base}/{q["id"]}/answer'
    assert c.post(path,json={'text':'Use the specification.'},headers=auth(6)).status_code==403
    assert c.post(path,json={'text':'Use the specification.'},headers=auth(1)).status_code==200
    assert c.post(path,json={'text':'Changed specification.'},headers=auth(1)).status_code==409
    assert c.get(base).json()==c.get(base,headers=auth(5)).json()
    with Session(engine) as db:
        db.get(Tender,2).bidding_end=datetime.now(UTC)-timedelta(seconds=2);db.commit()
    assert c.post(base,json={'text':'Late question'},headers=auth(2)).status_code==409


def test_bookmarks_isolated_and_private_drafts(api):
    c,engine=api
    assert c.get('/my/bookmarks').status_code==401
    assert c.put('/my/bookmarks/2',headers=auth(2)).status_code==200
    assert c.put('/my/bookmarks/2',headers=auth(2)).status_code==200
    assert len(c.get('/my/bookmarks',headers=auth(2)).json())==1
    assert c.get('/my/bookmarks',headers=auth(5)).json()==[]
    assert c.delete('/my/bookmarks/2',headers=auth(5)).status_code==200
    assert c.get('/my/bookmarks/2',headers=auth(2)).json()=={'saved':True}
    with Session(engine) as db:
        db.get(Tender,2).status='draft';db.commit()
    assert c.get('/tenders/2/clarifications').status_code==403
    assert c.put('/my/bookmarks/2',headers=auth(5)).status_code==403
    assert c.get('/my/bookmarks',headers=auth(2)).json()==[]
    assert sum(x['count'] for x in c.get('/public/tender-categories').json())==1


def test_simulated_full_procurement(api,monkeypatch):
    c,engine=api
    assert c.post('/tenders/1/milestones/0/simulate-payment',headers=auth(1)).status_code==409
    monkeypatch.setenv('CT_PROFILE','test')
    monkeypatch.setattr(settings,'app_env','development')
    monkeypatch.setattr(settings,'allow_placeholder_chain_refs',True)
    monkeypatch.setattr(settings,'winner_source','database')
    # No external chain process may be called by this test.
    def forbidden(*args,**kwargs): raise AssertionError('external transaction called')
    from app.services import relayer,chain_actions,midnight
    monkeypatch.setattr(relayer,'_relay',forbidden)
    monkeypatch.setattr(midnight,'read_state',forbidden)
    now=datetime.now(UTC)
    r=c.post('/tenders',headers=auth(1),json={'title':'Simulation acceptance tender','category':'Equipment','budget_lovelace':10000000,'bidding_end':(now+timedelta(hours=1)).isoformat(),'reveal_end':(now+timedelta(hours=2)).isoformat(),'milestones':[{'amount_lovelace':10000000}],'auto_publish':True});assert r.status_code==201,r.text
    tid=r.json()['id'];assert r.json()['escrow_version']==2;auditor=r.json()['assigned_auditor_id']
    base=f'/tenders/{tid}';payout='c'*56
    bids=[(2,'12'*32,7000000),(5,'34'*32,8000000)]
    for uid,secret,amount in bids:
        r=c.post(base+'/bids',headers=auth(uid),json={'bidder_key':bid_commitments.midnight_bidder_key(secret),'commitment':bid_commitments.midnight_commitment(tid,secret,amount,payout)});assert r.status_code==201,r.text
    public=c.get(base+'/bids',headers=auth(1)).json();assert all(b['revealed_amount'] is None and 'vendor_id' not in b for b in public)
    with Session(engine) as db:
        db.get(Tender,tid).bidding_end=now-timedelta(seconds=1);db.commit();tender_lifecycle.advance_open_tenders(db)
    for uid,secret,amount in bids:
        r=c.post(base+'/bids/reveal',headers=auth(uid),json={'secret':secret,'amount_lovelace':amount,'payout_key':payout});assert r.status_code==200,r.text
    with Session(engine) as db:
        t=db.get(Tender,tid);t.reveal_end=datetime.now(UTC)+timedelta(seconds=1);db.commit()
        assert simulation.award_due(db)==[]
        assert simulation.award_due(db,datetime.now(UTC)+timedelta(seconds=2))==[tid]
        assert simulation.award_due(db,datetime.now(UTC)+timedelta(seconds=2))==[]
    assert c.get(base).json()['winning_bid']==7000000
    contract=f'/contracts/{tid}';assert c.get(contract,headers=auth(5)).status_code==403
    assert c.get(contract,headers=auth(1)).json()['supplier']['email']=='2@example.test'
    m=base+'/milestones/0'
    assert c.post(m+'/approve',headers=auth(1)).status_code==409
    r=c.post(contract+'/milestones/0/deliveries',headers=auth(2),data={'summary':'Completed equipment delivery'});assert r.status_code==201,r.text
    assert c.post(m+'/approve',headers=auth(1)).status_code==200
    assert c.post(m+'/simulate-payment',headers=auth(1)).status_code==409
    assert c.post(m+'/audit',headers=auth(auditor)).status_code==200
    assert c.post(m+'/simulate-payment',headers=auth(5)).status_code==403
    r=c.post(m+'/simulate-payment',headers=auth(1));assert r.status_code==200,r.text
    assert r.json()['release_tx'] is None
    assert c.get(base).json()['status']=='completed'
    assert c.post(m+'/simulate-payment',headers=auth(1)).status_code==200
    with Session(engine) as db:
        events=db.query(ChainEvent).filter_by(tender_id=tid,event_type='simulated_milestone_released').all()
        assert len(events)==1 and events[0].tx_hash is None


def test_qualification_requirements_are_frozen_after_publication(api):
    c,engine=api
    with Session(engine) as db:
        db.get(Tender,2).status='draft';db.commit()
    path='/tenders/2'
    assert c.patch(path,headers=auth(6),json={'qualification_requirements':'Required certificate'}).status_code==403
    # Existing fixture milestone total differs from its budget; keep the draft consistent.
    r=c.patch(path,headers=auth(1),json={'qualification_requirements':'Required certificate','budget_lovelace':7000000});assert r.status_code==200,r.text
    assert r.json()['qualification_requirements']=='Required certificate'
    with Session(engine) as db:
        db.get(Tender,2).status='open';db.commit()
    assert c.get(path).json()['qualification_requirements']=='Required certificate'
    assert c.patch(path,headers=auth(1),json={'qualification_requirements':'Changed certificate'}).status_code==409
