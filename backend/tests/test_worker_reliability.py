"""Regression for WSL service error 0x80072746 and the resulting NUL DB failure.
No external blockchain commands or database credentials are used by these tests.
"""
import codecs
import subprocess
import sys
from concurrent.futures import Future
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import Mock

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from test_contract_workspaces import api, auth
from app.core import process
from app.core.config import settings
from app.models.relay_job import RelayJob
from app.models.tender import Tender
from app.models.bid_index import BidIndex
from app.services import auto_open, cardano, chain_actions, midnight, midnight_jobs, readiness, relayer
from app.services.bid_poll import BidPoller
from app.workers import run

MESSAGE = 'An existing connection was forcibly closed by the remote host.\r\nError code: Wsl/Service/0x80072746\r\n'


@pytest.mark.parametrize('data', [MESSAGE.encode('utf-16-le'), MESSAGE.encode('utf-16-be'),
    codecs.BOM_UTF16_LE + MESSAGE.encode('utf-16-le'), codecs.BOM_UTF16_BE + MESSAGE.encode('utf-16-be'),
    MESSAGE.encode('utf-8')])
def test_decode_wsl_error(data):
    assert process.decode_output(data) == MESSAGE
    assert '\x00' not in process.decode_output(data)


def test_utf8_json_and_invalid_bytes_not_confused():
    good = '{"title":"සිංහල — café"}'
    assert process.decode_output(good.encode()) == good
    assert process.decode_output(b'abc\xff') == 'abc\ufffd'
    assert process.safe_diagnostic('x\x00y\ud800') == 'xy?'
    assert process.decode_output(b'{"a":\x00"b"}') == '{"a":\x00"b"}'


def test_run_command_uses_binary_streams(monkeypatch):
    monkeypatch.delenv('CT_PROFILE', raising=False)
    # Local Python child only; mimic WSL's UTF-16 stderr and normal UTF-8 stdout.
    child = 'import sys;sys.stdout.buffer.write(b"{}\\n");sys.stderr.buffer.write('+repr(MESSAGE.encode('utf-16-le'))+');sys.exit(1)'
    result = process.run_command([sys.executable, '-c', child], timeout=10)
    assert result.returncode == 1 and result.stdout == '{}\n' and result.stderr == MESSAGE


def test_reader_rejects_failed_exit_even_if_json_present(monkeypatch):
    monkeypatch.setattr(settings, 'relayer_read_command', 'wsl -d Ubuntu -- bash -ic "reader {contract}"')
    monkeypatch.setattr(midnight, 'run_command', lambda *a, **k: process.CommandResult(4294967295, '{"hasWinner":true}', MESSAGE.encode('utf-16-le').decode('utf-8')))
    with pytest.raises(midnight.MidnightReadError, match='Wsl/Service/0x80072746') as error:
        midnight.read_state('a'*64)
    assert '\x00' not in str(error.value)
    assert midnight.last_read_observation()['status'] == 'failed'


def test_worker_log_readers_decode_wsl(tmp_path):
    p = tmp_path / 'wsl.log'; p.write_bytes(MESSAGE.encode('utf-16-le'))
    for reader in (auto_open._tail, midnight_jobs._output, chain_actions._output):
        assert 'Wsl/Service/0x80072746' in reader(str(p))
        assert '\x00' not in reader(str(p))


def setup_relay(db):
    t = db.get(Tender, 2); t.status='reveal'; t.midnight_contract='a'*64; t.escrow_tx='b'*64
    t.bidding_end=datetime.now(UTC)-timedelta(hours=2);t.reveal_end=datetime.now(UTC)-timedelta(hours=1)
    db.commit()
    j=RelayJob(tender_id=2,status='pending',next_attempt_at=datetime.now(UTC)-timedelta(minutes=1));db.add(j);db.commit();return j.id


