"""Does the file on disk hold exactly what the manifest says it holds?"""

from __future__ import annotations

import hashlib

from shared.contracts.model import ModelManifest
from shared.contracts.validation import Finding
from shared.enums import Severity
from validation_engine.geometry.probe import GlbProbe

SIZE_TOLERANCE = 0.002  # metres


def check(data: bytes, probe: GlbProbe, manifest: ModelManifest) -> list[Finding]:
    out = []
    digest = hashlib.sha256(data).hexdigest()
    if manifest.glb_sha256 and manifest.glb_sha256 != digest:
        out.append(_bad("FILE_CHANGED", "The model file is not the one that was built.", manifest.glb_sha256, digest))
    listed = {c.component_id: c for c in manifest.components}
    found = {c.component_id: c for c in probe.components}
    for cid in sorted(listed.keys() - found.keys()):
        out.append(_bad("COMPONENT_LOST", f"{cid} is listed but not in the file.", ids=[cid]))
    for cid in sorted(found.keys() - listed.keys()):
        out.append(_bad("COMPONENT_UNLISTED", f"{cid} is in the file but not listed.", ids=[cid]))
    for cid in listed.keys() & found.keys():
        a, b = listed[cid], found[cid]
        if a.component_type != b.component_type or a.source_id != b.source_id or a.origin_type != b.origin_type:
            out.append(_bad("COMPONENT_MISLABELLED", f"{cid} carries the wrong labels in the file.", ids=[cid]))
        if abs(a.volume - b.volume) > 1e-3 + 1e-3 * a.volume:
            out.append(_bad("COMPONENT_CHANGED", f"{cid} has a different volume in the file.", a.volume,
                            round(b.volume, 6), [cid]))  # fmt: skip
    street = {i for i, c in listed.items() if c.floor_id is None}  # stands around the building, on no floor of it
    building = [c for c in probe.components if c.component_id not in street]
    for axis in range(3):
        lo = min((c.bounds_min[axis] for c in building), default=0.0)
        hi = max((c.bounds_max[axis] for c in building), default=0.0)
        if abs(lo - manifest.bounds_min[axis]) > SIZE_TOLERANCE or abs(hi - manifest.bounds_max[axis]) > SIZE_TOLERANCE:
            out.append(_bad("SIZE_CHANGED", "The overall size differs from the build record."))
            break
    return out


def _bad(code, message, expected=None, actual=None, ids=()) -> Finding:
    return Finding(code=code, severity=Severity.CRITICAL, message=message, correctable=False, expected=expected,
                   actual=actual, element_ids=list(ids))  # fmt: skip
