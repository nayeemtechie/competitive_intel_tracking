# Phase 9.2 — Source coverage and discovery optimization (first increment)

Baseline: run 49878753630, artifact 17039376484, week 2026-12-07–13.
29 organizations, 386 source attempts, 344 accessible, 42 errors;
43 search calls, 395,221 search tokens of 502,288 total (78.7%).

## Changes
- Collect configured commercial sources before invoking primary discovery; retain primary search and existing two-call ceiling.
- Avoid a redundant fallback only for a configured, directly retrieved, date-bound product release section with an exact product heading and versioned change detail. The first profile uses the existing Adobe Target release index. No skipping on targeted benchmarks, provider errors, other source errors or stale/adjacent product evidence. Full evidence still proceeds to extraction, independent review and qualification.
- Filter unsupported discovered asset extensions and comment feeds before candidate limits; retain diagnostics, and do not skip explicitly configured sources. Reject unsupported response content types before reading the payload. Reuse existing within-run cache and expose cache-hit and skipped-candidate counts.
- Scope the engineering known-dated parsing-failure optimization to the actual reporting window.
- Add commercial dated-evidence coverage diagnostics; dates are not evidence of qualification or complete coverage.

## Isolated captured replay
The SHA-pinned artifact contains outcomes and extracted records, not raw HTML or original link graphs. The replay classifies actual failed candidates and replays the Adobe product index decision with captured accessible followups and records. It does not call the network, extraction, review or qualification. All ten captured Adobe records remain available to extraction; search calls fall from two to one in this bounded replay. Seven observed failed retrieval candidates are outside the supported formats (six assets and one comments feed). Other 35 errors remain unresolved, not relabeled successful. No extrapolated live savings or full-run recall guarantee.

Run: `python -m intel.discovery_replay --artifact /path/to/weekly-digest.zip`.
The workflow uses the original private artifact; ordinary unit tests use a narrow captured outcome fixture.

## Follow-up
A fresh weekly run must validate coverage, precision and actual token savings. Diagnose Walmart canonical-identity conflicts, Target publication metadata, Uber article identity, and Airbnb claim extraction against captured article content; do not relax source, date, identity, robots or qualification controls. Redirect approvals require separate verification; do not add hosts merely because a redirect points to them. Persistent cross-week caching is deferred until reliable invalidation and date-window replay are available. Access failures are not evidence of no changes.

Weekly Monday 08:00 IST schedule, 29 organizations, provider configuration, source policies and human approval remain unchanged.
