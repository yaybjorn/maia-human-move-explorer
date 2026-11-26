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


def android_sales():
    # Reuse the established two-way pagination and order validation. Capture
    # only validated product totals; raw order identities never leave the page.
    original = play_sales.count_snapshot
    groups = {}

    def capture(data, today):
        count = original(data, today)
        if "pages" in data:
            for page in data["pages"]:
                for row in page["rows"]:
                    title, product, _ = row["product"].splitlines()
                    status = row["status"].strip().split("\n")[-1].strip()
                    if (
                        product.startswith(play_sales.PREFIX)
                        and not title.startswith("Test:")
                        and status == "Processed"
                    ):
                        if not title or len(title) > 200:
                            raise ValueError("invalid course name")
                        key = (product, title)
                        groups[key] = groups.get(key, 0) + 1
        return count

    play_sales.count_snapshot = capture
    try:
        count, checked = play_sales.snapshot()
    finally:
        play_sales.count_snapshot = original
    if sum(groups.values()) != count:
        raise ValueError("course count mismatch")
    return {
        "units": count,
        "checkedAt": checked.isoformat(),
        "courses": [
            {"course": title, "units": units} for (_, title), units in sorted(groups.items())
        ],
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
    snapshot_path = STATE / "snapshot.json"
    try:
        previous = json.loads(snapshot_path.read_text()).get("sources", {})
    except (OSError, ValueError, AttributeError):
        previous = {}
    archive_path = STATE / "play-reviews.json"
    archive = json.loads(archive_path.read_text()) if archive_path.exists() else {}
    now = dt.datetime.now(dt.UTC).isoformat()
    result = {"generatedAt": now, "sources": {}}

    def collect(name, fn):
        try:
            result["sources"][name] = {"ok": True, "checkedAt": now, "lastAttemptAt": now, "data": fn()}
        except Exception:  # noqa: BLE001 — preserve independent source failures without leaking upstream payloads
            old = previous.get(name, {})
            retained = {k: old[k] for k in ("data", "checkedAt", "archiveStartedAt") if k in old}
            result["sources"][name] = {**retained, "ok": False, "lastAttemptAt": now}

    def note_archive_start(name, path):
        metadata_path = STATE / "archive-metadata.json"
        metadata = json.loads(metadata_path.read_text()) if metadata_path.exists() else {}
        if name not in metadata:
            metadata[name] = None if path.exists() else now
            write_private(metadata_path, metadata)
        return metadata[name]

    def archived_apple_reviews():
        path = STATE / "apple-reviews.json"
        started = note_archive_start("appleReviews", path)
        saved = json.loads(path.read_text()) if path.exists() else {}
        for review in apple_reviews():
            saved[review["id"]] = review
        write_private(path, saved)
        return list(saved.values()), started

    collect("appleReviews", archived_apple_reviews)
    if result["sources"]["appleReviews"]["ok"]:
        data, started = result["sources"]["appleReviews"]["data"]
        result["sources"]["appleReviews"].update(data=data, archiveStartedAt=started)

    def play_reviews():
        started = note_archive_start("androidReviews", archive_path)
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
        return list(archive.values()), started

    collect("androidReviews", play_reviews)
    if result["sources"]["androidReviews"]["ok"]:
        data, started = result["sources"]["androidReviews"]["data"]
        result["sources"]["androidReviews"].update(data=data, archiveStartedAt=started)
    collect("appleSales", apple_sales)

    collect("androidSales", android_sales)
    write_private(snapshot_path, result)
    print(json.dumps({key: value["ok"] for key, value in result["sources"].items()}))


if __name__ == "__main__":
    main()
