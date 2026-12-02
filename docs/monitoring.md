# Phase 2: private monitoring engine

Requires Python 3.10+; no external packages or LLM credentials. Run from repository root.

```sh
python3 -m unittest discover -s tests
python3 -m monitor scan --company Algolia --include-unvalidated
python3 -m monitor report --output private_data/weekly-candidates.json
```

Review source access terms before opting into unvalidated URLs. All original registry URLs remain pending validation. The default scan skips them until explicitly marked validated. A successful fetch alone does not establish that a source contains relevant release notes.

The first successful fetch establishes a baseline, not a product announcement. Subsequent normalized text changes create private candidates. Conditional requests, host pacing, robots.txt, response size limits and same-origin HTTPS redirects are supported. Errors preserve the last successful snapshot. Repeated old/new hash transitions are deduplicated; a genuine repeat transition is therefore not a separate candidate in this prototype.

SQLite and reports are private and excluded from Git; the static website does not consume them. Do not publish raw vendor snapshots or diffs. Candidate changes can include irrelevant text. HTML-only extraction will miss client-rendered content and feeds; validate source-specific selectors, RSS/API adapters, access policies and canonical URLs next. No live fetch tests, scheduling, cloud persistence or AI analysis are included in this milestone.

For production, move persistent state to a durable private database, add source-specific extraction and bounded cloud execution, and send candidate records to an evidence-grounded research and approval workflow. Do not schedule an ephemeral GitHub runner against a fresh SQLite database each time.
