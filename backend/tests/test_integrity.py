"""Isolated acceptance tests for v1.0.3 integrity rules; no real chain or PostgreSQL calls."""
from datetime import UTC,datetime,timedelta
from io import BytesIO
import zipfile
from unittest.mock import patch,MagicMock
from types import SimpleNamespace as NS
import pytest
from sqlalchemy.orm import Session
from test_contract_workspaces import api,auth
from app.models.tender import Tender
from app.models.bid_index import BidIndex
from app.models.chain_event import ChainEvent
from app.services import chain_actions,relayer,midnight,cardano,integrity,storage
from app.core.config import settings
from app.core.errors import AppError
from app.models.milestone import Milestone


def test_one_account_one_bid_preserves_original_receipt(api,monkeypatch):
    c,engine=api;monkeypatch.setattr(settings,'winner_source','database')
    url='/tenders/2/bids'
    assert c.post(url,headers=auth(2),json={'bidder_key':'a'*64,'commitment':'b'*64}).status_code==201
    r=c.post(url,headers=auth(2),json={'bidder_key':'e'*64,'commitment':'f'*64});assert r.status_code==409 and r.json()['error']['code']=='one_bid_per_supplier'
    assert c.post(url,headers=auth(2),json={'bidder_key':'a'*64,'commitment':'f'*64}).status_code==409
    with Session(engine) as db: assert db.query(BidIndex).filter_by(tender_id=2,vendor_id=2).count()==1


def test_qualification_review_private_and_enforced(api,monkeypatch):
    c,engine=api;monkeypatch.setattr(settings,'winner_source','database')
    with Session(engine) as db:
        t=db.get(Tender,2);t.integrity_policy=True;t.qualification_requirements='Documented relevant experience';db.query(BidIndex).filter_by(tender_id=2).delete();db.commit()
    base='/tenders/2/qualifications';bid={'bidder_key':'e'*64,'commitment':'f'*64}
    assert c.post('/tenders/2/bids',headers=auth(2),json=bid).json()['error']['code']=='qualification_required'
    r=c.post(base,headers=auth(2),json={'declaration':'Five years of equipment supply experience.','conflict_declaration':'No known conflicts.'});assert r.status_code==201,r.text
    qid=r.json()['id'];assert c.get(base,headers=auth(5)).json()['items']==[]
    assert c.get(base).status_code==401
    assert c.get(base,headers=auth(1)).status_code==403
    assert c.get(base,headers=auth(7)).status_code==403
    assert c.get('/my/qualification-queue',headers=auth(3)).json()[0]['qualification_id']==qid
    assert c.get('/my/qualification-queue',headers=auth(7)).json()==[]
    decision={'approved':True,'reason':'Declaration reviewed against published terms.','independent':True}
    url=f'{base}/{qid}/review'
    assert c.post(url,headers=auth(7),json=decision).status_code==403
    assert c.post(url,headers=auth(3),json={**decision,'independent':False}).status_code==400
    assert c.post(url,headers=auth(3),json=decision).status_code==200
    assert c.post(url,headers=auth(3),json=decision).status_code==409
    assert c.post('/tenders/2/bids',headers=auth(2),json=bid).status_code==201
    assert c.get('/my/qualification-queue',headers=auth(3)).json()==[]
    assert c.post('/tenders/2/bids',headers=auth(5),json={'bidder_key':'1'*64,'commitment':'2'*64}).status_code==409
    assert all('vendor_id' not in b for b in c.get('/tenders/2/bids').json())


