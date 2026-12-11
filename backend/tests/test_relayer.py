from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.chain_event import ChainEvent
from app.models.relay_job import RelayJob
from app.models.tender import Tender
from app.services import relayer

CONTRACT = "22" * 32
ESCROW_TX = "11" * 32
RELAY_TX = "cd" * 32


def soon() -> datetime:
    return datetime.now(UTC) + timedelta(minutes=1)


@pytest.fixture
def reveal_tender(make_tender):
    return make_tender("reveal", bidding_in_h=-48, reveal_in_h=-1)


def test_happy_path_awards_the_tender(db, reveal_tender, fake_commands):
    fake_commands.winner(CONTRACT)
    assert relayer.enqueue_due_jobs(db, soon()) == [reveal_tender.id]
    outcome = relayer.process_next_job(db, soon())

    assert outcome is not None and outcome.result == "done"
    tender = db.get(Tender, reveal_tender.id, populate_existing=True)
    assert tender.status == "awarded"
    assert tender.winner_payout_key == "ab" * 28
    assert tender.winning_bid == 700
    assert tender.awarded_tx == RELAY_TX
    job = db.scalars(select(RelayJob)).one()
    assert (job.status, job.tx_hash, job.attempts) == ("done", RELAY_TX, 1)
    event = db.scalars(select(ChainEvent)).one()
    assert (event.chain, event.event_type, event.tx_hash) == ("cardano", "winner_relayed", RELAY_TX)

    # the relay command got the escrow tx and the winner file
    call = fake_commands.relay_calls[0]
    assert call[1] == ESCROW_TX
    assert '"winnerPayout": "' + "ab" * 28 + '"' in fake_commands.relay_file_contents[0]


def test_idempotent_second_run_sends_nothing(db, reveal_tender, fake_commands):
    fake_commands.winner(CONTRACT)
    relayer.enqueue_due_jobs(db, soon())
    relayer.process_next_job(db, soon())
    assert relayer.enqueue_due_jobs(db, soon()) == []
    assert relayer.process_next_job(db, soon()) is None
    assert relayer.process_pending_jobs(db, soon()) == []
    assert len(fake_commands.relay_calls) == 1


def test_only_one_live_job_per_tender(db, reveal_tender):
    first = relayer.create_job(db, reveal_tender.id)
    db.commit()
    assert relayer.create_job(db, reveal_tender.id).id == first.id
    db.add(RelayJob(tender_id=reveal_tender.id))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_failed_job_can_be_replaced(db, reveal_tender):
    first = relayer.create_job(db, reveal_tender.id)
    first.status = "failed"
    db.commit()
    second = relayer.create_job(db, reveal_tender.id)
    db.commit()
    assert second.id != first.id


def test_never_before_reveal_end(db, make_tender, fake_commands):
    tender = make_tender("reveal", bidding_in_h=-1, reveal_in_h=2)
    fake_commands.winner(CONTRACT)
    assert relayer.enqueue_due_jobs(db, soon()) == []
    relayer.create_job(db, tender.id)
    db.commit()
    assert relayer.process_next_job(db, datetime.now(UTC) + timedelta(seconds=5)) is None
    assert fake_commands.read_calls == [] and fake_commands.relay_calls == []


def test_reader_says_reveal_not_closed(db, reveal_tender, fake_commands):
    fake_commands.winner(CONTRACT, revealClosed=False)
    relayer.enqueue_due_jobs(db, soon())
    outcome = relayer.process_next_job(db, soon())
    assert outcome.result == "deferred"
    assert fake_commands.relay_calls == []
    job = db.scalars(select(RelayJob)).one()
    db.refresh(job)
    assert (job.status, job.attempts) == ("pending", 0)  # not counted as a failure


def test_reader_exit_code_2_is_not_an_error(db, reveal_tender, fake_commands):
    fake_commands.read_code = 2
    relayer.enqueue_due_jobs(db, soon())
    assert relayer.process_next_job(db, soon()).result == "deferred"
    assert fake_commands.relay_calls == []


def test_reader_exit_code_3_means_no_winner(db, reveal_tender, fake_commands):
    fake_commands.read_code = 3
    relayer.enqueue_due_jobs(db, soon())
    outcome = relayer.process_next_job(db, soon())
    assert outcome.result == "failed" and "no bids" in outcome.detail
    assert fake_commands.relay_calls == []
    assert db.get(Tender, reveal_tender.id, populate_existing=True).status == "reveal"


@pytest.mark.parametrize("bad_key", ["xyz", "ab" * 27, "ab" * 29, "zz" * 28, "", None])
def test_bad_winner_key_is_rejected(db, reveal_tender, fake_commands, bad_key):
    fake_commands.winner(CONTRACT, winnerPayout=bad_key)
    relayer.enqueue_due_jobs(db, soon())
    outcome = relayer.process_next_job(db, soon())
    assert outcome.result == "failed"
    assert fake_commands.relay_calls == []
    tender = db.get(Tender, reveal_tender.id, populate_existing=True)
    assert tender.status == "reveal" and tender.winner_payout_key is None


def test_reader_for_other_contract_is_rejected(db, reveal_tender, fake_commands):
    fake_commands.winner("33" * 32)
    relayer.enqueue_due_jobs(db, soon())
    assert relayer.process_next_job(db, soon()).result == "retry"  # read error, retryable
    assert fake_commands.relay_calls == []


