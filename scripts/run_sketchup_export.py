"""Make the SketchUp file again from a downloaded package, or pack the SketchUp extension.

    python -m scripts.run_sketchup_export package.zip model.skp
    python -m scripts.run_sketchup_export --extension aiea_checker.rbz

The first form rebuilds the model from the plan and the design inside the package, stops if any
part differs from the packaged record, writes the .skp with OpenSKP and reads it back.
SketchUp itself is not involved: see geometry_engine/sketchup/README.md for the check to do there.
"""

from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path

EXTENSION = Path(__file__).resolve().parent.parent / "geometry_engine" / "sketchup" / "extension"


def convert(package: Path, target: Path) -> str:
    """Returns what the read-back found. Raises ``ValueError`` when something does not match."""
    from export_engine.asset_validator import reference_boxes, verify
    from geometry_engine.interchange.glb import write_glb
    from geometry_engine.kernel import build_model
    from geometry_engine.sketchup.writer import write_skp
    from shared.contracts.building import UABM
    from shared.contracts.concept import ExteriorConcept
    from shared.contracts.model import ModelManifest

    with zipfile.ZipFile(package) as z:
        plan = UABM.model_validate(json.loads(z.read("data/building.json")))
        concept = ExteriorConcept.model_validate(json.loads(z.read("data/concept.json")))
        record = ModelManifest.model_validate(json.loads(z.read("data/components.json")))
    model = build_model(plan, concept, record.model_id)
    built = {c.component_id: c.geometry_hash for c in model.manifest.components}
    if built != {c.component_id: c.geometry_hash for c in record.components}:
        raise ValueError("This version of the program does not rebuild the packaged model exactly. Export it again in the app.")
    data = write_skp(model)
    result = verify("SKP", data, record, reference_boxes(write_glb(model)))
    if not result.ok:
        raise ValueError(result.summary)
    target.write_bytes(data)
    return result.summary


def pack_extension(target: Path) -> list[str]:
    """An .rbz is a ZIP with the loader file and its folder at the top level."""
    files = sorted(p for p in EXTENSION.rglob("*.rb"))
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, p.relative_to(EXTENSION).as_posix())
    return [p.relative_to(EXTENSION).as_posix() for p in files]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("package", type=Path, nargs="?")
    parser.add_argument("target", type=Path, nargs="?")
    parser.add_argument("--extension", type=Path, metavar="FILE.rbz")
    args = parser.parse_args()
    if args.extension:
        print(f"{args.extension}: {', '.join(pack_extension(args.extension))}")
        return 0
    if not (args.package and args.target):
        parser.error("give a package and a target file, or --extension")
    try:
        print(convert(args.package, args.target))
    except (KeyError, ValueError, zipfile.BadZipFile) as exc:
        print(f"Not converted: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