def test_transient_reader_error_persists_retry(api, monkeypatch):
    _, engine=api
    monkeypatch.setattr(settings,'relayer_max_attempts',5)
    monkeypatch.setattr(settings,'relayer_backoff_seconds',30)
    with Session(engine) as db:
        jid=setup_relay(db)
        # SQLite normally accepts NUL strings. Enforce the relevant PostgreSQL restriction
        # in this fixture so the exact regression fails if diagnostics are not sanitized.
        db.execute(text("CREATE TRIGGER reject_nul BEFORE UPDATE ON relay_jobs WHEN instr(NEW.last_error, char(0)) > 0 BEGIN SELECT RAISE(ABORT, 'NUL not allowed'); END"));db.commit()
        raw=MESSAGE.encode('utf-16-le').decode('utf-8')
        monkeypatch.setattr(relayer,'_execute',Mock(side_effect=relayer.TransientRelayError(raw)))
        started=datetime.now(UTC)-timedelta(minutes=3)
        db.get(RelayJob,jid).next_attempt_at=started-timedelta(seconds=1);db.commit()
        outcome=relayer.process_next_job(db,started)
        j=db.get(RelayJob,jid)
        assert outcome.result=='retry' and j.status=='pending' and j.attempts==1
        assert '\x00' not in j.last_error and 'Wsl/Service/0x80072746' in j.last_error
        from app.schemas.common import to_utc
        assert to_utc(j.next_attempt_at)>datetime.now(UTC)+timedelta(seconds=25)
        assert j.tx_hash is None and db.get(Tender,2).status=='reveal'


def test_uncertain_submission_remains_failed_on_restart(api, monkeypatch):
    _,engine=api
    with Session(engine) as db:
        jid=setup_relay(db)
        execute=Mock(side_effect=relayer.AmbiguousRelayError('possible submission\x00'))
        monkeypatch.setattr(relayer,'_execute',execute)
        assert relayer.process_next_job(db).result=='failed'
        assert db.get(RelayJob,jid).last_error=='possible submission'
        assert relayer.process_next_job(db) is None and execute.call_count==1
        db.get(RelayJob,jid).status='running';db.commit()
        run.recover_interrupted(db)
        assert db.get(RelayJob,jid).status=='failed'
        assert relayer.process_next_job(db) is None


def test_manual_requeue_requires_confirmation_and_unspent_escrow(api,monkeypatch):
    c,engine=api
    with Session(engine) as db:
        jid=setup_relay(db);db.get(RelayJob,jid).status='failed';db.commit()
    probe=Mock(return_value=False);monkeypatch.setattr(cardano,'original_escrow_unspent',probe)
    url='/admin/tenders/2/relay'
    assert c.post(url,headers=auth(4)).json()['error']['code']=='reconciliation_required'
    probe.assert_not_called()
    assert c.post(url+'?reconciled=true',headers=auth(4)).json()['error']['code']=='escrow_spent'
    probe.side_effect=cardano.CardanoError('network unavailable')
    assert c.post(url+'?reconciled=true',headers=auth(4)).json()['error']['code']=='escrow_unverified'
    with Session(engine) as db:
        assert db.query(RelayJob).filter_by(tender_id=2).count()==1


@pytest.mark.parametrize('consumed,expected', [(None,True),('c'*64,False)])
def test_original_escrow_probe(monkeypatch,consumed,expected):
    monkeypatch.setattr(cardano,'_get',lambda _: {'outputs':[{'inline_datum':'aa','consumed_by_tx':consumed}]})
    assert cardano.original_escrow_unspent('a'*64) is expected
    monkeypatch.setattr(cardano,'_get',lambda _: {'outputs':[{'inline_datum':'aa'}]})
    with pytest.raises(cardano.CardanoError):cardano.original_escrow_unspent('a'*64)


def test_nonblocking_poll_and_stale_result_discard(api,monkeypatch):
    _,engine=api;monkeypatch.setattr(settings,'winner_source','midnight')
    monkeypatch.setattr(settings,'relayer_read_command','wsl -d Ubuntu -- bash -ic "reader {contract}"')
    poller=BidPoller();future=Future();poller.executor=Mock();poller.executor.submit.return_value=future
    with Session(engine) as db:
        t=db.get(Tender,2);t.midnight_contract='a'*64;db.commit()
        poller.tick(db);assert poller.inflight and not future.done()
        assert not db.in_transaction()
        poller.tick(db);assert poller.executor.submit.call_count==1
        # An award was recorded before the read came back: do not apply the old snapshot.
        db.get(Tender,2).status='awarded';db.commit()
        future.set_result(midnight.WinnerInfo.model_validate({'contractAddress':'a'*64,'revealClosed':False,'hasWinner':False,'bids':[{'bidderKey':'e'*64,'commitment':'f'*64}]}))
        poller.tick(db,allow_start=False)
        assert poller.inflight is None and db.query(BidIndex).filter_by(tender_id=2,bidder_key='e'*64).count()==0


