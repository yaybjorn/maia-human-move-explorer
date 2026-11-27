import json

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_private_reporting_checks_current_role_and_no_store(monkeypatch, tmp_path):
    from app import insights, main

    snapshot = tmp_path / "snapshot.json"
    snapshot.write_text(json.dumps({"sources": {"appleSales": {"ok": True, "data": []}}}))
    monkeypatch.setattr(insights, "SNAPSHOT", snapshot)

    async def authorized(_request, _path):
        return {"authenticated": True, "user": {"roles": ["superadmin"]}}

    monkeypatch.setattr(main, "studio_authenticated_read", authorized)
    page = client.get("/studio/api/insights-page")
    assert page.status_code == 200
    assert page.headers["cache-control"] == "no-store"
    assert "Sales &amp; reviews" in client.get("/studio").text
    assert 'href="/studio/api/insights-page"' in client.get("/studio").text
    response = client.get("/studio/api/insights")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["sources"]["appleSales"]["data"] == []

    async def viewer(_request, _path):
        return {"authenticated": True, "user": {"roles": ["viewer"]}}

    monkeypatch.setattr(main, "studio_authenticated_read", viewer)
    assert client.get("/studio/api/insights-page").status_code == 200
    assert client.get("/studio/api/insights").status_code == 403

    async def anonymous(_request, _path):
        return {"authenticated": False}

    monkeypatch.setattr(main, "studio_authenticated_read", anonymous)
    page = client.get("/studio/api/insights-page")
    assert page.status_code == 200
    assert page.headers["cache-control"] == "no-store"
    assert "Loading insights" in page.text
    assert client.get("/studio/api/insights").status_code == 403
    assert client.post("/studio/api/insights").status_code == 405
    assert client.post("/studio/api/insights-page").status_code == 405


def test_missing_and_invalid_snapshot_are_unavailable(monkeypatch, tmp_path):
    from app import insights, main

    async def authorized(_request, _path):
        return {"authenticated": True, "user": {"roles": ["superadmin"]}}

    monkeypatch.setattr(main, "studio_authenticated_read", authorized)
    p = tmp_path / "snapshot.json"
    monkeypatch.setattr(insights, "SNAPSHOT", p)
    assert client.get("/studio/api/insights").status_code == 503
    p.write_text("{}")
    assert client.get("/studio/api/insights").status_code == 503
