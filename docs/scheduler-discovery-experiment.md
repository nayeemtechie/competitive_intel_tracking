# Scheduler-first discovery experiment and automatic fallback

The ChatGPT Plus task runs Monday 06:00 IST, with the previous completed
Monday–Sunday window. It reads the live registry (29 organizations), official
sources and scope configuration. Only public official candidate URLs and
coverage statuses are handed off to the isolated GitHub branch
`scheduler-intake`, path `scheduler-inbox/candidates.json`. Do not put private
claims, credentials, screenshots, quoted content or client information there.
The branch is not a publication or executable code source.

Existing GitHub weekly workflow still runs Monday 08:00 IST and never waits
indefinitely for the task. It downloads the one data file with a 45 second
timeout. Missing/failed/late handoffs are treated as unavailable; old weeks
cannot be reused. The task itself must not dispatch any paid workflow. If
access or authorization is missing in a scheduled ChatGPT session, it reports
the gap; the existing workflow is unaffected.

## Modes

Set the optional repository Actions **variable** `SCHEDULER_MODE`:

- `shadow` (default): compare scheduler candidate URLs to records observed
  and qualified by the usual scheduled pipeline, but do not change normal
  discovery or add paid requests. The first two scheduled weeks establish
  coverage and identify missed/extra sources. URL overlap is NOT precision
  or development recall; independently review the actual source evidence.
- `preferred` (opt-in after human review): use validated scheduler URL
  candidates before the existing paid discovery step. For commercial vendors,
  every monitored segment must have a complete, nonempty handoff, every
  candidate must independently retrieve dated evidence within the window
  and no source errors may occur; otherwise the entire vendor returns to
  existing discovery. For engineering, deterministic feeds/history remain
  first; only a fully revalidated, relevant dated article batch may suppress
  the existing web-search fallback. Empty, stale, invalid, duplicate,
  unauthorized, inaccessible or incomplete handoff rows never suppress the
  existing logic. A scheduler assertion of "no developments" is not evidence
  of completeness. Existing budgets, source policy, date checks, evidence
  extraction, independent review and human publication approval all remain.
- `off`: bypass the new handoff entirely.

No separate API test or workflow dispatch is required. Normal scheduled API
costs continue during shadow; preferred can reduce search calls but actual
savings will need measurement. ChatGPT scheduled tasks may consume subscription
allowance. This experiment is not evidence that paid provider calls vanish.
Manual historical or diagnostic weekly dispatches keep the existing logic
unless using the explicit CLI diagnostic options.

## Contract

One bounded UTF-8 JSON object, maximum 128 KiB, exact envelope:
```json
{
  "schema_version": 1,
  "week_start": "2026-12-21",
  "week_end": "2026-12-27",
  "generated_at": "2026-12-28T06:30:00+05:30",
  "segments": [
    {
      "company": "Algolia",
      "segment": "Search & Discovery",
      "status": "complete",
      "urls": []
    }
  ]
}
```

Illustrative shape, not real results; actual task includes every registry
company/segment pair. Status is complete, partial or unavailable; up to eight
distinct allowed URLs per segment. A handoff must be generated after the
reporting week and no more than 24 hours old; future timestamps are invalid.
Data is not executed, unapproved hosts are rejected, and no scheduler
publication dates/quotes/claims are accepted as evidence.

## Assessment and rollback

Inspect private `scheduler-intake.json`, weekly digest and execution summary:
handoff status, validated segments, candidate counts, per-segment routing,
source URL overlaps and candidate URLs not observed by the pipeline. The
GitHub Actions readiness summary also reports aggregate scheduler status.
Review the two normal scheduled windows with the existing readiness
framework and independent labels. If source coverage or qualification
declines, leave `shadow` or set `off`. Promote to `preferred` only after
the handoff has successfully arrived and independently reviewed quality is
acceptable. Disabling the ChatGPT task or an unavailable handoff cannot
disable the original scheduled workflow. Do not merge candidate files or
create public updates without approval.