def test_poll_failure_backoff_does_not_apply_snapshot(api,monkeypatch):
    _,engine=api;monkeypatch.setattr(settings,'winner_source','midnight')
    poller=BidPoller();f=Future();f.set_exception(midnight.MidnightReadError('ECONNREFUSED'))
    poller.inflight=(2,'a'*64,f)
    with Session(engine) as db:
        poller.tick(db);assert poller.failures==1 and poller.inflight is None
        assert not db.in_transaction()


def test_health_reports_observed_failure_not_fake_health(tmp_path,monkeypatch):
    monkeypatch.setattr(readiness,'STATE',tmp_path/'worker.json')
    monkeypatch.setattr(settings,'winner_source','midnight')
    monkeypatch.setattr(midnight,'last_read_observation',lambda:{'status':'failed','at':datetime.now(UTC).isoformat()})
    readiness.heartbeat('running',current_step='step_run_jobs')
    assert readiness.midnight_status()[0]=='last read failed'
    assert readiness.midnight_status(datetime.now(UTC)+timedelta(hours=1))[0]=='read evidence stale'


def test_preprod_auth_probe_and_admin_privacy(api,monkeypatch):
    import io
    import urllib.error
    c,_=api
    monkeypatch.setattr(settings,'blockfrost_project_id','preprod'+'x'*32)
    monkeypatch.setattr(settings,'blockfrost_base_url',cardano.PREPROD_URL)
    probe=Mock(return_value=io.BytesIO(b'{"hash":"abc"}'))
    monkeypatch.setattr(cardano.urllib.request,'urlopen',probe)
    url='/admin/system-health/check-cardano'
    assert c.post(url,headers=auth(2)).status_code==403
    probe.assert_not_called()
    r=c.post(url,headers=auth(4));assert r.status_code==200 and r.json()['status']=='authenticated'
    assert settings.blockfrost_project_id not in r.text
    assert probe.call_args.args[0].full_url.endswith('/blocks/latest')
    probe.side_effect=urllib.error.HTTPError('https://example.test',403,'bad key',None,None)
    r=c.post(url,headers=auth(4));assert r.json()['status']=='authentication failed'
    assert settings.blockfrost_project_id not in r.text


def test_blockfrost_read_auth_backoff(monkeypatch):
    import io
    import urllib.error
    monkeypatch.setattr(settings,'blockfrost_project_id','preprod'+'y'*32)
    monkeypatch.setattr(cardano,'_auth_block_config',None)
    monkeypatch.setattr(cardano,'_auth_block_until',0)
    clock=Mock(return_value=100.0);monkeypatch.setattr(cardano.time,'monotonic',clock)
    req=Mock(side_effect=urllib.error.HTTPError('https://example.test',403,'bad key',None,None))
    monkeypatch.setattr(cardano.urllib.request,'urlopen',req)
    with pytest.raises(cardano.CardanoError,match='403'):cardano._get('/txs/a/utxos')
    with pytest.raises(cardano.CardanoError,match='paused'):cardano._get('/txs/b/utxos')
    assert req.call_count==1
    clock.return_value=221.0;req.side_effect=None;req.return_value=io.BytesIO(b'{"outputs":[]}')
    assert cardano._get('/txs/b/utxos')=={'outputs':[]}
    assert req.call_count==2


def test_opening_preflight_never_launches_command_on_auth_failure(api,monkeypatch):
    from app.models.chain_event import ChainEvent
    _,engine=api
    monkeypatch.setattr(settings,'winner_source','midnight')
    monkeypatch.setattr(settings,'open_tender_command','node open-tender.mjs {tender}')
    monkeypatch.setattr(cardano,'probe_auth',lambda:{'status':'authentication failed','detail':'Check project ID.'})
    popen=Mock();monkeypatch.setattr(auto_open.subprocess,'Popen',popen)
    with Session(engine) as db:
        t=db.get(Tender,2);t.status='draft';db.commit()
        auto_open.request(db,t);auto_open.step(db)
        state=auto_open.state_of(db,t);assert state.state=='failed' and state.preflight_blocked
        assert 'before command launch' in state.error
    popen.assert_not_called()


