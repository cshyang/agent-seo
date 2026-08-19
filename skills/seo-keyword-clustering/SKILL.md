---
name: seo-keyword-clustering
description: >-
  Group validated keywords into page-level clusters by SERP overlap and intent, map each cluster to one existing or proposed URL, and detect cannibalization before a brief is written. Also use when asked to 'cluster these keywords,' 'group keywords,' 'map keywords to pages,' or when two pages compete for the same query. Pure post-processing — pulls no new data (see dataforseo-seo-workflows for pulls). Winning cluster feeds seo-content-briefs.
version: 0.1.0
tags: [seo, keywords, clustering, cannibalization, content-briefs]
---

# SEO Keyword Clustering

## When to use

Use between opportunity validation and brief writing: a set of candidate keywords exists,
and you need to decide how many pages they justify and which URL owns each one.

Typical triggers: Section 7 of a monthly report produced more than one opportunity,
onboarding produced a raw keyword list, or two pages appear to compete for the same term.

## Do not use

- For discovering new keywords. That is `skills/dataforseo-seo-workflows`.
- For writing the brief itself. That is `skills/seo-content-briefs`.
- As a reason to pull fresh SERP data. This skill is post-processing.

## Required reading

`methodology/dataforseo-cost-control.md` governs which pulls are allowed.
This skill adds no new pull type and must not drift from that document.

## Inputs

All three are data you already hold. Clustering that needs a new API call is out of scope.

| Input | Source |
| --- | --- |
| Candidate keywords with volume and difficulty | `labs_google_keyword_ideas`, `labs_bulk_keyword_difficulty` envelopes from the current run |
| Top-10 organic results per keyword | the same SERP envelopes the monthly report already reuses |
| Real first-party demand | `python scripts/fetch_gsc.py --site <property>` piped through `scripts/classify_gsc_queries.py` |

Normalize raw envelopes before reading them into context:

```bash
python scripts/dataforseo_normalize.py response.json --max-chars 12000
```

If a keyword has no SERP envelope, do not fetch one to complete a cluster. Cluster what you have
and mark the rest `[NEEDS: SERP data for <keyword> — include in next scheduled pull?]`.

## Workflow

1. **Drop before you cluster.** Remove branded-only, off-intent, and noise terms first.
   `scripts/classify_gsc_queries.py` buckets already do most of this for GSC-derived terms.
2. **Cluster by SERP overlap, not by words.** Two keywords belong to the same page when their
   top-10 organic results share **3 or more URLs**. Word similarity is a tiebreaker, never the test.
   Google's own results are the evidence for whether one page can serve both queries.
3. **Assign intent per cluster**, not per keyword: informational, commercial, transactional, or local.
   A cluster whose members disagree on intent is two clusters.
4. **Map each cluster to exactly one URL.** Existing page, or a proposed path if none fits.
   One URL may own only one cluster.
5. **Flag cannibalization** where two existing URLs already rank for members of the same cluster,
   or where the ranking URL differs from the intended target URL. Record which URL should win
   and what happens to the loser: consolidate, redirect, or re-scope.
6. **Rank clusters by commercial value**, not by summed volume. A cluster of three transactional
   terms outranks a cluster of thirty informational ones for an SME.

## Output

A cluster table, plus a cannibalization list. Keep it to the clusters worth acting on.

| Field | Notes |
| --- | --- |
| cluster | short label, not a keyword |
| keywords | members, primary term first |
| intent | one value for the whole cluster |
| target URL | existing path, or proposed path marked `(new)` |
| current ranking URL | blank if not ranking |
| status | `aligned`, `mismatch`, `cannibalized`, or `new page` |
| evidence | shared SERP URL count, and GSC impressions if the cluster has first-party demand |

## Handoff

Pass the highest-value cluster to `skills/seo-content-briefs` as one brief.
Do not hand over more clusters than the client can actually publish in the period.

Cannibalization findings are report actions, not briefs. Route them to the report's action list.

## Quality gates

- Every cluster names a target URL. No cluster is left unmapped.
- Every cluster carries evidence: shared SERP URLs, GSC impressions, or both.
- No keyword appears in two clusters.
- Any cluster built without SERP evidence is marked `[NEEDS:]`, never presented as validated.
- No new DataForSEO task was created by running this skill. If one was needed, it was deferred
  to the next scheduled pull and logged.
