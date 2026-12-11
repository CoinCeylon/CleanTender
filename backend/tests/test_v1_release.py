"""v1 evidence privacy and edge-case acceptance. No live network calls."""
from datetime import UTC, datetime, timedelta
import pytest
from sqlalchemy.orm import Session
from test_contract_workspaces import api, auth
from app.models.tender import Tender
from app.models.bid_index import BidIndex
from app.models.chain_event import ChainEvent
from app.models.milestone import Milestone
from app.core.config import settings
from app.services import simulation, tender_lifecycle, bid_commitments, chain_actions


def test_report_no_private_fields_and_no_false_verification(api):
    c,engine=api
    with Session(engine) as db:
        t=db.get(Tender,1);t.escrow_tx='a'*64;t.midnight_contract='b'*64;t.awarded_tx='c'*64
        m=t.milestones[0];m.status='released';m.release_tx='d'*64;t.status='completed'
        db.add(ChainEvent(chain='cardano',event_type='tender_published',tender_id=1,tx_hash=t.escrow_tx,payload={'placeholder_escrow':False,'placeholder_contract':False}))
        db.add(ChainEvent(chain='cardano',event_type='winner_relayed',tender_id=1,tx_hash=t.awarded_tx,payload={'verified_by':'midnight','private':'secret','vendor_id':2}))
        db.commit()
    r=c.get('/tenders/1/trust-report');assert r.status_code==200,r.text
    report=r.json();assert report['mode']=='testnet' and report['award_state']=='recorded' and report['winner_source']=='midnight'
    assert report['milestones'][0]['payment_state']=='unverified_record' and report['milestones'][0]['transaction'] is None
    for secret in ['vendor_id','@example.test','"private":','bidder_key','payout_key','"commitment":']:
        assert secret not in r.text
    assert r.headers['cache-control']=='no-store'
    with Session(engine) as db:
        db.add(ChainEvent(chain='cardano',event_type='milestone_released',tender_id=1,tx_hash='d'*64,payload={'position':0,'amount_lovelace':7000000}));db.commit()
    assert c.get('/tenders/1/trust-report').json()['milestones'][0]['transaction']=='d'*64


def test_report_draft_and_early_reveal_and_error_redaction(api):
    c,engine=api
    with Session(engine) as db:
        t=db.get(Tender,2);b=db.query(BidIndex).filter_by(tender_id=2).first();b.revealed_amount=7000000;b.revealed_at=datetime.now(UTC)
        db.add(ChainEvent(chain='cardano',event_type='release_failed',tender_id=2,tx_hash=None,payload={'error':'private-diagnostic/path','position':0}));db.commit()
    r=c.get('/tenders/2/trust-report').json();assert r['indexed_reveals']==0 and r['winning_bid'] is None
    assert 'private-diagnostic' not in c.get('/tenders/2/actions').text
    assert c.get('/tenders/2/actions').json()['revealed_bids']==0
    with Session(engine) as db:
        t=db.get(Tender,2);t.status='draft';db.commit()
    assert c.get('/tenders/2/trust-report').status_code==404
    assert c.get('/tenders/2/trust-report',headers=auth(1)).status_code==404


@pytest.mark.parametrize('scenario',['no_bids','no_reveal','tie'])
def test_exceptional_simulated_tenders(api,monkeypatch,scenario):
    c,engine=api;monkeypatch.setenv('CT_PROFILE','test');monkeypatch.setattr(settings,'app_env','development');monkeypatch.setattr(settings,'allow_placeholder_chain_refs',True);monkeypatch.setattr(settings,'winner_source','database')
    now=datetime.now(UTC)
    r=c.post('/tenders',headers=auth(1),json={'title':'Edge scenario '+scenario,'budget_lovelace':10000000,'bidding_end':(now+timedelta(hours=1)).isoformat(),'reveal_end':(now+timedelta(hours=2)).isoformat(),'milestones':[{'amount_lovelace':10000000}],'auto_publish':True});assert r.status_code==201,r.text
    tid=r.json()['id'];base=f'/tenders/{tid}';payout='c'*56;amount=7000000
    bids=[(2,'12'*32),(5,'34'*32)]
    if scenario!='no_bids':
        for uid,secret in bids:
            assert c.post(base+'/bids',headers=auth(uid),json={'bidder_key':bid_commitments.midnight_bidder_key(secret),'commitment':bid_commitments.midnight_commitment(tid,secret,amount,payout)}).status_code==201
    with Session(engine) as db:
        db.get(Tender,tid).bidding_end=now-timedelta(seconds=1);db.commit();tender_lifecycle.advance_open_tenders(db)
    if scenario=='tie':
        # The Compact contract retains the first valid reveal on equal prices, not the first submission.
        for uid,secret in reversed(bids):
            assert c.post(base+'/bids/reveal',headers=auth(uid),json={'secret':secret,'amount_lovelace':amount,'payout_key':payout}).status_code==200
    with Session(engine) as db:
        db.get(Tender,tid).reveal_end=datetime.now(UTC)+timedelta(seconds=1);db.commit()
        simulation.award_due(db,datetime.now(UTC)+timedelta(seconds=2))
        assert simulation.award_due(db,datetime.now(UTC)+timedelta(seconds=3))==[]
        t=db.get(Tender,tid);assert t.status==('awarded' if scenario=='tie' else 'cancelled')
        if scenario=='tie':assert t.winning_vendor_id==5
    r=c.get(base+'/trust-report').json();assert r['mode']=='placeholder' and r['escrow_transaction'] is None and r['midnight_contract'] is None
    assert r['award_state']==('simulated' if scenario=='tie' else 'not_awarded')


def test_refund_waits_for_finality(api,monkeypatch):
    _,engine=api;monkeypatch.setattr(settings,'winner_source','midnight');monkeypatch.setattr(settings,'reveal_finality_grace_seconds',120)
    with Session(engine) as db:
        t=db.get(Tender,2);t.status='reveal';t.bidding_end=datetime.now(UTC)-timedelta(hours=1);t.reveal_end=datetime.now(UTC)-timedelta(seconds=1)
        db.commit();assert chain_actions.finality_pending(db,t)
        with pytest.raises(Exception,match='finality'):chain_actions.request_refund(db,t)
