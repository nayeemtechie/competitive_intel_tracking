# competitive_intel_tracking

## Commerce Product Radar

Initial static prototype for product launches, feature enhancements and architecture insights. All 22 vendors are configured; sources are candidate URLs requiring validation. No fabricated announcements.

## Run locally

```sh
python3 -m http.server 8000 --directory site
```
Open http://localhost:8000. For Netlify, publish the site directory with no build command.

## Content contract

site/updates.json is an array of approved articles with company, segment, title, summary, published_at (ISO date), source_url, architecture, owner_value, maturity, and status (must be approved). Only public, reviewed content belongs in this file.

This prototype uses plain HTML/CSS/JS to avoid dependency and deployment friction. Astro migration, live monitoring, agent calls, persistent history and scheduled publishing are not implemented. See docs/architecture.md.