def test_qualification_rejection_and_cutoff(api,monkeypatch):
    c,engine=api;monkeypatch.setattr(settings,'winner_source','database')
    with Session(engine) as db:
        t=db.get(Tender,2);t.integrity_policy=True;t.qualification_requirements='Relevant experience';db.query(BidIndex).filter_by(tender_id=2).delete();db.commit()
    base='/tenders/2/qualifications';body={'declaration':'Claimed qualification evidence.','conflict_declaration':'None declared.'}
    q=c.post(base,headers=auth(2),json=body).json()
    assert c.post(f'{base}/{q["id"]}/review',headers=auth(3),json={'approved':False,'reason':'Insufficient information.','independent':True}).status_code==200
    assert c.post('/tenders/2/bids',headers=auth(2),json={'bidder_key':'e'*64,'commitment':'f'*64}).status_code==409
    with Session(engine) as db:
        db.get(Tender,2).bidding_end=datetime.now(UTC)-timedelta(seconds=1);db.commit()
    assert c.post(base,headers=auth(5),json=body).status_code==409


def test_multiple_disputes_hold_payments_until_all_resolved(api,monkeypatch):
    c,engine=api;monkeypatch.setattr(settings,'release_command','never-run {prev_tx}')
    with Session(engine) as db:
        t=db.get(Tender,1);t.awarded_tx='a'*64;t.escrow_tx='b'*64;t.milestones[0].status='approved';t.milestones[0].auditor_approved_at=datetime.now(UTC);db.commit()
    url='/contracts/1/issues';body={'reason':'Evidence requires additional independent inspection.','formal_dispute':True}
    assert c.post(url,headers=auth(5),json=body).status_code==403
    ordinary=c.post(url,headers=auth(2),json={'reason':'An ordinary scheduling concern.'});assert ordinary.status_code==201
    assert not c.get('/contracts/1',headers=auth(2)).json()['payment_held']
    a=c.post(url,headers=auth(2),json=body).json();b=c.post(url,headers=auth(1),json=body).json()
    assert c.get('/contracts/1',headers=auth(2)).json()['payment_held']
    pay='/tenders/1/milestones/0/pay';assert c.post(pay,headers=auth(1)).json()['error']['code']=='payment_disputed'
    assert c.post(f'{url}/{a["id"]}/resolve',headers=auth(1),json={'reason':'Inspected evidence.'}).status_code==403
    assert c.post(f'{url}/{a["id"]}/resolve',headers=auth(4),json={'reason':'Inspected evidence.'}).status_code==200
    assert c.get('/contracts/1',headers=auth(2)).json()['payment_held']
    r=c.post(f'{url}/{b["id"]}/resolve',headers=auth(4),json={'reason':'Inspected all evidence.'});assert r.status_code==200 and r.json()['resolved_at']
    assert not c.get('/contracts/1',headers=auth(2)).json()['payment_held']
    assert c.post(pay,headers=auth(1)).status_code==202


def test_queued_payment_not_dispatched_after_dispute(api,monkeypatch):
    c,engine=api;monkeypatch.setattr(settings,'release_command','never-run {prev_tx}')
    with Session(engine) as db:
        t=db.get(Tender,1);t.awarded_tx='a'*64;t.escrow_tx='b'*64;t.milestones[0].status='approved';t.milestones[0].auditor_approved_at=datetime.now(UTC);db.commit()
    assert c.post('/tenders/1/milestones/0/pay',headers=auth(1)).status_code==202
    assert c.post('/contracts/1/issues',headers=auth(2),json={'reason':'Formal evidence dispute.','formal_dispute':True}).status_code==201
    with Session(engine) as db, patch.object(chain_actions.subprocess,'Popen') as spawn:
        chain_actions.step(db);spawn.assert_not_called();assert chain_actions.state_of(db,db.get(Tender,1),'release').state=='queued'


def docx(entries):
    b=BytesIO()
    with zipfile.ZipFile(b,'w') as z:
        for name in entries:z.writestr(name,'<test/>')
    b.seek(0);return b

@pytest.mark.parametrize('extra', ['../escape','word/vbaProject.bin','word/embeddings/oleObject.bin','word/activeX/control.xml'])
def test_reject_unsafe_docx(extra):
    with pytest.raises(AppError):storage.validate_docx(docx(['[Content_Types].xml','word/document.xml','_rels/.rels',extra]))

