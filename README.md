# Uni Crawler

A production-ready Python framework for continuously crawling German university websites, extracting admissions and study program facts, and exporting structured datasets (CSV/Excel) with full provenance.

## Features

- Prioritized BFS crawler with robots.txt respect, rate limiting, and sitemap discovery
- HTML parsing (Requests + BeautifulSoup) and PDF parsing via PyMuPDF
- Optional Playwright rendering for JavaScript-heavy pages
- Multilingual (DE/EN) rule-based extraction covering admissions, language requirements, deadlines, tuition, modules, and more
- Provenance tracking for every field (value + source URL + evidence snippet)
- SQLite persistence with change detection and provenance table
- Config-driven keyword lexicon and per-university overrides
- Automated exports to `data/outputs/programs.csv` and `programs.xlsx`
- Scheduler for periodic runs (hourly/weekly/cron-like)
- Docker/Docker Compose support
- Pytest unit and integration tests with a local HTTP fixture

## Quick Start

### 1. Clone & Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

(Optional) Install Playwright browsers if you plan to crawl JS-heavy pages:

```bash
playwright install chromium
```

### 2. Run a Crawl

Provide base URLs either directly or via a seed file:

```bash
python main.py --universities https://www.tum.de,https://www.uni-heidelberg.de
```

or

```bash
python main.py --from-file configs/seed_unis.txt
```

CLI overrides:

- `--max-depth 6` – increase crawl depth
- `--ignore-robots` – ignore robots.txt (use with caution)
- `--headless false` – launch Playwright in headed mode
- `--out outputs/custom.xlsx` – export to a specific file stem (`custom.csv` + `custom.xlsx`)
- `--db data/cache/custom.sqlite3` – custom SQLite cache path
- `--repeat weekly` or `--weekly` – schedule weekly reruns
- `--keywords configs/custom_keywords.yml` – load an alternative keyword lexicon

### 3. Outputs

Results are exported to `data/outputs/`:

- `programs.csv`
- `programs.xlsx`

Each column includes a `*_source_url` and `*_evidence` companion column. The SQLite cache lives in `data/cache/crawler.sqlite3` and holds normalized `universities`, `programs`, and `provenance` tables with change tracking.

## Data Dictionary

Per-program fields:

| Column | Description |
| --- | --- |
| `university_name` | Official university name |
| `university_type` | Public, private, applied sciences, etc. |
| `program_name` | Name of the study program |
| `degree` | Degree type (BSc, MSc, etc.) |
| `ects_credits` | Total ECTS/Leistungspunkte |
| `duration` | Nominal duration (semesters/years) |
| `semester_availability` | Winter/Summer/both |
| `teaching_language` | Language(s) of instruction |
| `language_certificates_required` | Accepted exams (TestDaF, DSH, IELTS, etc.) |
| `language_level_required` | Required CEFR level (B2, C1, …) |
| `application_deadlines_winter` | ISO date for winter applications |
| `application_deadlines_summer` | ISO date for summer applications |
| `application_procedure` | Portal/Uni-Assist/postal |
| `admission_restrictions` | NC / Zulassungsbeschränkung |
| `tuition_fees` | Tuition or semester contribution statements |
| `program_modules_or_credit_structure` | Module handbook or credit structure details |
| `intake_notes` | Notes like “nur Winter” or limited seats |
| `faq_or_notes` | Additional qualitative notes |
| `last_seen_at` | Timestamp of last crawl |
| `crawl_run_id` | Unique run identifier |
| `changed_fields` | Comma-separated list of fields that changed since the previous crawl |
| plus `*_source_url` and `*_evidence` columns for each field |

If a field could not be extracted, the value is `null`, confidence is `0`, and `search_exhausted=True` (exposed in the provenance table).

## Configuration

- `configs/default.yml` – global crawler, storage, and scheduler defaults
- `configs/keywords.yml` – keyword lexicon for URL scoring and extraction hints
- `configs/university_overrides/*.yml` – per-university tweaks (name, type, allowed subdomains, additional keywords)
- `configs/seed_unis.txt` – example seed list

To add custom keywords without code changes, extend `configs/keywords.yml` or add `extra_keywords` in a university override file:

```yaml
extra_keywords:
  programs:
    - Wirtschaftsinformatik
  admissions:
    - Eignungsfeststellungsverfahren
```

### Adding a New Field

1. Add extraction rules in `extractor/rules.py` (regex/heuristics).
2. Include the field name in `extractor/rules.default_field_names()` and update data consolidation if needed.
3. Add column handling in `utils/models.ProgramRecord.to_flat_dict()` if the field should appear in exports.
4. Optionally extend keyword lexicon for discovery.
5. Add tests under `tests/` covering the new extraction logic.

## Scheduler

Use the built-in scheduler for repeated runs:

```bash
python main.py --from-file configs/seed_unis.txt --repeat weekly
```

Modes: `once` (default), `hourly`, `weekly`, `cron` (daily). Combine with `--interval-seconds` for custom cadence.

## Development Workflow

Common tasks are defined in the `Makefile`:

```bash
make install   # pip install -r requirements.txt
make lint      # run ruff linting
make format    # run black formatting
make test      # run pytest
make run       # example crawl using seeds
```

### Testing

Tests use Pytest with unit coverage for regex extractors and an integration crawl against a local HTTP server. Run:

```bash
pytest
```

### Logging

Logs are written to stdout and `data/logs/crawler.log` with rotation. Each crawl run logs visited URLs, rule hits, and extraction summaries.

## Docker Usage

Build and run via Docker Compose:

```bash
docker compose build
docker compose run crawler --universities https://www.tum.de
```

The container stores outputs under `/app/data`. Mount volumes as needed.

## Legal & Ethical Notes

- Always review university terms of use before crawling.
- Keep the default polite settings (robots.txt respect, delays, limited concurrency).
- Disable politeness options only when you have explicit permission.
- Store provenance (source URL + evidence) to ensure transparency and auditability.

## Extensibility

The codebase is modular (`crawler/`, `parser/`, `extractor/`, `storage/`, `scheduler/`, `utils/`). Adding a new university is as simple as providing base URLs, and overrides allow fine-grained tuning without touching code. The rule-first extractor makes it easy to add new fields or adjust heuristics for German- or English-language sources.

Happy crawling! 🚀
