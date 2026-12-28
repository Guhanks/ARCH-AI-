"""Record what a package contains, where it came from and how each file was checked."""

from __future__ import annotations

import hashlib

from shared.contracts.concept import ExteriorConcept
from shared.contracts.export import ExportFile, ExportManifest
from shared.contracts.model import ModelManifest
from shared.enums import OriginType


def entry(path: str, fmt: str, data: bytes, verified: bool = False, verification: str = "") -> ExportFile:
    return ExportFile(
        path=path, format=fmt, sha256=hashlib.sha256(data).hexdigest(), size=len(data),
        verified=verified, verification=verification,
    )  # fmt: skip


def manifest(
    export_id: str, model: ModelManifest, concept: ExteriorConcept, files: list[ExportFile], notes: list[str],
    sources: list[dict],
) -> ExportManifest:  # fmt: skip
    kinds = {k: sum(c.origin_type is k for c in model.components) for k in OriginType}
    return ExportManifest(
        export_id=export_id,
        project_id=model.project_id,
        model_id=model.model_id,
        building_version=model.building_version,
        concept_id=model.concept_id,
        files=files,
        notes=notes,
        provenance={
            "source_files": sources,
            "design_generator": concept.generator.model_dump(mode="json"),
            "components_by_origin": {k.value: v for k, v in kinds.items()},
            "units": "metres (GLB is Y-up, the other formats are Z-up)",
        },
    )
