#!/usr/bin/env python3
"""Fetch GA4 event counts for the monthly report's enquiry-event fields.

Emits CSV: event_name, count for the requested period (default: previous
calendar month). Filter to the client's enquiry events with repeated --event
flags; with no filter, all events are listed for discovery during onboarding.

Auth is the same service account as fetch_gsc.py. Add its client_email to the
GA4 property under Admin -> Property access management with the Viewer role.

ponytail: reuses fetch_gsc's openssl-signed JWT — still stdlib-only, no google-auth.
"""
from __future__ import annotations

import argparse
import csv
import datetime
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

from fetch_gsc import access_token, previous_month

SCOPE = "https://www.googleapis.com/auth/analytics.readonly"
API = "https://analyticsdata.googleapis.com/v1beta"
FIELDNAMES = ["event_name", "count"]


def fetch_events(token: str, property_id: str, start: str, end: str) -> list[dict[str, object]]:
    body = json.dumps(
        {
            "dateRanges": [{"startDate": start, "endDate": end}],
            "dimensions": [{"name": "eventName"}],
            "metrics": [{"name": "eventCount"}],
            "limit": 1000,
        }
    ).encode()
    request = urllib.request.Request(
        f"{API}/properties/{property_id}:runReport",
        data=body,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        report = json.load(response)
    return [
        {"event_name": row["dimensionValues"][0]["value"], "count": int(row["metricValues"][0]["value"])}
        for row in report.get("rows", []) or []
    ]


def filter_events(rows: list[dict[str, object]], wanted: list[str]) -> list[dict[str, object]]:
    """Keep requested events, emitting zero-count rows for any that are absent.

    A missing enquiry event must appear as 0, not vanish: the report reads
    absence as "no data source", zero as "no enquiries" — different diagnoses.
    """
    if not wanted:
        return rows
    by_name = {str(r["event_name"]): r for r in rows}
    return [by_name.get(name, {"event_name": name, "count": 0}) for name in wanted]


def self_check() -> int:
    rows = [
        {"event_name": "generate_lead", "count": 7},
        {"event_name": "page_view", "count": 900},
    ]
    picked = filter_events(rows, ["generate_lead", "phone_click"])
    assert picked == [
        {"event_name": "generate_lead", "count": 7},
        {"event_name": "phone_click", "count": 0},
    ], picked
    assert filter_events(rows, []) == rows
    assert list(picked[0]) == FIELDNAMES
    assert previous_month(datetime.date(2026, 3, 5)) == ("2026-02-01", "2026-02-28")
    print("self-check ok")
    return 0


def main() -> int:
    default_start, default_end = previous_month(datetime.date.today())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--property", help="GA4 numeric property ID (Admin -> Property details)")
    parser.add_argument("--event", action="append", default=[], help="Enquiry event name. Repeatable.")
    parser.add_argument("--start", default=default_start)
    parser.add_argument("--end", default=default_end)
    parser.add_argument(
        "--credentials",
        type=Path,
        default=os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"),
        help="Service account JSON. Defaults to $GOOGLE_APPLICATION_CREDENTIALS.",
    )
    parser.add_argument("--self-check", action="store_true")
    args = parser.parse_args()

    if args.self_check:
        return self_check()
    if not args.property:
        parser.error("--property is required")
    if not args.credentials:
        parser.error("set GOOGLE_APPLICATION_CREDENTIALS or pass --credentials")

    service_account = json.loads(Path(args.credentials).read_text(encoding="utf-8"))
    token = access_token(service_account, scope=SCOPE)
    try:
        rows = fetch_events(token, args.property, args.start, args.end)
    except urllib.error.HTTPError as error:
        if error.code in (401, 403):
            print(
                f"GA4 refused access to property {args.property}.\n"
                f"Add {service_account.get('client_email')} under Admin -> Property access\n"
                "management with the Viewer role, then retry.",
                file=sys.stderr,
            )
            return 1
        raise

    writer = csv.DictWriter(sys.stdout, fieldnames=FIELDNAMES)
    writer.writeheader()
    for row in filter_events(rows, args.event):
        writer.writerow(row)
    print(f"{len(rows)} event types, property {args.property}, {args.start}..{args.end}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
