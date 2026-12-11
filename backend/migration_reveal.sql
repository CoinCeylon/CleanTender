-- 1. New column for the reveal (run once)
ALTER TABLE bids_index ADD COLUMN IF NOT EXISTS payout_key VARCHAR(56);

-- 2. Unstick tenders hit by the old worker bug (relayer.execute did not exist, so these jobs
--    never ran any command and no Cardano transaction was sent). Deleting them lets the fixed
--    worker queue a fresh job.
DELETE FROM relay_jobs
WHERE status IN ('failed', 'running')
  AND tx_hash IS NULL
  AND (last_error IS NULL OR last_error LIKE 'Interrupted while running%');
