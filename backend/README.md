# CleanTender API

FastAPI backend and worker for CleanTender. It stores tenders, milestones, documents and public
chain data, and carries the Midnight winner to the Cardano escrow by running the existing
scripts. It never holds a private key and never decides who wins.

## Python and virtual environment

Use **`.venv`**. CI and the Docker image use Python 3.12.

```powershell
cd D:\Workspace\CleanTender\backend
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and edit it. `.env` is read once at startup: restart the API and
the worker after editing it. Never commit it.

## Database and migrations

From the backend directory, apply the release schema to the PostgreSQL database
configured for your profile. Back up existing data before migrating.

```powershell
python apply_migrations.py
```

This script is used by the Windows launcher and CI. Alembic files retain the
original revision history.

## Run

```powershell
uvicorn app.main:app --reload          # http://localhost:8000/docs
python -m app.workers.run              # second terminal
```

## Test

Run the release suite from the backend directory. The runner uses an isolated
SQLite fixture with deployment settings excluded.

```powershell
python ../tests/run-offline.py
```

The older PostgreSQL integration suite reflects an earlier API and schema. CI
checks the current PostgreSQL release migration in a separate job.

## What the worker does every `WORKER_INTERVAL_SECONDS`

1. `open` tenders past `bidding_end` become `reveal`.
2. `reveal` tenders past `reveal_end` with no job get one relay job.
3. Pending jobs run: the reader reads the Midnight winner, then the relay script sets it on Cardano.
4. Public Midnight bids are stored in `bids_index` (throttled, `BIDS_SYNC_INTERVAL_SECONDS`).
5. Awarded tenders are synced from Cardano: milestones are marked released, and the tender completes.

Safety rules: a job never relays before `reveal_end`; there is at most one live job per tender
(database index); a tender that is already awarded is never relayed again; a relay timeout, a
relay failure, or a relay without a transaction hash line fails the job and is never retried by
itself (check the chain, then `POST /admin/tenders/{id}/relay`); a read failure retries up to
`RELAYER_MAX_READ_ATTEMPTS`; reader exit code 2 is "try later", not an error.
Failure messages keep the first and the last line of the command output.

## Routes

`/docs` lists all of them. New in WS1: `PATCH /tenders/{id}` (drafts only), `POST /tenders/{id}/cancel`,
`GET /tenders/{id}/escrow`, `GET/POST /tenders/{id}/documents`, `GET /documents/{id}/download`,
`GET /tenders/{id}/bids`, `GET /tenders/{id}/events`, `POST /admin/tenders/{id}/relay`,
`POST /admin/tenders/{id}/sync` (admin routes need `X-API-Key`), `GET /ready`.
Errors are always `{"error": {"code": "...", "message": "..."}}`. Illegal status changes are 409.
Milestones: at least 2 ADA each (2000000 lovelace) and they must add up to the budget.

See `docs/READER_CONTRACT.md` (reader change still to do) and `docs/FRONTEND_NOTES.md`.

## Docker

Build from the backend directory. Pass your legacy settings file through
`--env-file`, or supply the environment and matching profile file for an explicit
`CT_PROFILE`. The database host must be reachable from inside the container.

```powershell
docker build -t cleantender-api .
docker run --rm --env-file .env cleantender-api python apply_migrations.py
docker run --rm --env-file .env -p 127.0.0.1:8000:8000 -v cleantender-documents:/srv/storage cleantender-api
```

Configure the relayer runtime separately for chain-enabled workers.
