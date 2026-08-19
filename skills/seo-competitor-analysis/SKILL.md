---
name: seo-competitor-analysis
description: >-
  Turn the quarterly competitor gap and LLM Mentions pulls into a positioning decision: who actually competes for the client's money keywords, what they own, where the openings are, and the one thing to do about it. Also use when a money keyword loses rank to an unknown domain, or when asked for a 'competitor gap' or 'who is beating us.' Quarterly by cost policy — pulls run via dataforseo-seo-workflows; backlink context via external-seo-enrichment.
version: 0.1.0
tags: [seo, geo, competitors, keyword-gap, llm-mentions, quarterly]
---

# SEO Competitor Analysis

## When to use

Use on the quarterly cycle, or during onboarding, once the competitor pulls have run.
The pulls are already sanctioned; this skill is the workflow that reads them.

Also use when a monthly report shows a fixed money keyword lost rank to a domain
that is not on the client's competitor list.

## Do not use

- Monthly. Competitor pulls are quarterly by policy. Monthly reports use only the
  competitor observations already visible in the SERP envelopes they reuse.
- To justify unscheduled pulls. If the answer needs data the quarterly run did not
  collect, mark it `[NEEDS:]` and let the next cycle collect it.

## Required reading

`methodology/dataforseo-cost-control.md` is the canonical list of what may be pulled and when.
This skill is a consumer of that policy and must not drift from it.
`skills/dataforseo-seo-workflows` holds the pull mechanics and pitfalls.

## Inputs

Quarterly defaults only. No new pull types.

| Input | Estimator slug |
| --- | --- |
| Competitor ranking keywords, for the gap diff | `labs_google_ranked_keywords` |
| Difficulty on contested terms | `labs_bulk_keyword_difficulty` |
| AI/GEO share of voice | `llm_mentions` |
| Who the SERP actually shows, per money keyword | reused `serp_google_organic_live_advanced` envelopes |
| Local competitor set, where local intent is high | `business_data_google_my_business_info` |

Estimate before running anything:

```bash
python scripts/dataforseo_cost_estimate.py estimate labs_google_ranked_keywords --count 3
```

## Workflow

1. **Fix the competitor set from the SERPs, not from the client.** The client names business
   rivals. The SERP names search rivals. They overlap less than clients expect. Take the domains
   that appear in the top 10 for the fixed money keywords, ranked by how many of those keywords
   they hold. Cap at three. A fourth competitor buys almost no new insight and costs a pull.
2. **Diff the keyword sets.** For each competitor, pull ranked keywords and subtract the client's.
   Keep only terms that are commercially relevant to the client. A competitor ranking for
   terms the client should not sell against is not a gap.
3. **Sort the gap into three buckets**, because they need different responses:
   - **Reachable** — client ranks 11-30, competitor ranks top 10. Fix the existing page.
   - **Structural** — competitor holds a page type the client has none of. Needs a new page.
   - **Ignore** — high difficulty, low commercial fit, or off-intent. Say so explicitly so it
     stops being re-litigated every quarter.
4. **Read LLM Mentions as a separate market.** Domains cited by AI engines are often not the
   domains ranking organically. Record both, and where they disagree, say which surface the
   client's buyers actually use. Keep the model pins the report already fixes; a mention
   without a named model is not evidence.
5. **Name the counter-position.** For the strongest competitor, state in one sentence what they
   are winning on and whether the client should match it, avoid it, or attack a flank.
   Matching a stronger competitor head-on is usually the wrong call for an SME.
6. **Reduce to one action.** The report carries at most three actions total across all sections.
   This skill contributes one candidate, with its evidence.

## Output

Three short blocks. Resist producing a competitor dossier nobody reads.

1. **Competitor set** — domain, money keywords held, whether SERP-derived or client-named.
2. **Gap table** — keyword, client position, competitor position, bucket, difficulty, target URL.
3. **Positioning call** — one paragraph, one recommended action, and what evidence would
   change the recommendation.

## Quality gates

- Every competitor in the set traces to a SERP envelope or a client-config entry. No invented rivals.
- Every gap row carries a position for both sides. A missing position is `[NEEDS:]`, not a guess.
- Every LLM Mentions claim names the model it came from.
- The ignore bucket is written down, not silently dropped.
- Pull count and estimated cost are recorded for the report appendix.
- Output contributes one action candidate, not a list of recommendations.
