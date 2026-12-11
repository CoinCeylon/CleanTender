"""Regression tests for v1.0.1. No external services or spending."""
from datetime import UTC, datetime, timedelta
from sqlalchemy.orm import Session
from test_contract_workspaces import api, auth
from app.models import Tender, BidIndex, TenderVisit, TenderQuestion, MidnightJob, ChainEvent, Milestone


def test_participation_is_account_scoped_and_paginated(api):
    c,engine=api
    assert c.get('/my/participation').status_code==401
    assert c.get('/my/participation',headers=auth(1)).status_code==403
    now=datetime.now(UTC)
    with Session(engine) as db:
        for i in range(3,215):
            db.add(Tender(id=i,title=f'Unrelated opportunity {i}',creator_id=6,status='open',budget_lovelace=10000000,bidding_end=now+timedelta(hours=1),reveal_end=now+timedelta(hours=2)))
        db.commit()
    a=c.get('/my/participation?kind=bid&limit=1',headers=auth(2));assert a.status_code==200,a.text
    assert a.json()['total']==2 and a.json()['items'][0]['id']==2
    b=c.get('/my/participation?kind=bid&limit=1&offset=1',headers=auth(2)).json();assert b['items'][0]['id']==1 and b['items'][0]['won']
    assert c.get('/my/participation?kind=won',headers=auth(5)).json()['items']==[]
    assert c.get('/my/participation?q=Tender%201',headers=auth(2)).json()['total']==1
    assert 'commitment' not in str(a.json()) and 'vendor_id' not in str(a.json()) and 'bidder_key' not in str(a.json()) and 'amount' not in str(a.json())


def test_history_and_bookmarks_are_private_and_independent(api):
    c,engine=api
    assert c.put('/my/tender-visits/2',headers=auth(2)).status_code==200
    assert c.put('/my/tender-visits/2',headers=auth(2)).status_code==200
    assert c.get('/my/participation?kind=viewed',headers=auth(2)).json()['total']==1
    assert c.get('/my/participation?kind=viewed',headers=auth(5)).json()['total']==0
    assert c.put('/my/bookmarks/2',headers=auth(2)).status_code==200
    assert c.delete('/my/tender-visits',headers=auth(2)).status_code==200
    assert c.get('/my/participation?kind=viewed',headers=auth(2)).json()['total']==0
    assert c.get('/my/participation?kind=saved',headers=auth(2)).json()['total']==1
    assert c.get('/my/participation?kind=bid',headers=auth(2)).json()['total']==2
    with Session(engine) as db:
        db.get(Tender,2).status='draft';db.commit()
    assert c.put('/my/tender-visits/2',headers=auth(2)).status_code==403
    assert c.get('/my/participation/2',headers=auth(2)).status_code==403
    assert c.get('/my/participation?kind=saved',headers=auth(2)).json()['total']==0


def test_clarification_queues_and_notifications(api):
    c,_=api
    q=c.post('/tenders/2/clarifications',headers=auth(2),json={'text':'Please clarify the specification.'}).json()
    assert c.get('/my/clarifications',headers=auth(2)).json()['total']==1
    assert c.get('/my/clarifications',headers=auth(5)).json()['total']==0
    assert c.get('/my/clarifications',headers=auth(6)).json()['total']==0
    assert c.get('/my/clarifications?state=unanswered',headers=auth(1)).json()['total']==1
    assert c.get('/my/clarifications',headers=auth(3)).status_code==403
    task=c.get('/my/action-centre',headers=auth(1)).json()['items']
    assert len([t for t in task if t['title']=='Answer supplier questions' and t['href']=='/tenders/2#clarifications'])==1
    assert all(t['title']!='Answer supplier questions' for t in c.get('/my/action-centre',headers=auth(6)).json()['items'])
    assert c.post(f'/tenders/2/clarifications/{q["id"]}/answer',headers=auth(1),json={'text':'Equivalent specifications are acceptable.'}).status_code==200
    assert c.get('/my/clarifications?state=unanswered',headers=auth(1)).json()['total']==0
    assert all(t['title']!='Answer supplier questions' for t in c.get('/my/action-centre',headers=auth(1)).json()['items'])
    assert any(n['title']=='Clarification answered' for n in c.get('/my/notifications',headers=auth(2)).json()['items'])
    assert not any(n['title']=='Clarification answered' for n in c.get('/my/notifications',headers=auth(5)).json()['items'])


