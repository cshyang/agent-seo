#!/usr/bin/env python3
"""Estimate and log DataForSEO costs for agent-seo workflows.

Rates verified against dataforseo.com/pricing on 2026-08-19. Re-check before
quoting spend in a client report; DataForSEO changes rates without notice.
The goal is operational friction: make expensive choices visible before they
become habits.

DataForSEO bills most endpoints as `task + item`, not as a flat unit, so this
table carries both. Estimating a Labs pull without --items understates it by
roughly 10x: 1000 keyword ideas is one task and a thousand items.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

# usd_per_task: charged once per request. usd_per_item: charged per returned row.
# Endpoints billed as a flat unit carry usd_per_item 0.0.
COST_TABLE_USD = {
    # Live mode. The pricing page quotes one live rate and does not separate
    # regular from advanced; depth is the real cost lever, since a "SERP" is
    # 10 results and each extra 100 raises the task price.
    "serp_google_organic_live_advanced": {"usd_per_task": 0.002, "usd_per_item": 0.0},
    "serp_google_organic_live_regular": {"usd_per_task": 0.002, "usd_per_item": 0.0},
    # Labs "all other endpoints" tier. include_clickstream_data doubles the task price.
    "labs_google_keyword_ideas": {"usd_per_task": 0.012, "usd_per_item": 0.00012},
    "labs_google_ranked_keywords": {"usd_per_task": 0.012, "usd_per_item": 0.00012},
    "labs_bulk_keyword_difficulty": {"usd_per_task": 0.012, "usd_per_item": 0.00012},
    # Live mode, per business profile. Standard queue is $0.0015 if turnaround allows.
    "business_data_google_my_business_info": {"usd_per_task": 0.0054, "usd_per_item": 0.0},
    # Billed per page crawled, not per task. Pass pages as --items.
    # Basic crawl. load_javascript is 10x this, browser rendering 34x.
    "onpage_task_post": {"usd_per_task": 0.0, "usd_per_item": 0.00015},
    # Live mode base fee only. DataForSEO adds the underlying model's own charge,
    # which varies by model and prompt length and cannot be pinned here.
    "llm_responses": {"usd_per_task": 0.0006, "usd_per_item": 0.0},
    # UNCONFIRMED: the LLM Mentions pricing page states $0.1/task + $0.001/row, but
    # its own worked example contradicts those figures. Treat as a ceiling and
    # correct against a real invoice line before quoting it.
    "llm_mentions": {"usd_per_task": 0.1, "usd_per_item": 0.001},
}

# Real API paths, so an agent never has to browse the docs to find one.
# The DataForSEO MCP exposes a generic `api_request` tool; its docs index is ~54k
# tokens and a single endpoint page is 24k-44k, all of it paid for in context
# before any data arrives. Pinning the path here skips that entirely.
# Verified against docs.dataforseo.com llms.txt on 2026-08-19.
API_PATHS = {
    "serp_google_organic_live_advanced": "/v3/serp/google/organic/live/advanced",
    "serp_google_organic_live_regular": "/v3/serp/google/organic/live/regular",
    "labs_google_keyword_ideas": "/v3/dataforseo_labs/google/keyword_ideas/live",
    "labs_google_ranked_keywords": "/v3/dataforseo_labs/google/ranked_keywords/live",
    "labs_bulk_keyword_difficulty": "/v3/dataforseo_labs/google/bulk_keyword_difficulty/live",
    "business_data_google_my_business_info": "/v3/business_data/google/my_business_info/live",
    "onpage_task_post": "/v3/on_page/task_post",
    "llm_responses": "/v3/ai_optimization/chat_gpt/llm_responses/live",
    "llm_mentions": "/v3/ai_optimization/llm_mentions/top_mentioned_domains/live",
}


def estimate(endpoint: str, count: int, items: int = 0) -> float:
    if endpoint not in COST_TABLE_USD:
        raise KeyError(f"unknown endpoint: {endpoint}")
    rate = COST_TABLE_USD[endpoint]
    return rate["usd_per_task"] * count + rate["usd_per_item"] * items


def warning_for(endpoint: str, items: int) -> str | None:
    """Flag the estimate that silently understates: item-priced endpoint, no items."""
    if COST_TABLE_USD[endpoint]["usd_per_item"] > 0 and items == 0:
        return f"{endpoint} is billed per returned row; pass --items or this understates the cost"
    return None


def build_record(endpoint: str, count: int, items: int) -> dict[str, object]:
    record: dict[str, object] = {
        "endpoint": endpoint,
        "api_path": API_PATHS[endpoint],
        "count": count,
        "items": items,
        "estimated_usd": round(estimate(endpoint, count, items), 6),
    }
    warning = warning_for(endpoint, items)
    if warning:
        record["warning"] = warning
    return record


def self_check() -> int:
    assert set(COST_TABLE_USD) == set(API_PATHS), "cost table and path map disagree"
    for endpoint, path in API_PATHS.items():
        assert path.startswith("/v3/"), f"{endpoint} path is not a real API path: {path}"

    # 1000 keyword ideas is one task plus a thousand items: 0.012 + 0.12.
    assert estimate("labs_google_keyword_ideas", 1, 1000) == 0.132
    # The old flat-rate table charged 0.05 for the same pull, understating it 2.6x.
    assert estimate("serp_google_organic_live_advanced", 20) == 0.04
    assert estimate("onpage_task_post", 1, 500) == 0.075
    assert warning_for("labs_google_keyword_ideas", 0) is not None
    assert warning_for("serp_google_organic_live_advanced", 0) is None
    print("self-check ok")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    for name in ("estimate", "log"):
        cmd = sub.add_parser(name)
        cmd.add_argument("endpoint", choices=sorted(COST_TABLE_USD))
        cmd.add_argument("--count", type=int, default=1, help="Number of requests/tasks.")
        cmd.add_argument("--items", type=int, default=0, help="Rows or pages returned across those tasks.")
        if name == "log":
            cmd.add_argument("--note", default="")
            cmd.add_argument("--ledger", type=Path, default=Path(".seo-ops/dataforseo-ledger.jsonl"))

    sub.add_parser("self-check")

    args = parser.parse_args()
    if args.cmd == "self-check":
        return self_check()

    record = build_record(args.endpoint, args.count, args.items)
    if args.cmd == "estimate":
        print(json.dumps(record, indent=2))
        return 0

    record = {"ts": datetime.now(timezone.utc).isoformat(), **record, "note": args.note}
    args.ledger.parent.mkdir(parents=True, exist_ok=True)
    with args.ledger.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")
    print(json.dumps(record, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
