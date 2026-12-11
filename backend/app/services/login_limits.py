"""Database-backed fixed-window limit; no passwords or raw IP addresses stored."""
import time
from hashlib import sha256
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from app.models.nexus import LoginLimit
from app.core.errors import AppError

def enforce(db, address, email):
    bucket=int(time.time()//600)
    insert=pg_insert if db.get_bind().dialect.name=='postgresql' else sqlite_insert
    blocked=False
    for label,limit in [('ip:'+address,60),('account:'+email.strip().lower(),10)]:
        key=sha256(label.encode()).hexdigest()
        q=insert(LoginLimit).values(key=key,bucket=bucket,attempts=1)
        q=q.on_conflict_do_update(index_elements=['key','bucket'],set_={'attempts':LoginLimit.attempts+1}).returning(LoginLimit.attempts)
        blocked |= db.execute(q).scalar_one()>limit
    db.execute(delete(LoginLimit).where(LoginLimit.bucket<bucket-6))
    db.commit()
    if blocked: raise AppError(429,'login_throttled','Too many sign-in attempts. Wait up to 10 minutes and try again.')
