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
