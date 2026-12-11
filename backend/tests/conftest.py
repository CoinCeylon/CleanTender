"""Test setup. Everything runs against the separate `cleantender_test` database and never
touches a real chain: subprocess and Blockfrost are always mocked."""

import os
import shutil
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://postgres:postgres@localhost:5432/cleantender_test"
)
# Override (not setdefault) so a developer's real DATABASE_URL can never be used by tests.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["APP_ENV"] = "development"
os.environ["ADMIN_API_KEY"] = "test-admin-key-0123456789"
os.environ["BLOCKFROST_PROJECT_ID"] = ""
os.environ["MAX_UPLOAD_MB"] = "1"
STORAGE = tempfile.mkdtemp(prefix="ct-test-storage-")
os.environ["STORAGE_DIR"] = STORAGE

import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from alembic import command  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TABLES = "chain_events, relay_jobs, bids_index, documents, milestones, tenders"


def alembic_config() -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    return cfg


def _ensure_database() -> None:
    url = make_url(TEST_DATABASE_URL)
    assert url.database and url.database.endswith("_test"), "test database must end in _test"
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": url.database}
        )
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()


@pytest.fixture(scope="session", autouse=True)
def _schema() -> Iterator[None]:
    _ensure_database()
    command.upgrade(alembic_config(), "head")
    yield
    engine.dispose()


@pytest.fixture(autouse=True)
def _clean() -> Iterator[None]:
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))
    for item in Path(STORAGE).iterdir():
        item.unlink() if item.is_file() else shutil.rmtree(item)
    yield


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


ADMIN_HEADERS = {"X-API-Key": "test-admin-key-0123456789"}


class FakeCommands:
    """Stands in for the Midnight reader and the Cardano relay scripts."""

    def __init__(self) -> None:
        self.read_code = 0
        self.read_json: dict | None = None
        self.relay_code = 0
        self.relay_stdout = ""
        self.relay_stderr = "boom"
        self.read_calls: list[list[str]] = []
        self.relay_calls: list[list[str]] = []
        self.relay_file_contents: list[str] = []

    def winner(self, contract: str, **overrides: object) -> None:
        data: dict = {
            "contractAddress": contract,
            "revealEnd": "1",
            "checkedAt": "2",
            "revealClosed": True,
            "hasWinner": True,
            "lowestBid": "700",
            "winnerPayout": "ab" * 28,
        }
        data.update(overrides)
        self.read_json = data

    def run(self, argv: list[str], timeout: float, cwd: str | None = None):  # noqa: ANN201
        import json

        from app.core.process import CommandResult

        if argv[0] == "read-cmd":
            self.read_calls.append(argv)
            return CommandResult(self.read_code, json.dumps(self.read_json or {}), "")
        if argv[0] == "relay-cmd":
            self.relay_calls.append(argv)
            self.relay_file_contents.append(Path(argv[-1]).read_text())
            out = self.relay_stdout or f"Submitted.\nTransaction hash: {'cd' * 32}\n"
            if self.relay_code != 0:
                return CommandResult(self.relay_code, "", self.relay_stderr)
            return CommandResult(0, out, "")
        raise AssertionError(f"unexpected command {argv[0]}")


@pytest.fixture
def fake_commands(monkeypatch: pytest.MonkeyPatch) -> FakeCommands:
    fake = FakeCommands()
    monkeypatch.setattr("app.services.midnight.run_command", fake.run)
    monkeypatch.setattr("app.services.relayer.run_command", fake.run)
    monkeypatch.setattr(settings, "relayer_read_command", "read-cmd")
    monkeypatch.setattr(settings, "relayer_relay_command", "relay-cmd")
    monkeypatch.setattr(settings, "relayer_workdir", "")
    monkeypatch.setattr(settings, "relayer_read_output_file", "")
    monkeypatch.setattr(settings, "relayer_max_attempts", 3)
    monkeypatch.setattr(settings, "relayer_backoff_seconds", 10)
    return fake


@pytest.fixture
def make_tender(db: Session) -> Callable[..., object]:
    """Create a tender straight in the database in any status (published fields included)."""
    from datetime import UTC, datetime, timedelta

    from app.models.milestone import Milestone
    from app.models.tender import Tender

    def _make(
        status: str = "draft",
        *,
        bidding_in_h: float = 24,
        reveal_in_h: float = 48,
        amounts: tuple[int, ...] = (4_000_000, 6_000_000),
        published: bool = True,
    ):
        now = datetime.now(UTC)
        tender = Tender(
            title="Road repair",
            description="",
            category="works",
            budget_lovelace=sum(amounts),
            bidding_end=now + timedelta(hours=bidding_in_h),
            reveal_end=now + timedelta(hours=reveal_in_h),
            status=status,
            escrow_tx=("11" * 32) if published else None,
            midnight_contract=("22" * 32) if published else None,
        )
        db.add(tender)
        db.flush()
        for pos, amount in enumerate(amounts):
            db.add(Milestone(tender_id=tender.id, position=pos, amount_lovelace=amount))
        db.commit()
        db.refresh(tender)
        return tender

    return _make
