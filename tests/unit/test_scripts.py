"""The command-line helpers, without the services they normally talk to."""

from __future__ import annotations

import hashlib
import json
import re
import zipfile
from pathlib import Path

import pytest

from ai_engine.llm.providers import ProviderError
from geometry_engine.kernel import build_model
from geometry_engine.sketchup import writer
from rendering_engine.presets import LIGHTING
from scripts import fetch_assets
from scripts.check_gemini import check
from scripts.run_sketchup_export import EXTENSION, convert, pack_extension
from tests.helpers import approved_concept, building


class Scripted:
    name = "scripted"

    def __init__(self, **answers) -> None:
        self.answers = answers

    def complete(self, *, model, system, prompt, schema):
        answer = self.answers[model]
        if isinstance(answer, Exception):
            raise answer
        return json.dumps(answer)


def test_gemini_check_reports_each_model():
    said: list[str] = []
    right = {"roof": "flat", "storeys": 2}
    assert check(Scripted(a=right, b=right), {"designs": "a", "requests": "b"}, said.append)
    assert len(said) == 2 and all(s.startswith("OK") for s in said)
    said.clear()
    gone = ProviderError("That Gemini model name does not exist.")
    assert not check(Scripted(a=gone, b=right), {"designs": "a", "requests": "b"}, said.append)
    assert "does not exist" in said[0] and said[1].startswith("OK")
    assert not check(Scripted(a={"roof": "gable", "storeys": 2}), {"designs": "a"}, said.append)


@pytest.fixture
def packaged(tmp_path):
    u = building("l_shaped")
    c = approved_concept(u)
    m = build_model(u, c, "M-1").manifest
    path = tmp_path / "package.zip"

    def write(**changes) -> Path:
        with zipfile.ZipFile(path, "w") as z:
            for name, part in (("building", u), ("concept", c), ("components", m)):
                z.writestr(f"data/{name}.json", changes.get(name) or part.model_dump_json())
        return path

    return write, u, c, m


def test_sketchup_file_is_made_from_a_package(packaged, tmp_path):
    write, *_, m = packaged
    said = convert(write(), tmp_path / "model.skp")
    assert f"{len(m.components)} components" in said
    assert (tmp_path / "model.skp").stat().st_size > 10_000


def test_package_that_does_not_match_its_record_is_refused(packaged, tmp_path):
    write, u, *_ = packaged
    u.ordered_floors()[0].openings[0].width += 0.2
    with pytest.raises(ValueError, match="does not rebuild"):
        convert(write(), tmp_path / "model.skp")
    assert not (tmp_path / "model.skp").exists()


def test_extension_package_and_the_names_it_shares_with_the_writer(tmp_path):
    names = pack_extension(tmp_path / "checker.rbz")
    assert "aiea_checker.rb" in names and "aiea_checker/main.rb" in names
    assert zipfile.ZipFile(tmp_path / "checker.rbz").testzip() is None
    ruby = (EXTENSION / "aiea_checker" / "main.rb").read_text("utf-8")
    assert f"DICTIONARY = '{writer.DICTIONARY}'" in ruby
    keys = re.search(r"KEYS = %w\[(.*?)\]", ruby).group(1).split()
    source = Path(writer.__file__).read_text("utf-8")
    assert keys and all(f'"{k}":' in source for k in keys)


# -- skies and plants ------------------------------------------------------------------
def test_library_lists_every_plant_the_renderer_uses():
    files = json.loads(fetch_assets.LOCK.read_text("utf-8"))
    used = set(re.findall(r'"(\w+_\d\d|\w+_tree)"', Path("rendering_engine/blender/plants.py").read_text("utf-8")))
    assert used and used == set(fetch_assets.PLANTS)
    assert {f"plants/{n}/{n}.blend" for n in used} <= files.keys()
    assert {f"skies/{x.sky}.hdr" for x in LIGHTING.values() if x.sky} == {k for k in files if k.startswith("skies/")}
    assert all(f["url"].startswith("https://dl.polyhaven.org/") and len(f["sha256"]) == 64 for f in files.values())


def test_library_accepts_only_the_chosen_files(tmp_path, monkeypatch, capsys):
    good, sent = b"sky", {"https://x/a": b"sky", "https://x/b": b"something else"}
    sha = hashlib.sha256(good).hexdigest()
    lock = tmp_path / "lock.json"
    want = {"a.hdr": "https://x/a", "b.hdr": "https://x/b", "../c.hdr": "https://x/a"}
    lock.write_text(json.dumps({k: {"url": u, "sha256": sha, "size": 3} for k, u in want.items()}))
    asked: list[str] = []
    monkeypatch.setattr(fetch_assets, "LOCK", lock)
    monkeypatch.setattr(fetch_assets, "_read", lambda url: asked.append(url) or sent[url])
    assert fetch_assets.fetch(tmp_path / "library") == 2
    said = capsys.readouterr().out
    assert "b.hdr: not the file that was chosen" in said and "outside the folder" in said
    assert (tmp_path / "library/a.hdr").read_bytes() == good and not (tmp_path / "library/b.hdr").exists()
    asked.clear()
    fetch_assets.fetch(tmp_path / "library")
    assert asked == ["https://x/b"]  # what is there and right is not fetched again
