#!/usr/bin/env python3
"""Fetch Search Console query performance as a CSV that classify_gsc_queries.py reads.

Emits the same columns as a Search Console UI export: query, clicks, impressions,
ctr, position. Defaults to the previous calendar month.

Auth is a Google service account. The service account email must be added to the
property in Search Console -> Settings -> Users and permissions, with the Owner
role. Domain-wide delegation is not needed and does not grant this access.

ponytail: signs the auth JWT via the openssl binary instead of adding google-auth,
so this repo stays stdlib-only. Swap in google-auth if openssl is ever unavailable.
"""
from __future__ import annotations

import argparse
import base64
import csv
import datetime
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

TOKEN_URL = "https://oauth2.googleapis.com/token"
SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
API_ROOT = "https://searchconsole.googleapis.com/webmasters/v3/sites"
MAX_ROWS_PER_REQUEST = 25000
FIELDNAMES = ["query", "clicks", "impressions", "ctr", "position"]


def _b64url(raw: bytes) -> bytes:
    return base64.urlsafe_b64encode(raw).rstrip(b"=")


def _post_json(url: str, body: bytes, headers: dict[str, str]) -> dict[str, Any]:
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(request) as response:
        return json.load(response)


def access_token(service_account: dict[str, Any], scope: str = SCOPE) -> str:
    now = int(time.time())
    header = _b64url(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
    claims = _b64url(
        json.dumps(
            {
                "iss": service_account["client_email"],
                "scope": scope,
                "aud": TOKEN_URL,
                "iat": now,
                "exp": now + 3600,
            }
        ).encode()
    )
    signing_input = header + b"." + claims

    with tempfile.NamedTemporaryFile("w", suffix=".pem") as key_file:
        key_file.write(service_account["private_key"])
        key_file.flush()
        signed = subprocess.run(
            ["openssl", "dgst", "-sha256", "-sign", key_file.name],
            input=signing_input,
            capture_output=True,
            check=True,
        )

    assertion = signing_input + b"." + _b64url(signed.stdout)
    payload = urllib.parse.urlencode(
        {
            "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
            "assertion": assertion.decode(),
        }
    ).encode()
    token = _post_json(
        TOKEN_URL,
        payload,
        {"Content-Type": "application/x-www-form-urlencoded"},
    )
    return token["access_token"]


def fetch_rows(
    token: str,
    site_url: str,
    start_date: str,
    end_date: str,
    search_type: str,
) -> list[dict[str, Any]]:
    url = f"{API_ROOT}/{urllib.parse.quote(site_url, safe='')}/searchAnalytics/query"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    rows: list[dict[str, Any]] = []
    start_row = 0

    while True:
        body = json.dumps(
            {
                "startDate": start_date,
                "endDate": end_date,
                "dimensions": ["query"],
                "type": search_type,
                "rowLimit": MAX_ROWS_PER_REQUEST,
                "startRow": start_row,
            }
        ).encode()
        page = _post_json(url, body, headers).get("rows", []) or []
        rows.extend(page)
        if len(page) < MAX_ROWS_PER_REQUEST:
            return rows
        start_row += MAX_ROWS_PER_REQUEST


def format_row(row: dict[str, Any]) -> dict[str, Any]:
    """Match the Search Console UI export: ctr as a percent string, position to 1dp."""
    return {
        "query": row["keys"][0],
        "clicks": int(row.get("clicks", 0)),
        "impressions": int(row.get("impressions", 0)),
        "ctr": f"{round(row.get('ctr', 0.0) * 100, 2)}%",
        "position": round(row.get("position", 0.0), 1),
    }


def previous_month(today: datetime.date) -> tuple[str, str]:
    last_day = today.replace(day=1) - datetime.timedelta(days=1)
    return last_day.replace(day=1).isoformat(), last_day.isoformat()


def self_check() -> int:
    assert _b64url(b"\xfb\xff") == b"-_8", "base64url must be URL-safe and unpadded"

    row = format_row(
        {"keys": ["example service provider city"], "clicks": 12, "impressions": 240,
         "ctr": 0.05, "position": 8.4123}
    )
    assert list(row) == FIELDNAMES, f"header drifted from classifier contract: {list(row)}"
    assert row["ctr"] == "5.0%", row["ctr"]
    assert row["position"] == 8.4, row["position"]
    assert format_row({"keys": ["b"], "ctr": 0.1125, "position": 1.2})["ctr"] == "11.25%"

    sample = Path(__file__).resolve().parent.parent / "examples" / "sample-gsc-export.csv"
    if sample.exists():
        with sample.open(newline="", encoding="utf-8") as fh:
            header = next(csv.reader(fh))
        assert header == FIELDNAMES, f"sample export header is {header}, expected {FIELDNAMES}"

    assert previous_month(datetime.date(2026, 1, 15)) == ("2025-12-01", "2025-12-31")
    print("self-check ok")
    return 0


def main() -> int:
    default_start, default_end = previous_month(datetime.date.today())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", help="Property URL, e.g. sc-domain:example.com")
    parser.add_argument("--start", default=default_start, help="YYYY-MM-DD")
    parser.add_argument("--end", default=default_end, help="YYYY-MM-DD")
    parser.add_argument("--search-type", default="web", choices=["web", "image", "video", "news", "discover"])
    parser.add_argument(
        "--credentials",
        type=Path,
        default=os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"),
        help="Service account JSON. Defaults to $GOOGLE_APPLICATION_CREDENTIALS.",
    )
    parser.add_argument("--self-check", action="store_true", help="Run offline assertions and exit.")
    args = parser.parse_args()

    if args.self_check:
        return self_check()
    if not args.site:
        parser.error("--site is required")
    if not args.credentials:
        parser.error("set GOOGLE_APPLICATION_CREDENTIALS or pass --credentials")

    service_account = json.loads(Path(args.credentials).read_text(encoding="utf-8"))
    token = access_token(service_account)

    try:
        rows = fetch_rows(token, args.site, args.start, args.end, args.search_type)
    except urllib.error.HTTPError as error:
        if error.code in (403, 401):
            print(
                f"Search Console refused access to {args.site}.\n"
                f"Add {service_account.get('client_email')} in Search Console -> Settings ->\n"
                "Users and permissions -> Add user, with the Owner role, then retry.",
                file=sys.stderr,
            )
            return 1
        raise

    writer = csv.DictWriter(sys.stdout, fieldnames=FIELDNAMES)
    writer.writeheader()
    for row in rows:
        writer.writerow(format_row(row))
    print(f"{len(rows)} queries for {args.site} {args.start}..{args.end}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
