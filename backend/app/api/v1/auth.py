"""Accounts and sessions."""

from __future__ import annotations

from fastapi import APIRouter, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from backend.app import schemas as S
from backend.app.core.config import get_settings
from backend.app.core.exceptions import Conflict, Forbidden, Unauthorised
from backend.app.core.security import create_token, hash_password, verify_password
from backend.app.database import transaction
from backend.app.dependencies import CurrentUser, limit
from backend.app.models import User
from backend.app.services import audit

router = APIRouter(prefix="/auth", tags=["accounts"])


def _token(user: User) -> S.TokenOut:
    return S.TokenOut(access_token=create_token(user.id), expires_in=get_settings().token_hours * 3600,
                      user=S.UserOut.model_validate(user))  # fmt: skip


@router.post("/register", status_code=201)
def register(body: S.Register, request: Request) -> S.TokenOut:
    """Make an account and log in. Switched off unless ALLOW_REGISTRATION is true."""
    if not get_settings().allow_registration:
        raise Forbidden("New accounts are switched off. Ask the administrator.")
    limit(request, "register", "", get_settings().registrations_per_quarter_hour)
    email = body.email.lower()
    try:
        with transaction() as db:
            user = User(email=email, name=body.name, password_hash=hash_password(body.password))
            db.add(user)
            db.flush()
            audit.record(db, "user.registered", user_id=user.id)
    except IntegrityError as exc:
        raise Conflict("There is already an account with this email address.", "EMAIL_TAKEN") from exc
    return _token(user)


@router.post("/login")
def login(body: S.Login, request: Request) -> S.TokenOut:
    """Get an access token. Ten attempts per address and account in 15 minutes."""
    limit(request, "login", body.email, 10)
    with transaction() as db:
        user = db.scalars(select(User).where(func.lower(User.email) == body.email.lower())).first()
        good = verify_password(body.password, user.password_hash if user else None)
        if good and user.is_active:
            audit.record(db, "user.login", user_id=user.id)
            return _token(user)
    raise Unauthorised("The email address or password is wrong.", "WRONG_LOGIN")


@router.get("/me")
def me(user: CurrentUser) -> S.UserOut:
    """The person this token belongs to."""
    return S.UserOut.model_validate(user)
