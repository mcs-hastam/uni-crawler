from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Iterable

import pandas as pd

from utils.models import ProgramRecord
from utils.text import slugify

LOGGER = logging.getLogger(__name__)


class StorageRepository:
    def __init__(
        self,
        sqlite_path: str | Path | None = None,
        output_dir: str | Path | None = None,
        file_stem: str = "programs",
    ) -> None:
        self.sqlite_path = Path(sqlite_path or "data/cache/crawler.sqlite3")
        self.output_dir = Path(output_dir or "data/outputs")
        self.file_stem = file_stem
        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.sqlite_path)
        self.connection.execute("PRAGMA foreign_keys = ON")
        self._init_db()

    def _init_db(self) -> None:
        cursor = self.connection.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS universities (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                type TEXT,
                base_url TEXT NOT NULL
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS programs (
                id TEXT PRIMARY KEY,
                university_id TEXT NOT NULL,
                name TEXT NOT NULL,
                degree TEXT,
                data_json TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                crawl_run_id TEXT NOT NULL,
                changed_fields TEXT,
                FOREIGN KEY(university_id) REFERENCES universities(id)
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS provenance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                program_id TEXT NOT NULL,
                field_name TEXT NOT NULL,
                value TEXT,
                source_url TEXT,
                evidence_snippet TEXT,
                extracted_at TEXT NOT NULL,
                FOREIGN KEY(program_id) REFERENCES programs(id)
            )
            """
        )
        self.connection.commit()

    def save_programs(self, programs: Iterable[ProgramRecord]) -> None:
        cursor = self.connection.cursor()
        for program in programs:
            existing_row = cursor.execute(
                "SELECT data_json FROM programs WHERE id = ?", (program.program_id,)
            ).fetchone()
            if existing_row:
                try:
                    existing_data = json.loads(existing_row[0])
                except json.JSONDecodeError:
                    existing_data = {}
                old_fields = existing_data.get("fields", {})
                changed = set(program.changed_fields)
                for field_name, field in program.fields.items():
                    old_value = None
                    if isinstance(old_fields, dict):
                        old_value = (old_fields.get(field_name) or {}).get("value")
                    if old_value != field.value:
                        changed.add(field_name)
                program.changed_fields = sorted(changed)
            university_id = slugify(program.university_name, extra=[program.base_url])
            cursor.execute(
                """
                INSERT OR REPLACE INTO universities (id, name, type, base_url)
                VALUES (?, ?, ?, ?)
                """,
                (
                    university_id,
                    program.university_name,
                    program.university_type,
                    program.base_url,
                ),
            )
            cursor.execute(
                """
                INSERT OR REPLACE INTO programs (
                    id,
                    university_id,
                    name,
                    degree,
                    data_json,
                    last_seen_at,
                    crawl_run_id,
                    changed_fields
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    program.program_id,
                    university_id,
                    program.program_name,
                    program.degree,
                    program.to_json(),
                    program.last_seen_at.isoformat(),
                    program.crawl_run_id,
                    ",".join(sorted(program.changed_fields)),
                ),
            )
            cursor.execute(
                "DELETE FROM provenance WHERE program_id = ?", (program.program_id,)
            )
            for field_name, field in program.fields.items():
                cursor.execute(
                    """
                    INSERT INTO provenance (
                        program_id,
                        field_name,
                        value,
                        source_url,
                        evidence_snippet,
                        extracted_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        program.program_id,
                        field_name,
                        field.value,
                        field.source_url,
                        field.evidence_snippet,
                        field.extracted_at.isoformat(),
                    ),
                )
        self.connection.commit()

    def export_programs(self, programs: Iterable[ProgramRecord]) -> None:
        rows = [program.to_flat_dict() for program in programs]
        if not rows:
            LOGGER.info("No programs to export")
            return
        frame = pd.DataFrame(rows)
        csv_path = self.output_dir / f"{self.file_stem}.csv"
        excel_path = self.output_dir / f"{self.file_stem}.xlsx"
        frame.to_csv(csv_path, index=False)
        frame.to_excel(excel_path, index=False, engine="xlsxwriter")
        LOGGER.info(
            "Exported %d program rows to %s and %s", len(rows), csv_path, excel_path
        )

    def close(self) -> None:  # pragma: no cover - used at shutdown
        self.connection.close()
