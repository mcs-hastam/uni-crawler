from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Iterable, List, Optional

import dateparser

from parser.html_parser import HTMLPage
from parser.pdf_parser import PDFDocument
from utils.text import normalize_whitespace

LOGGER = logging.getLogger(__name__)


@dataclass
class ProgramCandidate:
    program_name: str
    degree: Optional[str]
    source_url: str
    evidence_snippet: str
    confidence: float = 0.6


@dataclass
class FieldCandidate:
    field_name: str
    value: str
    source_url: str
    evidence_snippet: str
    confidence: float
    program_name: Optional[str] = None


DEGREE_KEYWORDS = [
    "b.sc.",
    "bachelor",
    "b.a.",
    "m.sc.",
    "master",
    "m.a.",
    "phd",
    "dr.",
]

ECTS_PATTERN = re.compile(r"(\d{2,3})\s*(ECTS|Leistungspunkte)", re.IGNORECASE)
DURATION_PATTERN = re.compile(
    r"(\d+(?:\.\d+)?)\s*(Semester|Semesters|Jahre|Years|Jahr)", re.IGNORECASE
)
LANGUAGE_LEVEL_PATTERN = re.compile(r"\b(A2|B1|B2|C1|C2)\b")
DATE_PATTERN = re.compile(
    r"(\d{1,2}[./]\d{1,2}[./]\d{2,4}|\d{1,2}\.?\s*(January|February|March|April|May|June|July|August|September|October|November|December|Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)\s*\d{2,4})",
    re.IGNORECASE,
)
FEE_PATTERN = re.compile(r"(\d+[.,]?\d*)\s*(€|EUR|Euro)", re.IGNORECASE)
UNIASSIST_PATTERN = re.compile(r"uni-?assist", re.IGNORECASE)
PORTAL_PATTERN = re.compile(r"portal|online-bewerbung|bewerbungsportal", re.IGNORECASE)
POSTAL_PATTERN = re.compile(r"postal|postweg|per post", re.IGNORECASE)
NC_PATTERN = re.compile(
    r"\bNC\b|Zulassungsbeschränkung|restricted admission", re.IGNORECASE
)

LANGUAGE_KEYWORDS = [
    "unterrichtssprache",
    "lehrsprache",
    "language of instruction",
    "sprach",
]
CERTIFICATE_KEYWORDS = [
    "ielts",
    "toefl",
    "testdaf",
    "dsh",
    "sprachzertifikat",
    "sprachkenntnisse",
]
PROGRAM_KEYWORDS = [
    "studiengang",
    "degree program",
    "program",
    "studies",
]


def _snippet(text: str, match: re.Match[str], window: int = 120) -> str:
    start, end = match.span()
    snippet_start = max(start - window, 0)
    snippet_end = min(end + window, len(text))
    return normalize_whitespace(text[snippet_start:snippet_end])


def extract_program_candidates(page: HTMLPage) -> List[ProgramCandidate]:
    candidates: List[ProgramCandidate] = []
    for heading in page.headings:
        heading_norm = heading.lower()
        if any(keyword in heading_norm for keyword in PROGRAM_KEYWORDS) or any(
            degree in heading_norm for degree in DEGREE_KEYWORDS
        ):
            degree = None
            for degree_keyword in DEGREE_KEYWORDS:
                if degree_keyword in heading_norm:
                    degree = degree_keyword.replace(".", "").upper()
                    break
            candidates.append(
                ProgramCandidate(
                    program_name=heading.strip(),
                    degree=degree,
                    source_url=page.url,
                    evidence_snippet=heading.strip(),
                )
            )
    return candidates


def _extract_with_pattern(
    field_name: str,
    text: str,
    url: str,
    pattern: re.Pattern[str],
    confidence: float = 0.7,
) -> List[FieldCandidate]:
    matches = []
    for match in pattern.finditer(text):
        value = match.group(0)
        matches.append(
            FieldCandidate(
                field_name=field_name,
                value=normalize_whitespace(value),
                source_url=url,
                evidence_snippet=_snippet(text, match),
                confidence=confidence,
            )
        )
    return matches


def extract_ects(page_text: str, url: str) -> List[FieldCandidate]:
    return _extract_with_pattern(
        "ects_credits", page_text, url, ECTS_PATTERN, confidence=0.9
    )


def extract_duration(page_text: str, url: str) -> List[FieldCandidate]:
    return _extract_with_pattern(
        "duration", page_text, url, DURATION_PATTERN, confidence=0.6
    )


