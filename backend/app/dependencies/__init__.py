"""Things every request may need: the user, and limits on repeated attempts."""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated

import redis
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.app.core.config import get_settings
from backend.app.core.exceptions import TooMany, Unauthorised
from backend.app.core.logging import get_logger
from backend.app.core.security import read_token
from backend.app.database import transaction
from backend.app.models import User

log = get_logger("api")
_bearer = HTTPBearer(auto_error=False)


@lru_cache
def redis_client() -> redis.Redis:
    return redis.Redis.from_url(get_settings().redis_url, socket_timeout=2, socket_connect_timeout=2)


def current_user(given: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]) -> User:
    if given is None:
        raise Unauthorised("Log in first.")
    user_id = read_token(given.credentials)
    with transaction() as db:
        user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise Unauthorised("This account is no longer active.")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def limit(request: Request, action: str, subject: str, allowed: int, window_s: int = 900) -> None:
    """Count attempts per address and subject. If Redis is down the attempt is allowed and logged."""
    address = request.client.host if request.client else "unknown"
    name = f"limit:{action}:{address}:{subject.lower()}"
    try:
        with redis_client().pipeline() as pipe:
            pipe.incr(name)
            pipe.expire(name, window_s, nx=True)
            count = pipe.execute()[0]
    except redis.RedisError:
        log.warning("attempt limit unavailable", action=action)
        return
    if count > allowed:
        raise TooMany("Too many attempts. Wait 15 minutes and try again.")
