"""Assemble the delivery package. Refuses any model that has not passed validation."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field

from export_engine.asset_validator import reference_boxes, verify
from export_engine.manifest_generator import entry, manifest
from export_engine.reports import LIMITS, build_pdf
from geometry_engine.interchange.dae import write_dae
from geometry_engine.interchange.ifc import write_ifc
from geometry_engine.kernel import build_model
from geometry_engine.sketchup.writer import NOTICE as SKP_NOTICE
from geometry_engine.sketchup.writer import write_skp
from shared.contracts.building import UABM
from shared.contracts.concept import ExteriorConcept
from shared.contracts.export import ExportFile, ExportFormat, ExportManifest
from shared.contracts.model import ModelManifest
from shared.contracts.validation import GateReport, ModelValidationReport


class CannotExport(ValueError):
    """The message is for the user."""


@dataclass
class Bundle:
    """Everything approved and stored about one model."""

    export_id: str
    project_name: str
    created: str
    uabm: UABM
    concept: ExteriorConcept
    model: ModelManifest
    glb: bytes
    gate: GateReport
    validation: ModelValidationReport
    renders: dict[str, bytes] = field(default_factory=dict)
    visual_passed: bool | None = None
    blend: bytes | None = None
    blend_readback: bytes | None = None
    sources: list[dict] = field(default_factory=list)


def package(
    b: Bundle, formats: list[ExportFormat], progress: Callable[[str], None] = lambda s: None
) -> tuple[bytes, ExportManifest]:
    if not b.validation.passed:
        raise CannotExport("This model has not passed validation, so it cannot be exported.")
    if hashlib.sha256(b.glb).hexdigest() != b.validation.glb_sha256:
        raise CannotExport("The stored model file is not the one that was validated. Build the model again.")
    built = build_model(b.uabm, b.concept, b.model.model_id)
    if [(c.component_id, c.geometry_hash) for c in built.manifest.components] != [
        (c.component_id, c.geometry_hash) for c in b.model.components
    ]:
        raise CannotExport("The model could not be reproduced exactly. Build the model again.")

    contents: dict[str, bytes] = {}
    files: list[ExportFile] = []
    notes = [LIMITS]
    reference = reference_boxes(b.glb)

    def put(path: str, fmt: str, data: bytes, ok: bool = False, how: str = "") -> None:
        contents[path] = data
        files.append(entry(path, fmt, data, ok, how))

    for fmt in dict.fromkeys(formats):
        progress(fmt)
        extra: dict[str, bytes] = {}
        if fmt == "GLB":
            data = b.glb
        elif fmt == "DAE":
            data, extra = write_dae(built)
        elif fmt == "IFC":
            data = write_ifc(built, b.uabm)
        elif fmt == "SKP":
            data = write_skp(built)
            notes.append(f"SketchUp file: {SKP_NOTICE}")
        else:
            if b.blend is None or b.blend_readback is None:
                raise CannotExport("The Blender file is made while rendering. Render the model first, or leave .blend out.")
            data = b.blend
        result = verify(fmt, b.blend_readback if fmt == "BLEND" else data, b.model, reference)
        if not result.ok:
            raise CannotExport(f"The {fmt} file failed its check and was not packaged. {result.summary}")
        put(f"model/model.{fmt.lower()}", fmt, data, True, result.summary)
        for path, image in extra.items():
            put(f"model/{path}", "TEXTURE", image)

    progress("reports")
    for view, image in b.renders.items():
        put(f"renders/{view}.png", "PNG", image)
    put("reports/report.pdf", "PDF", build_pdf(b.uabm, b.concept, b.model, b.gate, b.validation, b.renders,
                                                b.project_name, b.created, b.visual_passed))  # fmt: skip
    put("reports/concept_check.json", "JSON", _json(b.gate))
    put("reports/model_validation.json", "JSON", _json(b.validation))
    put("data/building.json", "JSON", _json(b.uabm))
    put("data/concept.json", "JSON", _json(b.concept))
    put("data/components.json", "JSON", _json(b.model))
    record = manifest(b.export_id, b.model, b.concept, files, notes, b.sources)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for path, data in contents.items():
            z.writestr(path, data)
        z.writestr("manifest.json", _json(record))
        z.writestr("README.txt", _readme(b, record))
    data = buffer.getvalue()
    check_package(data)
    return data, record


def check_package(data: bytes) -> None:
    """Reopen the ZIP and compare every file with the manifest inside it."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        listed = json.loads(z.read("manifest.json"))["files"]
        names = set(z.namelist()) - {"manifest.json", "README.txt"}
        if names != {f["path"] for f in listed}:
            raise CannotExport("The package contents do not match its manifest.")
        for f in listed:
            if hashlib.sha256(z.read(f["path"])).hexdigest() != f["sha256"]:
                raise CannotExport(f"{f['path']} was damaged while packaging.")


def _json(item) -> bytes:
    return item.model_dump_json(indent=2).encode()


def _readme(b: Bundle, record: ExportManifest) -> str:
    lines = [f"{b.project_name}: {b.concept.name}", f"Created {b.created}", ""]
    lines += [f"{f.path:<36} {f.verification}".rstrip() for f in record.files if f.path.startswith("model/model.")]
    lines += ["", "Lengths are in metres.", "Start with reports/report.pdf.", "", *record.notes]
    return "\n".join(lines) + "\n"
