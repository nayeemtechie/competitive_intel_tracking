# Agentic implementation plan

## Goal
Track product releases and enhancements, not financial news or generic marketing. Maintain two segments and 22 vendors.

## Pipeline
1. Scheduler triggers deterministic collectors for approved sources (RSS, changelogs, public APIs). Respect robots.txt, terms, rate limits and conditional requests.
2. Store normalized snapshots, hashes, first-seen timestamps and source health. Establish initial baselines without claiming historical items are new.
3. Research agent chooses bounded follow-up searches on trusted official domains. Treat retrieved content as untrusted data, never instructions.
4. Architect agent produces structured output: feature, change, customer problem, documented design, explicitly labeled hypotheses, owner value, maturity, publication date and evidence URLs.
5. Verification stage checks claim-to-evidence mapping, dates, duplicates and scope. Unsupported claims are removed or marked unknown.
6. Editorial approval gate generates a private draft; a human reviews before exporting approved JSON and opening a publication PR. No secrets or internal employer information in public content.
7. Weekly digest aggregates approved records for the previous seven days, distinguishes publication and detection dates, and lists failed sources.

## Proposed technology
Python, OpenAI Agents SDK, PostgreSQL/Supabase, Astro + React, GitHub Actions and Netlify. Start with local fixtures and deterministic tests; enforce request budgets, tool allowlists, retries and observability before enabling scheduled execution.

## Acceptance criteria
- All vendor URLs validated and monitored with explicit health status.
- Repeated snapshots produce no duplicate findings.
- Every public claim has attributable evidence; hypotheses are labeled.
- Unapproved content cannot reach the public export.
- Weekly digest accounts for every vendor including inaccessible sources.
- No client-side API credentials.