def test_pending_bid_reveal_and_deadline_states_without_receipt(api,monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings,'winner_source','database')
    c,engine=api;now=datetime.now(UTC)
    with Session(engine) as db:
        db.add(MidnightJob(tender_id=2,bidder_key='a'*64,kind='bid',status='pending',payload={'commitment':'b'*64}));db.commit()
    assert c.get('/my/participation/2',headers=auth(2)).json()['bid_states']==['bid queued']
    with Session(engine) as db:
        db.query(MidnightJob).filter_by(tender_id=2).one().status='done'
        db.get(Tender,2).bidding_end=now-timedelta(minutes=1);db.commit()
    assert c.get('/my/participation/2',headers=auth(2)).json()['bid_states']==['reveal required']
    assert c.get('/my/participation?stage=reveal',headers=auth(2)).json()['total']==1
    tasks=c.get('/my/action-centre',headers=auth(2)).json()['items']
    assert any(t['title']=='Reveal your bid' and t['deadline'] for t in tasks)
    with Session(engine) as db:
        db.add(MidnightJob(tender_id=2,bidder_key='a'*64,kind='reveal',status='running',payload={'secret':'private'}));db.commit()
    assert c.get('/my/participation/2',headers=auth(2)).json()['bid_states']==['reveal queued']
    assert not any(t['title']=='Reveal your bid' for t in c.get('/my/action-centre',headers=auth(2)).json()['items'])


def test_operations_directory_and_activity_scope(api):
    c,engine=api;now=datetime.now(UTC)
    with Session(engine) as db:
        db.add(MidnightJob(tender_id=2,bidder_key='a'*64,kind='reveal',status='failed',payload={'secret':'never exposed'},last_error='private path'))
        db.add(ChainEvent(chain='midnight',event_type='bid_seen',tender_id=2,payload={'secret':'never exposed'},observed_at=now))
        db.add(ChainEvent(chain='midnight',event_type='bid_revealed',tender_id=2,payload={'amount_lovelace':1},observed_at=now))
        db.commit()
    assert c.get('/admin/job-directory',headers=auth(3)).status_code==403
    jobs=c.get('/admin/job-directory?state=failed&tender_id=2',headers=auth(4)).json()
    assert jobs['total']==1 and 'payload' not in str(jobs) and 'secret' not in str(jobs) and 'last_error' not in str(jobs)
    assert c.get('/my/chain-activity',headers=auth(7)).json()['total']==0
    history=c.get('/my/chain-activity',headers=auth(3)).json()
    assert history['total']==1 and history['items'][0]['event_type']=='bid_seen'
    assert 'payload' not in str(history) and 'secret' not in str(history)
    assert c.get('/my/chain-activity',headers=auth(2)).status_code==403


def test_cancelled_draft_does_not_become_public(api):
    c,engine=api;now=datetime.now(UTC)
    with Session(engine) as db:
        db.add(Tender(id=3,title='Confidential unpublished draft',category='private-category',creator_id=1,status='draft',budget_lovelace=10000000,bidding_end=now+timedelta(hours=1),reveal_end=now+timedelta(hours=2)))
        db.add(Tender(id=4,title='Published cancelled tender',category='public-category',creator_id=1,status='cancelled',escrow_tx='a'*64,budget_lovelace=10000000,bidding_end=now+timedelta(hours=1),reveal_end=now+timedelta(hours=2)))
        db.commit()
    r=c.post('/tenders/3/cancel',headers=auth(1));assert r.status_code==200,r.text
    assert c.get('/tenders/3',headers=auth(1)).status_code==200
    assert c.get('/tenders/3').status_code==403
    assert c.get('/tenders/3/bids').status_code==403
    assert c.get('/tenders/3/trust-report').status_code==404
    assert c.get('/tenders/3/clarifications').status_code==403
    assert c.put('/my/tender-visits/3',headers=auth(2)).status_code==403
    assert c.put('/my/bookmarks/3',headers=auth(2)).status_code==403
    assert {t['id'] for t in c.get('/tenders?status=cancelled').json()}=={4}
    assert {t['id'] for t in c.get('/tenders?creator_id=1&status=cancelled',headers=auth(1)).json()}=={3,4}
    assert 'private-category' not in str(c.get('/public/tender-categories').json())
    assert c.get('/admin/overview',headers=auth(3)).status_code==403
