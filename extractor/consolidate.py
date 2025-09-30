from __future__ import annotations

import logging
from typing import Dict, Iterable, List, Optional

from extractor.rules import FieldCandidate, ProgramCandidate, default_field_names
from utils.models import FieldExtraction, ProgramRecord
from utils.text import normalize_whitespace, slugify

LOGGER = logging.getLogger(__name__)


def _canonical_program_key(program_name: str, degree: Optional[str]) -> str:
    return slugify(program_name, extra=[degree or ""])


class ProgramConsolidator:
    """Merge field candidates into structured program records."""

    def __init__(
        self,
        university_name: str,
        base_url: str,
        crawl_run_id: str,
        university_type: Optional[str] = None,
    ) -> None:
        self.university_name = university_name
        self.base_url = base_url
        self.crawl_run_id = crawl_run_id
        self.university_type = university_type
        self._programs: Dict[str, ProgramRecord] = {}
        self._program_aliases: Dict[str, str] = {}
        self._general_fields: Dict[str, FieldCandidate] = {}

    def register_program(self, candidate: ProgramCandidate) -> ProgramRecord:
        key = _canonical_program_key(candidate.program_name, candidate.degree)
        if key not in self._programs:
            LOGGER.debug(
                "Registering program %s (degree=%s)",
                candidate.program_name,
                candidate.degree,
            )
            record = ProgramRecord(
                program_id=key,
                university_name=self.university_name,
                university_type=self.university_type,
                base_url=self.base_url,
                program_name=candidate.program_name,
                degree=candidate.degree,
                crawl_run_id=self.crawl_run_id,
                fields={},
            )
            self._programs[key] = record
        else:
            record = self._programs[key]
        self._program_aliases[candidate.program_name.lower()] = key
        return record

    def register_general_field(self, candidate: FieldCandidate) -> None:
        existing = self._general_fields.get(candidate.field_name)
        if existing is None or candidate.confidence >= existing.confidence:
            self._general_fields[candidate.field_name] = candidate

    def add_field_candidate(self, candidate: FieldCandidate) -> None:
        target_programs: Iterable[ProgramRecord]
        if candidate.program_name:
            key = self._program_aliases.get(candidate.program_name.lower())
            if key and key in self._programs:
                target_programs = [self._programs[key]]
            else:
                target_programs = self._programs.values()
        else:
            target_programs = []

        if target_programs:
            for program in target_programs:
                program.register_field(
                    FieldExtraction(
                        field_name=candidate.field_name,
                        value=normalize_whitespace(candidate.value),
                        source_url=candidate.source_url,
                        evidence_snippet=normalize_whitespace(
                            candidate.evidence_snippet
                        ),
                        confidence=candidate.confidence,
                    )
                )
        else:
            self.register_general_field(candidate)

    def finalize(self) -> List[ProgramRecord]:
        for record in self._programs.values():
            for field_name, candidate in self._general_fields.items():
                if field_name not in record.fields:
                    record.register_field(
                        FieldExtraction(
                            field_name=field_name,
                            value=normalize_whitespace(candidate.value),
                            source_url=candidate.source_url,
                            evidence_snippet=normalize_whitespace(
                                candidate.evidence_snippet
                            ),
                            confidence=candidate.confidence,
                        )
                    )
            # ensure required metadata fields exist
            for field_name in default_field_names():
                if field_name in {"program_name", "degree"}:
                    value = getattr(
                        record,
                        field_name if field_name != "program_name" else "program_name",
                    )
                elif field_name == "university_name":
                    value = self.university_name
                elif field_name == "university_type":
                    value = self.university_type
                elif field_name == "last_seen_at":
                    value = record.last_seen_at.isoformat()
                elif field_name == "crawl_run_id":
                    value = record.crawl_run_id
                else:
                    value = None
                if field_name not in record.fields:
                    record.fields[field_name] = FieldExtraction(
                        field_name=field_name,
                        value=value,
                        source_url=self.base_url,
                        evidence_snippet="Generated by crawler",
                        confidence=0.3 if value else 0.0,
                        search_exhausted=value is None,
                    )
                else:
                    existing = record.fields[field_name]
                    if existing.value is None:
                        existing.search_exhausted = True
        return list(self._programs.values())

    def programs(self) -> List[ProgramRecord]:  # pragma: no cover - convenience wrapper
        return list(self._programs.values())

    def known_program_names(self) -> List[str]:
        return [program.program_name for program in self._programs.values()]
