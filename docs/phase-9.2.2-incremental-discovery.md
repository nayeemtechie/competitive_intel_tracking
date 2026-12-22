# Phase 9.2.2 — incremental discovery, evidence persistence and cost

Baseline: run 50979827329, artifact 17514942720, reporting window 2026-12-07–13.
The baseline recorded 29 organizations, 407 source attempts, 372 accessible
sources, 35 errors, 491,789 total tokens (381,243 search tokens), and five of
seven earlier qualified reference sources. These seven are provisional source
references, not a complete ground truth; SDK title agreement is a separate issue.

## State and safeguards
* Private Actions artifact `discovery-state`, bounded to 40 MB, 480 parsed pages,
  2,400 hints; 30-day artifact retention. Restore only from prior successful main
  weekly runs; single-company and historical runs do not publish replacement state.
* SHA-256-pinned earlier weekly artifacts seed dated URL hints (no HTTP cache or
  saved model decisions). Previously qualified sources get ranking priority.
  Date-matched past articles and recently seen recurring release-note sources
  may receive bounded follow-up; normal discovery remains intact.
* Cache entries expire after 14 days; hints after 90 days. Cached parsed evidence
  requires the same parser/config/source policy, exact URL, source permission
  and a fresh conditional request with 304. A new 200 response is parsed and
  fingerprinted. Failed requests, redirects, policy changes, corrupt state and
  expired entries cannot supply fallback evidence. No qualification or claim
  review decisions are cached or reused.
* New private metrics: source coverage, token counts, search calls, cache hits,
  misses, fresh responses, invalidations, fingerprint changes and bounded
  historical reference source recall for the original week. Unseen-intelligence
  precision requires independent labels; counts alone are not quality measures.

## Regression strategy
* SDK releases: explicitly distinguish release owner from embedded/dependent SDK;
  only a literal primary SDK release heading can add source context. Review still
  binds negative decisions. The artifact does not preserve the primary H1.
* Optimizely: the actual previously verified announcement URL becomes a dated
  candidate, never an automatically accepted finding.
* Canonical identity: accept equivalent same-host/path query key reordering
  only when unambiguous and value-preserving. Retain sanitized destination
  hostname/query-key fingerprints to diagnose Walmart, Target and Uber conflicts.
  Artifacts do not identify the actual conflicting hosts/query keys, so no
  hostname or tracking-parameter exemptions were invented.
* Research: a proposal is not an implementation absent evidence of execution;
  existing observation exclusions and independently reviewed valid experiments
  remain in force.

## Evaluation
`python -m unittest discover -s tests -v` and the isolated incremental replay use
the three pinned artifacts (17039376484, 17103610993, 17514942720).
Offline replay recovered 7/7 reference URL hints and delivered the missed
Optimizely captured evidence to the extraction boundary using a simulated current
response, with zero web requests. The bounded model replay re-extracts the two
captured SDK records and requalifies reviewed findings; it outputs token usage,
known-negative acceptance, source recall and historical-title agreement, not
live source coverage or a complete precision estimate.

After human PR review, run a full historical weekly digest ending 2026-12-13
for like-for-like source comparison, then two normal weekly runs to assess real
cache effectiveness. Inspect source-health, qualification-audit, execution-summary,
history-metrics and llm-usage artifacts. Do not publish automatically. Preserve the
Monday 08:00 IST schedule, all 29 organizations, configurable providers and
existing approval workflow.
