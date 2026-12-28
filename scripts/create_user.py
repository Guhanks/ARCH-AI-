"""Create an account, or give an existing one a new password.

    python -m scripts.create_user someone@example.com --name "Their name"

Needed in production, where nobody can sign up by themselves. The password is read from the
terminal, or from standard input with --stdin, so that it does not end up in the shell history.
"""

from __future__ import annotations

import argparse
import getpass
import sys

from pydantic import ValidationError
from sqlalchemy import func, select

from backend.app import schemas as S
from backend.app.core.security import hash_password
from backend.app.database import transaction
from backend.app.models import User
from backend.app.services import audit


def create(email: str, name: str, password: str) -> str:
    """Returns "created" or "password changed". Raises ``ValidationError`` for unusable input."""
    given = S.Register(email=email, name=name, password=password)
    with transaction() as db:
        user = db.scalars(select(User).where(func.lower(User.email) == given.email.lower())).first()
        if user:
            user.password_hash = hash_password(given.password)
            audit.record(db, "user.password_reset", user_id=user.id)
            return "password changed"
        user = User(email=given.email.lower(), name=given.name, password_hash=hash_password(given.password))
        db.add(user)
        db.flush()
        audit.record(db, "user.registered", user_id=user.id)
        return "created"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("email")
    parser.add_argument("--name", default="")
    parser.add_argument("--stdin", action="store_true", help="read the password from standard input")
    args = parser.parse_args()
    if args.stdin:
        password = sys.stdin.readline().rstrip("\r\n")
    else:
        password = getpass.getpass("Password: ")
        if getpass.getpass("Again: ") != password:
            print("The two passwords differ.")
            return 1
    try:
        what = create(args.email, args.name or args.email.split("@")[0], password)
    except ValidationError as exc:
        print("; ".join(f"{e['loc'][0]}: {e['msg']}" for e in exc.errors()))
        return 1
    print(f"Account {what}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
