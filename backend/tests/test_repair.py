"""Offline regression tests. No wallet, network or external database is contacted."""
import hashlib
import os
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("JWT_SECRET", "test-only-secret")

import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.core.errors import AppError
from app.core.process import CommandFailedToStart, CommandResult, build_argv
from app.services import bid_commitments, midnight, relayer, chain_actions, tender_lifecycle
from app.schemas.tender import TenderCreate


def test_health_and_config():
    client = TestClient(app)
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/config/chain").status_code == 200


def test_payout_tender_amount_bound_to_seal():
    secret, payout = "12" * 32, "34" * 28
    expected = hashlib.sha256((7).to_bytes(8, "little") + bytes.fromhex(secret) + (1000000).to_bytes(8, "little") + bytes.fromhex(payout)).hexdigest()
    assert bid_commitments.midnight_commitment(7, secret, 1000000, payout) == expected
    assert bid_commitments.midnight_commitment(8, secret, 1000000, payout) != expected
    assert bid_commitments.midnight_commitment(7, secret, 1000001, payout) != expected
    assert bid_commitments.midnight_commitment(7, secret, 1000000, "56" * 28) != expected


def test_command_bad_quote():
    with pytest.raises(CommandFailedToStart):
        build_argv('wsl "bad', {})


def test_wsl_command_does_not_append_windows_out_path(monkeypatch):
    contract = "aa" * 32
    monkeypatch.setattr(midnight.settings, "relayer_read_command", 'wsl -d Ubuntu -- bash -ic "cd ~/midnight && npx tsx scripts/read-winner.ts {contract}"')
    with patch.object(midnight, "run_command", return_value=CommandResult(2, '{}', '')) as run:
        midnight._invoke(contract)
        argv = run.call_args.args[0]
        assert argv[-1].endswith(contract)
        assert len(argv) == 7


@pytest.mark.parametrize("code,closed,winner,exc", [(3, False, False, midnight.RevealWindowOpen), (3, True, False, midnight.NoWinnerRevealed)])
def test_reader_validates_result_before_no_winner(code,closed,winner,exc):
    contract = "ab" * 32
    data = {"contractAddress":contract,"revealClosed":closed,"hasWinner":winner}
    with patch.object(midnight, "_invoke", return_value=(code,data,"")):
        with pytest.raises(exc): midnight.read_winner(contract)
    with patch.object(midnight, "_invoke", return_value=(code,{**data,"contractAddress":"cd"*32},"")):
        with pytest.raises(midnight.MidnightReadError): midnight.read_winner(contract)


def test_reject_expired_tender_before_db_write():
    now = datetime.now(UTC)
    data = TenderCreate(title="Expired tender", budget_lovelace=1000000, bidding_end=now-timedelta(minutes=5), reveal_end=now+timedelta(minutes=5), milestones=[{"amount_lovelace":1000000}])
    db = MagicMock()
    with pytest.raises(AppError): tender_lifecycle.create_tender(db,data)
    db.add.assert_not_called()


def test_payment_budget_mismatch_blocked():
    tender = SimpleNamespace(status="awarded",winning_bid=2000000,budget_lovelace=3000000)
    with pytest.raises(AppError): chain_actions.request_release(MagicMock(),tender,0)


def test_winner_above_budget_not_relayed():
    contract = "ab" * 32
    deadline = datetime.now(UTC)
    tender = SimpleNamespace(budget_lovelace=100, reveal_end=deadline)
    info = midnight.WinnerInfo.model_validate({"contractAddress":contract,"revealClosed":True,"hasWinner":True,"lowestBid":"101","winnerPayout":"ab"*28,"revealEnd":str(int(deadline.timestamp()))})
    with patch.object(relayer,"_read_winner",return_value=info),patch.object(relayer,"get_tender",return_value=tender),patch.object(relayer,"_relay") as relay:
        with pytest.raises(relayer.PermanentRelayError): relayer._execute(MagicMock(),1,contract,"cd"*32)
        relay.assert_not_called()


def test_relay_nonzero_exit_is_ambiguous(monkeypatch):
    monkeypatch.setattr(relayer.settings,"relayer_relay_command","node relay.mjs {escrow_tx} {winner_file}")
    info = midnight.WinnerInfo.model_validate({"contractAddress":"ab"*32,"revealClosed":True,"hasWinner":True})
    with patch.object(relayer,"run_command",return_value=CommandResult(1,"","failure")):
        with pytest.raises(relayer.AmbiguousRelayError): relayer._relay("cd"*32,info)


def test_hosted_postgres_url_selects_installed_driver():
    from app.core.config import Settings
    for prefix in ("postgresql://", "postgres://", "postgresql+psycopg://"):
        assert Settings(database_url=prefix + "example/db").database_url == "postgresql+psycopg://example/db"

def test_legacy_lower_winner_not_relayed():
    contract = "ab" * 32
    deadline = datetime.now(UTC)
    tender = SimpleNamespace(budget_lovelace=100, reveal_end=deadline)
    info = midnight.WinnerInfo.model_validate({"contractAddress":contract,"revealClosed":True,"hasWinner":True,"lowestBid":"70","winnerPayout":"ab"*28,"revealEnd":str(int(deadline.timestamp()))})
    with patch.object(relayer,"_read_winner",return_value=info),patch.object(relayer,"get_tender",return_value=tender),patch.object(relayer,"_relay") as relay:
        with pytest.raises(relayer.PermanentRelayError, match="Legacy escrow"):
            relayer._execute(MagicMock(),1,contract,"cd"*32)
        relay.assert_not_called()
