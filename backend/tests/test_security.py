"""Who may see and change what, and what nobody may change."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, InternalError

from tests.benchmarks.draw import draw, to_dxf
from tests.benchmarks.shapes import by_name
from tests.journey import PASSWORD, Journey

pytestmark = pytest.mark.stack


def dxf(name: str = "narrow_urban") -> bytes:
    return to_dxf(draw(by_name(name)))


def test_every_address_needs_a_login(http):
    from backend.app.main import app

    open_ones = {"/api/v1/auth/register", "/api/v1/auth/login", "/api/v1/system", "/health", "/health/live"}
    for path, methods in app.openapi()["paths"].items():
        if path in open_ones:
            continue
        for method in methods:
            r = http.request(method, path.replace("{", "").replace("}", ""), json={})
            assert r.status_code == 401, f"{method} {path} answered {r.status_code}"


def test_bad_tokens_are_refused(http, me):
    from backend.app.core.config import get_settings

    user = me.get("/auth/me")["id"]
    now = datetime.now(UTC)
    good = {"sub": user, "iat": now, "exp": now + timedelta(hours=1), "aud": "aiea"}
    secret = get_settings().jwt_secret.get_secret_value()
    forged = {
        "expired": jwt.encode(good | {"exp": now - timedelta(seconds=1)}, secret, "HS256"),
        "other secret": jwt.encode(good, "x" * 40, "HS256"),
        "unsigned": jwt.encode(good, None, "none"),
        "other audience": jwt.encode(good | {"aud": "elsewhere"}, secret, "HS256"),
    }
    for name, token in forged.items():
        assert http.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401, name


def test_login_and_limit(http):
    j = Journey(http)
    email = j.register()
    j.post("/auth/register", {"email": email.upper(), "name": "Twin", "password": PASSWORD}, expect=409)
    j.post("/auth/register", {"email": "a@example.com", "name": "Short", "password": "short"}, expect=422)
    assert j.post("/auth/login", {"email": email.upper(), "password": PASSWORD})["user"]["email"] == email
    for _ in range(9):
        wrong = j.post("/auth/login", {"email": email, "password": "wrong password"}, expect=401)
    unknown = j.post("/auth/login", {"email": "nobody@example.com", "password": "wrong password"}, expect=401)
    assert wrong == unknown, "the answer does not tell whether the account exists"
    j.post("/auth/login", {"email": email, "password": PASSWORD}, expect=429)


def test_password_never_comes_back(http):
    r = http.post("/api/v1/auth/register", json={"email": "not-an-address", "name": "x", "password": "my secret password"})
    assert r.status_code == 422 and "my secret password" not in r.text


def test_roles(http, me):
    drawing = me.upload(dxf())[0]
    other = Journey(http)
    email = other.register("Colleague")
    other.project = me.project
    for path in (f"/projects/{me.project}", f"/projects/{me.project}/drawings", f"/drawings/{drawing['id']}",
                 f"/drawings/{drawing['id']}/original", f"/projects/{me.project}/activity"):  # fmt: skip
        other.get(path, expect=404)
    assert other.get("/projects") == []

    me.call("PUT", f"/projects/{me.project}/members", json={"email": email, "role": "VIEWER"})
    assert other.get(f"/drawings/{drawing['id']}")["title"] == "plan.dxf"
    assert other.get(f"/projects/{me.project}")["role"] == "VIEWER"
    other.call("PATCH", f"/drawings/{drawing['id']}/confirm", json={}, expect=403)
    other.call("POST", "/drawings/upload", data={"project_id": me.project}, files={"file": ("b.dxf", dxf())}, expect=403)

    members = me.call("PUT", f"/projects/{me.project}/members", json={"email": email, "role": "EDITOR"})
    other.confirm(drawing)
    other.call("PATCH", f"/projects/{me.project}", json={"allow_ai": True}, expect=403)
    owner = next(m for m in members if m["role"] == "OWNER")
    me.call("DELETE", f"/projects/{me.project}/members/{owner['user_id']}", expect=409)
    me.call("DELETE", f"/projects/{me.project}/members/{next(m for m in members if m['role'] == 'EDITOR')['user_id']}")
    other.get(f"/projects/{me.project}", expect=404)


@pytest.mark.parametrize(
    ("name", "data", "code"),
    [
        ("plan.dwg", b"AC1032" + b"\0" * 200, "UNSUPPORTED_FILE"),
        ("plan.dxf", b"MZ\x90\0 this is a program", "UNSUPPORTED_FILE"),
        ("plan.pdf", b"", "EMPTY_FILE"),
        ("plan.png", b"\x89PNG\r\n\x1a\n broken", "UNSUPPORTED_FILE"),
    ],
)
def test_wrong_files_are_refused(me, name, data, code):
    r = me.call("POST", "/drawings/upload", data={"project_id": me.project}, files={"file": (name, data)}, expect=400)
    assert r["error"]["code"] == code
    assert me.get(f"/projects/{me.project}/drawings") == []


def test_uploads_keep_their_name_and_bytes(me):
    data = dxf()
    drawing = me.upload(data, "../../etc/passwd\\..\\my plan.dxf")[0]
    assert drawing["file_name"] == "my plan.dxf"
    assert me.get(f"/drawings/{drawing['id']}/original") == data
    r = me.call("POST", "/drawings/upload", data={"project_id": me.project}, files={"file": ("again.dxf", data)}, expect=409)
    assert r["error"]["code"] == "DUPLICATE_FILE"


def test_the_database_protects_history(me):
    """Even a direct SQL command cannot rewrite what was approved."""
    from backend.app.database import transaction

    building = me.building(dxf())
    concept = me.concepts(building)[0]["id"]
    me.approve_concept(concept)
    me.model(concept)
    attempts = (
        f"UPDATE building_versions SET uabm = '{{}}' WHERE id = '{building}'",
        f"UPDATE building_versions SET status = 'DRAFT' WHERE id = '{building}'",
        f"DELETE FROM building_versions WHERE id = '{building}'",
        f"UPDATE design_concepts SET concept = '{{}}' WHERE id = '{concept}'",
        "UPDATE geometry_models SET checksum = 'x'",
        "UPDATE project_files SET checksum = 'x'",
        "UPDATE audit_logs SET action = 'nothing'",
        "DELETE FROM approval_records",
        "UPDATE compliance_reports SET status = 'PASSED'",
    )
    for sql in attempts:
        with pytest.raises((IntegrityError, InternalError)), transaction() as db:
            db.execute(text(sql))


def test_stored_files_are_never_replaced(stack):
    from backend.app.services import storage

    storage.put("test/one.bin", b"first")
    storage.put("test/one.bin", b"first")
    with pytest.raises(storage.AlreadyStored):
        storage.put("test/one.bin", b"second")
    assert storage.get("test/one.bin") == b"first"
