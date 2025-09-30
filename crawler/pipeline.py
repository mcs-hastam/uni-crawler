from __future__ import annotations

import logging
from copy import deepcopy
from datetime import datetime
from typing import Dict, Optional

from crawler.engine import CrawlerEngine
from extractor.consolidate import ProgramConsolidator
from extractor.rules import (
    ProgramCandidate,
    extract_all_fields,
    extract_program_candidates,
)
from storage.repository import StorageRepository
from utils.config import deep_update, load_university_override
from utils.models import CrawlResult

LOGGER = logging.getLogger(__name__)


class CrawlPipeline:
    def __init__(
        self,
        base_config: Dict,
        keyword_lexicon,
        repository: StorageRepository,
    ) -> None:
        self.base_config = base_config
        self.keyword_lexicon = keyword_lexicon
        self.repository = repository

    def _merge_config(self, overrides: Dict | None) -> Dict:
        config = deepcopy(self.base_config)
        if overrides:
            config = deep_update(config, overrides)
        return config

    def run_for_university(
        self,
        base_url: str,
        inline_overrides: Optional[Dict] = None,
    ) -> CrawlResult:
        override_from_disk = load_university_override(base_url)
        combined_overrides = deep_update(override_from_disk, inline_overrides or {})
        config = self._merge_config(combined_overrides)
        lexicon = self.keyword_lexicon.clone()
        for group, keywords in (combined_overrides.get("extra_keywords") or {}).items():
            lexicon.add(group, keywords)
        run_id = datetime.utcnow().strftime("%Y%m%d%H%M%S")
        university_name = combined_overrides.get("university_name") or base_url
        university_type = combined_overrides.get("university_type")

        engine = CrawlerEngine(config=config, keyword_lexicon=lexicon)
        LOGGER.info("Starting crawl for %s", base_url)
        fetched_pages = engine.crawl(base_url)
        LOGGER.info("Fetched %d pages from %s", len(fetched_pages), base_url)

        consolidator = ProgramConsolidator(
            university_name=university_name,
            base_url=base_url,
            crawl_run_id=run_id,
            university_type=university_type,
        )

        for fetched in fetched_pages:
            if fetched.html:
                page = fetched.html
                program_candidates = extract_program_candidates(page)
                if not program_candidates and not consolidator.known_program_names():
                    fallback_candidate = ProgramCandidate(
                        program_name=f"General Admissions ({university_name})",
                        degree=None,
                        source_url=page.url,
                        evidence_snippet=page.title or page.url,
                    )
                    program_candidates.append(fallback_candidate)
                for candidate in program_candidates:
                    consolidator.register_program(candidate)
                known_names = [
                    candidate.program_name for candidate in program_candidates
                ]
                field_candidates = extract_all_fields(page, known_programs=known_names)
                for field_candidate in field_candidates:
                    consolidator.add_field_candidate(field_candidate)
            elif fetched.pdf:
                page = fetched.pdf
                known_names = consolidator.known_program_names()
                field_candidates = extract_all_fields(page, known_programs=known_names)
                for field_candidate in field_candidates:
                    consolidator.add_field_candidate(field_candidate)

        programs = consolidator.finalize()
        self.repository.save_programs(programs)
        self.repository.export_programs(programs)
        return CrawlResult(
            run_id=run_id,
            university_name=university_name,
            base_url=base_url,
            programs=programs,
        )
