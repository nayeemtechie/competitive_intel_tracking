# Phase 9.2.3 — API cost governance and offline testing

## Zero API regression
Run `python -m intel.offline_tests` from the repo root. The runner strips provider
credentials, sets INTEL_OFFLINE=1, blocks provider HTTP and denies real socket
connections/DNS. Tests use existing checked-in captured evidence/labels from
qualification, discovery, source reliability and historical replay, with mocked
provider and source responses. No API key or expiring artifact download is needed
for pull-request CI. The original pinned-artifact workflows are manual-only;
qualification/source reliability require approve_paid_replay, and incremental
replay defaults to its offline branch. A manual weekly run requires explicit
approve_live_run. Scheduled Monday 02:30 UTC (08:00 IST) is unchanged.
No automatic paid validation on a pull request.

## Per-run configuration
`config/cost_governance.json` is the editable policy. Defaults (initial guardrails,
not measured optimal values): 4,000,000 aggregate tokens; $20 estimated cost;
100 HTTP attempts per vendor, including failures/retries; at most 3 web tool
calls per search request. Vendor-specific overrides are available in the file.
Use `--budget-config PATH` or API_BUDGET_CONFIG; weekly Actions variables
API_MAX_TOTAL_TOKENS, API_MAX_ESTIMATED_COST_USD, API_MAX_API_CALLS_PER_VENDOR
override the corresponding limits. Zero disables spending in that dimension.
API_RATES_USD_JSON merges provider/model rate entries into the file.
Each entry has input_per_million, output_per_million and web_tool_call, in USD.
Default rates are configurable estimates for the two configured OpenAI models,
not a verified billing quote. Before using another model/provider, configure
its rate entry (including the independent challenger). Unknown rate fails closed.
Provider selection, endpoint, model and challenger remain configurable.

Every outgoing provider HTTP attempt reserves estimated input (UTF-8 payload
bytes + framing + configured search context allowance), maximum output and
bounded web calls. Successful requests reconcile to reported usage; failures
or missing/split usage are conservatively charged the reservation. Cache tokens
are charged at full input rate. Estimates cannot guarantee a provider invoice:
tool billing and provider tokenization may differ. An unexpected overrun
cannot be undone; subsequent requests are blocked by the ledger.
HTTP retries are included; blocked requests do not consume a call.
Per-vendor exhaustion does not block other vendors; a global budget blocks
further model requests while deterministic discovery continues. Unresolved
extraction/verification/qualification is never treated as accepted evidence.

Private `provider-usage.json` and execution summary give configured limits,
attempts, input/output tokens, estimated costs, estimated-usage counts,
provider/model breakdown, per-vendor counts and blocked reasons. Successful
requests keep their original raw usage entries in `llm-usage.json`. Budget
exhaustion marks the weekly draft partial; already verified/qualified findings
remain subject to human approval. No public publishing was added.

## Selective execution
- `python -m intel.hybrid --stage full`: complete weekly pipeline (default).
- `python -m intel.hybrid --stage discovery`: deterministic source collection,
  no model/web search, no qualification, no history-state replacement.
- `python -m intel.hybrid --stage reviewed-extraction`: discovery and independent
  atomic claim extraction/review, no qualification or publishable findings.
- `python -m intel.hybrid --stage qualification --captured-audit PATH`: isolated
  qualification and independent challenge of previously reviewed raw findings
  in a trusted private qualification-audit.json, diagnostic only. Does not
  re-fetch or independently re-verify prior extraction; not a publication path.
All accept --company. Partial stages write separate private diagnostics.
Do not run paid stages without authorization.

## Discovery coverage
Feeds, registry, alternatives, history candidates and deterministic ranked
links run before paid search. A primary query is omitted only when every
configured source is an explicit product release index with evidence in the
window, no source errors, and no targeted benchmark; ordinary dated articles
cannot prove comprehensive coverage. Otherwise the existing independent
search/fallback and direct news-index passes remain. Engineering retains
feed-first behavior. No evidence acceptance rule is relaxed.
Coverage/recall against live sources and actual invoice savings are not
established by mocked regressions. No paid baseline replay or full live
validation is part of this phase without explicit authorization.
