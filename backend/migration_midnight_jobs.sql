-- CleanTender v7: queue for browser-sealed bids and reveals sent to Midnight (run once)
CREATE TABLE IF NOT EXISTS midnight_jobs (
    id              SERIAL PRIMARY KEY,
    tender_id       INTEGER NOT NULL REFERENCES tenders(id) ON DELETE CASCADE,
    bidder_key      VARCHAR(64) NOT NULL,
    kind            VARCHAR(10) NOT NULL,
    status          VARCHAR(20) NOT NULL DEFAULT 'pending',
    payload         JSONB NOT NULL DEFAULT '{}',
    attempts        INTEGER NOT NULL DEFAULT 0,
    last_error      TEXT,
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_midnight_jobs_kind CHECK (kind IN ('bid','reveal')),
    CONSTRAINT ck_midnight_jobs_status CHECK (status IN ('pending','running','done','failed'))
);
CREATE INDEX IF NOT EXISTS ix_midnight_jobs_status_next ON midnight_jobs (status, next_attempt_at);
CREATE INDEX IF NOT EXISTS ix_midnight_jobs_bidder ON midnight_jobs (tender_id, bidder_key);