def test_has_winner_false_sends_nothing(db, reveal_tender, fake_commands):
    fake_commands.winner(CONTRACT, hasWinner=False, winnerPayout=None, lowestBid=None)
    relayer.enqueue_due_jobs(db, soon())
    assert relayer.process_next_job(db, soon()).result == "failed"
    assert fake_commands.relay_calls == []


def test_retry_with_backoff_then_give_up(db, reveal_tender, fake_commands):
    fake_commands.winner(CONTRACT)
    fake_commands.relay_code = 1
    relayer.enqueue_due_jobs(db, soon())
    t0 = soon()

    assert relayer.process_next_job(db, t0).result == "retry"  # attempt 1, wait 10 s
    job = db.scalars(select(RelayJob)).one()
    db.refresh(job)
    assert job.status == "pending" and job.attempts == 1 and "boom" in job.last_error
    assert relayer.process_next_job(db, t0 + timedelta(seconds=5)) is None  # not due yet

    assert relayer.process_next_job(db, t0 + timedelta(seconds=11)).result == "retry"  # attempt 2
    assert relayer.process_next_job(db, t0 + timedelta(seconds=11 + 20 - 1)) is None
    out = relayer.process_next_job(db, t0 + timedelta(seconds=11 + 20 + 1))  # attempt 3 = max
    assert out.result == "failed"
    db.refresh(job)
    assert job.status == "failed" and job.attempts == 3 and "gave up" in job.last_error
    assert len(fake_commands.relay_calls) == 3
    assert relayer.process_next_job(db, t0 + timedelta(days=1)) is None
    assert db.get(Tender, reveal_tender.id, populate_existing=True).status == "reveal"


def test_missing_tx_hash_is_not_retried(db, reveal_tender, fake_commands):
    """If we cannot tell whether the tx was sent, never send a second one."""
    fake_commands.winner(CONTRACT)
    fake_commands.relay_stdout = "all done, no hash printed\n"
    relayer.enqueue_due_jobs(db, soon())
    assert relayer.process_next_job(db, soon()).result == "failed"
    assert relayer.process_next_job(db, soon() + timedelta(days=1)) is None
    assert len(fake_commands.relay_calls) == 1


def test_relay_timeout_is_not_retried(db, reveal_tender, fake_commands, monkeypatch):
    from app.core.process import CommandTimeout

    fake_commands.winner(CONTRACT)

    def timeout(argv, timeout_s, cwd=None):
        if argv[0] == "read-cmd":
            return fake_commands.run(argv, timeout_s, cwd)
        raise CommandTimeout("timed out")

    monkeypatch.setattr("app.services.relayer.run_command", timeout)
    relayer.enqueue_due_jobs(db, soon())
    assert relayer.process_next_job(db, soon()).result == "failed"
    assert relayer.process_next_job(db, soon() + timedelta(days=1)) is None


def test_skip_locked_two_workers_never_claim_the_same_job(reveal_tender, db):
    relayer.create_job(db, reveal_tender.id)
    db.commit()
    with SessionLocal() as a, SessionLocal() as b:
        claimed = relayer._claim_next(a, soon())  # A holds the row lock (not committed)
        assert claimed is not None
        assert relayer._claim_next(b, soon()) is None  # B skips it instead of waiting
        b.rollback()
        a.rollback()


def test_stale_running_job_is_failed_not_resent(db, reveal_tender, fake_commands):
    job = relayer.create_job(db, reveal_tender.id)
    job.status = "running"
    db.commit()
    count = relayer.fail_stale_running_jobs(db, datetime.now(UTC) + timedelta(days=1))
    assert count == 1
    db.refresh(job)
    assert job.status == "failed"
    assert fake_commands.relay_calls == []


def test_admin_relay_route_guards(client, make_tender):
    from tests.conftest import ADMIN_HEADERS

    open_tender = make_tender("open")
    r = client.post(f"/admin/tenders/{open_tender.id}/relay", headers=ADMIN_HEADERS)
    assert r.status_code == 409

    early = make_tender("reveal", bidding_in_h=-1, reveal_in_h=3)
    r = client.post(f"/admin/tenders/{early.id}/relay", headers=ADMIN_HEADERS)
    assert r.status_code == 409 and r.json()["error"]["code"] == "reveal_open"

    due = make_tender("reveal", bidding_in_h=-5, reveal_in_h=-1)
    first = client.post(f"/admin/tenders/{due.id}/relay", headers=ADMIN_HEADERS)
    again = client.post(f"/admin/tenders/{due.id}/relay", headers=ADMIN_HEADERS)
    assert first.status_code == again.status_code == 202
    assert first.json()["id"] == again.json()["id"]  # no duplicate job
    assert client.post("/admin/tenders/999/relay", headers=ADMIN_HEADERS).status_code == 404


def test_settings_keep_relay_commands_as_argument_lists():
    from app.core.process import build_argv

    argv = build_argv(
        "relay-cmd --flag {escrow_tx}", {"escrow_tx": "a; rm -rf /", "winner_file": "/t/w.json"}
    )
    assert argv == ["relay-cmd", "--flag", "a; rm -rf /", "/t/w.json"]
    assert settings.relayer_max_attempts >= 1
