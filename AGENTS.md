# Project: local-rag-sync

## Goal
Build a local ingestion and synchronization pipeline for RAG.

Sources:
- BookStack as knowledge source
- Google Sheets as structured data source

Target flow:
1. Pull data from BookStack API
2. Pull data from Google Sheets API
3. Normalize both sources into local Markdown documents with front matter
4. Store output in:
   - data/bookstack/
   - data/sheets/
5. Provide scripts for repeated sync
6. Provide tests for transformation logic
7. Do not implement the chat UI or vector database in this repository

## Constraints
- Python 3.12
- Linux-first
- Keep dependencies minimal
- Use environment variables for secrets
- Never hardcode credentials
- Never commit secrets or service-account files
- Prefer readable code over abstraction
- Prefer idempotent sync behavior
- Do not delete source data remotely
- Local output must be deterministic

## Required deliverables
- requirements.txt or pyproject.toml
- scripts/sync_bookstack.py
- scripts/sync_sheets.py
- scripts/sync_all.py
- config/sources.yaml
- .env.example
- README.md
- tests/ for normalization logic
- logging to logs/
- clear exit codes and error handling

## BookStack output format
Each page should become one Markdown file with YAML front matter:
- source: bookstack
- page_id
- title
- book
- chapter
- url
- updated_at
- tags

Body should contain normalized page content in Markdown if possible.

## Google Sheets output format
Each logical row should become one Markdown document with YAML front matter:
- source: google_sheets
- spreadsheet_id
- spreadsheet_title
- sheet_name
- row_id
- primary_key
- updated_at

The body should be human-readable and optimized for retrieval, not raw CSV dumps.

## Engineering rules
- Add a small shared utility module if duplication appears
- Prefer pathlib
- Use requests for BookStack and google-api-python-client for Sheets
- Write pure transformation functions when possible
- Add dry-run mode
- Add incremental sync when source metadata allows it
- File names must be stable across runs
- Use UTF-8 everywhere

## Validation checklist
Before considering the task done:
1. Project installs in a fresh venv
2. .env.example is complete
3. README has setup steps
4. Sync scripts run independently
5. Output files are generated correctly
6. Tests pass
7. No secrets are stored in repository files

## Working style
- First inspect repository structure
- Then propose a short implementation plan
- Then implement in small commits or checkpoints
- Explain assumptions in README
- If a requirement is ambiguous, choose the simplest robust option and document it