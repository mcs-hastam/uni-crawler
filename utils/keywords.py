from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, Iterable, List, Set

import yaml

LOGGER = logging.getLogger(__name__)


class KeywordLexicon:
    """Keyword collection with basic normalization."""

    def __init__(self, keywords: Dict[str, Iterable[str]] | None = None) -> None:
        self._keywords: Dict[str, Set[str]] = {}
        if keywords:
            for group, words in keywords.items():
                self._keywords[group] = {self._normalize(word) for word in words}

    @staticmethod
    def _normalize(value: str) -> str:
        return value.lower().strip()

    def add(self, group: str, keywords: Iterable[str]) -> None:
        self._keywords.setdefault(group, set())
        self._keywords[group].update(self._normalize(word) for word in keywords)

    def clone(self) -> "KeywordLexicon":
        cloned = KeywordLexicon()
        for group, keywords in self._keywords.items():
            cloned._keywords[group] = set(keywords)
        return cloned

    def groups(self) -> List[str]:
        return list(self._keywords)

    def match_score(self, text: str) -> int:
        text_norm = text.lower()
        score = 0
        for group_keywords in self._keywords.values():
            for keyword in group_keywords:
                if keyword in text_norm:
                    score += 1
        return score

    def any_keyword_present(
        self, text: str, groups: Iterable[str] | None = None
    ) -> bool:
        text_norm = text.lower()
        if groups is None:
            groups = self._keywords.keys()
        for group in groups:
            for keyword in self._keywords.get(group, set()):
                if keyword in text_norm:
                    return True
        return False


def load_keywords(path: Path | None = None) -> KeywordLexicon:
    if path is None:
        path = Path("configs/keywords.yml")
    if not path.exists():
        LOGGER.warning("Keyword configuration file %s missing, using defaults", path)
        return KeywordLexicon()
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    return KeywordLexicon({key: set(values) for key, values in data.items()})
