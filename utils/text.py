from __future__ import annotations

import re
import unicodedata
from typing import Iterable

WHITESPACE_RE = re.compile(r"\s+")


def normalize_whitespace(text: str) -> str:
    return WHITESPACE_RE.sub(" ", text).strip()


def slugify(value: str, extra: Iterable[str] | None = None) -> str:
    normalized = (
        unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    )
    normalized = normalized.lower()
    normalized = re.sub(r"[^a-z0-9]+", "-", normalized)
    normalized = normalized.strip("-")
    if extra:
        suffix = "-".join(e.lower().replace(" ", "-") for e in extra if e)
        if suffix:
            if normalized:
                normalized = f"{normalized}-{suffix}"
            else:
                normalized = suffix
    return normalized or "item"
