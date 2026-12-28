"""Scripts that change the database, against the real one."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from tests.journey import PASSWORD, Journey


def test_account_made_on_the_command_line_can_log_in(http, monkeypatch):
    from backend.app.core.config import get_settings
    from scripts.create_user import create

    assert create("Boss@Example.com", "Boss", PASSWORD) == "created"
    j = Journey(http)
    j.post("/auth/login", {"email": "boss@example.com", "password": PASSWORD})
    assert create("boss@example.com", "Boss", "another long password") == "password changed"
    j.post("/auth/login", {"email": "boss@example.com", "password": PASSWORD}, expect=401)
    j.post("/auth/login", {"email": "boss@example.com", "password": "another long password"})
    with pytest.raises(ValidationError):
        create("boss@example.com", "Boss", "short")
    # The way in when nobody may sign up by themselves.
    monkeypatch.setattr(get_settings(), "allow_registration", False)
    j.post("/auth/register", {"email": "x@example.com", "name": "X", "password": PASSWORD}, expect=403)
    j.post("/auth/login", {"email": "boss@example.com", "password": "another long password"})


def test_sample_project_goes_through_the_whole_flow(http):
    from scripts.seed_database import seed

    made = seed(http, say=lambda _: None)
    j = Journey(http)
    token = j.post("/auth/login", {"email": made["email"], "password": made["password"]})["access_token"]
    j.headers = {"Authorization": f"Bearer {token}"}
    j.project = made["project"]
    model = j.get(f"/projects/{made['project']}/models")[0]
    assert model["status"]
