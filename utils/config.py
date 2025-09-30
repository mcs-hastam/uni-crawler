from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, Iterable

import yaml

LOGGER = logging.getLogger(__name__)


def deep_update(base: Dict[str, Any], other: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively merge two dictionaries, returning the merged result."""
    for key, value in other.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            base[key] = deep_update(base[key], value)
        else:
            base[key] = value
    return base


def load_yaml_file(path: Path) -> Dict[str, Any]:
    if not path.exists():
        LOGGER.debug("Config file %s not found, skipping", path)
        return {}
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Config file {path} must contain a mapping")
    return data


def load_config(
    default_path: Path | None = None,
    override_paths: Iterable[Path] | None = None,
    inline_overrides: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    config: Dict[str, Any] = {}
    if default_path is None:
        default_path = Path("configs/default.yml")
    config = load_yaml_file(default_path)
    for path in override_paths or []:
        override = load_yaml_file(path)
        config = deep_update(config, override)
    if inline_overrides:
        config = deep_update(config, inline_overrides)
    return config


def load_university_override(
    base_url: str, overrides_dir: Path | None = None
) -> Dict[str, Any]:
    """Load per-university configuration based on hostname matching."""
    from urllib.parse import urlparse

    if overrides_dir is None:
        overrides_dir = Path("configs/university_overrides")
    parsed = urlparse(base_url)
    host = parsed.netloc.replace(":", "_")
    candidate_files = [
        overrides_dir / f"{host}.yml",
        overrides_dir / f"{host}.yaml",
    ]
    for candidate in candidate_files:
        if candidate.exists():
            LOGGER.info("Loading university override config from %s", candidate)
            return load_yaml_file(candidate)
    return {}
