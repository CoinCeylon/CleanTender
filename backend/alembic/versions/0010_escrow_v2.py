"""Versioned escrow and auditor authorization."""
from alembic import op
import sqlalchemy as sa
revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

def upgrade():
    op.execute("ALTER TABLE tenders ADD COLUMN IF NOT EXISTS escrow_version INTEGER NOT NULL DEFAULT 1")
    op.execute("ALTER TABLE milestones ADD COLUMN IF NOT EXISTS auditor_approved_at TIMESTAMPTZ")

def downgrade():
    op.drop_column("milestones", "auditor_approved_at")
    op.drop_column("tenders", "escrow_version")
