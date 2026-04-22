from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.append(str(Path(__file__).resolve().parents[1]))

from scripts.common import setup_logging  # noqa: E402
from scripts.sync_bookstack import sync_bookstack  # noqa: E402
from scripts.sync_sheets import sync_sheets  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Sync all configured sources to Markdown files.")
    parser.add_argument("--dry-run", action="store_true", help="Log output paths without writing files.")
    parser.add_argument("--cleanup", action="store_true", help="Remove previously generated files missing from sources.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    logger = setup_logging("sync_all")
    statuses: list[int] = []
    for name, sync_func in (("BookStack", sync_bookstack), ("Google Sheets", sync_sheets)):
        try:
            statuses.append(sync_func(dry_run=args.dry_run, cleanup=args.cleanup))
        except Exception as exc:
            logger.error("%s sync failed: %s", name, exc)
            statuses.append(1)
    return 0 if all(status == 0 for status in statuses) else 1


if __name__ == "__main__":
    raise SystemExit(main())
