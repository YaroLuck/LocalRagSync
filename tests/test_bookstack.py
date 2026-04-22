from scripts.sync_bookstack import output_filename, page_to_markdown


def test_bookstack_output_filename_is_stable_and_includes_page_id():
    page = {"id": 123, "name": "Install / Upgrade Guide"}

    assert str(output_filename(page)) == "123-install-upgrade-guide.md"


def test_bookstack_page_to_markdown_preserves_metadata():
    page = {
        "id": 123,
        "name": "Install Guide",
        "url": "https://bookstack.example/books/docs/page/install-guide",
        "updated_at": "2026-01-01T00:00:00Z",
        "book": {"name": "Docs"},
        "chapter": {"name": "Ops"},
        "tags": [{"name": "runbook"}],
    }

    document = page_to_markdown(page, "# Install\n", "https://bookstack.example")

    assert "source: bookstack\n" in document
    assert "page_id: 123\n" in document
    assert "book: Docs\n" in document
    assert "- runbook\n" in document
    assert "# Install\n" in document
