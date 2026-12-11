"""Outcome evidence, privacy and lifecycle presentation; no network or chain writes."""
from datetime import UTC, datetime, timedelta
import pytest
from sqlalchemy.orm import Session
from sqlalchemy import select
from test_contract_workspaces import api, auth
from app.models import Tender, ChainEvent, RelayJob, BidIndex
from app.services import outcomes, tender_lifecycle
from app.core.config import settings


def event(db, kind, payload=None, tx=None, chain='cardano'):
    db.add(ChainEvent(tender_id=2,chain=chain,event_type=kind,tx_hash=tx,payload=payload or {}))


def closed(db, status='reveal', real=True):
    t=db.get(Tender,2);t.status=status;t.bidding_end=datetime.now(UTC)-timedelta(hours=2);t.reveal_end=datetime.now(UTC)-timedelta(hours=1)
    t.escrow_tx='a'*64;t.midnight_contract='b'*64
    event(db,'tender_published',{'placeholder_escrow':not real,'placeholder_contract':not real},t.escrow_tx)
    db.commit();return t


def test_private_draft_outcome(api):
    c,engine=api
    with Session(engine) as db:
        db.get(Tender,2).status='draft';db.commit()
    assert c.get('/tenders/2/outcome').status_code in (403,404)
    assert c.get('/tenders/2/outcome',headers=auth(2)).status_code in (403,404)
    assert c.get('/tenders/2/outcome',headers=auth(1)).status_code==200


def test_pre_reveal_counts_and_diagnostics_hidden(api):
    c,engine=api
    with Session(engine) as db:
        b=db.scalar(select(BidIndex).where(BidIndex.tender_id==2));b.revealed_at=datetime.now(UTC);b.revealed_amount=1234
        event(db,'refund_failed',{'error':'secret diagnostic path'});db.commit()
    r=c.get('/tenders/2/outcome');assert r.status_code==200
    assert r.json()['indexed_reveals'] is None and 'secret' not in r.text
    assert r.json()['reason']=='unknown'


@pytest.mark.parametrize('commitments,reveals,reason',[(0,0,'no_bids'),(2,0,'no_reveals'),(2,1,'no_valid_bids')])
def test_reason_codes(commitments,reveals,reason):
    assert outcomes.reason_from_counts(commitments,reveals)==reason


def test_legacy_cancellation_no_invented_reason_or_refund(api):
    c,engine=api
    with Session(engine) as db: closed(db,'cancelled')
    r=c.get('/tenders/2/outcome').json();assert r['reason']=='unknown' and r['refund_state']=='not_recorded' and r['refund_transaction'] is None
    report=c.get('/tenders/2/trust-report').json();assert report['outcome']==r and report['award_state']=='not_awarded'
    assert all(m['payment_state']=='not_applicable' for m in report['milestones'])


def test_recorded_refund_and_reason_survive_refresh(api):
    c,engine=api
    with Session(engine) as db:
        closed(db)
        outcomes.record_no_winner(db,2,source='midnight',reason='no_reveals')
        outcomes.record_no_winner(db,2,source='midnight',reason='no_reveals')
        event(db,'refund_started',{'reason':'no_reveals'});db.commit()
        tender_lifecycle.mark_refunded(db,2,'d'*64)
        assert len(db.scalars(select(ChainEvent).where(ChainEvent.tender_id==2,ChainEvent.event_type=='no_winner_verified')).all())==1
    r=c.get('/tenders/2/outcome').json();assert r['reason']=='no_reveals' and r['source']=='midnight' and r['refund_state']=='recorded' and r['refund_transaction']=='d'*64
    assert c.get('/tenders/2/trust-report').json()['refund_transaction']=='d'*64
    assert c.get('/my/participation/2',headers=auth(2)).json()['outcome']==r
    assert c.get('/tenders/2/outcome').json()==r


