"""Text recognition for scans. Vector drawings carry real text and never come here."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

MIN_CONFIDENCE = 0.6


@dataclass(frozen=True)
class Word:
    text: str
    box: tuple[float, float, float, float]  # pixels, y down
    confidence: float


@lru_cache(maxsize=1)
def _engine():
    from rapidocr import RapidOCR

    return RapidOCR(params={"Global.log_level": "error"})


def read_words(image: np.ndarray) -> list[Word]:
    result = _engine()(image)
    if result.boxes is None:
        return []
    out = []
    for box, text, score in zip(result.boxes, result.txts, result.scores, strict=True):
        if score >= MIN_CONFIDENCE and text.strip():
            x, y = np.array(box)[:, 0], np.array(box)[:, 1]
            out.append(Word(text.strip(), (float(x.min()), float(y.min()), float(x.max()), float(y.max())), float(score)))
    return out
