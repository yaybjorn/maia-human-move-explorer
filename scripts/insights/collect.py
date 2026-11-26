#!/usr/bin/env python3
"""Build a private, aggregate-only reporting snapshot on the existing reporting host.

The Play archive starts on first successful collection; Play API only supplies recent
reviews. The existing Discord collectors are independent and are not modified.
"""

import datetime as dt
import importlib.util
import json
import os
import sys
import tempfile
import urllib.request
from pathlib import Path

WORKSPACE = Path("/Users/odin/.openclaw/workspace")
sys.path.insert(0, str(WORKSPACE / "scripts"))
sys.path.insert(0, str(WORKSPACE / "repos/apps/gingergm-backend/scripts/sales-reporting"))
import coffee_sales_digest as sales
import play_sales
from pane_quote_review_monitor import load_env, make_token

STATE = WORKSPACE / "data/ggm-insights-private"


def module(path):
    spec = importlib.util.spec_from_file_location("play_review_monitor", path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def apple_reviews():
    token = make_token(load_env(WORKSPACE / "repos/apps/gingergm-ios/.env"))
    url = "https://api.appstoreconnect.apple.com/v1/apps/6791572231/customerReviews?limit=200"
    result, seen = [], set()
    while url:
        if (
            url in seen
            or not url.startswith("https://api.appstoreconnect.apple.com/v1/")
            or len(seen) >= 100
        ):
            raise ValueError("invalid pagination")
        seen.add(url)
        with urllib.request.urlopen(
            urllib.request.Request(url, headers={"Authorization": "Bearer " + token}), timeout=30
        ) as response:
            page = json.load(response)
        for item in page["data"]:
            a = item["attributes"]
            result.append(
                {
                    "id": item["id"],
                    "platform": "Apple",
                    "rating": a["rating"],
                    "title": a.get("title") or "",
                    "text": a.get("body") or "",
                    "author": a.get("reviewerNickname") or "",
                    "date": a.get("createdDate") or "",
                    "territory": a.get("territory") or "",
                }
            )
        url = page.get("links", {}).get("next")
    return result


def apple_sales():
    data = sales.fetch_apple()
    # Validate the source using the existing digest's fail-closed semantics first.
    sales.format_report(data)
    groups = {}
    unknown = zero = 0
    for row in data["sales"]:
        if row["refunded"]:
            continue
        price = row.get("price_milliunits")
        if price is None:
            unknown += 1
        elif price == 0:
            zero += 1
        else:
            product = row["product_id"]
            groups[product] = groups.get(product, 0) + 1
    return {
        "courses": [
            {"course": sales.TITLES.get(k, k), "units": v} for k, v in sorted(groups.items())
        ],
        "unknownPriceExcluded": unknown,
        "zeroPriceExcluded": zero,
    }


def write_private(path, value):
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".snapshot-")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(value, f, ensure_ascii=False, separators=(",", ":"))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def main():
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(STATE, 0o700)
    archive_path = STATE / "play-reviews.json"
    archive = json.loads(archive_path.read_text()) if archive_path.exists() else {}
    now = dt.datetime.now(dt.UTC).isoformat()
    result = {"generatedAt": now, "sources": {}}

    def collect(name, fn):
        try:
            result["sources"][name] = {"ok": True, "checkedAt": now, "data": fn()}
        except Exception:  # noqa: BLE001 — preserve independent source failures without leaking upstream payloads
            result["sources"][name] = {"ok": False, "checkedAt": now}

    collect("appleReviews", apple_reviews)

    def play_reviews():
        monitor = module(WORKSPACE / "data/gingergm-android-reviews/monitor.py")
        for r in monitor.fetch_reviews(monitor.access_token()):
            seconds = int(r["updated"].get("seconds", 0))
            archive[r["id"]] = {
                "id": r["id"],
                "platform": "Android",
                "rating": r["rating"],
                "title": "",
                "text": r["text"],
                "author": r["author"],
                "date": dt.datetime.fromtimestamp(seconds, dt.UTC).isoformat(),
                "territory": "",
            }
        write_private(archive_path, archive)
        return list(archive.values())

    collect("androidReviews", play_reviews)
    collect("appleSales", apple_sales)

    def android_sales():
        count, checked = play_sales.snapshot()
        return {"units": count, "checkedAt": checked.isoformat()}

    collect("androidSales", android_sales)
    write_private(STATE / "snapshot.json", result)
    print(json.dumps({key: value["ok"] for key, value in result["sources"].items()}))


if __name__ == "__main__":
    main()
