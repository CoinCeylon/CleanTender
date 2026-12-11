"""Explicit deployment profiles. Legacy .env remains supported for existing installs."""
import os
from pathlib import Path
from sqlalchemy.engine import make_url

PROFILES = ('demo', 'test', 'production')
ROOT = Path(__file__).resolve().parents[2]

def selected_profile():
    value = os.getenv('CT_PROFILE', '').strip().lower()
    if value and value not in PROFILES:
        raise RuntimeError('CT_PROFILE must be demo, test or production')
    return value

def env_file(profile):
    if not profile or profile == 'demo':
        return ROOT / '.env'
    path = ROOT / ('.env.' + profile)
    if not path.is_file():
        raise RuntimeError(f'Create backend/{path.name} from the matching profile example first.')
    return path

def validate_profile(s, profile):
    url = make_url(s.database_url)
    if not profile:
        if (url.database or "").lower().endswith(("_test","_production")):
            raise RuntimeError("Set CT_PROFILE explicitly before accessing a named test/production database.")
        return
    db = (url.database or '').lower()
    if not url.drivername.startswith('postgresql'):
        raise RuntimeError('Explicit profiles require separate PostgreSQL databases.')
    if profile in ('test','production') and not db.endswith('_'+profile):
        raise RuntimeError(f'{profile} requires a database name ending in _{profile}.')
    if profile == 'demo' and db.endswith(('_test','_production')):
        raise RuntimeError('Demo must not use a test or production database.')
    if profile != 'demo' and s.enable_demo_accounts:
        raise RuntimeError('Shared demo accounts must be disabled outside demo.')
    if len(s.jwt_secret)<32 or len(s.admin_api_key)<32 or s.jwt_secret==s.admin_api_key or any('change-me' in v.lower() for v in (s.jwt_secret,s.admin_api_key)):
        raise RuntimeError('Set two distinct random secrets (at least 32 characters).')
    if profile in ('test','production') and not str(Path(s.storage_dir)).lower().endswith('storage-'+profile):
        raise RuntimeError(f'Use a separate storage-{profile} directory.')
    if profile == 'test':
        if s.app_env.lower() not in ('development','dev','local'):
            raise RuntimeError('Test requires APP_ENV=development for local placeholders.')
        if s.midnight_mode or s.auto_settle or s.blockfrost_project_id or any(getattr(s,n) for n in ('open_tender_command','refund_command','release_command','relayer_read_command','relayer_relay_command','midnight_deploy_command','midnight_bid_command','midnight_reveal_command')):
            raise RuntimeError('Test must use database mode, no automatic settlement, no chain credentials or commands.')
    if profile == 'production':
        if s.app_env.lower()!='production': raise RuntimeError('Production requires APP_ENV=production.')
        if s.allow_placeholder_chain_refs or not s.midnight_mode:
            raise RuntimeError('Production deployment requires Midnight and disables placeholder references.')
        if s.blockfrost_base_url.rstrip('/')!='https://cardano-preprod.blockfrost.io/api/v0' or not s.blockfrost_project_id.startswith('preprod'):
            raise RuntimeError('Only Cardano Preprod is supported. Mainnet is not enabled.')
        if not s.wallet_dir or not Path(s.wallet_dir).is_absolute() or Path(s.wallet_dir).resolve()==Path(s.relayer_workdir).resolve():
            raise RuntimeError('Production requires a separate absolute WALLET_DIR, not the demo scripts directory.')
        if '*' in s.cors_origin_list:
            raise RuntimeError('Use explicit allowed frontend origins.')

def bind_database(engine, *, initialize=False):
    """Bind a database to one profile. Refuse accidentally reused populated databases."""
    profile=selected_profile()
    if not profile: return
    from sqlalchemy import inspect, text
    with engine.begin() as conn:
        if conn.dialect.name!='postgresql': raise RuntimeError('Profile binding requires PostgreSQL.')
        conn.execute(text('SELECT pg_advisory_xact_lock(634780117)'))
        names=set(inspect(conn).get_table_names())
        if 'ct_deployment_profile' not in names:
            if not initialize: raise RuntimeError('Run apply_migrations.py for the selected profile first.')
            if profile!='demo' and names:
                raise RuntimeError('Use a new empty database for test/production; refusing to adopt existing tables.')
            conn.execute(text('CREATE TABLE ct_deployment_profile (id INTEGER PRIMARY KEY CHECK (id=1), profile VARCHAR(20) NOT NULL)'))
            conn.execute(text('INSERT INTO ct_deployment_profile (id,profile) VALUES (1,:p)'),{'p':profile})
        actual=conn.execute(text('SELECT profile FROM ct_deployment_profile WHERE id=1')).scalar_one_or_none()
        if actual!=profile: raise RuntimeError(f'Database is bound to {actual!r}, not {profile!r}.')
