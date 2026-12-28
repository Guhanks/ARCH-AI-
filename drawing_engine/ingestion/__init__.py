"""Turn an uploaded file into :class:`DrawingPrimitives`."""

from drawing_engine.ingestion.dxf import read_dxf
from drawing_engine.ingestion.file_classifier import FileKind, UnsupportedFile, classify
from drawing_engine.ingestion.pdf import NoVectorContent, page_count, read_pdf, render_page

__all__ = [
    "FileKind",
    "NoVectorContent",
    "UnsupportedFile",
    "classify",
    "page_count",
    "read_dxf",
    "read_pdf",
    "render_page",
]
