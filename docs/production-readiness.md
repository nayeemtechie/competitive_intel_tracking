# Phase 9.3–10.0 — production readiness and release gates

Scope freeze: maintain all 29 organizations, existing provider choices, independent evidence review and explicit editorial approval. No extra paid historical replay is required. The normally scheduled Monday 08:00 IST workflow is unchanged. A scheduled run may incur provider costs under the existing governance policy.

## Phase 9.3 — acceptance

`config/production_acceptance.json` records the initial proposed thresholds:
- every organization in `site/vendors.json` attempted exactly once (currently 29) and at least one accessible source per organization;
- >= 90% source-attempt accessibility, with every outcome accounted for;
- zero unresolved extraction and qualification counters, structural evidence traceability for each qualified finding, no duplicates of development IDs;
- no exhausted/blocked provider requests or estimated token, cost or per-vendor call overruns;
- >= 90% independent precision and >= 85% known-development recall on independently reviewed samples;
- two consecutive distinct scheduled full seven-day reporting windows, with successful workflow outcomes and reviewed evidence.

The historical 2026-12-07–13 baseline (run 50979827329, artifact 17514942720) recorded 29 organizations, 372 accessible sources out of 407 (91.4%), 35 source errors, 491,789 tokens and 5/7 earlier qualified reference sources (71.4%). The offline history replay recovered 7/7 source hints. This is not a production pass, a claim about current performance, or a complete development recall measure. No fabricated precision estimate.

## Phase 9.4 — operational workflow

The scheduled job now generates `production-readiness.json` and `production-readiness.md` alongside the private digest even if research fails. The Actions step summary contains gate statuses and aggregate metrics only. Missing artifacts, labels or outcomes cannot be treated as a pass. For a partial but otherwise healthy source scan, inspect every source error; partial status is not equivalent to workflow failure. Investigate unresolved candidates or inaccessible organizations. No automatic publication or retry is initiated.

After each scheduled run, download the weekly artifact, inspect its source-health, qualification-audit, research-trace, provider-usage and readiness files. Confirm the actual final GitHub workflow outcome. The in-workflow summary can only observe its research step, not the yet-unfinished job. Independently review at least five qualified findings (or all if fewer than five), including source evidence, ownership, novelty, relevance and exact dates. Record labels without using the pipeline's verdict as ground truth. Independently curate at least five known developments for the same week, including misses; a second human should validate uncertain matches where possible. If either sample is unavailable, leave the metric unverified. Precision and recall here are sample measures, not guarantees of completeness.

Example review file (illustrative schema; replace placeholders with actual values from the exact digest):
```json
{
  "reviewer": "human reviewer identifier",
  "independently_reviewed": true,
  "digest_sha256": "SHA-256 of original weekly-digest.json bytes",
  "labels": {"actual-development-id": "positive"},
  "references": [{"reference_id": "independent-reference-id",
    "source_url": "https://official.example/release",
    "matched_development_id": null}]
}
```

A negative label is `negative`; `null` records a known development missed by the digest. IDs must be unique; each matched reference must map to a positively reviewed development. Do not select only developments already returned by the pipeline. The review file is an editorial assertion, not proof of independent review by itself.

Offline evaluation of downloaded artifacts:

```sh
python -m intel.readiness --digest weekly-digest.json --review independent-review.json \
  --event schedule --run-id ACTUAL_RUN_ID --commit-sha ACTUAL_SHA \
  --workflow-result success --out private_review/week1

python -m intel.readiness --digest next-week/weekly-digest.json --review next-week/review.json \
  --event schedule --run-id NEXT_RUN_ID --commit-sha ACTUAL_SHA --workflow-result success \
  --previous private_review/week1/production-readiness.json --out private_review/week2
```

Only set workflow-result to success after checking GitHub. For a genuine failure use failure. CLI is read-only with respect to the original digest and never calls a provider. The two-run operational gate cannot override manual publication or release review. Keep reviewer data private.

## Phase 9.5 — public site and publication

CI tests filter behavior (status, organization, segment, technology, keyword and inclusive date window) without external requests. Publish only a full pipeline digest with explicit digest and item approvals, validated claim-span links and both qualification decisions. Publication export strips private claim/diagnostic fields and requires a separate PR. Existing public updates.json was empty at the start of this phase; **do not manufacture example updates**.

Each public record carries a stable `id`. Re-exporting a reviewed digest with a corrected title or summary updates that record in place. Leaving an item out of a digest does not remove it. To withdraw one, use its ID from `site/updates.json`:

```sh
python -m intel.publish --retract ID --reason "Why it was withdrawn" --confirm-reviewed
```

The reason is public. A retraction removes the title, summary and perspectives, leaves a minimal tombstone and blocks that ID from being republished. The text remains in Git history. Weekly archives are rebuilt from `site/updates.json` on every export. Undocumented architecture and business value are omitted instead of being published as placeholder text.

Before release, use a human-approved publication PR to verify historical records, duplicate handling, working official-source links, filters and mobile usability on the Netlify preview. Test that draft/held/diagnostic data never appears in public JSON or UI. Do not infer browser or deployment verification from unit tests.

## Phase 10.0 — v1.0.0 release checklist (not yet a release)

- [ ] Two consecutive scheduled full-run readiness assessments pass; inspect both actual GitHub workflow outcomes.
- [ ] Independent precision and recall evidence meets thresholds in both windows.
- [ ] Current offline Python and JavaScript CI checks pass.
- [ ] Provider estimated usage within the configured limits; documented pricing assumptions.
- [ ] Human approval and allowlisted publication demonstrated on a real reviewed digest; no unapproved public content.
- [ ] Public Netlify preview checked on desktop/mobile and citations verified by human.
- [ ] Confirm operational summary, incident handling and artifact access/retention (weekly default 30 days).
- [ ] Human release approval; create v1.0.0 tag and release notes only then.

Target windows: scheduled runs December 28, 2026 and January 4, 2027, subject to the existing schedule and outcomes. If any gate fails or is unverified, fix only the blocker and evaluate another scheduled window. No new features until release.