def extract_languages(page_text: str, url: str) -> List[FieldCandidate]:
    lower = page_text.lower()
    hits: List[str] = []
    if "deutsch" in lower or "german" in lower:
        hits.append("German")
    if "englisch" in lower or "english" in lower:
        hits.append("English")
    if not hits:
        return []
    snippet = page_text[:300]
    return [
        FieldCandidate(
            field_name="teaching_language",
            value=", ".join(sorted(set(hits))),
            source_url=url,
            evidence_snippet=normalize_whitespace(snippet),
            confidence=0.6,
        )
    ]


def extract_language_requirements(page_text: str, url: str) -> List[FieldCandidate]:
    lower = page_text.lower()
    certificates = [kw for kw in CERTIFICATE_KEYWORDS if kw in lower]
    results: List[FieldCandidate] = []
    if certificates:
        snippet = normalize_whitespace(
            _find_keyword_snippet(page_text, certificates[0])
        )
        results.append(
            FieldCandidate(
                field_name="language_certificates_required",
                value=", ".join(sorted(set(certificates))).title(),
                source_url=url,
                evidence_snippet=snippet,
                confidence=0.7,
            )
        )
    levels = set(match.group(0) for match in LANGUAGE_LEVEL_PATTERN.finditer(page_text))
    if levels:
        match = next(LANGUAGE_LEVEL_PATTERN.finditer(page_text))
        results.append(
            FieldCandidate(
                field_name="language_level_required",
                value=", ".join(sorted(levels)),
                source_url=url,
                evidence_snippet=_snippet(page_text, match),
                confidence=0.7,
            )
        )
    return results


def _find_keyword_snippet(text: str, keyword: str) -> str:
    index = text.lower().find(keyword.lower())
    if index == -1:
        return text[:200]
    start = max(index - 120, 0)
    end = min(index + len(keyword) + 120, len(text))
    return text[start:end]


def extract_semester_availability(page_text: str, url: str) -> List[FieldCandidate]:
    lower = page_text.lower()
    semesters = set()
    if (
        "wintersemester" in lower
        or "winter intake" in lower
        or "winter semester" in lower
    ):
        semesters.add("winter")
    if (
        "sommersemester" in lower
        or "summer intake" in lower
        or "summer semester" in lower
    ):
        semesters.add("summer")
    if not semesters:
        return []
    if semesters == {"winter", "summer"}:
        value = "winter, summer"
    else:
        value = next(iter(semesters))
    snippet = normalize_whitespace(
        _find_keyword_snippet(page_text, next(iter(semesters)))
    )
    return [
        FieldCandidate(
            field_name="semester_availability",
            value=value,
            source_url=url,
            evidence_snippet=snippet,
            confidence=0.6,
        )
    ]


def _parse_date(value: str) -> Optional[str]:
    parsed = dateparser.parse(value, languages=["de", "en"])
    if not parsed:
        return None
    return parsed.date().isoformat()


def extract_deadlines(page_text: str, url: str) -> List[FieldCandidate]:
    matches: List[FieldCandidate] = []
    for match in DATE_PATTERN.finditer(page_text):
        date_str = _parse_date(match.group(0))
        if not date_str:
            continue
        snippet = _snippet(page_text, match)
        context_before = page_text[max(match.start() - 80, 0) : match.start()].lower()
        context_after = page_text[
            match.end() : min(match.end() + 80, len(page_text))
        ].lower()
        snippet_lower = snippet.lower()
        field_name = None
        short_before = context_before[-40:]
        short_after = context_after[:40]
        if "winter" in short_before:
            field_name = "application_deadlines_winter"
        elif "sommer" in short_before:
            field_name = "application_deadlines_summer"
        elif "winter" in short_after:
            field_name = "application_deadlines_winter"
        elif "sommer" in short_after:
            field_name = "application_deadlines_summer"
        elif "winter" in snippet_lower:
            field_name = "application_deadlines_winter"
        elif "sommer" in snippet_lower:
            field_name = "application_deadlines_summer"
        else:
            field_name = "application_deadlines_winter"
        matches.append(
            FieldCandidate(
                field_name=field_name,
                value=date_str,
                source_url=url,
                evidence_snippet=snippet,
                confidence=0.6,
            )
        )
    return matches


