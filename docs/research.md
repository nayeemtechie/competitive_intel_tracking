# Phase 4/5: dated weekly research
The weekly run now uses the existing configurable LLM adapter to select up to three same-origin product links per registered source, analyze dated public evidence and independently review draft claims using a second model call. It works on the first run without a previous snapshot. The seven complete calendar days end yesterday in Asia/Kolkata; --end supports historical runs. The schedule remains Monday 08:00 IST.

Source access validation occurs at runtime using the existing HTTPS, robots and rate-limited collector. Candidate registry entries are not marked editorially validated merely because HTTP access works. Coverage includes each attempted source, access errors and follow-up outcomes. No extra search API is needed. The model cannot invent fetch URLs: it chooses indices from actual links. HTML-only collection, same-origin restriction, 18,000-character excerpts, maximum three follow-ups and explicit full-date matching limit recall. Generic vendor homepages may not expose relevant updates. Source access and terms still need individual review before production; this is not comprehensive web search.

Run locally with provider credentials in environment:
python -m intel.research --company Algolia
python -m intel.research --end 2026-12-03

The result is compatible with the existing human-reviewed publish command. Model review is not independent human verification. Review date association, claims and maturity against original pages before setting approval. Use only public material. No raw page snapshots or credentials in public output. The existing change monitor remains available separately; this weekly workflow prioritizes dated research instead of running two collection pipelines.

The default OpenAI model remains unchanged. No new secret required. The workflow has a 90-minute cap to accommodate sequential vendor research. A failing source is recorded and the run exits nonzero after writing partial results; review artifacts even on failure. The scheduled workflow must be on main before its schedule runs. Live coverage and model calls must be verified in GitHub Actions; fixture tests do not prove live access.
