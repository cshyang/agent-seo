---
name: dataforseo-seo-workflows
description: >-
  Use DataForSEO for SME SEO/GEO rank tracking, SERP blocker detection, local pack checks, opportunity validation, AI visibility, and quarterly refreshes with cost controls. Also use when asked to 'check rankings,' 'pull SERPs,' 'validate search volume,' or 'check the local pack.' Every pull is estimated first via scripts/dataforseo_cost_estimate.py, which also prints the API path. Post-process keyword sets with seo-keyword-clustering.
version: 0.1.3
tags: [seo, dataforseo, serp, rank-tracking, geo, local-seo]
---

# DataForSEO SEO Workflows

## When to use

Use when a report or diagnostic needs stable rank/SERP data, search volume validation, local pack presence, AI/GEO visibility, or quarterly competitor/technical refreshes.

## Required reading

`methodology/dataforseo-cost-control.md` is the canonical version of the monthly/quarterly/avoid lists below — read it first; this skill is a summary and must not drift from it.

## Default monthly pulls

- SERP rank for fixed money keywords.
- Ranking URL for cannibalization/target mismatch detection.
- SERP blockers: AI Overview, local pack, heavy ads.
- Local pack presence using the same SERP response where local intent is high or medium.
- Labs volume/difficulty validation for Section 7 opportunities only.

## Default quarterly pulls

- Competitor keyword gap.
- LLM Mentions Top Domains/Top Pages.
- On-Page crawl.
- GBP/review benchmark where local intent is relevant.

## Cost control

Reuse the same SERP response for as many report fields as possible. Record task count / estimated cost in the report appendix.

Before large pulls, estimate cost with:

```bash
python scripts/dataforseo_cost_estimate.py estimate serp_google_organic_live_advanced --count 20
```

Most endpoints bill as `task + item`. Pass `--items` for anything that returns rows,
or the estimate understates the spend by roughly 10x:

```bash
python scripts/dataforseo_cost_estimate.py estimate labs_google_keyword_ideas --count 1 --items 1000
```

That command also prints the real API path, so no documentation lookup is needed to
make the call. The DataForSEO MCP server exposes a generic `api_request` tool rather
than named tools; its documentation index costs roughly 54k tokens of context and a
single endpoint page 24k-44k. Never browse for a path that is already pinned in
`scripts/dataforseo_cost_estimate.py`.

For raw API envelopes, normalize items before handing them to an agent:

```bash
python scripts/dataforseo_normalize.py response.json --max-chars 12000
```

Prefer bulk endpoints over many single-keyword calls where the endpoint supports bulk, and avoid re-fetching data already pulled in the same report run.

Pitfall: `serp/google/organic/live/advanced` accepts only one live SERP task per request; if you POST an array of many keywords, DataForSEO may execute the first task and return `40000 You can set only one task at a time` for the rest. Loop one keyword per request, cache each raw envelope, then combine results for reporting. Google Ads search-volume endpoints can batch keyword lists.

## Operational constants

The constants below are the kind normally learned from a surprise invoice. Several were
salvaged from the OpenSEO plugin's tool descriptions (MIT, `every-app/open-seo`), the rest
verified against DataForSEO's own documentation. Check them before inventing a workflow.

**Batching**

- `serp/google/organic/live/advanced` accepts exactly one live SERP task per request. See the pitfall below.
- Keyword metrics endpoints accept large keyword lists in a single call — hydrate a known
  keyword set in one request rather than looping. Google Ads search-volume endpoints batch too.
- A "SERP" is 10 results. Raising `depth` raises the task price per additional 100 results.

**Queued tasks**

- A queued task returns a `task_id` with a `processing` status. Poll that id again after
  30-60 seconds. **Re-polling is free; re-POSTing the task charges you a second time.**
  Never resubmit a job that is merely still running.

**Reuse identifiers, not requests**

- Local SERP responses carry `cid` and `place_id` for every business. Collect them once and
  reuse them across every later local call. Re-searching to recover an id you already had is
  a paid mistake.
- One wide-radius business search returns category, rating, review count, claimed status and
  coordinates for every location. That is usually enough, and removes the need for a
  per-location profile call.

**Cost multipliers that do not look like multipliers**

- `include_clickstream_data: true` doubles the price of a Labs request.
- On-Page crawls: `load_javascript` costs 10x a basic crawl, full browser rendering 34x.
  Crawl basic unless a rendering-specific finding is the point of the run.
- A 3x3 local rank grid is nine searches, a 5x5 is twenty-five. Size the grid to the service
  area, not to the nicer-looking picture.

**Order of evidence**

- First-party before third-party. Where Search Console covers the question, use
  `scripts/fetch_gsc.py` rather than paying for an estimate of the client's own performance.
  Third-party rank data is for competitors and for keywords the client does not yet rank for.

## Avoid by default

- Backlinks API.
- Content Generation API.
- AI search volume as a headline metric.
- Google Trends endpoints (seasonality notes in the client config suffice).
- Unscheduled full-domain crawls.