def test_docx_requires_word_parts():
    with pytest.raises(AppError):storage.validate_docx(docx(['arbitrary.txt']))
    storage.validate_docx(docx(['[Content_Types].xml','word/document.xml','_rels/.rels']))

@pytest.mark.parametrize('scenario', ['winner_mismatch','payout_mismatch','spent','unavailable','ok'])
def test_relay_checks_before_write(api,monkeypatch,scenario):
    c,engine=api;monkeypatch.setattr(settings,'winner_source','midnight')
    contract='a'*64;escrow='b'*64;key='a'*64;payout='c'*56
    with Session(engine) as db:
        t=db.get(Tender,2);t.status='reveal';t.integrity_policy=True;t.escrow_version=2;t.escrow_tx=escrow;t.midnight_contract=contract;t.reveal_end=datetime.now(UTC)-timedelta(hours=1);t.bidding_end=t.reveal_end-timedelta(hours=1);t.budget_lovelace=7000000
        b=db.query(BidIndex).filter_by(tender_id=2,vendor_id=2).one();b.identity_reveal_verified=True;b.payout_key='d'*56 if scenario=='payout_mismatch' else payout;db.commit()
        # SQLite strips tzinfo; the production PostgreSQL columns are timezone-aware.
        t=db.get(Tender,2);deadline=t.reveal_end.replace(tzinfo=UTC)
        info=midnight.WinnerInfo.model_validate({'contractAddress':contract,'revealClosed':True,'hasWinner':True,'lowestBid':'7000000','winnerPayout':payout,'winnerKey':key,'revealEnd':str(int(deadline.timestamp())),'bids':[{'bidderKey':key,'commitment':'b'*64,'revealedAmount':'6000000' if scenario=='winner_mismatch' else '7000000'}]})
        from app.schemas.common import to_utc
        t.reveal_end=deadline
        with patch.object(relayer,'get_tender',return_value=t),patch.object(relayer,'_read_winner',return_value=info),patch.object(cardano,'original_escrow_unspent',side_effect=cardano.CardanoError('unavailable') if scenario=='unavailable' else None,return_value=scenario!='spent'),patch.object(relayer,'_relay',return_value='e'*64) as send:
            if scenario=='ok':
                assert relayer._execute(db,2,contract,escrow)[0]=='e'*64;send.assert_called_once()
                assert db.query(ChainEvent).filter_by(tender_id=2,event_type='relay_preflight_verified').count()==1
            else:
                with pytest.raises((relayer.PermanentRelayError,relayer.TransientRelayError)):relayer._execute(db,2,contract,escrow)
                send.assert_not_called()

def test_simulated_payment_respects_formal_dispute(api,monkeypatch):
    from app.services import simulation
    from app.core.security import Principal
    c,engine=api;monkeypatch.setenv('CT_PROFILE','test');monkeypatch.setattr(settings,'app_env','development');monkeypatch.setattr(settings,'allow_placeholder_chain_refs',True);monkeypatch.setattr(settings,'winner_source','database')
    with Session(engine) as db:
        t=db.get(Tender,1);t.milestones[0].status='approved';t.milestones[0].auditor_approved_at=datetime.now(UTC);db.commit()
    issue=c.post('/contracts/1/issues',headers=auth(2),json={'reason':'Formal dispute before simulated payment.','formal_dispute':True});assert issue.status_code==201
    with Session(engine) as db,patch.object(simulation,'is_simulated',return_value=True):
        with pytest.raises(AppError,match='suspended'):simulation.pay(db,db.get(Tender,1),0,Principal(role='buyer',user_id=1))
    assert c.post(f'/contracts/1/issues/{issue.json()["id"]}/resolve',headers=auth(4),json={'reason':'Independent review completed.'}).status_code==200
    with Session(engine) as db,patch.object(simulation,'is_simulated',return_value=True):
        assert simulation.pay(db,db.get(Tender,1),0,Principal(role='buyer',user_id=1)).status=='released'
