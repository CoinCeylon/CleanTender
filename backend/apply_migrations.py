"""Apply migrations_phase1.sql to the database configured in backend/.env.

Run from the backend folder with the virtual environment active:
    python apply_migrations.py
Safe to run more than once.
"""
from pathlib import Path

from sqlalchemy import text

from app.db.session import Base, engine
import app.models  # register every table

from app.core.profiles import bind_database
bind_database(engine, initialize=True)

# Create missing tables on a fresh install; existing tables are not dropped.
Base.metadata.create_all(engine)

sql = Path(__file__).with_name("migrations_phase1.sql").read_text(encoding="utf-8")
# Drop comment lines, then run each statement.
body = "\n".join(line for line in sql.splitlines() if not line.strip().startswith("--"))
with engine.begin() as conn:
    for statement in (s.strip() for s in body.split(";")):
        if statement:
            conn.execute(text(statement))
    conn.execute(text("ALTER TABLE tenders ADD COLUMN IF NOT EXISTS qualification_requirements TEXT NOT NULL DEFAULT ''"))
    conn.execute(text("ALTER TABLE bids_index ADD COLUMN IF NOT EXISTS vendor_id INTEGER REFERENCES users(id)"))
    conn.execute(text("ALTER TABLE bids_index ADD COLUMN IF NOT EXISTS identity_reveal_verified BOOLEAN NOT NULL DEFAULT FALSE"))
    conn.execute(text("ALTER TABLE tenders ADD COLUMN IF NOT EXISTS winner_bidder_key VARCHAR(64)"))
    conn.execute(text("ALTER TABLE tenders ADD COLUMN IF NOT EXISTS winning_vendor_id INTEGER"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_bids_index_vendor_id ON bids_index(vendor_id)"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_tenders_winning_vendor_id ON tenders(winning_vendor_id)"))
    conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE"))
    conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS session_version INTEGER NOT NULL DEFAULT 0"))
    conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS last_login_at TIMESTAMPTZ"))
    conn.execute(text("ALTER TABLE tenders ADD COLUMN IF NOT EXISTS escrow_version INTEGER NOT NULL DEFAULT 1"))
    conn.execute(text("ALTER TABLE milestones ADD COLUMN IF NOT EXISTS auditor_approved_at TIMESTAMPTZ"))
    conn.execute(text("ALTER TABLE milestones ADD COLUMN IF NOT EXISTS review_note TEXT"))
    conn.execute(text("ALTER TABLE milestones ADD COLUMN IF NOT EXISTS review_requested_at TIMESTAMPTZ"))
    conn.execute(text("ALTER TABLE tenders ADD COLUMN IF NOT EXISTS assigned_auditor_id INTEGER"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_tenders_assigned_auditor_id ON tenders (assigned_auditor_id)"))
    conn.execute(text("ALTER TABLE tenders ADD COLUMN IF NOT EXISTS integrity_policy BOOLEAN NOT NULL DEFAULT FALSE"))
    conn.execute(text("ALTER TABLE contract_issues ADD COLUMN IF NOT EXISTS formal_dispute BOOLEAN NOT NULL DEFAULT FALSE"))
    conn.execute(text("ALTER TABLE contract_issues ADD COLUMN IF NOT EXISTS resolved_at TIMESTAMPTZ"))
from app.services.readiness import missing_schema
with engine.connect() as conn:
    missing = missing_schema(conn)
if missing:
    raise SystemExit("Migration incomplete. Missing columns/tables: " + ", ".join(missing) + ". Back up and inspect the original migration history.")
print("Database schema matches application models.")
