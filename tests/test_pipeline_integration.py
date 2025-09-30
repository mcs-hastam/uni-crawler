from __future__ import annotations

from pathlib import Path

from crawler.pipeline import CrawlPipeline
from storage.repository import StorageRepository
from utils.config import deep_update, load_config
from utils.keywords import load_keywords


def test_pipeline_with_local_server(tmp_path, local_server):
    program_html = Path("tests/fixtures/program_page.html").read_text(encoding="utf-8")
    admission_html = Path("tests/fixtures/admission_page.html").read_text(
        encoding="utf-8"
    )

    local_server.serve(
        "/robots.txt", "User-agent: *\nAllow: /\n", content_type="text/plain"
    )
    local_server.serve("/", program_html, content_type="text/html")
    local_server.serve("/admission.html", admission_html, content_type="text/html")

    base_config = load_config()
    overrides = {
        "crawler": {
            "max_depth": 2,
            "max_pages": 10,
            "delay_seconds": 0,
            "jitter_seconds": 0,
        },
        "storage": {
            "sqlite_path": str(tmp_path / "cache.sqlite3"),
            "output_dir": str(tmp_path / "outputs"),
            "file_stem": "integration",
        },
    }
    config = deep_update(base_config, overrides)
    keyword_lexicon = load_keywords(
        Path(config.get("keywords_config", "configs/keywords.yml"))
    )
    repository = StorageRepository(
        sqlite_path=config["storage"]["sqlite_path"],
        output_dir=config["storage"]["output_dir"],
        file_stem=config["storage"].get("file_stem", "programs"),
    )

    pipeline = CrawlPipeline(config, keyword_lexicon, repository)
    result = pipeline.run_for_university(f"{local_server.url}/")
    repository.close()

    assert result.programs, "Expected at least one program record"
    exported_csv = Path(config["storage"]["output_dir"]) / "integration.csv"
    assert exported_csv.exists(), "CSV export missing"
    program = result.programs[0]
    assert program.fields["ects_credits"].value == "180 ECTS"
    assert "winter" in (program.fields["semester_availability"].value or "")
    assert (
        "testdaf"
        in (program.fields["language_certificates_required"].value or "").lower()
    )
