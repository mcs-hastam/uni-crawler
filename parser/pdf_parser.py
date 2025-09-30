from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

import fitz
from langdetect import DetectorFactory, LangDetectException, detect

from utils.text import normalize_whitespace

DetectorFactory.seed = 42

LOGGER = logging.getLogger(__name__)


@dataclass
class PDFDocument:
    url: str
    text: str
    language: Optional[str]


def parse_pdf(url: str, content: bytes) -> PDFDocument:
    try:
        document = fitz.open(stream=content, filetype="pdf")
    except Exception as exc:  # pragma: no cover - depends on external library
        raise RuntimeError(f"Unable to open PDF {url}: {exc}") from exc
    texts = []
    for page in document:
        texts.append(page.get_text("text"))
    document.close()
    merged_text = normalize_whitespace("\n".join(texts))
    language = None
    try:
        if merged_text and len(merged_text.split()) >= 3:
            language = detect(merged_text)
    except LangDetectException as exc:  # pragma: no cover
        LOGGER.debug("Language detection failed for PDF %s: %s", url, exc)
    return PDFDocument(url=url, text=merged_text, language=language)
