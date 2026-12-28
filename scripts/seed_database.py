"""Fill a development installation with one finished sample project.

    python -m scripts.seed_database [--url http://localhost:8000] [--render]

Goes through the public API exactly as a person would, so it also proves that the running stack works.
Makes a new account with a random password each time and prints it. Refuses to touch a production installation.
"""

from __future__ import annotations

import argparse
import secrets
import sys
from pathlib import Path

import httpx

SAMPLES = Path(__file__).resolve().parent.parent / "frontend" / "e2e" / "files"


def seed(http: httpx.Client, render: bool = False, say=print) -> dict[str, str]:
    from tests.journey import Journey

    j = Journey(http, patience=600)
    password = secrets.token_urlsafe(12)
    email = f"sample-{secrets.token_hex(3)}@example.com"
    out = j.post("/auth/register", {"email": email, "name": "Sample Architect", "password": password})
    j.headers = {"Authorization": f"Bearer {out['access_token']}"}
    j.new_project("Sample villa")
    building = j.building((SAMPLES / "villa.dxf").read_bytes(), "villa.dxf")
    say("Plan read and approved.")
    concept = j.concepts(building)[0]
    j.approve_concept(concept["id"])
    model = j.model(concept["id"])
    say("Design approved, model built and checked.")
    if render:
        j.render(model["id"], ["perspective_front", "front"])
        say("Rendered.")
    return {"email": email, "password": password, "project": j.project}


def main() -> int:
    from backend.app.core.config import get_settings

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default="http://api:8000")
    parser.add_argument("--render", action="store_true", help="also make two draft renders")
    args = parser.parse_args()
    if get_settings().environment == "production":
        print("This is a production installation. Nothing was changed.")
        return 1
    with httpx.Client(base_url=args.url, timeout=60) as http:
        made = seed(http, args.render)
    print(f"Log in as {made['email']} with the password {made['password']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
