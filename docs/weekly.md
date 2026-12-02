# Weekly intelligence configuration

Default schedule Monday 08:00 IST (02:30 UTC). GitHub Actions may delay scheduled jobs.
Default provider OpenAI, model gpt-4.1-mini (subject to account access). Set repository Settings > Secrets and variables > Actions:
- Variable LLM_PROVIDER: openai, anthropic, gemini, compatible.
- Variable LLM_MODEL: exact model identifier; required when changing provider.
- Optional variable LLM_BASE_URL: HTTPS API base; required for compatible.
- Secret OPENAI_API_KEY, ANTHROPIC_API_KEY, GEMINI_API_KEY or LLM_API_KEY as applicable.
Provider adapters are initial implementations; test selected endpoint and model before production. API credentials are not ChatGPT subscriptions.

Weekly workflow restores latest private SQLite artifact (90-day retention), scans validated sources, saves state and prepares private draft JSON. Artifact retention is not durable backup; migrate to durable storage for long-term history. The initial scan only establishes a baseline. All existing sources are still pending validation, so the workflow will skip them until validated. No historical backfill, live search tool or agentic follow-up research yet. Model analysis is bounded to 30 detected changes per run; excess candidates require follow-up. Evidence quote checks are not semantic verification.

Review the weekly-digest artifact. Set top-level status to approved, retain only independently verified findings, assign each approved finding a company and segment from the registry and set item status approved. Then run:
```
python -m intel.publish reviewed-digest.json --confirm-reviewed
```
Commit public JSON through a PR. Netlify deploys after merge. The current website shows approved updates; archive files are created but an archive navigation UI is pending. No automatic publication of AI drafts. Do not commit private artifacts or full vendor snapshots.

Manual run: Actions > Weekly product intelligence > Run workflow after merge. Source validation and tests must precede production use.
