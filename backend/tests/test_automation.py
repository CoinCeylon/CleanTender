"""Offline checks for the new settlement and authorization workflow.
External transactions are replaced by deterministic test doubles, never sent.
"""
import os
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as NS
from unittest.mock import MagicMock, patch

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("JWT_SECRET", "test-only-secret")

import pytest
from app.core.errors import AppError
from app.services import settlement, relayer, chain_actions, midnight
from app.workers import run
from app.routers.milestones import audit
from app.core.security import Principal

@pytest.mark.parametrize("plan,bid,expected", [
    ([2_000_000,3_000_000,5_000_000],7_000_000,[1_400_000,2_100_000,3_500_000]),
    ([2_000_000,3_000_000,5_000_000],7_000_001,[1_400_000,2_100_000,3_500_001]),
    ([2_000_000,3_000_000,5_000_000],5_000_000,[1_000_000,1_500_000,2_500_000]),
    ([9_000_000],1_000_000,[1_000_000]),
    ([2_000_000,3_000_000],5_000_000,[2_000_000,3_000_000]),
])
def test_settlement_vectors(plan,bid,expected):
    assert settlement.settlement_plan(plan,bid) == expected
    assert sum(expected) == bid
    assert all(x >= settlement.MIN_PAYOUT for x in expected)

@pytest.mark.parametrize("plan,bid", [([],1),([999_999],999_999),([2_000_000,3_000_000],2_000_000),([2_000_000],3_000_000)])
def test_bad_settlement_rejected(plan,bid):
    with pytest.raises(ValueError): settlement.settlement_plan(plan,bid)


def tender():
    return NS(id=1,creator_id=2,assigned_auditor_id=3,status="awarded",escrow_version=2,winning_bid=7_000_000,budget_lovelace=10_000_000,
              awarded_tx="ab"*32,milestones=[NS(position=0,amount_lovelace=1_400_000,status="approved",auditor_approved_at=None),
              NS(position=1,amount_lovelace=2_100_000,status="pending"),NS(position=2,amount_lovelace=3_500_000,status="pending")])


def test_unapproved_payment_is_blocked():
    with pytest.raises(AppError,match="auditor"):
        chain_actions.request_release(MagicMock(),tender(),0)


def test_authorized_payment_is_queued():
    t=tender();t.milestones[0].auditor_approved_at=datetime.now(UTC)
    with patch.object(chain_actions,"escrow_is_real",return_value=True),patch.object(chain_actions,"_request") as request:
        chain_actions.request_release(MagicMock(),t,0)
        assert request.call_args.args[2:] == ("release",{"position":0})


def test_wrong_auditor_rejected(monkeypatch):
    monkeypatch.setattr(run.settings,"auditor_user_id",3)
    with patch("app.routers.milestones.lifecycle.get_tender",return_value=tender()):
        with pytest.raises(AppError): audit(1,0,MagicMock(),Principal(role="auditor",user_id=4))


def test_assigned_auditor_records_approval(monkeypatch):
    monkeypatch.setattr(run.settings,"auditor_user_id",3)
    t=tender()
    with patch("app.routers.milestones.lifecycle.get_tender",return_value=t), patch("app.services.chain_events.record_event") as ev:
        m=audit(1,0,MagicMock(),Principal(role="auditor",user_id=3))
        assert m.auditor_approved_at is not None
        ev.assert_called_once()


def test_worker_schedules_payment_after_both_approvals(monkeypatch):
    monkeypatch.setattr(run.settings,"auto_settle",True)
    t=tender();t.milestones[0].auditor_approved_at=datetime.now(UTC)
    db=MagicMock();db.scalars.return_value.all.return_value=[1]
    with patch.object(run.lifecycle,"get_tender",return_value=t), patch.object(chain_actions,"state_of",return_value=chain_actions.ActionState("idle")),patch.object(chain_actions,"enabled",return_value=True),patch.object(chain_actions,"request_release") as req:
        run.step_auto_payments(db)
        req.assert_called_once_with(db,t,0)


