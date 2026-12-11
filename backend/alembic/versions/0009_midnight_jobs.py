"""Add Midnight job queue and bid payout key.

Revision ID: 0009
Revises: 0008
"""
from pathlib import Path
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

def upgrade():
    # Keep legacy manually patched databases compatible.
    sql = Path(__file__).resolve().parents[2] / "migrations_phase1.sql"
    body = "\n".join(line for line in sql.read_text(encoding="utf-8").splitlines() if not line.strip().startswith("--"))
    for stmt in body.split(";"):
        if stmt.strip():
            op.execute(stmt.strip())

def downgrade():
    raise RuntimeError("Manual downgrade required: dropping this queue would lose bid/reveal job records.")
