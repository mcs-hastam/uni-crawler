from __future__ import annotations

import logging
import time
from typing import Callable, Optional

LOGGER = logging.getLogger(__name__)


class Scheduler:
    """Simple scheduler that repeatedly runs the provided crawl callable."""

    def __init__(self, runner: Callable[[], None]) -> None:
        self.runner = runner

    def run(self, repeat: str = "once", interval_seconds: Optional[int] = None) -> None:
        if repeat == "once" or repeat is None:
            self.runner()
            return
        if repeat == "cron":  # treat as daily
            interval_seconds = interval_seconds or 24 * 3600
        elif repeat == "weekly":
            interval_seconds = interval_seconds or 7 * 24 * 3600
        elif repeat == "hourly":
            interval_seconds = interval_seconds or 3600
        else:
            raise ValueError(f"Unsupported repeat mode: {repeat}")

        while True:
            start = time.time()
            LOGGER.info("Scheduled run started with mode %s", repeat)
            self.runner()
            elapsed = time.time() - start
            sleep_for = max((interval_seconds or 0) - elapsed, 0)
            if sleep_for > 0:
                LOGGER.info("Sleeping for %.1f seconds before next run", sleep_for)
                time.sleep(sleep_for)
