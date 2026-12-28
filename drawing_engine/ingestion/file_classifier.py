"""Identify uploaded files by content, not by extension."""

from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image

MAX_FILE_BYTES = 100 * 1024 * 1024
MAX_PIXELS = 120_000_000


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
        return _picture(data, FileKind("IMAGE", "image/png", ".png"))
    if head.startswith(b"\xff\xd8\xff"):
        return _picture(data, FileKind("IMAGE", "image/jpeg", ".jpg"))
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


def _picture(data: bytes, kind: FileKind) -> FileKind:
    """Read the header only: a small file can claim a size that would fill the memory."""
    try:
        with Image.open(io.BytesIO(data)) as image:
            width, height = image.size
            image.verify()
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise UnsupportedFile("The image is damaged or too large to open.") from exc
    if width * height > MAX_PIXELS:
        raise UnsupportedFile("The image is larger than 120 megapixels. Scan at 200 to 300 dots per inch.")
    return kind
