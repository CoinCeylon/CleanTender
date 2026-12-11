from pydantic import field_validator
from app.core.profiles import selected_profile, env_file, validate_profile
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str

    @field_validator("database_url", mode="before")
    @classmethod
    def use_psycopg3(cls, value):
        # Hosted Postgres usually supplies a plain postgresql:// URL. This project installs psycopg 3.
        if isinstance(value, str):
            for prefix in ("postgresql://", "postgres://"):
                if value.startswith(prefix):
                    return "postgresql+psycopg://" + value[len(prefix):]
        return value
    # "development" seeds the demo accounts; anything else (e.g. "production") does not.
    app_env: str = "production"
    enable_demo_accounts: bool = False
    cors_origins: str = "http://localhost:3000"

    # Admin API key (plain string, compared with hmac.compare_digest)
    admin_api_key: str = ""

    # Relayer commands (see .env for the actual values)
    relayer_read_command: str = ""
    relayer_relay_command: str = ""
    relayer_workdir: str = ""
    relayer_read_output_file: str = "winner.json"
    relayer_command_timeout_seconds: int = 240
    relayer_max_attempts: int = 5
    relayer_backoff_seconds: int = 30

    # Uploaded tender documents (used by app/services/storage.py)
    wallet_dir: str = ""
    storage_dir: str = "./storage"
    max_upload_mb: int = 10

    # Cardano read-only (Blockfrost)
    blockfrost_project_id: str = ""
    blockfrost_base_url: str = "https://cardano-preprod.blockfrost.io/api/v0"

    worker_interval_seconds: int = 30
    auditor_user_id: int = 0
    auto_settle: bool = True
    reveal_finality_grace_seconds: int = 120

    # Where the relayer gets the winner from when the reveal window closes:
    #   "database" - lowest valid bid revealed through POST /tenders/{id}/bids/reveal (default)
    #   "midnight" - the Midnight reader script in RELAYER_READ_COMMAND (needs a real contract)
    winner_source: str = "database"

    # Folder the Midnight reader runs in (midnight-hello). Falls back to RELAYER_WORKDIR.
    relayer_read_workdir: str = ""
    # Midnight mode: how often the worker copies public bids from the ledger into bids_index.
    midnight_sync_interval_seconds: int = 120
    # Database mode only: publish may fill in placeholder escrow / contract ids for demos.
    # Midnight mode never allows them, because the reader needs a real deployed contract.
    allow_placeholder_chain_refs: bool = False

    # One-click "Open bidding": the worker runs this in RELAYER_WORKDIR (blockchain/scripts).
    # Example: node open-tender.mjs {tender}     Empty = the button asks for the ids instead.
    open_tender_command: str = ""
    open_tender_timeout_seconds: int = 1800
    # Website buttons for Cardano: "Cancel & refund" and "Pay on Cardano" (run in RELAYER_WORKDIR).
    # Examples:  node --experimental-wasm-modules refund.mjs {escrow_tx}
    #            node --experimental-wasm-modules release.mjs {prev_tx}
    refund_command: str = ""
    # Midnight mode, website bidding (contract v2). Run in RELAYER_READ_WORKDIR. Examples:
    #   wsl -d Ubuntu -- bash -ic "cd ~/cleantender/midnight-hello && npx tsx scripts/submit-bid.ts {contract} {bidder} {commitment}"
    #   wsl -d Ubuntu -- bash -ic "cd ~/cleantender/midnight-hello && npx tsx scripts/submit-reveal.ts {contract} {secret} {amount} {payout}"
    midnight_deploy_command: str = ""
    midnight_bid_command: str = ""
    midnight_reveal_command: str = ""
    # Website bidding / revealing stops this many minutes before each deadline, so every request
    # can still reach Midnight in time.
    midnight_cutoff_minutes: int = 10
    release_command: str = ""

    # Secret that signs login tokens. Set it in production. Falls back to ADMIN_API_KEY, then to a
    # random value per process (tokens then stop working after a restart).
    jwt_secret: str = ""

    @property
    def profile(self) -> str:
        return selected_profile() or ("demo" if self.is_development and self.enable_demo_accounts else "legacy")

    @property
    def is_development(self) -> bool:
        return self.app_env.strip().lower() in ("development", "dev", "local")

    @property
    def demo_accounts_enabled(self) -> bool:
        return selected_profile() not in ("test", "production") and self.is_development and self.enable_demo_accounts

    @property
    def midnight_mode(self) -> bool:
        return self.winner_source.strip().lower() == "midnight"

    @property
    def placeholders_allowed(self) -> bool:
        return selected_profile() != "production" and self.is_development and self.allow_placeholder_chain_refs and not self.midnight_mode

    @property
    def cors_origin_list(self) -> list[str]:
        """Split the comma-separated CORS_ORIGINS string into a list."""
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


_profile = selected_profile()
settings = Settings(_env_file=env_file(_profile)) if _profile else Settings()
validate_profile(settings, _profile)
