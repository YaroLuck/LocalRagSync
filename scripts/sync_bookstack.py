from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import requests

if __package__ in {None, ""}:
    sys.path.append(str(Path(__file__).resolve().parents[1]))

from scripts.common import (  # noqa: E402
    ConfigError,
    cleanup_stale_files,
    load_sources_config,
    load_manifest,
    manifest_entry,
    markdown_document,
    require_env,
    save_manifest,
    setup_logging,
    stable_filename,
    write_document_if_changed,
)


def bookstack_headers(token_id: str, token_secret: str) -> dict[str, str]:
    return {
        "Authorization": f"Token {token_id}:{token_secret}",
        "Accept": "application/json",
    }


def list_pages(base_url: str, headers: dict[str, str], session: requests.Session) -> list[dict[str, Any]]:
    pages: list[dict[str, Any]] = []
    offset = 0
    count = 100
    while True:
        response = session.get(
            f"{base_url.rstrip('/')}/api/pages",
            headers=headers,
            params={"count": count, "offset": offset},
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
        batch = payload.get("data", [])
        pages.extend(batch)
        total = int(payload.get("total", len(pages)))
        if len(pages) >= total or not batch:
            return pages
        offset += count


def get_page(base_url: str, page_id: Any, headers: dict[str, str], session: requests.Session) -> dict[str, Any]:
    response = session.get(
        f"{base_url.rstrip('/')}/api/pages/{page_id}",
        headers=headers,
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


def export_page_markdown(
    base_url: str,
    page_id: Any,
    headers: dict[str, str],
    session: requests.Session,
) -> str | None:
    response = session.get(
        f"{base_url.rstrip('/')}/api/pages/{page_id}/export/markdown",
        headers={**headers, "Accept": "text/markdown"},
        timeout=30,
    )
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.text


def page_to_markdown(page: dict[str, Any], body: str, base_url: str) -> str:
    book = page.get("book") or {}
    chapter = page.get("chapter") or {}
    metadata = {
        "source": "bookstack",
        "page_id": page.get("id"),
        "title": page.get("name"),
        "book": book.get("name"),
        "chapter": chapter.get("name"),
        "url": page.get("url") or f"{base_url.rstrip('/')}/books/{book.get('slug', '')}/page/{page.get('slug', '')}",
        "updated_at": page.get("updated_at"),
        "tags": [tag.get("name") for tag in page.get("tags", []) if isinstance(tag, dict) and tag.get("name")],
    }
    return markdown_document(metadata, body)


def output_filename(page: dict[str, Any], flatten: bool = True) -> Path:
    book = (page.get("book") or {}).get("name")
    title = page.get("name") or page.get("slug") or page.get("id")
    filename = stable_filename(page.get("id"), title)
    if flatten:
        return Path(filename)
    return Path(stable_filename(book, extension="").strip("-") or "bookstack") / filename


def source_id_for_page(page_id: Any) -> str:
    return f"bookstack:page:{page_id}"


def sync_bookstack(dry_run: bool = False, cleanup: bool = False) -> int:
    logger = setup_logging("sync_bookstack")
    config = load_sources_config().get("bookstack", {})
    if not config.get("enabled", True):
        logger.info("BookStack sync disabled in config")
        return 0
    env = require_env(["BOOKSTACK_URL", "BOOKSTACK_TOKEN_ID", "BOOKSTACK_TOKEN_SECRET"])

    output_dir = Path(config.get("output_dir", "data/bookstack"))
    if not output_dir.is_absolute():
        output_dir = Path(__file__).resolve().parents[1] / output_dir
    flatten = bool(config.get("flatten_filenames", True))

    session = requests.Session()
    headers = bookstack_headers(env["BOOKSTACK_TOKEN_ID"], env["BOOKSTACK_TOKEN_SECRET"])
    pages = list_pages(env["BOOKSTACK_URL"], headers, session)
    logger.info("Fetched %d BookStack page references", len(pages))

    previous_manifest = load_manifest(output_dir)
    previous_entries = previous_manifest.get("entries", {})
    current_entries: dict[str, dict[str, Any]] = {}
    written = 0
    unchanged = 0
    for page_ref in pages:
        page_id = page_ref["id"]
        source_id = source_id_for_page(page_id)
        previous_entry = previous_entries.get(source_id)
        previous_output_path = previous_entry.get("output_path") if previous_entry else None
        previous_updated_at = previous_entry.get("source_updated_at") if previous_entry else None
        current_updated_at = page_ref.get("updated_at")
        if (
            previous_entry
            and previous_output_path
            and current_updated_at
            and previous_updated_at == current_updated_at
            and (output_dir / previous_output_path).exists()
        ):
            logger.info("Unchanged by source metadata %s", source_id)
            current_entries[source_id] = previous_entry
            unchanged += 1
            continue

        page = get_page(env["BOOKSTACK_URL"], page_ref["id"], headers, session)
        body = export_page_markdown(env["BOOKSTACK_URL"], page["id"], headers, session)
        if body is None:
            body = page.get("markdown") or page.get("html") or page.get("text") or ""
        content = page_to_markdown(page, body, env["BOOKSTACK_URL"])
        output_path = output_dir / output_filename(page, flatten)
        entry = manifest_entry(
            "bookstack",
            source_id,
            output_dir,
            output_path,
            content,
            page.get("updated_at") or page_ref.get("updated_at"),
        )
        status = write_document_if_changed(output_path, content, previous_entry, dry_run, logger)
        if status == "unchanged":
            unchanged += 1
        else:
            written += 1
        current_entries[source_id] = entry

    removed = cleanup_stale_files(output_dir, previous_entries, current_entries, dry_run, logger) if cleanup else 0
    save_manifest(output_dir, {"version": 1, "entries": current_entries}, dry_run, logger)
    logger.info(
        "BookStack sync complete: %d written, %d unchanged, %d removed",
        written,
        unchanged,
        removed,
    )
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Sync BookStack pages to Markdown files.")
    parser.add_argument("--dry-run", action="store_true", help="Log output paths without writing files.")
    parser.add_argument("--cleanup", action="store_true", help="Remove previously generated files missing from the source.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        return sync_bookstack(dry_run=args.dry_run, cleanup=args.cleanup)
    except (ConfigError, requests.RequestException, KeyError) as exc:
        logger = setup_logging("sync_bookstack")
        logger.error("%s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
