from scripts.sync_sheets import row_to_document, values_to_rows


def test_values_to_rows_uses_first_row_as_headers_and_skips_empty_rows():
    values = [
        ["id", "name", "notes"],
        ["A-1", "Alpha", "Ready"],
        ["", "", ""],
    ]

    assert values_to_rows(values) == [{"id": "A-1", "name": "Alpha", "notes": "Ready"}]


def test_sheet_row_to_document_uses_primary_key_filename_and_body_fields():
    spreadsheet = {"id": "sheet123", "title": "Team Inventory"}
    tab = {
        "name": "Assets",
        "key_column": "asset_id",
        "title_template": "{asset_id}: {name}",
        "fields": ["name", "owner"],
    }
    row = {"asset_id": "LAP-001", "name": "Build Laptop", "owner": "Ops"}

    filename, document = row_to_document(row, spreadsheet, tab, row_number=2)

    assert filename == "sheet123-assets-lap-001.md"
    assert "source: google_sheets\n" in document
    assert "primary_key: LAP-001\n" in document
    assert "updated_at: unknown\n" in document
    assert "# LAP-001: Build Laptop\n" in document
    assert "## owner\nOps\n" in document