def extract_application_procedure(page_text: str, url: str) -> List[FieldCandidate]:
    procedures: List[str] = []
    snippet_source = None
    if UNIASSIST_PATTERN.search(page_text):
        procedures.append("Uni-Assist")
        snippet_source = UNIASSIST_PATTERN.search(page_text)
    if PORTAL_PATTERN.search(page_text):
        procedures.append("University portal")
        snippet_source = snippet_source or PORTAL_PATTERN.search(page_text)
    if POSTAL_PATTERN.search(page_text):
        procedures.append("Postal submission")
        snippet_source = snippet_source or POSTAL_PATTERN.search(page_text)
    if not procedures:
        return []
    snippet = (
        _snippet(page_text, snippet_source)
        if snippet_source
        else normalize_whitespace(page_text[:200])
    )
    return [
        FieldCandidate(
            field_name="application_procedure",
            value=", ".join(dict.fromkeys(procedures)),
            source_url=url,
            evidence_snippet=snippet,
            confidence=0.7,
        )
    ]


def extract_admission_restrictions(page_text: str, url: str) -> List[FieldCandidate]:
    match = NC_PATTERN.search(page_text)
    if not match:
        return []
    return [
        FieldCandidate(
            field_name="admission_restrictions",
            value="NC",  # default value for NC detection
            source_url=url,
            evidence_snippet=_snippet(page_text, match),
            confidence=0.7,
        )
    ]


def extract_tuition_fees(page_text: str, url: str) -> List[FieldCandidate]:
    matches = []
    for match in FEE_PATTERN.finditer(page_text):
        snippet = _snippet(page_text, match)
        matches.append(
            FieldCandidate(
                field_name="tuition_fees",
                value=match.group(0),
                source_url=url,
                evidence_snippet=snippet,
                confidence=0.6,
            )
        )
    return matches


def extract_modules(page_text: str, url: str) -> List[FieldCandidate]:
    keywords = [
        "modulhandbuch",
        "curriculum",
        "module",
        "prufungsordnung",
        "module handbook",
    ]
    lower = page_text.lower()
    for keyword in keywords:
        if keyword in lower:
            snippet = normalize_whitespace(_find_keyword_snippet(page_text, keyword))
            return [
                FieldCandidate(
                    field_name="program_modules_or_credit_structure",
                    value=snippet,
                    source_url=url,
                    evidence_snippet=snippet,
                    confidence=0.5,
                )
            ]
    return []


def extract_intake_notes(page_text: str, url: str) -> List[FieldCandidate]:
    phrases = [
        "nur winter",
        "nur sommer",
        "only winter",
        "only summer",
        "limited seats",
        "beschränkt",
    ]
    lower = page_text.lower()
    for phrase in phrases:
        if phrase in lower:
            snippet = normalize_whitespace(_find_keyword_snippet(page_text, phrase))
            return [
                FieldCandidate(
                    field_name="intake_notes",
                    value=snippet,
                    source_url=url,
                    evidence_snippet=snippet,
                    confidence=0.5,
                )
            ]
    return []


def extract_faq(page_text: str, url: str) -> List[FieldCandidate]:
    keywords = ["faq", "hinweis", "note", "wichtige information"]
    lower = page_text.lower()
    for keyword in keywords:
        if keyword in lower:
            snippet = normalize_whitespace(_find_keyword_snippet(page_text, keyword))
            return [
                FieldCandidate(
                    field_name="faq_or_notes",
                    value=snippet,
                    source_url=url,
                    evidence_snippet=snippet,
                    confidence=0.4,
                )
            ]
    return []


def extract_all_fields(
    page: HTMLPage | PDFDocument,
    known_programs: Iterable[str] | None = None,
) -> List[FieldCandidate]:
    text = page.text
    url = page.url
    candidates: List[FieldCandidate] = []
    candidates.extend(extract_ects(text, url))
    candidates.extend(extract_duration(text, url))
    candidates.extend(extract_languages(text, url))
    candidates.extend(extract_language_requirements(text, url))
    candidates.extend(extract_semester_availability(text, url))
    candidates.extend(extract_deadlines(text, url))
    candidates.extend(extract_application_procedure(text, url))
    candidates.extend(extract_admission_restrictions(text, url))
    candidates.extend(extract_tuition_fees(text, url))
    candidates.extend(extract_modules(text, url))
    candidates.extend(extract_intake_notes(text, url))
    candidates.extend(extract_faq(text, url))

    if known_programs:
        for candidate in candidates:
            candidate.program_name = next(iter(known_programs), None)
    return candidates


def default_field_names() -> List[str]:
    return [
        "university_name",
        "university_type",
        "program_name",
        "degree",
        "ects_credits",
        "duration",
        "semester_availability",
        "teaching_language",
        "language_certificates_required",
        "language_level_required",
        "application_deadlines_winter",
        "application_deadlines_summer",
        "application_procedure",
        "admission_restrictions",
        "tuition_fees",
        "program_modules_or_credit_structure",
        "intake_notes",
        "faq_or_notes",
        "last_seen_at",
        "crawl_run_id",
    ]
