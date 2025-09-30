from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


def hash_value(value: Optional[str]) -> str:
    digest = hashlib.sha256()
    digest.update((value or "").encode("utf-8"))
    return digest.hexdigest()


class FieldExtraction(BaseModel):
    field_name: str
    value: Optional[str] = None
    source_url: Optional[str] = None
    evidence_snippet: Optional[str] = None
    confidence: float = 0.0
    search_exhausted: bool = False
    extracted_at: datetime = Field(default_factory=datetime.utcnow)

    def hash(self) -> str:
        return hash_value(self.value)


class ProgramRecord(BaseModel):
    program_id: str
    university_name: str
    university_type: Optional[str] = None
    base_url: str
    program_name: str
    degree: Optional[str] = None
    crawl_run_id: str
    last_seen_at: datetime = Field(default_factory=datetime.utcnow)
    fields: Dict[str, FieldExtraction] = Field(default_factory=dict)
    changed_fields: List[str] = Field(default_factory=list)

    def to_flat_dict(self) -> Dict[str, Optional[str]]:
        data: Dict[str, Optional[str]] = {
            "program_id": self.program_id,
            "university_name": self.university_name,
            "university_type": self.university_type,
            "program_name": self.program_name,
            "degree": self.degree,
            "crawl_run_id": self.crawl_run_id,
            "last_seen_at": self.last_seen_at.isoformat(),
        }
        for field_name, field_value in self.fields.items():
            data[field_name] = field_value.value
            data[f"{field_name}_source_url"] = field_value.source_url
            data[f"{field_name}_evidence"] = field_value.evidence_snippet
        if self.changed_fields:
            data["changed_fields"] = ", ".join(sorted(self.changed_fields))
        return data

    def to_json(self) -> str:
        payload = self.dict()
        payload["fields"] = {name: field.dict() for name, field in self.fields.items()}
        return json.dumps(payload, default=str)

    def register_field(self, field: FieldExtraction) -> None:
        existing = self.fields.get(field.field_name)
        if existing is None or field.confidence >= existing.confidence:
            if existing and existing.hash() != field.hash():
                self.changed_fields.append(field.field_name)
            self.fields[field.field_name] = field


class CrawlResult(BaseModel):
    run_id: str
    university_name: str
    base_url: str
    programs: List[ProgramRecord]


class PageSnapshot(BaseModel):
    url: str
    title: Optional[str]
    text: str
    language: Optional[str]
    links: List[str]
    extracted_at: datetime = Field(default_factory=datetime.utcnow)
