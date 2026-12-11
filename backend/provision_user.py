"""Run locally by the operator, with the backend venv active; no password in shell history."""
import argparse
from getpass import getpass
from sqlalchemy import select
from app.db.session import SessionLocal, engine
from app.core.profiles import bind_database
bind_database(engine)
from app.models.user import User
from app.core.security import hash_password

p = argparse.ArgumentParser()
p.add_argument("email")
p.add_argument("role", choices=["buyer", "auditor", "admin"])
p.add_argument("name")
a = p.parse_args()
password = getpass("New password: ")
if len(password) < 12 or password != getpass("Confirm password: "):
    raise SystemExit("Password must be at least 12 characters and match.")
with SessionLocal() as db:
    if db.scalar(select(User).where(User.email == a.email.lower())):
        raise SystemExit("Account already exists; no changes made.")
    user = User(email=a.email.lower(), role=a.role, full_name=a.name, password_hash=hash_password(password))
    db.add(user)
    db.commit()
    print(f"Created {a.role} account ID {user.id}")