def test_worker_never_retries_uncertain_payment(monkeypatch):
    monkeypatch.setattr(run.settings,"auto_settle",True)
    db=MagicMock();db.scalars.return_value.all.return_value=[1]
    with patch.object(run.lifecycle,"get_tender",return_value=tender()),patch.object(chain_actions,"state_of",return_value=chain_actions.ActionState("failed")),patch.object(chain_actions,"request_release") as req:
        run.step_auto_payments(db)
        req.assert_not_called()


def test_lower_bid_reaches_v2_relayer(monkeypatch):
    monkeypatch.setattr(run.settings,"winner_source","database")
    contract="ab"*32; deadline=datetime.now(UTC)-timedelta(minutes=5)
    t=NS(id=1,budget_lovelace=10_000_000,reveal_end=deadline,escrow_version=2,milestones=[NS(amount_lovelace=x) for x in [2_000_000,3_000_000,5_000_000]])
    info=midnight.WinnerInfo.model_validate({"contractAddress":contract,"revealClosed":True,"hasWinner":True,"lowestBid":"7000000","winnerPayout":"ab"*28,"revealEnd":str(int(deadline.timestamp()))})
    with patch.object(relayer,"_read_winner",return_value=info),patch.object(relayer,"get_tender",return_value=t),patch.object(chain_actions,"escrow_is_real",return_value=True),patch.object(chain_actions,"state_of",return_value=chain_actions.ActionState("idle")),patch.object(relayer,"_relay",return_value="cd"*32) as send:
        assert relayer._execute(MagicMock(),1,contract,"ef"*32)[2]==7_000_000
        send.assert_called_once()


def test_wrong_ledger_terms_never_awarded(monkeypatch):
    monkeypatch.setattr(run.settings,"winner_source","midnight")
    contract="ab"*32;deadline=datetime.now(UTC)-timedelta(minutes=5)
    t=NS(id=1,budget_lovelace=10_000_000,reveal_end=deadline,escrow_version=2,milestones=[NS(amount_lovelace=10_000_000)])
    info=midnight.WinnerInfo.model_validate({"contractAddress":contract,"revealClosed":True,"hasWinner":False,"tenderId":"2","maxBudget":"10000000","minBid":"1000000","revealEnd":str(int(deadline.timestamp()))})
    with patch.object(relayer,"get_tender",return_value=t),patch.object(midnight,"read_state",return_value=info):
        with pytest.raises(relayer.PermanentRelayError,match="terms"): relayer._read_winner(MagicMock(),1,contract)


def test_no_winner_queues_refund_after_verified_result(monkeypatch):
    monkeypatch.setattr(run.settings,"auto_settle",True)
    t=NS(id=1,status="reveal",midnight_contract="ab"*32,escrow_tx="cd"*32)
    job=NS(id=2,tender_id=1,status="running",attempts=1)
    db=MagicMock()
    db.get.side_effect=lambda model,*args,**kwargs: job if model is relayer.RelayJob else t
    with patch.object(relayer,"_claim_next",return_value=job),patch.object(relayer,"_execute",side_effect=relayer.NoWinner("no winner")),patch.object(relayer,"get_tender",return_value=t),patch.object(chain_actions,"escrow_is_real",return_value=True),patch.object(chain_actions,"request_refund") as refund:
        result=relayer.process_next_job(db)
        assert result.result=="no_winner"
        refund.assert_called_once_with(db,t)


def test_tender_detail_exposes_minimum_bid():
    from app.schemas.tender import TenderDetail
    now=datetime.now(UTC)
    detail=TenderDetail.model_validate(dict(id=1,title="Test tender",description="",category="goods",budget_lovelace=10_000_000,bidding_end=now,reveal_end=now+timedelta(minutes=30),status="open",escrow_version=2,buyer_key_hash=None,auditor_key_hash=None,escrow_tx=None,midnight_contract=None,winner_payout_key=None,winning_bid=None,awarded_tx=None,created_at=now,updated_at=now,milestones=[dict(id=i+1,tender_id=1,position=i,amount_lovelace=x,status="pending",auditor_approved_at=None,approved_at=None,release_tx=None,released_at=None) for i,x in enumerate([2_000_000,3_000_000,5_000_000])]))
    assert detail.model_dump()["minimum_bid_lovelace"]==5_000_000
