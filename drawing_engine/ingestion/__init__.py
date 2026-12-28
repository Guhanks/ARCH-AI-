"""Turn an uploaded file into :class:`DrawingPrimitives`."""

from drawing_engine.ingestion.dxf import read_dxf
from drawing_engine.ingestion.file_classifier import FileKind, UnsupportedFile, classify
from drawing_engine.ingestion.pdf import NoVectorContent, page_count, read_pdf, render_page
from drawing_engine.ingestion.raster import PoorScan, read_image

__all__ = [
    "FileKind",
    "NoVectorContent",
    "PoorScan",
    "UnsupportedFile",
    "classify",
    "page_count",
    "read_dxf",
    "read_image",
    "read_pdf",
    "render_page",
]
