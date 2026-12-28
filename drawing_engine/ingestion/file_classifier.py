"""Identify uploaded files by content, not by extension."""

from __future__ import annotations

from dataclasses import dataclass

MAX_FILE_BYTES = 100 * 1024 * 1024


class UnsupportedFile(ValueError):
    """Raised with a message that is safe to show to the user."""


@dataclass(frozen=True)
class FileKind:
    kind: str  # DXF | PDF | IMAGE
    media_type: str
    extension: str


def classify(data: bytes, filename: str) -> FileKind:
    """Return the file kind or raise :class:`UnsupportedFile`."""
    if not data:
        raise UnsupportedFile("The file is empty.")
    if len(data) > MAX_FILE_BYTES:
        raise UnsupportedFile("The file is larger than 100 MB.")
    head = data[:32]
    if head.startswith(b"%PDF-") or b"%PDF-" in data[:1024]:
        return FileKind("PDF", "application/pdf", ".pdf")
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return FileKind("IMAGE", "image/png", ".png")
    if head.startswith(b"\xff\xd8\xff"):
        return FileKind("IMAGE", "image/jpeg", ".jpg")
    if head[:2] == b"AC" and head[2:6].isdigit():
        raise UnsupportedFile(
            "DWG files cannot be read directly. In AutoCAD use Save As and choose DXF, "
            "or export the sheet to PDF, then upload that file."
        )
    if head.startswith(b"AutoCAD Binary DXF"):
        return FileKind("DXF", "image/vnd.dxf", ".dxf")
    sample = data[:4096].decode("latin-1").upper()
    if "SECTION" in sample and ("HEADER" in sample or "ENTITIES" in sample or "CLASSES" in sample):
        return FileKind("DXF", "image/vnd.dxf", ".dxf")
    raise UnsupportedFile(
        f"'{filename}' is not a supported drawing. Upload DXF, PDF, PNG or JPG."
    )
