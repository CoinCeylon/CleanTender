from alembic.script import ScriptDirectory
from sqlalchemy import inspect

from alembic import command
from app.db.session import engine
from tests.conftest import alembic_config

EXPECTED = {
    "tenders",
    "milestones",
    "documents",
    "bids_index",
    "chain_events",
    "relay_jobs",
    "alembic_version",
}


def test_history_is_one_straight_line_ending_at_0007():
    script = ScriptDirectory.from_config(alembic_config())
    revisions = [r.revision for r in script.walk_revisions()][::-1]
    assert revisions == ["0001", "0002", "0003", "0004", "0005", "0006", "0007"]
    assert script.get_heads() == ["0007"]


def test_upgrade_downgrade_upgrade_builds_the_full_schema():
    cfg = alembic_config()
    engine.dispose()
    command.downgrade(cfg, "base")
    assert set(inspect(engine).get_table_names()) <= {"alembic_version"}
    command.upgrade(cfg, "head")
    assert set(inspect(engine).get_table_names()) == EXPECTED
    cols = [c["name"] for c in inspect(engine).get_columns("tenders")]
    assert cols[-4:] == ["buyer_key_hash", "auditor_key_hash", "awarded_tx", "updated_at"]
    index_names = {i["name"] for i in inspect(engine).get_indexes("tenders")}
    assert {"ix_tenders_bidding_end_open", "ix_tenders_reveal_end_reveal"} <= index_names