def test_historical_no_winner_with_refund_request(api):
    c,engine=api
    with Session(engine) as db:
        closed(db,'cancelled');db.add(RelayJob(tender_id=2,status='failed',last_error='no bids were revealed, so there is no winner'))
        event(db,'refund_requested');event(db,'escrow_refunded',tx='d'*64);db.commit()
    r=c.get('/tenders/2/outcome').json();assert r['reason']=='no_winner' and r['reason_evidence']=='historical' and r['refund_state']=='recorded'


@pytest.mark.parametrize('kind,waiting',[('refund_requested','refund_queued'),('refund_started','refund_running'),('refund_failed','refund_failed')])
def test_refund_progress_not_confirmed(api,kind,waiting):
    c,engine=api
    with Session(engine) as db:
        closed(db);event(db,kind,{'error':'private output'});db.commit()
    r=c.get('/tenders/2/outcome');assert r.json()['waiting_state']==waiting and r.json()['refund_transaction'] is None and 'private output' not in r.text


def test_no_winner_is_not_an_award_failure(api):
    c,engine=api
    with Session(engine) as db:
        closed(db);db.add(RelayJob(tender_id=2,status='failed',last_error='private relay error'));db.commit()
    r=c.get('/tenders/2/outcome');assert r.json()['waiting_state']=='review_required' and 'private relay error' not in r.text


def test_placeholder_never_links_hash(api):
    c,engine=api
    with Session(engine) as db:
        closed(db,'cancelled',False);event(db,'simulated_no_winner',{'simulated':True});event(db,'escrow_refunded',tx='d'*64);db.commit()
    r=c.get('/tenders/2/outcome').json();assert r['refund_state']=='simulated' and r['refund_transaction'] is None


def test_buyer_cancel_records_reason(api):
    c,engine=api
    with Session(engine) as db:
        t=db.get(Tender,2);t.escrow_tx=None;t.midnight_contract=None;db.commit()
        tender_lifecycle.cancel(db,2)
        r=outcomes.snapshot(db,t);assert r['reason']=='buyer_cancelled' and r['refund_state']=='not_required'


def test_refund_finality_status(api,monkeypatch):
    c,engine=api;monkeypatch.setattr(settings,'winner_source','midnight');monkeypatch.setattr(settings,'reveal_finality_grace_seconds',120)
    with Session(engine) as db:
        t=closed(db);t.reveal_end=datetime.now(UTC)-timedelta(seconds=1);db.commit()
    assert c.get('/tenders/2/outcome').json()['waiting_state']=='finality'
    assert c.get('/tenders/2/actions').json()['finality_pending'] is True


def test_directory_and_notifications_are_scoped_and_deduplicated(api):
    c,engine=api
    with Session(engine) as db:
        closed(db,'cancelled');outcomes.record_cancelled(db,2,'no_reveals');event(db,'escrow_refunded',tx='e'*64);db.commit()
    rows=c.get('/tenders?include_outcomes=true&status=cancelled',headers=auth(1)).json()
    assert rows[0]['outcome']['reason']=='no_reveals'
    rows=c.get('/tenders?status=cancelled').json();assert rows[0]['outcome'] is None
    one=c.get('/my/notifications',headers=auth(1)).json()
    assert any(n['title']=='Tender cancelled' for n in one['items'])
    assert any(n['title']=='Escrow refund recorded' for n in one['items'])
    assert c.get('/my/notifications',headers=auth(1)).json()['total']==one['total']
    other=c.get('/my/notifications',headers=auth(6)).json()
    assert not any(n['title']=='Tender cancelled' for n in other['items'])
    vendor=c.get('/my/notifications',headers=auth(2)).json()
    assert any(n['title']=='Tender cancelled' for n in vendor['items'])


def test_event_reasons_allowlisted(api):
    c,engine=api
    with Session(engine) as db:
        event(db,'open_failed',{'reason':'private recovery note','source':'internal'});event(db,'tender_cancelled',{'reason':'no_reveals','source':'midnight','error':'private'});db.commit()
    events=c.get('/tenders/2/events').json()
    assert next(e for e in events if e['event_type']=='open_failed')['payload']=={}
    assert next(e for e in events if e['event_type']=='tender_cancelled')['payload']=={'reason':'no_reveals','source':'midnight'}
