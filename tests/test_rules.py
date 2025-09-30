from __future__ import annotations

from extractor import rules
from parser.html_parser import HTMLPage


def test_extract_ects_and_duration():
    text = "Der Studiengang umfasst 180 ECTS und dauert 6 Semester."
    ects = rules.extract_ects(text, "http://example.com")
    duration = rules.extract_duration(text, "http://example.com")
    assert ects and ects[0].value == "180 ECTS"
    assert duration and "6 Semester" in duration[0].value


def test_extract_languages_and_requirements():
    text = (
        "Unterrichtssprache ist Deutsch und Englisch. "
        "Sprachnachweise: TestDaF auf Niveau C1."
    )
    languages = rules.extract_languages(text, "http://example.com")
    requirements = rules.extract_language_requirements(text, "http://example.com")
    assert (
        languages and "German" in languages[0].value and "English" in languages[0].value
    )
    cert_fields = {field.field_name: field.value for field in requirements}
    assert "language_certificates_required" in cert_fields
    assert "language_level_required" in cert_fields


def test_extract_deadlines_and_semesters():
    text = "Bewerbungsfrist Wintersemester: 15.07.2024 und Sommersemester: 15.01.2024."
    deadlines = rules.extract_deadlines(text, "http://example.com")
    fields = {field.field_name: field.value for field in deadlines}
    assert fields["application_deadlines_winter"] == "2024-07-15"
    assert fields["application_deadlines_summer"] == "2024-01-15"
    semesters = rules.extract_semester_availability(text, "http://example.com")
    assert semesters and "winter" in semesters[0].value


def test_extract_procedure_and_nc_and_fees():
    text = (
        "Bewerbung über das Online-Bewerbungsportal, nicht über Uni-Assist. "
        "Keine NC. Semesterbeitrag 120 Euro."
    )
    procedure = rules.extract_application_procedure(text, "http://example.com")
    restrictions = rules.extract_admission_restrictions(text, "http://example.com")
    fees = rules.extract_tuition_fees(text, "http://example.com")
    assert (
        procedure
        and "Uni-Assist" in procedure[0].value
        and "University portal" in procedure[0].value
    )
    assert restrictions and restrictions[0].value == "NC"
    assert fees and any("120" in fee.value for fee in fees)


def test_extract_program_candidates_from_headings():
    page = HTMLPage(
        url="http://example.com",
        html="<h1>Studiengang Informatik B.Sc.</h1>",
        title="Studiengang Informatik B.Sc.",
        text="Studiengang Informatik B.Sc.",
        headings=["Studiengang Informatik B.Sc."],
        tables=[],
        links=[],
        language="de",
    )
    programs = rules.extract_program_candidates(page)
    assert programs and programs[0].program_name.startswith("Studiengang Informatik")
