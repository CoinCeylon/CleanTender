"""Persist per-tender auditor account assignment."""
from alembic import op
revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

def upgrade():
    op.execute("ALTER TABLE tenders ADD COLUMN IF NOT EXISTS assigned_auditor_id INTEGER")
    op.execute("CREATE INDEX IF NOT EXISTS ix_tenders_assigned_auditor_id ON tenders (assigned_auditor_id)")

def downgrade():
    op.drop_index("ix_tenders_assigned_auditor_id", table_name="tenders")
    op.drop_column("tenders", "assigned_auditor_id")
