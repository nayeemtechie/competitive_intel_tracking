# Competitive Intelligence — Commerce Product Radar

Evidence-first weekly product and engineering intelligence for 29 organizations across search, discovery, personalization and adjacent commerce engineering. The project is in production-readiness validation; version 1.0 is not yet certified.

## Architecture

```mermaid
flowchart LR
    A[Monday 08:00 IST] --> B[Registry, feeds, history and approved source retrieval]
    B --> C[Bounded fallback search]
    C --> D[Dated evidence and atomic claims]
    B --> D
    D --> E[Independent fact verification]
    E --> F[Qualification and independent challenge]
    F --> G[Private digest and operational readiness]
    G --> H{Human editorial review}
    H -->|Approved findings only| I[Publication PR]
    I --> J[Static public radar]
    K[Provider budget ledger] -.-> C
    K -.-> D
    K -.-> E
    K -.-> F
```

## Offline development

Python 3.12 and Node.js (for pure website filter tests). No provider keys or live source requests are required.

```sh
python -m intel.offline_tests
node --test tests/site_filters.test.js
python -m intel.build_site
python -m http.server 8000 --directory dist
```

Open http://localhost:8000 for the public site preview. Netlify runs the same build and serves `dist/`, which contains only files made from `site/`. Stories come from two places: weekly editions in `site/editions/` (all of retail tech, see [weekly edition](docs/weekly-edition.md)) and evidence-checked developments in `site/updates.json`. The site may be empty until a human-approved publication PR is merged.

## Operations

The existing GitHub Actions weekly workflow runs Mondays at 02:30 UTC (08:00 IST). Manual live runs and paid model replays require explicit opt-in. Do not dispatch either for routine pull-request testing. Configure the provider/model through the repository variables and authorized secrets; never store credentials in the repository or public site.

- [Cost governance and stage selection](docs/phase-9.2.3-api-cost-governance.md)
- [Production readiness, review and release checklist](docs/production-readiness.md)
- [Source reliability](docs/phase-9.2.1-source-reliability.md)
- [Incremental discovery](docs/phase-9.2.2-incremental-discovery.md)
- [Private retail tech brief](docs/private-brief.md)
- [Private artifacts](docs/private-artifacts.md) and [custom domain](docs/custom-domain.md)
- [Weekly edition: ChatGPT prompt and format](docs/weekly-edition.md)

Generated weekly artifacts include the digest, source health, evidence and qualification audit, provider usage and production-readiness checks. Treat diagnostic artifacts as non-public and restrict access at the repository level.

## Editorial publication

Download the `weekly-digest` artifact and open it with your passphrase (see [private artifacts](docs/private-artifacts.md)), then:

```sh
python -m intel.review prepare DIGEST_DIR
# edit private_data/review-<week>.json: publish or skip, title, why it matters, priority
python -m intel.review apply DIGEST_DIR private_data/review-<week>.json --confirm-reviewed
```

The sheet also lists held items and vendors whose sources could not be read, so silence is not mistaken for a quiet week.

Review original sources and the private evidence/qualification audit, explicitly approve the full digest and each selected finding, and use `python -m intel.publish reviewed.json --confirm-reviewed`. This exports an allowlisted public record, not private evidence or diagnostics. Inspect the diff and open a separate publication PR; never automatically publish a draft. The export does not automatically approve, commit, merge, or deploy. Re-exporting corrects a record in place; `--retract ID --reason TEXT` withdraws one (see [production readiness](docs/production-readiness.md)).

The public interface supports organization, category, technology, keyword and date filters. No client-side API credentials.
