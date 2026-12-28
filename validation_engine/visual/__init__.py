"""Check renders against the validated model: right building, whole building, sound image.

The expected silhouette is projected here from the model file and the camera record,
separately from Blender, then compared with the pixels Blender marked as building.
"""

from __future__ import annotations

import io
import math

import numpy as np
import trimesh
from PIL import Image, ImageDraw

from shared.contracts.validation import VisualFinding, VisualReport
from shared.enums import Severity

MIN_MATCH = 0.96
MIN_COVER, MAX_COVER = 0.05, 0.92
MISSING_PINK = 0.0005


def check(glb: bytes, views: list[dict], images: dict[str, bytes], masks: dict[str, bytes]) -> VisualReport:
    """``views`` holds ``{"view", "camera"}`` records written by the renderer."""
    triangles = _triangles(glb)
    findings: list[VisualFinding] = []
    measured: dict[str, dict[str, float]] = {}
    for item in views:
        name = item["view"]
        if name not in images or name not in masks:
            findings.append(_bad("RENDER_MISSING", "The image was not produced.", name))
            continue
        try:
            picture = np.asarray(Image.open(io.BytesIO(images[name])).convert("RGB"), dtype=np.float32) / 255
            mask = np.asarray(Image.open(io.BytesIO(masks[name])).convert("RGBA"))[:, :, 3] > 127
        except OSError:
            findings.append(_bad("RENDER_UNREADABLE", "The image file is damaged.", name))
            continue
        measured[name] = _measure(picture, mask, triangles, item["camera"])
        findings += _judge(name, measured[name], item["camera"], picture.shape)
    return VisualReport(
        passed=not any(f.severity in (Severity.ERROR, Severity.CRITICAL) for f in findings),
        findings=findings,
        measurements=measured,
    )


def _triangles(glb: bytes) -> np.ndarray:
    """The building only. The garden and the road belong to no floor and may be cut by the frame."""
    scene = trimesh.load_scene(io.BytesIO(glb), file_type="glb", process=False)
    p = []
    for node in scene.graph.nodes_geometry:
        transform, name = scene.graph[node]
        mesh = scene.geometry[name]
        if (mesh.metadata or {}).get("floor_id") or not (mesh.metadata or {}).get("component_id"):
            p.append(trimesh.transform_points(np.asarray(mesh.triangles).reshape(-1, 3), transform).reshape(-1, 3, 3))
    p = np.concatenate(p)
    return np.stack([p[..., 0], -p[..., 2], p[..., 1]], axis=-1)


def _project(points: np.ndarray, cam: dict) -> tuple[np.ndarray, np.ndarray]:
    d = points - np.array(cam["position"])
    x, y, z = (d @ np.array(cam[k]) for k in ("right", "up", "forward"))
    if cam["orthographic"]:
        scale = np.full_like(z, cam["width"] / cam["ortho_width"])
    else:
        scale = cam["width"] / (2 * math.tan(math.radians(cam["fov_x"]) / 2)) / np.maximum(z, 0.01)
    px = cam["width"] / 2 + x * scale
    py = cam["height"] / 2 - y * scale + cam["shift_y"] * cam["width"]
    return np.stack([px, py], axis=-1), z


def silhouette(triangles: np.ndarray, cam: dict, size: tuple[int, int]) -> np.ndarray:
    pts, depth = _project(triangles, cam)
    pts = pts * np.array([size[0] / cam["width"], size[1] / cam["height"]])
    canvas = Image.new("1", size)
    draw = ImageDraw.Draw(canvas)
    for tri, z in zip(pts, depth, strict=True):
        if (z > 0.01).all():
            draw.polygon([tuple(p) for p in tri], fill=1)
    return np.asarray(canvas)


def _measure(picture, mask, triangles, cam) -> dict[str, float]:
    h, w = mask.shape
    want = silhouette(triangles, cam, (w, h))
    both, either = (mask & want).sum(), (mask | want).sum()
    luma = picture @ np.array([0.2126, 0.7152, 0.0722])
    small = np.asarray(Image.fromarray(mask).resize((picture.shape[1], picture.shape[0])), dtype=bool)
    on_building = luma[small] if small.any() else np.zeros(1)
    pink = (picture[..., 0] > 0.9) & (picture[..., 1] < 0.15) & (picture[..., 2] > 0.9)
    edge = np.concatenate([mask[0], mask[-1], mask[:, 0], mask[:, -1]])
    return {
        "silhouette_match": round(float(both / either) if either else 0.0, 4),
        "coverage": round(float(mask.mean()), 4),
        "touches_edge": float(edge.any()),
        "mean_brightness": round(float(on_building.mean()), 4),
        "contrast": round(float(on_building.std()), 4),
        "burnt_out": round(float((luma > 0.995).mean()), 4),
        "missing_texture": round(float(pink.mean()), 5),
    }


def _judge(view: str, m: dict[str, float], cam: dict, shape) -> list[VisualFinding]:
    out = []
    if shape[1] != cam["width"] or shape[0] != cam["height"]:
        out.append(_bad("RENDER_SIZE", f"The image is {shape[1]}x{shape[0]}, not {cam['width']}x{cam['height']}.", view))
    if m["silhouette_match"] < MIN_MATCH:
        out.append(_bad("WRONG_MODEL", f"The image matches only {m['silhouette_match']:.0%} of the approved model's "
                        "outline.", view))  # fmt: skip
    if m["touches_edge"]:
        out.append(_bad("CLIPPED", "Part of the building is outside the picture.", view))
    if not MIN_COVER <= m["coverage"] <= MAX_COVER:
        out.append(_bad("FRAMING", f"The building fills {m['coverage']:.0%} of the picture.", view))
    if m["contrast"] < 0.01:
        out.append(_bad("BLANK", "The building has no visible detail.", view))
    if not 0.08 <= m["mean_brightness"] <= 0.97:
        out.append(_bad("EXPOSURE", "The picture is far too dark or too bright.", view))
    if m["burnt_out"] > 0.10:
        out.append(VisualFinding(code="BURNT_OUT", severity=Severity.WARNING, view=view,
                                 message=f"{m['burnt_out']:.0%} of the picture is pure white."))  # fmt: skip
    if m["missing_texture"] > MISSING_PINK:
        out.append(_bad("MISSING_TEXTURE", "Some surfaces have no texture.", view))
    return out


def _bad(code: str, message: str, view: str) -> VisualFinding:
    return VisualFinding(code=code, severity=Severity.ERROR, message=message, view=view)