def test_opening_diagnostic_preserves_root_error(tmp_path):
    f=tmp_path/'open.log';f.write_text('Error: invalid project ID\n'+'\n'.join(f'frame {i}' for i in range(30)))
    assert 'Error: invalid project ID' in auto_open._tail(str(f))


def _failed_draft(db):
    from app.services.chain_events import record_event
    from app.models.milestone import Milestone
    t=Tender(id=39,title='Failed draft',status='draft',creator_id=1,assigned_auditor_id=3,budget_lovelace=9000000,bidding_end=datetime.now(UTC)+timedelta(hours=1),reveal_end=datetime.now(UTC)+timedelta(hours=2))
    db.add(t);db.flush();db.add(Milestone(tender_id=t.id,position=0,amount_lovelace=9000000,status='pending'))
    record_event(db,chain='cardano',event_type=auto_open.FAILED,tender_id=t.id,tx_hash=None,payload={'error':'test failure'})
    db.commit();return t


def _journal(tmp_path, **updates):
    import json
    p=tmp_path/'39.json'
    p.write_text(json.dumps({'terms':json.dumps([2,'http://localhost:8000',True,100,1,2,'a','b',[]]),**updates}))
    return p


def test_operator_reset_archives_and_unlocks_draft(api,tmp_path):
    from app.services.open_recovery import reset_failed
    from app.services.tender_lifecycle import update_draft
    from app.schemas.tender import TenderPatch
    _,engine=api
    with Session(engine) as db:
        t=_failed_draft(db);p=_journal(tmp_path,contract=None)
        with pytest.raises(Exception,match='reconcile'):update_draft(db,t.id,TenderPatch(title='New title'))
        db.rollback()
        before=p.read_bytes()
        archive=reset_failed(db,t.id,p,confirmed=True,evidence='Operator test reconciliation')
        assert archive.read_bytes()==before and not p.exists()
        assert auto_open.state_of(db,t).state=='idle'
        assert update_draft(db,t.id,TenderPatch(title='New title',bidding_end=datetime.now(UTC)+timedelta(hours=2),reveal_end=datetime.now(UTC)+timedelta(hours=3))).title=='New title'


@pytest.mark.parametrize('state',[{'contract':'a'*64},{'escrowTx':'b'*64},{'lockSubmitting':True},{'published':True}])
def test_operator_reset_refuses_recorded_chain_state(api,tmp_path,state):
    from app.services.open_recovery import reset_failed
    from app.core.errors import ConflictError
    _,engine=api
    with Session(engine) as db:
        t=_failed_draft(db);p=_journal(tmp_path,**state);before=p.read_bytes()
        with pytest.raises(ConflictError):reset_failed(db,t.id,p,confirmed=True,evidence='test')
        assert p.read_bytes()==before and auto_open.state_of(db,t).state=='failed'


def test_operator_reset_refuses_missing_attestation_or_incomplete_journal(api,tmp_path):
    from app.services.open_recovery import reset_failed
    from app.core.errors import ConflictError
    _,engine=api
    with Session(engine) as db:
        t=_failed_draft(db);p=_journal(tmp_path)
        with pytest.raises(ConflictError):reset_failed(db,t.id,p,confirmed=False,evidence='test')
        p.with_name(p.name+'.tmp').write_text('{}')
        with pytest.raises(ConflictError):reset_failed(db,t.id,p,confirmed=True,evidence='test')
        assert p.exists() and auto_open.state_of(db,t).state=='failed'


@pytest.mark.parametrize("failures", [1, 3])
def test_locked_heartbeat_preserves_last_status(tmp_path, monkeypatch, failures):
    path = tmp_path / "worker.json"
    monkeypatch.setattr(readiness, "STATE", path)
    readiness.heartbeat("running")
    before = path.read_bytes()
    replace = Path.replace
    attempts = []
    def locked(source, target):
        attempts.append(target)
        if len(attempts) <= failures:
            raise PermissionError("file is locked")
        return replace(source, target)
    monkeypatch.setattr(Path, "replace", locked)
    readiness.heartbeat("idle")
    assert len(attempts) == min(failures + 1, 3)
    assert (path.read_bytes() == before) == (failures == 3)
    assert not list(tmp_path.glob("*.tmp"))
