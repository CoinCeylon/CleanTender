"""Account management and review workflow."""
from alembic import op
import sqlalchemy as sa
revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None

def upgrade():
    op.execute('ALTER TABLE users ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE')
    op.execute('ALTER TABLE users ADD COLUMN IF NOT EXISTS session_version INTEGER NOT NULL DEFAULT 0')
    op.execute('ALTER TABLE users ADD COLUMN IF NOT EXISTS last_login_at TIMESTAMPTZ')
    op.execute('''CREATE TABLE IF NOT EXISTS account_audit (id SERIAL PRIMARY KEY, target_id INTEGER NOT NULL, actor_id INTEGER, action VARCHAR(50) NOT NULL, detail TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now())''')
    op.execute('CREATE INDEX IF NOT EXISTS ix_account_audit_target_id ON account_audit(target_id)')
    op.execute('ALTER TABLE milestones ADD COLUMN IF NOT EXISTS review_note TEXT')
    op.execute('ALTER TABLE milestones ADD COLUMN IF NOT EXISTS review_requested_at TIMESTAMPTZ')

def downgrade():
    raise RuntimeError('Account management migration is intentionally irreversible; restore a backup rather than deleting account history.')
