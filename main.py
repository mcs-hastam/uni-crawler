from __future__ import annotations

import argparse
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Dict, List

from crawler.pipeline import CrawlPipeline
from scheduler.run_loop import Scheduler
from storage.repository import StorageRepository
from utils.config import deep_update, load_config
from utils.keywords import KeywordLexicon, load_keywords


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Crawl German university programs")
    parser.add_argument(
        "--universities",
        type=str,
        help="Comma separated list of university base URLs",
        default="",
    )
    parser.add_argument(
        "--from-file", type=str, help="Path to file with one base URL per line"
    )
    parser.add_argument("--out", type=str, help="Output Excel/CSV file path")
    parser.add_argument("--max-depth", type=int, help="Maximum crawl depth override")
    parser.add_argument(
        "--ignore-robots", action="store_true", help="Ignore robots.txt restrictions"
    )
    parser.add_argument(
        "--headless", type=str, choices=["true", "false"], help="Headless browser mode"
    )
    parser.add_argument(
        "--config", action="append", help="Additional YAML config files"
    )
    parser.add_argument("--db", type=str, help="Override SQLite storage path")
    parser.add_argument(
        "--repeat",
        type=str,
        choices=["once", "weekly", "hourly", "cron"],
        default="once",
    )
    parser.add_argument(
        "--interval-seconds", type=int, help="Custom repeat interval in seconds"
    )
    parser.add_argument("--log-level", type=str, default="INFO")
    parser.add_argument("--weekly", action="store_true", help="Shortcut to run weekly")
    parser.add_argument("--keywords", type=str, help="Path to keywords YAML file")
    return parser.parse_args()


def load_university_list(args: argparse.Namespace) -> List[str]:
    universities: List[str] = []
    if args.universities:
        universities.extend(
            url.strip() for url in args.universities.split(",") if url.strip()
        )
    if args.from_file:
        path = Path(args.from_file)
        if not path.exists():
            raise FileNotFoundError(f"Seed file not found: {path}")
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line and not line.startswith("#"):
                    universities.append(line)
    return universities


def configure_logging(level: str, log_path: Path | None = None) -> None:
    log_level = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(
        level=log_level, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    )
    if log_path:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(log_path, maxBytes=5_000_000, backupCount=5)
        handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        )
        logging.getLogger().addHandler(handler)


def build_inline_config(args: argparse.Namespace) -> Dict:
    inline: Dict[str, Dict] = {}
    if args.max_depth is not None:
        inline = deep_update(inline, {"crawler": {"max_depth": args.max_depth}})
    if args.ignore_robots:
        inline = deep_update(inline, {"crawler": {"respect_robots": False}})
    if args.headless:
        inline = deep_update(
            inline, {"playwright": {"headless": args.headless.lower() == "true"}}
        )
    if args.out:
        out_path = Path(args.out)
        inline = deep_update(
            inline,
            {
                "storage": {
                    "output_dir": str(out_path.parent),
                    "file_stem": out_path.stem,
                }
            },
        )
    if args.db:
        inline = deep_update(inline, {"storage": {"sqlite_path": args.db}})
    return inline


def main() -> None:
    args = parse_args()
    configure_logging(args.log_level, log_path=Path("data/logs/crawler.log"))

    config_paths = [Path(path) for path in args.config or []]
    base_config = load_config(override_paths=config_paths)
    inline_config = build_inline_config(args)
    base_config = deep_update(base_config, inline_config)

    keywords_path = (
        Path(args.keywords)
        if args.keywords
        else Path(base_config.get("keywords_config", "configs/keywords.yml"))
    )
    keyword_lexicon: KeywordLexicon = load_keywords(keywords_path)

    storage_cfg = base_config.get("storage", {})
    repository = StorageRepository(
        sqlite_path=storage_cfg.get("sqlite_path"),
        output_dir=storage_cfg.get("output_dir"),
        file_stem=storage_cfg.get("file_stem", "programs"),
    )

    universities = load_university_list(args)
    if not universities:
        raise ValueError(
            "No universities specified. Provide --universities or --from-file"
        )

    pipeline = CrawlPipeline(base_config, keyword_lexicon, repository)

    def run_all() -> None:
        for university_url in universities:
            try:
                pipeline.run_for_university(university_url)
            except Exception as exc:  # pragma: no cover - ensures resilience
                logging.getLogger(__name__).exception(
                    "Failed to crawl %s: %s", university_url, exc
                )

    scheduler = Scheduler(run_all)
    repeat_mode = "weekly" if args.weekly else args.repeat

    try:
        scheduler.run(repeat=repeat_mode, interval_seconds=args.interval_seconds)
    finally:
        repository.close()


if __name__ == "__main__":
    main()
