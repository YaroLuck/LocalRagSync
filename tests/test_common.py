import logging

from scripts.common import (
    cleanup_stale_files,
    content_hash,
    load_manifest,
    manifest_entry,
    markdown_document,
    normalize_text,
    save_manifest,
    stable_filename,
    write_document_if_changed,
)


def test_normalize_text_collapses_blank_lines_and_trims_trailing_spaces():
    raw = "  First line  \r\n\r\n\r\nSecond line\t \n"

    assert normalize_text(raw) == "First line\n\nSecond line\n"


def test_stable_filename_slugifies_parts():
    assert stable_filename("Page 42", "API & Auth: Tokens!") == "page-42-api-auth-tokens.md"


def test_markdown_document_adds_yaml_front_matter():
    document = markdown_document({"source": "test", "title": "Hello"}, "Body")

    assert document.startswith("---\nsource: test\ntitle: Hello\n---\n\n")
    assert document.endswith("Body\n")


def test_manifest_entry_tracks_relative_output_path_and_hash(tmp_path):
    output_dir = tmp_path / "data"
    output_path = output_dir / "doc.md"
    entry = manifest_entry("test", "source:1", output_dir, output_path, "hello\n", "v1")

    assert entry["source_id"] == "source:1"
    assert entry["output_path"] == "doc.md"
    assert entry["content_hash"] == content_hash("hello\n")
    assert entry["source_updated_at"] == "v1"


def test_manifest_round_trip(tmp_path):
    output_dir = tmp_path / "data"
    logger = logging.getLogger("test_manifest_round_trip")
    manifest = {"version": 1, "entries": {"source:1": {"output_path": "doc.md"}}}

    save_manifest(output_dir, manifest, dry_run=False, logger=logger)

    assert load_manifest(output_dir) == manifest


def test_write_document_if_changed_skips_existing_matching_hash(tmp_path):
    logger = logging.getLogger("test_write_document_if_changed")
    path = tmp_path / "doc.md"
    content = "same\n"
    path.write_text(content, encoding="utf-8")
    before = path.stat().st_mtime_ns
    previous_entry = {"content_hash": content_hash(content)}

    status = write_document_if_changed(path, content, previous_entry, dry_run=False, logger=logger)

    assert status == "unchanged"
    assert path.stat().st_mtime_ns == before


def test_cleanup_stale_files_removes_only_manifested_stale_files(tmp_path):
    logger = logging.getLogger("test_cleanup_stale_files")
    output_dir = tmp_path / "data"
    stale = output_dir / "stale.md"
    current = output_dir / "current.md"
    stale.parent.mkdir(parents=True)
    stale.write_text("old", encoding="utf-8")
    current.write_text("new", encoding="utf-8")
    previous = {
        "source:old": {"output_path": "stale.md"},
        "source:current": {"output_path": "current.md"},
    }
    active = {"source:current": {"output_path": "current.md"}}

    removed = cleanup_stale_files(output_dir, previous, active, dry_run=False, logger=logger)

    assert removed == 1
    assert not stale.exists()
    assert current.exists()
