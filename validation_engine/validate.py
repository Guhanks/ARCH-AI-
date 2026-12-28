"""Validate a finished model file against the approved building and design."""

from __future__ import annotations

import hashlib
import uuid

from adaptability_engine import check_model
from shared.contracts.building import UABM
from shared.contracts.concept import ExteriorConcept
from shared.contracts.model import ModelManifest
from shared.contracts.validation import ModelValidationReport
from shared.enums import GateOutcome
from validation_engine import model_integrity, structural
from validation_engine.geometry.probe import GlbProbe


def validate_model(data: bytes, uabm: UABM, concept: ExteriorConcept, manifest: ModelManifest) -> ModelValidationReport:
    probe = GlbProbe(data)
    gate = check_model(uabm, concept, probe, manifest.model_id, manifest.building_version)
    integrity = model_integrity.check(data, probe, manifest)
    return ModelValidationReport(
        report_id=f"VAL-{uuid.uuid4().hex[:12]}",
        model_id=manifest.model_id,
        passed=gate.outcome is GateOutcome.APPROVED and not integrity,
        gate=gate,
        integrity=integrity,
        structural=structural.review(uabm, concept),
        component_count=len(probe.components),
        glb_sha256=hashlib.sha256(data).hexdigest(),
    )
