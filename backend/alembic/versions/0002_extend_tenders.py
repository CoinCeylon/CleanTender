"""extend tenders: key columns, updated_at, checks, indexes

Revision ID: 0002
Revises: 0001
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql  # noqa: F401

from alembic import op

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("tenders", sa.Column("buyer_key_hash", sa.String(length=56), nullable=True))
    op.add_column("tenders", sa.Column("auditor_key_hash", sa.String(length=56), nullable=True))
    op.add_column("tenders", sa.Column("awarded_tx", sa.String(length=64), nullable=True))
    op.add_column(
        "tenders",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.alter_column("tenders", "status", server_default="draft")
    op.create_check_constraint(
        "ck_tenders_status",
        "tenders",
        "status IN ('draft','open','reveal','awarded','completed','cancelled')",
    )
    op.create_check_constraint(
        "ck_tenders_reveal_after_bidding", "tenders", "reveal_end > bidding_end"
    )
    op.create_check_constraint("ck_tenders_budget_positive", "tenders", "budget_lovelace > 0")
    op.create_index("ix_tenders_status", "tenders", ["status"])
    op.create_index("ix_tenders_category", "tenders", ["category"])
    op.create_index(
        "ix_tenders_bidding_end_open",
        "tenders",
        ["bidding_end"],
        postgresql_where=sa.text("status = 'open'"),
    )
    op.create_index(
        "ix_tenders_reveal_end_reveal",
        "tenders",
        ["reveal_end"],
        postgresql_where=sa.text("status = 'reveal'"),
    )


def downgrade() -> None:
    op.drop_index("ix_tenders_reveal_end_reveal", table_name="tenders")
    op.drop_index("ix_tenders_bidding_end_open", table_name="tenders")
    op.drop_index("ix_tenders_category", table_name="tenders")
    op.drop_index("ix_tenders_status", table_name="tenders")
    op.drop_constraint("ck_tenders_budget_positive", "tenders", type_="check")
    op.drop_constraint("ck_tenders_reveal_after_bidding", "tenders", type_="check")
    op.drop_constraint("ck_tenders_status", "tenders", type_="check")
    op.alter_column("tenders", "status", server_default=None)
    op.drop_column("tenders", "updated_at")
    op.drop_column("tenders", "awarded_tx")
    op.drop_column("tenders", "auditor_key_hash")
    op.drop_column("tenders", "buyer_key_hash")
