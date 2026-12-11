from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.models.chain_event import ChainEvent
from app.models.milestone import Milestone
from app.models.relay_job import RelayJob
from app.models.tender import Tender
from app.services import chain_sync
from app.services.cardano import EscrowDatum, EscrowState
from app.workers.run import run_once

CONTRACT = "22" * 32


def test_worker_moves_open_to_reveal_to_awarded_and_relays_once(db, make_tender, fake_commands):
    tender = make_tender("open", bidding_in_h=-3, reveal_in_h=-1)
    fake_commands.winner(CONTRACT)

    first = run_once(now=datetime.now(UTC))
    assert first["moved_to_reveal"] == [tender.id]
    assert first["jobs_queued"] == [tender.id]
    assert first["relay"] == [(tender.id, "done")]
    assert db.get(Tender, tender.id, populate_existing=True).status == "awarded"

    second = run_once(now=datetime.now(UTC) + timedelta(minutes=5))
    assert second["moved_to_reveal"] == [] and second["jobs_queued"] == [] and second["relay"] == []
    assert len(fake_commands.relay_calls) == 1
    assert db.scalar(select(func.count()).select_from(RelayJob)) == 1
    assert db.scalar(select(func.count()).select_from(ChainEvent)) == 1


def test_worker_waits_while_reveal_window_is_open(db, make_tender, fake_commands):
    tender = make_tender("open", bidding_in_h=-3, reveal_in_h=4)
    summary = run_once(now=datetime.now(UTC))
    assert summary["moved_to_reveal"] == [tender.id]
    assert summary["jobs_queued"] == []
    assert fake_commands.read_calls == [] and fake_commands.relay_calls == []


def test_one_broken_tender_does_not_stop_the_loop(db, make_tender, fake_commands):
    broken = make_tender("reveal", bidding_in_h=-9, reveal_in_h=-2, published=False)
    good = make_tender("reveal", bidding_in_h=-9, reveal_in_h=-1)
    fake_commands.winner(CONTRACT)
    summary = run_once(now=datetime.now(UTC) + timedelta(minutes=1))
    assert (broken.id, "failed") in summary["relay"]
    assert (good.id, "done") in summary["relay"]


class FakeBlockfrost:
    def __init__(self, paid: int, utxo_tx: str) -> None:
        self.paid, self.utxo_tx = paid, utxo_tx

    def find_escrow_state(self, escrow_tx, expected_buyer_hash=None):
        datum = EscrowDatum("aa" * 28, "bb" * 28, "ab" * 28, (4_000_000, 6_000_000), self.paid)
        return EscrowState("addr_test1xyz", self.utxo_tx, datum)


def test_cardano_sync_marks_milestones_and_completes(db, make_tender):
    tender = make_tender("awarded")
    tender.winner_payout_key = "ab" * 28
    db.commit()

    actions = chain_sync.sync_awarded_tender(db, tender.id, FakeBlockfrost(1, "e1" * 32))
    assert actions == ["milestone_0_released"]
    assert chain_sync.sync_awarded_tender(db, tender.id, FakeBlockfrost(1, "e1" * 32)) == []

    rows = db.scalars(select(Milestone).order_by(Milestone.position)).all()
    db.expire_all()
    assert [m.status for m in rows] == ["released", "pending"]
    assert rows[0].release_tx == "e1" * 32

    actions = chain_sync.sync_awarded_tender(db, tender.id, FakeBlockfrost(2, "e2" * 32))
    assert "tender_completed" in actions
    assert db.get(Tender, tender.id, populate_existing=True).status == "completed"
    # one escrow_state event per distinct escrow UTxO, never duplicated
    assert db.scalar(select(func.count()).select_from(ChainEvent)) == 2


def test_cardano_sync_ignores_tenders_that_are_not_awarded(db, make_tender):
    tender = make_tender("reveal")
    assert chain_sync.sync_awarded_tender(db, tender.id, FakeBlockfrost(1, "e1" * 32)) == []
