"""Passwords and access tokens."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from backend.app.core.config import get_settings
from backend.app.core.exceptions import Unauthorised

_hasher = PasswordHasher()
#: Checked when an account does not exist, so both cases take the same time.
_NOBODY = _hasher.hash("no such account")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, stored: str | None) -> bool:
    try:
        return _hasher.verify(stored or _NOBODY, password) and stored is not None
    except (VerificationError, InvalidHashError):
        return False


def create_token(user_id: str) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    claims = {"sub": user_id, "iat": now, "exp": now + timedelta(hours=s.token_hours), "aud": "aiea"}
    return jwt.encode(claims, s.jwt_secret.get_secret_value(), algorithm="HS256")


def read_token(token: str) -> str:
    try:
        claims = jwt.decode(
            token, get_settings().jwt_secret.get_secret_value(), algorithms=["HS256"], audience="aiea",
            options={"require": ["exp", "sub"]},
        )  # fmt: skip
    except jwt.PyJWTError as exc:
        raise Unauthorised("Your session has ended. Log in again.") from exc
    return claims["sub"]
