from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from google.oauth2 import service_account
from googleapiclient.discovery import build

if __package__ in {None, ""}:
    sys.path.append(str(Path(__file__).resolve().parents[1]))

from scripts.common import (  # noqa: E402
    ConfigError,
    cleanup_stale_files,
    load_sources_config,
    load_manifest,
    manifest_entry,
    markdown_document,
    normalize_text,
    require_env,
    save_manifest,
    setup_logging,
    stable_filename,
    write_document_if_changed,
)


SCOPES = ["https://www.googleapis.com/auth/spreadsheets.readonly"]


def build_sheets_service(credentials_path: str):
    credentials = service_account.Credentials.from_service_account_file(credentials_path, scopes=SCOPES)
    return build("sheets", "v4", credentials=credentials)


def row_to_document(
    row: dict[str, Any],
    spreadsheet: dict[str, Any],
    tab: dict[str, Any],
    row_number: int,
) -> tuple[str, str]:
    key_column = tab.get("key_column") or ""
    primary_key = str(row.get(key_column, "")).strip() if key_column else ""
    row_id = primary_key or f"row-{row_number}"
    title_template = tab.get("title_template") or "{primary_key}"
    template_values = defaultdict(str, {**row, "primary_key": primary_key, "row_number": row_number})
    title = title_template.format_map(template_values)
    fields = tab.get("fields") or list(row.keys())

    lines = [f"# {title.strip() or row_id}", ""]
    for field in fields:
        value = str(row.get(field, "")).strip()
        if value:
            lines.extend([f"## {field}", value, ""])

    if len(lines) <= 2:
        lines.append("No populated fields.")

    metadata = {
        "source": "google_sheets",
        "spreadsheet_id": spreadsheet.get("id"),
        "spreadsheet_title": spreadsheet.get("title"),
        "sheet_name": tab.get("name"),
        "row_id": row_id,
        "primary_key": primary_key or None,
        "updated_at": tab.get("updated_at") or spreadsheet.get("updated_at") or "unknown",
    }
    filename = stable_filename(spreadsheet.get("id"), tab.get("name"), row_id)
    return filename, markdown_document(metadata, normalize_text("\n".join(lines)))


def source_id_for_row(spreadsheet_id: Any, tab_name: Any, row_id: Any) -> str:
    return f"google_sheets:{spreadsheet_id}:{tab_name}:{row_id}"


def values_to_rows(values: list[list[Any]]) -> list[dict[str, Any]]:
    if not values:
        return []
    headers = [str(header).strip() for header in values[0]]
    rows: list[dict[str, Any]] = []
    for values_row in values[1:]:
        row = {}
        for index, header in enumerate(headers):
            if not header:
                continue
            row[header] = values_row[index] if index < len(values_row) else ""
        if any(str(value).strip() for value in row.values()):
            rows.append(row)
    return rows


def fetch_tab_values(service: Any, spreadsheet_id: str, tab_name: str) -> list[list[Any]]:
    result = (
        service.spreadsheets()
        .values()
        .get(spreadsheetId=spreadsheet_id, range=tab_name)
        .execute()
    )
    return result.get("values", [])


def sync_sheets(dry_run: bool = False, cleanup: bool = False) -> int:
    logger = setup_logging("sync_sheets")
    config = load_sources_config().get("google_sheets", {})
    if not config.get("enabled", True):
        logger.info("Google Sheets sync disabled in config")
        return 0
    env = require_env(["GOOGLE_APPLICATION_CREDENTIALS"])

    output_dir = Path(config.get("output_dir", "data/sheets"))
    if not output_dir.is_absolute():
        output_dir = Path(__file__).resolve().parents[1] / output_dir

    spreadsheets = config.get("spreadsheets") or []
    if not spreadsheets:
        raise ConfigError("No google_sheets.spreadsheets configured in config/sources.yaml")

    service = build_sheets_service(env["GOOGLE_APPLICATION_CREDENTIALS"])
    previous_manifest = load_manifest(output_dir)
    previous_entries = previous_manifest.get("entries", {})
    current_entries: dict[str, dict[str, Any]] = {}
    written = 0
    unchanged = 0
    for spreadsheet in spreadsheets:
        spreadsheet_id = spreadsheet.get("id")
        if not spreadsheet_id:
            raise ConfigError("Each Google Sheets spreadsheet entry requires an id")
        for tab in spreadsheet.get("tabs") or []:
            tab_name = tab.get("name")
            if not tab_name:
                raise ConfigError(f"Spreadsheet {spreadsheet_id} contains a tab without a name")
            values = fetch_tab_values(service, spreadsheet_id, tab_name)
            rows = values_to_rows(values)
            logger.info("Fetched %d logical rows from %s/%s", len(rows), spreadsheet_id, tab_name)
            for index, row in enumerate(rows, start=2):
                filename, content = row_to_document(row, spreadsheet, tab, index)
                key_column = tab.get("key_column") or ""
                primary_key = str(row.get(key_column, "")).strip() if key_column else ""
                row_id = primary_key or f"row-{index}"
                source_id = source_id_for_row(spreadsheet_id, tab_name, row_id)
                output_path = output_dir / filename
                previous_entry = previous_entries.get(source_id)
                entry = manifest_entry(
                    "google_sheets",
                    source_id,
                    output_dir,
                    output_path,
                    content,
                    tab.get("updated_at") or spreadsheet.get("updated_at") or "unknown",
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
        "Google Sheets sync complete: %d written, %d unchanged, %d removed",
        written,
        unchanged,
        removed,
    )
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Sync Google Sheets rows to Markdown files.")
    parser.add_argument("--dry-run", action="store_true", help="Log output paths without writing files.")
    parser.add_argument("--cleanup", action="store_true", help="Remove previously generated files missing from the source.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        return sync_sheets(dry_run=args.dry_run, cleanup=args.cleanup)
    except Exception as exc:
        logger = setup_logging("sync_sheets")
        logger.error("%s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
