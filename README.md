# local-rag-sync

Local sync pipeline that exports BookStack pages and Google Sheets rows into
deterministic Markdown documents for later RAG ingestion.

## What it writes

- `data/bookstack/*.md` for BookStack pages
- `data/sheets/*.md` for Google Sheets logical rows
- `data/bookstack/_manifest.yaml` and `data/sheets/_manifest.yaml` with source
  IDs, relative output paths, content hashes, and source update markers
- YAML front matter with source metadata
- retrieval-friendly Markdown bodies

Generated data and logs are ignored by git.

## Setup

Requires Python 3.12.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Fill `.env` with local credentials:

```bash
BOOKSTACK_URL=https://bookstack.example
BOOKSTACK_TOKEN_ID=...
BOOKSTACK_TOKEN_SECRET=...
GOOGLE_APPLICATION_CREDENTIALS=/absolute/path/to/service-account.json
```

Keep the Google service account JSON outside the repository, or use a filename
matched by `.gitignore` such as `service-account.local.json`.

## Configuration

Google Sheets sources are configured in `config/sources.yaml`.

```yaml
google_sheets:
  enabled: true
  output_dir: data/sheets
  spreadsheets:
    - id: "spreadsheet-id"
      title: "Inventory"
      tabs:
        - name: "Assets"
          key_column: "asset_id"
          title_template: "{asset_id}: {name}"
          fields: ["name", "owner", "status", "notes"]
```

`key_column` is used for stable row filenames when populated. If it is empty or
missing in a row, the sync falls back to the sheet row number.

BookStack configuration currently controls output location and whether filenames
are flattened:

```yaml
bookstack:
  enabled: true
  output_dir: data/bookstack
  flatten_filenames: true
```

## Usage

Run each source independently:

```bash
python scripts/sync_bookstack.py
python scripts/sync_sheets.py
```

Run both:

```bash
python scripts/sync_all.py
```

Remove generated files whose source records no longer exist:

```bash
python scripts/sync_all.py --cleanup
```

Preview output paths without writing files:

```bash
python scripts/sync_all.py --dry-run
python scripts/sync_all.py --dry-run --cleanup
```

Logs are written to `logs/sync_bookstack.log` and `logs/sync_sheets.log`.

## Incremental behavior

Each sync writes a manifest in the configured output directory. On later runs,
the scripts hash newly rendered Markdown and skip rewriting files whose content
hash is unchanged.

BookStack also uses page `updated_at` from the page listing when available. If
the source update marker matches the manifest and the previous output file still
exists, it skips fetching/exporting that page body.

Google Sheets does not expose row-level update metadata through the values API,
so Sheets tabs are still read each run. Unchanged row documents are not rewritten.

`--cleanup` only removes files listed in the previous manifest that are missing
from the latest source records, or old generated paths for records whose stable
filename changed. It does not scan and delete arbitrary files in `data/`.

## Tests

```bash
pytest
```

## Troubleshooting

`Missing required environment variable(s)`: copy `.env.example` to `.env` and
fill the variables for the source you are running. Disabled sources in
`config/sources.yaml` do not require credentials.

`Config file not found`: run scripts from this repository checkout, or restore
`config/sources.yaml`.

BookStack returns `401` or `403`: verify `BOOKSTACK_URL`,
`BOOKSTACK_TOKEN_ID`, and `BOOKSTACK_TOKEN_SECRET`. The token needs permission
to read pages and export page content.

BookStack Markdown is empty or HTML-like: the script tries
`/api/pages/{id}/export/markdown` first and falls back to fields returned by the
page API. Confirm your BookStack version supports Markdown export.

Google Sheets authentication fails: set `GOOGLE_APPLICATION_CREDENTIALS` to an
absolute path for a service-account JSON file, and share the spreadsheet with
that service account email.

Google Sheets produces no documents: confirm the spreadsheet ID, tab name, and
that the first row contains headers. Empty logical rows are skipped.

Cleanup did not remove a file: cleanup is manifest-based. Files created manually
or generated before a manifest existed are left alone.

## Assumptions

- BookStack exposes `/api/pages`, `/api/pages/{id}`, and
  `/api/pages/{id}/export/markdown`.
- Google Sheets tabs use the first row as headers.
- Each configured sheet row becomes one Markdown document rather than a raw CSV
  dump.
- This repository only prepares local Markdown; embedding, vector storage, chat
  UI, Ollama, and AnythingLLM integration are outside this first version.

## Non-goals

- No UI
- No direct embedding or vector database logic
