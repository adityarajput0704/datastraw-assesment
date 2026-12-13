#!/usr/bin/env python3
"""Exercise production HTTP, SPA, roster-readiness, and publish flows."""

import json
import sys
import time
from datetime import datetime
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo


def request(base_url, path, method="GET", body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = Request(
        f"{base_url.rstrip('/')}{path}",
        data=data,
        method=method,
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "X-Role": "OPS_MANAGER",
        },
    )
    try:
        with urlopen(req, timeout=15) as response:
            return response.status, response.read()
    except HTTPError as exc:
        return exc.code, exc.read()


def json_request(base_url, path, method="GET", body=None):
    status, content = request(base_url, path, method, body)
    try:
        payload = json.loads(content.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        payload = content.decode("utf-8", errors="replace")
    return status, payload


def next_month():
    today = datetime.now(ZoneInfo("Asia/Kolkata"))
    if today.month == 12:
        return f"{today.year + 1:04d}-01"
    return f"{today.year:04d}-{today.month + 1:02d}"


def report(name, passed, detail=""):
    print(f"{'PASS' if passed else 'FAIL'}: {name}" + (f" ({detail})" if detail else ""))


def main():
    if len(sys.argv) != 2:
        print("Usage: python3 scripts/smoke_test.py BASE_URL")
        return 2

    base_url = sys.argv[1].rstrip("/")
    failures = 0

    try:
        code, health = json_request(base_url, "/health")
        passed = code == 200 and health == {"status": "ok"}
    except (OSError, URLError, TimeoutError) as exc:
        code, passed = 0, False
        health = str(exc)
    report("GET /health", passed, f"HTTP {code}")
    failures += not passed

    try:
        code, page = request(base_url, "/")
        html = page.decode("utf-8", errors="replace")
        passed = code == 200 and "<html" in html.lower() and 'id="root"' in html
    except (OSError, URLError, TimeoutError):
        code, passed = 0, False
    report("Home page returns SPA HTML", passed, f"HTTP {code}")
    failures += not passed

    target_month = next_month()
    deadline = time.monotonic() + 90
    plan = None
    while time.monotonic() < deadline:
        try:
            code, plans = json_request(base_url, f"/api/v1/plans?month={target_month}")
            if code == 200 and isinstance(plans, list):
                available = [item for item in plans if item.get("status") != "ARCHIVED"]
                if available:
                    plan = available[0]
                    break
            status_code, startup = json_request(base_url, "/api/v1/startup")
            if status_code == 200 and startup.get("status") == "failed":
                break
        except (OSError, URLError, TimeoutError):
            pass
        time.sleep(2)

    passed = plan is not None
    report("Next-month plan exists", passed, f"{target_month}; waited up to 90 seconds")
    failures += not passed
    if plan is None:
        report("Summary matches Problems counts", False, "no next-month plan")
        report("Conditional plan blocks publish", False, "no next-month plan")
        report("Approved proposals allow publish", False, "no next-month plan")
        return 1

    plan_id = plan["id"]
    try:
        summary_code, summary = json_request(base_url, f"/api/v1/plans/{plan_id}/summary")
        grouped_code, grouped = json_request(
            base_url,
            f"/api/v1/plans/{plan_id}/issues/grouped?state=OPEN",
        )
        counts_match = (
            summary_code == 200
            and grouped_code == 200
            and summary.get("setup_problems_count") == grouped.get("setup_count")
            and summary.get("schedule_problems_count") == grouped.get("schedule_count")
        )
    except (OSError, URLError, TimeoutError):
        summary, counts_match = {}, False
    report("Summary matches Problems counts", counts_match)
    failures += not counts_match

    try:
        inbox_code, inbox = json_request(base_url, f"/api/v1/inbox?month={target_month}")
        proposals = [
            item
            for item in inbox.get("waiting_for_approval", [])
            if item.get("kind") == "staffing_proposal"
        ]
        conditional = (
            summary.get("plan_quality_status") == "CONDITIONAL"
            and summary.get("setup_proposals_count", 0) > 0
            and inbox_code == 200
            and bool(proposals)
        )
        publish_code, _ = json_request(base_url, f"/api/v1/plans/{plan_id}/publish", "POST", {})
        blocked = conditional and publish_code == 409
    except (OSError, URLError, TimeoutError):
        proposals, blocked = [], False
    report("Conditional plan with proposals blocks publish", blocked)
    failures += not blocked

    published = False
    if blocked:
        try:
            approved = True
            for proposal in proposals:
                approve_code, _ = json_request(
                    base_url,
                    "/api/v1/inbox/decide",
                    "POST",
                    {
                        "kind": "staffing_proposal",
                        "employee_id": proposal["employee_id"],
                        "process_id": proposal["process_id"],
                        "month": target_month,
                    },
                )
                approved = approved and approve_code == 200
            final_summary_code, final_summary = json_request(
                base_url, f"/api/v1/plans/{plan_id}/summary"
            )
            publish_code, _ = json_request(
                base_url, f"/api/v1/plans/{plan_id}/publish", "POST", {}
            )
            published = (
                approved
                and final_summary_code == 200
                and final_summary.get("plan_quality_status") == "COMPLETE"
                and publish_code == 200
            )
        except (OSError, URLError, TimeoutError, KeyError):
            published = False
    report("Approving proposals allows publish", published)
    failures += not published

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())