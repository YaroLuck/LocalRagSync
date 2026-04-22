from __future__ import annotations

import logging
import os
import re
import hashlib
import unicodedata
from pathlib import Path
from typing import Any, Iterable

import yaml
from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "sources.yaml"
LOG_DIR = PROJECT_ROOT / "logs"


class ConfigError(RuntimeError):
    """Raised when required local configuration is missing or invalid."""


def load_environment() -> None:
    load_dotenv(PROJECT_ROOT / ".env")


def require_env(names: Iterable[str]) -> dict[str, str]:
    load_environment()
    missing = [name for name in names if not os.getenv(name)]
    if missing:
        joined = ", ".join(missing)
        raise ConfigError(f"Missing required environment variable(s): {joined}")
    return {name: os.environ[name] for name in names}


def load_sources_config(path: Path = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    if not path.exists():
        raise ConfigError(f"Config file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ConfigError(f"Config file must contain a YAML mapping: {path}")
    return data


def setup_logging(name: str) -> logging.Logger:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")

    stream = logging.StreamHandler()
    stream.setFormatter(formatter)
    logger.addHandler(stream)

    logfile = logging.FileHandler(LOG_DIR / f"{name}.log", encoding="utf-8")
    logfile.setFormatter(formatter)
    logger.addHandler(logfile)
    return logger


def normalize_text(value: Any) -> str:
    text = "" if value is None else str(value)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+$", "", line) for line in text.split("\n")]
    compacted: list[str] = []
    blank_count = 0
    for line in lines:
        if line.strip():
            blank_count = 0
            compacted.append(line.strip())
        else:
            blank_count += 1
            if blank_count <= 1:
                compacted.append("")
    return "\n".join(compacted).strip() + "\n"


def slugify(value: Any, fallback: str = "untitled", max_length: int = 80) -> str:
    text = "" if value is None else str(value)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    text = re.sub(r"-{2,}", "-", text).strip("-")
    if not text:
        text = fallback
    return text[:max_length].strip("-") or fallback


def stable_filename(*parts: Any, extension: str = ".md") -> str:
    slugs = [slugify(part) for part in parts if str(part or "").strip()]
    base = "-".join(slugs) if slugs else "document"
    return f"{base}{extension}"


def markdown_document(metadata: dict[str, Any], body: str) -> str:
    cleaned_metadata = {key: value for key, value in metadata.items() if value is not None}
    front_matter = yaml.safe_dump(
        cleaned_metadata,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
    ).strip()
    return f"---\n{front_matter}\n---\n\n{normalize_text(body)}"


def content_hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def manifest_path(output_dir: Path) -> Path:
    return output_dir / "_manifest.yaml"


def load_manifest(output_dir: Path) -> dict[str, Any]:
    path = manifest_path(output_dir)
    if not path.exists():
        return {"version": 1, "entries": {}}
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        return {"version": 1, "entries": {}}
    entries = data.get("entries")
    if not isinstance(entries, dict):
        data["entries"] = {}
    data.setdefault("version", 1)
    return data


def save_manifest(output_dir: Path, manifest: dict[str, Any], dry_run: bool, logger: logging.Logger) -> None:
    path = manifest_path(output_dir)
    if dry_run:
        logger.info("DRY RUN would write manifest %s", path)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        yaml.safe_dump(manifest, sort_keys=True, allow_unicode=True),
        encoding="utf-8",
    )
    logger.info("Wrote manifest %s", path)


def manifest_entry(
    source: str,
    source_id: str,
    output_dir: Path,
    output_path: Path,
    content: str,
    source_updated_at: Any = None,
) -> dict[str, Any]:
    return {
        "source": source,
        "source_id": source_id,
        "output_path": output_path.relative_to(output_dir).as_posix(),
        "content_hash": content_hash(content),
        "source_updated_at": source_updated_at,
    }


def write_document(path: Path, content: str, dry_run: bool, logger: logging.Logger) -> str:
    if dry_run:
        logger.info("DRY RUN would write %s", path)
        return "written"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    logger.info("Wrote %s", path)
    return "written"


def write_document_if_changed(
    path: Path,
    content: str,
    previous_entry: dict[str, Any] | None,
    dry_run: bool,
    logger: logging.Logger,
) -> str:
    digest = content_hash(content)
    if previous_entry and previous_entry.get("content_hash") == digest and path.exists():
        logger.info("Unchanged %s", path)
        return "unchanged"
    return write_document(path, content, dry_run, logger)


def cleanup_stale_files(
    output_dir: Path,
    previous_entries: dict[str, dict[str, Any]],
    current_entries: dict[str, dict[str, Any]],
    dry_run: bool,
    logger: logging.Logger,
) -> int:
    root = output_dir.resolve()
    stale_paths: set[Path] = set()
    for source_id, previous in previous_entries.items():
        current = current_entries.get(source_id)
        previous_path_value = previous.get("output_path")
        if not previous_path_value:
            continue
        if current is None or current.get("output_path") != previous_path_value:
            stale_paths.add((output_dir / previous_path_value).resolve())

    removed = 0
    for path in sorted(stale_paths):
        try:
            path.relative_to(root)
        except ValueError:
            logger.warning("Skipping cleanup path outside output dir: %s", path)
            continue
        if not path.exists():
            continue
        if dry_run:
            logger.info("DRY RUN would remove stale generated file %s", path)
        else:
            path.unlink()
            logger.info("Removed stale generated file %s", path)
        removed += 1
    return removed
