"""Download the skies and plants used in renders. They are CC0 files from Poly Haven.

    python -m scripts.fetch_assets [--to FOLDER]     download what is missing, check every file
    python -m scripts.fetch_assets --lock            choose the files again and write their checksums

The Blender image does this once while it is built, so the running app never contacts another website.
Files land in ``assets/library`` unless ``AIEA_ASSETS`` or ``--to`` names another folder.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCK = ROOT / "assets" / "library.lock.json"
HEADERS = {"User-Agent": "asset-fetch-script/1.0 (architectural rendering)"}
API = "https://api.polyhaven.com/files/"
SKIES = {"kloppenheim_06_puresky": "4k", "kloofendal_48d_partly_cloudy_puresky": "4k"}
PLANTS = {
    "jacaranda_tree": "1k", "pachira_aquatica_01": "1k", "fern_02": "1k", "anthurium_botany_01": "1k",
    "calathea_orbifolia_01": "1k",
}  # fmt: skip


def folder() -> Path:
    return Path(os.environ.get("AIEA_ASSETS") or ROOT / "assets" / "library")


def _read(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=120) as r:
        return r.read()


def _wanted() -> dict[str, str]:
    """path in the library -> address"""
    out = {}
    for name, size in SKIES.items():
        out[f"skies/{name}.hdr"] = json.loads(_read(API + name))["hdri"][size]["hdr"]["url"]
    for name, size in PLANTS.items():
        file = json.loads(_read(API + name))["blend"][size]["blend"]
        out[f"plants/{name}/{name}.blend"] = file["url"]
        for path, extra in file.get("include", {}).items():
            out[f"plants/{name}/{path}"] = extra["url"]
    return out


def lock(to: Path) -> None:
    def one(item):
        path, url = item
        data = _read(url)
        _save(to / path, data)
        return path, {"url": url, "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}

    with ThreadPoolExecutor(6) as pool:
        files = dict(pool.map(one, _wanted().items()))
    LOCK.write_text(json.dumps(files, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(files)} files, {sum(f['size'] for f in files.values()) / 1e6:.0f} MB, written to {LOCK.name}")


def fetch(to: Path) -> int:
    """Returns how many files could not be had. The renderer works without them, only plainer."""
    files = json.loads(LOCK.read_text("utf-8"))

    def one(item):
        path, want = item
        if not (to / path).resolve().is_relative_to(to.resolve()):
            return f"{path}: outside the folder"
        if (to / path).exists() and _sha(to / path) == want["sha256"]:
            return None
        for attempt in (1, 2, 3):
            try:
                data = _read(want["url"])
                if hashlib.sha256(data).hexdigest() != want["sha256"]:
                    return f"{path}: not the file that was chosen"
                _save(to / path, data)
                return None
            except OSError as exc:
                if attempt == 3:
                    return f"{path}: {exc}"

    with ThreadPoolExecutor(6) as pool:
        problems = [p for p in pool.map(one, files.items()) if p]
    print(f"{len(files) - len(problems)} of {len(files)} files are in {to}")
    print("\n".join(problems), end="\n" if problems else "")
    return len(problems)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _save(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--to", type=Path, default=folder())
    parser.add_argument("--lock", action="store_true")
    args = parser.parse_args()
    if args.lock:
        lock(args.to)
        return 0
    return 1 if fetch(args.to) else 0


if __name__ == "__main__":
    sys.exit(main())
