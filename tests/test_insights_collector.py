import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "insights_collector", Path(__file__).parents[1] / "scripts/insights/collect.py"
)
collector = importlib.util.module_from_spec(spec)
spec.loader.exec_module(collector)


def test_paid_apple_units_exclude_refunds_free_and_unknown(monkeypatch):
    product = "com.gingergm.openingdrill.version.2.kilkenny.gambit"

    def row(price, refunded=False):
        return {
            "environment": "Production",
            "product_id": product,
            "refunded": refunded,
            "price_milliunits": price,
            "currency": None,
            "storefront": None,
        }

    monkeypatch.setattr(
        collector.sales,
        "fetch_apple",
        lambda: {"sales": [row(5000), row(0), row(None), row(5000, True)]},
    )
    result = collector.apple_sales()
    assert result["courses"] == [{"course": "Kilkenny Gambit", "units": 1}]
    assert result["zeroPriceExcluded"] == 1
    assert result["unknownPriceExcluded"] == 1


def test_android_course_totals_use_validated_snapshot(monkeypatch):
    import datetime as dt

    product = "com.gingergm.openingdrill.kilkenny"
    rows = [
        {"product": f"Kilkenny\n{product}\nBuy", "status": "Processed", "price": "GBP 4.99"},
        {"product": f"Kilkenny\n{product}\nBuy", "status": "Refunded", "price": "GBP 4.99"},
        {"product": f"Test: Kilkenny\n{product}\nBuy", "status": "Processed", "price": "GBP 4.99"},
    ]
    today = dt.date(2026, 11, 26)
    page = {
        "rows": rows,
        "range": [1, 3],
        "prevDisabled": "true",
        "nextDisabled": "true",
        "unfiltered": True,
        "date": "1 Jan 2008 - 26 Nov 2026 Select a date range",
    }

    def snapshot():
        return collector.play_sales.count_snapshot(
            {"pages": [page], "verified": True}, today
        ), dt.datetime(2026, 11, 26, tzinfo=dt.UTC)

    monkeypatch.setattr(collector.play_sales, "snapshot", snapshot)
    actual = collector.android_sales()
    assert actual["units"] == 1
    assert actual["courses"] == [{"course": "Kilkenny", "units": 1}]
